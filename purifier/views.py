from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.csrf import csrf_exempt
from rest_framework import status
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from alerts.models import Alert
from dashboard.services import ensure_seed_data, evaluate_purifier_automation
from sensors.aqi_utils import classify_indian_aqi
from sensors.models import IoTDevice, SensorReading

from .models import PurifierCommandLog, PurifierStatus


@login_required
def purifier_view(request):
    """Air Purifier Control Panel supporting Auto/Manual modes, threshold configuration, and simulation."""
    ensure_seed_data()
    devices = IoTDevice.objects.all()
    selected_id = request.GET.get("device") or request.POST.get("device_id") or "ESP8266-NODE-01"
    device = IoTDevice.objects.filter(device_id=selected_id).first() or devices.first()

    latest_reading = (
        SensorReading.objects.filter(device=device).order_by("-recorded_at").first()
        if device
        else None
    )
    current_aqi = latest_reading.aqi if latest_reading else 185

    purifier, _ = PurifierStatus.objects.get_or_create(
        device=device,
        defaults={
            "mode": "AUTO",
            "is_on": current_aqi >= 150,
            "fan_speed": classify_indian_aqi(current_aqi).recommended_purifier_speed,
            "aqi_threshold": 150,
            "simulation_mode": True,
        },
    )

    if request.method == "POST":
        action = request.POST.get("action")

        if action == "turn_on":
            fan_speed = request.POST.get("fan_speed", "HIGH")
            purifier.mode = "MANUAL"
            purifier.is_on = True
            purifier.fan_speed = fan_speed if fan_speed != "STANDBY" else "MEDIUM"
            purifier.last_command = "ON"
            purifier.last_command_source = "USER_MANUAL"
            purifier.updated_by = request.user
            purifier.save()
            PurifierCommandLog.objects.create(
                purifier=purifier,
                command="ON",
                mode=purifier.mode,
                fan_speed=purifier.fan_speed,
                trigger_reason=f"Manual Turn ON by {request.user.username}",
                aqi_at_trigger=current_aqi,
            )
            messages.success(request, f"Air Purifier turned ON (Manual Mode, {purifier.fan_speed} speed).")

        elif action == "turn_off":
            purifier.mode = "MANUAL"
            purifier.is_on = False
            purifier.fan_speed = "STANDBY"
            purifier.last_command = "OFF"
            purifier.last_command_source = "USER_MANUAL"
            purifier.updated_by = request.user
            purifier.save()
            PurifierCommandLog.objects.create(
                purifier=purifier,
                command="OFF",
                mode=purifier.mode,
                fan_speed="STANDBY",
                trigger_reason=f"Manual Turn OFF by {request.user.username}",
                aqi_at_trigger=current_aqi,
            )
            messages.info(request, "Air Purifier turned OFF (Manual Standby).")

        elif action == "set_mode_auto":
            purifier.mode = "AUTO"
            purifier.updated_by = request.user
            purifier.save()
            evaluate_purifier_automation(device, current_aqi, user=request.user)
            purifier.refresh_from_db()
            PurifierCommandLog.objects.create(
                purifier=purifier,
                command=purifier.last_command,
                mode="AUTO",
                fan_speed=purifier.fan_speed,
                trigger_reason=f"Switched to Automatic Mode (threshold {purifier.aqi_threshold})",
                aqi_at_trigger=current_aqi,
            )
            messages.success(
                request,
                f"Automatic Mode enabled (threshold AQI ≥ {purifier.aqi_threshold}). Current relay: {purifier.status_label}.",
            )

        elif action == "set_mode_manual":
            purifier.mode = "MANUAL"
            purifier.updated_by = request.user
            purifier.save()
            messages.info(request, "Switched to Manual Control Mode.")

        elif action == "update_config":
            try:
                threshold = int(request.POST.get("aqi_threshold", purifier.aqi_threshold))
                threshold = max(50, min(400, threshold))
                sim_mode = request.POST.get("simulation_mode") == "on"
                purifier.aqi_threshold = threshold
                purifier.simulation_mode = sim_mode
                purifier.updated_by = request.user
                purifier.save()

                if purifier.mode == "AUTO":
                    evaluate_purifier_automation(device, current_aqi, user=request.user)
                    purifier.refresh_from_db()

                Alert.objects.create(
                    device=device,
                    title="Purifier Threshold Updated",
                    message=(
                        f"Activation threshold set to AQI {threshold} "
                        f"({'Simulated Relay' if sim_mode else 'Hardware Relay'} mode)."
                    ),
                    severity="INFO",
                    category="PURIFIER",
                    aqi_value=current_aqi,
                )
                messages.success(
                    request,
                    f"Threshold saved (AQI ≥ {threshold}) in {'Simulated' if sim_mode else 'ESP8266 Hardware Relay'} mode.",
                )
            except ValueError:
                messages.error(request, "Please enter a valid numeric AQI threshold between 50 and 400.")

        return redirect(f"/purifier/?device={device.device_id}")

    command_logs = purifier.logs.order_by("-created_at")[:12]
    category_meta = classify_indian_aqi(current_aqi)

    return render(
        request,
        "purifier.html",
        {
            "active_page": "purifier",
            "devices": devices,
            "device": device,
            "purifier": purifier,
            "latest_reading": latest_reading,
            "category_meta": category_meta,
            "command_logs": command_logs,
        },
    )


@csrf_exempt
@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def api_get_purifier_command(request):
    """
    ESP8266 Endpoint: GET /api/purifier/command/?device_id=ESP8266-NODE-01
    Returns desired relay state ('ON'/'OFF'), mode, fan speed, and configured threshold.
    """
    ensure_seed_data()
    device_id = request.GET.get("device_id", "ESP8266-NODE-01")
    device = IoTDevice.objects.filter(device_id=device_id).first()
    if not device:
        return Response(
            {"status": "error", "detail": f"Device '{device_id}' not found."},
            status=status.HTTP_404_NOT_FOUND,
        )

    purifier = PurifierStatus.objects.filter(device=device).first()
    if not purifier:
        return Response(
            {"status": "error", "detail": "No purifier controller mapped to this node."},
            status=status.HTTP_404_NOT_FOUND,
        )

    latest_reading = device.readings.order_by("-recorded_at").first()
    return Response(
        {
            "status": "ok",
            "device_id": device.device_id,
            "command": "ON" if purifier.is_on else "OFF",
            "relay_high": purifier.is_on,
            "mode": purifier.mode,
            "fan_speed": purifier.fan_speed,
            "aqi_threshold": purifier.aqi_threshold,
            "simulation_mode": purifier.simulation_mode,
            "latest_aqi": latest_reading.aqi if latest_reading else None,
            "updated_at": purifier.updated_at.isoformat(),
        }
    )


@csrf_exempt
@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def api_purifier_control(request):
    """
    REST Endpoint: POST /api/purifier/control/
    Allows remote toggling or ESP8266 acknowledgement of relay state.
    """
    device_id = request.data.get("device_id", "ESP8266-NODE-01")
    device = get_object_or_404(IoTDevice, device_id=device_id)
    purifier = get_object_or_404(PurifierStatus, device=device)

    command = str(request.data.get("command", "")).upper()
    mode = str(request.data.get("mode", purifier.mode)).upper()

    if mode in ("AUTO", "MANUAL"):
        purifier.mode = mode
    if command in ("ON", "OFF"):
        purifier.is_on = command == "ON"
        purifier.last_command = command
        purifier.fan_speed = request.data.get("fan_speed", "MEDIUM" if purifier.is_on else "STANDBY")
        purifier.last_command_source = "API_REMOTE"
    if "aqi_threshold" in request.data:
        purifier.aqi_threshold = max(50, min(400, int(request.data["aqi_threshold"])))

    purifier.save()
    return Response(
        {
            "status": "ok",
            "device_id": device.device_id,
            "is_on": purifier.is_on,
            "command": "ON" if purifier.is_on else "OFF",
            "mode": purifier.mode,
            "fan_speed": purifier.fan_speed,
            "aqi_threshold": purifier.aqi_threshold,
        }
    )
