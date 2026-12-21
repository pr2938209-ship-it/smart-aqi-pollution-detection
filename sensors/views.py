from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from rest_framework import status
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from dashboard.services import (
    ensure_seed_data,
    generate_simulated_reading,
    process_new_reading,
)
from purifier.models import PurifierStatus

from .aqi_utils import calculate_indian_aqi
from .models import IoTDevice, SensorReading
from .serializers import (
    DeviceStatusUpdateSerializer,
    ESP8266ReadingUploadSerializer,
    IoTDeviceSerializer,
    SensorReadingSerializer,
)


def _authorize_device(request, device: IoTDevice) -> bool:
    """
    Validate optional X-Device-API-Key header for ESP8266 requests.
    Allows authenticated web users or matching device API keys (and accepts demo key when header omitted in dev).
    """
    api_key = request.headers.get("X-Device-API-Key") or request.data.get("api_key")
    if request.user.is_authenticated:
        return True
    if api_key:
        return api_key == device.api_key
    # Allow explicit device_id lookup in local academic demo if DEBUG=True
    from django.conf import settings

    return bool(settings.DEBUG)


@login_required
def devices_view(request):
    """Device management view (create, toggle status, regenerate key, inspect ESP8266 API)."""
    ensure_seed_data()

    if request.method == "POST":
        action = request.POST.get("action")

        if action == "add_device":
            device_id = request.POST.get("device_id", "").strip().upper()
            name = request.POST.get("name", "").strip()
            location = request.POST.get("location", "").strip()
            device_type = request.POST.get("device_type", "ESP8266 NodeMCU v3").strip()
            conn_status = request.POST.get("connection_status", "SIMULATED")

            if not device_id or not name or not location:
                messages.error(request, "Device ID, Name, and Location are required.")
            elif IoTDevice.objects.filter(device_id=device_id).exists():
                messages.error(request, f"Device ID '{device_id}' already exists.")
            else:
                device = IoTDevice.objects.create(
                    device_id=device_id,
                    name=name,
                    location=location,
                    device_type=device_type,
                    connection_status=conn_status,
                    last_seen=timezone.now(),
                    owner=request.user,
                )
                PurifierStatus.objects.create(
                    device=device,
                    mode="AUTO",
                    is_on=False,
                    fan_speed="STANDBY",
                    aqi_threshold=150,
                    simulation_mode=(conn_status == "SIMULATED"),
                    updated_by=request.user,
                )
                messages.success(request, f"IoT node '{device.name}' registered successfully.")
            return redirect("devices")

        elif action == "toggle_status":
            dev_pk = request.POST.get("device_pk")
            device = get_object_or_404(IoTDevice, pk=dev_pk)
            next_status = request.POST.get("next_status")
            if next_status in dict(IoTDevice.STATUS_CHOICES):
                device.connection_status = next_status
                device.is_active = next_status != "OFFLINE"
                device.last_seen = timezone.now()
                device.save()
                messages.success(
                    request, f"{device.device_id} switched to {device.get_connection_status_display()}."
                )
            return redirect("devices")

        elif action == "push_test_telemetry":
            dev_pk = request.POST.get("device_pk")
            device = get_object_or_404(IoTDevice, pk=dev_pk)
            generate_simulated_reading(device, scenario="auto")
            messages.success(request, f"Simulated telemetry packet recorded for {device.device_id}.")
            return redirect("devices")

    devices = IoTDevice.objects.prefetch_related("readings").all()
    return render(
        request,
        "devices.html",
        {
            "devices": devices,
            "active_page": "devices",
        },
    )


@csrf_exempt
@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def api_upload_reading(request):
    """
    ESP8266 Endpoint: POST /api/sensors/upload/
    Accepts JSON telemetry from ESP8266 (or simulator) and triggers AQI calculation,
    AI pollution source classification, purifier automation, and alert generation.
    """
    serializer = ESP8266ReadingUploadSerializer(data=request.data)
    if not serializer.is_valid():
        return Response({"status": "error", "errors": serializer.errors}, status=status.HTTP_400_BAD_REQUEST)

    data = serializer.validated_data
    device = IoTDevice.objects.filter(device_id=data["device_id"]).first()
    if not device:
        return Response(
            {"status": "error", "detail": f"Unknown device_id '{data['device_id']}'."},
            status=status.HTTP_404_NOT_FOUND,
        )

    if not _authorize_device(request, device):
        return Response(
            {"status": "error", "detail": "Invalid or missing X-Device-API-Key."},
            status=status.HTTP_401_UNAUTHORIZED,
        )

    if data.get("ip_address"):
        device.ip_address = data["ip_address"]
    if "wifi_rssi" in data:
        device.wifi_rssi = data["wifi_rssi"]
    device.connection_status = "ONLINE"
    device.is_active = True
    device.last_seen = timezone.now()
    device.save()

    aqi_val = data.get("aqi")
    if aqi_val is None:
        aqi_val = calculate_indian_aqi(
            pm25=data["pm25"],
            pm10=data["pm10"],
            co_ppm=data.get("co_ppm"),
            no2_ppb=data.get("no2_ppb"),
            mq135_ppm=data.get("mq135_ppm"),
        )

    result = process_new_reading(
        device=device,
        aqi=aqi_val,
        pm25=data["pm25"],
        pm10=data["pm10"],
        temperature=data["temperature"],
        humidity=data["humidity"],
        co_ppm=data.get("co_ppm", 2.2),
        no2_ppb=data.get("no2_ppb", 45.0),
        mq135_ppm=data.get("mq135_ppm", 650.0),
        source_type="ESP8266_LIVE",
        is_validated=bool(data.get("is_validated", True)),
    )

    reading = result["reading"]
    purifier = result["purifier"]
    prediction = result["prediction"]

    return Response(
        {
            "status": "ok",
            "reading": SensorReadingSerializer(reading).data,
            "ai_prediction": {
                "predicted_source": prediction.predicted_source,
                "confidence_score": prediction.confidence_score,
                "prediction_mode": prediction.prediction_mode,
                "is_demo": prediction.is_demo,
            },
            "purifier_command": {
                "command": "ON" if purifier.is_on else "OFF",
                "is_on": purifier.is_on,
                "mode": purifier.mode,
                "fan_speed": purifier.fan_speed,
                "aqi_threshold": purifier.aqi_threshold,
            },
        },
        status=status.HTTP_201_CREATED,
    )


@api_view(["GET"])
@permission_classes([AllowAny])
def api_latest_aqi(request):
    """
    ESP8266 & Frontend Polling Endpoint: GET /api/sensors/latest/
    Optional query parameter: ?device_id=ESP8266-NODE-01
    """
    ensure_seed_data()
    device_id = request.GET.get("device_id")
    qs = SensorReading.objects.select_related("device")
    if device_id:
        qs = qs.filter(device__device_id=device_id)

    reading = qs.order_by("-recorded_at").first()
    if not reading:
        return Response({"status": "empty", "detail": "No readings recorded yet."}, status=404)

    purifier = PurifierStatus.objects.filter(device=reading.device).first()
    history = list(
        qs.filter(device=reading.device).order_by("-recorded_at")[:15]
    )
    history.reverse()

    return Response(
        {
            "status": "ok",
            "latest": SensorReadingSerializer(reading).data,
            "device": IoTDeviceSerializer(reading.device).data,
            "purifier": {
                "is_on": purifier.is_on if purifier else False,
                "mode": purifier.mode if purifier else "AUTO",
                "fan_speed": purifier.fan_speed if purifier else "STANDBY",
                "aqi_threshold": purifier.aqi_threshold if purifier else 150,
                "simulation_mode": purifier.simulation_mode if purifier else True,
            },
            "history": [
                {
                    "timestamp": item.recorded_at.strftime("%H:%M:%S"),
                    "aqi": item.aqi,
                    "pm25": item.pm25,
                    "pm10": item.pm10,
                    "temperature": item.temperature,
                    "humidity": item.humidity,
                }
                for item in history
            ],
        }
    )


@csrf_exempt
@api_view(["POST", "PATCH"])
@authentication_classes([])
@permission_classes([AllowAny])
def api_update_device_status(request):
    """
    ESP8266 Endpoint: POST /api/sensors/device-status/
    Updates device heartbeat, IP address, RSSI, firmware version, and connection state.
    """
    serializer = DeviceStatusUpdateSerializer(data=request.data)
    if not serializer.is_valid():
        return Response({"status": "error", "errors": serializer.errors}, status=status.HTTP_400_BAD_REQUEST)

    data = serializer.validated_data
    device = IoTDevice.objects.filter(device_id=data["device_id"]).first()
    if not device:
        return Response(
            {"status": "error", "detail": f"Unknown device_id '{data['device_id']}'."},
            status=status.HTTP_404_NOT_FOUND,
        )

    if not _authorize_device(request, device):
        return Response({"status": "error", "detail": "Invalid API key."}, status=status.HTTP_401_UNAUTHORIZED)

    device.connection_status = data.get("connection_status", "ONLINE")
    device.is_active = device.connection_status != "OFFLINE"
    if data.get("firmware_version"):
        device.firmware_version = data["firmware_version"]
    if data.get("ip_address"):
        device.ip_address = data["ip_address"]
    if "wifi_rssi" in data:
        device.wifi_rssi = data["wifi_rssi"]
    if "uptime_seconds" in data:
        device.uptime_seconds = data["uptime_seconds"]
    device.last_seen = timezone.now()
    device.save()

    return Response({"status": "ok", "device": IoTDeviceSerializer(device).data})
