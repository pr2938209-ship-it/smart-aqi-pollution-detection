import csv
import json
from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.db.models import Avg, Max, Min
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from alerts.models import Alert
from pollution_analysis.models import PollutionPrediction
from purifier.models import PurifierStatus
from sensors.aqi_utils import classify_indian_aqi, get_aqi_scale_legend
from sensors.models import IoTDevice, SensorReading

from .services import ensure_seed_data, generate_simulated_reading


def home_view(request):
    """Public commercial SaaS landing page with live system preview."""
    ensure_seed_data()
    primary_device = IoTDevice.objects.filter(is_active=True).first() or IoTDevice.objects.first()
    latest_reading = (
        SensorReading.objects.filter(device=primary_device).order_by("-recorded_at").first()
        if primary_device
        else SensorReading.objects.order_by("-recorded_at").first()
    )
    purifier = (
        PurifierStatus.objects.filter(device=primary_device).first()
        if primary_device
        else PurifierStatus.objects.first()
    )
    category_meta = classify_indian_aqi(latest_reading.aqi if latest_reading else 185)

    return render(
        request,
        "home.html",
        {
            "latest_reading": latest_reading,
            "category_meta": category_meta,
            "purifier": purifier,
            "aqi_legend": get_aqi_scale_legend(),
            "device_count": IoTDevice.objects.count(),
            "reading_count": SensorReading.objects.count(),
        },
    )


def _get_primary_device(request):
    device_id = request.GET.get("device")
    if device_id:
        dev = IoTDevice.objects.filter(device_id=device_id).first()
        if dev:
            return dev
    return IoTDevice.objects.filter(device_id="ESP8266-NODE-01").first() or IoTDevice.objects.first()


@login_required
def dashboard_view(request):
    """Main SaaS environmental monitoring dashboard."""
    ensure_seed_data()
    devices = IoTDevice.objects.all()
    primary_device = _get_primary_device(request)

    latest_reading = (
        SensorReading.objects.filter(device=primary_device).order_by("-recorded_at").first()
        if primary_device
        else None
    )
    history_qs = (
        SensorReading.objects.filter(device=primary_device).order_by("-recorded_at")[:12]
        if primary_device
        else SensorReading.objects.none()
    )
    history_list = list(history_qs)
    chart_readings = list(reversed(history_list))

    purifier = PurifierStatus.objects.filter(device=primary_device).first() if primary_device else None
    latest_prediction = (
        PollutionPrediction.objects.filter(device=primary_device).order_by("-created_at").first()
        if primary_device
        else PollutionPrediction.objects.order_by("-created_at").first()
    )
    recent_alerts = Alert.objects.order_by("-created_at")[:5]

    aqi_val = latest_reading.aqi if latest_reading else 185
    category_meta = classify_indian_aqi(aqi_val)

    chart_payload = {
        "labels": [r.recorded_at.strftime("%H:%M") for r in chart_readings],
        "aqi": [r.aqi for r in chart_readings],
        "pm25": [r.pm25 for r in chart_readings],
        "pm10": [r.pm10 for r in chart_readings],
        "temperature": [r.temperature for r in chart_readings],
        "humidity": [r.humidity for r in chart_readings],
    }

    return render(
        request,
        "dashboard.html",
        {
            "active_page": "dashboard",
            "devices": devices,
            "primary_device": primary_device,
            "latest_reading": latest_reading,
            "category_meta": category_meta,
            "purifier": purifier,
            "latest_prediction": latest_prediction,
            "recent_alerts": recent_alerts,
            "historical_readings": history_list[:8],
            "chart_payload_json": json.dumps(chart_payload),
            "aqi_legend": get_aqi_scale_legend(),
        },
    )


@login_required
def monitoring_view(request):
    """Live AQI monitoring workspace with real-time polling, scenario simulator, and multi-axis charts."""
    ensure_seed_data()
    devices = IoTDevice.objects.all()
    primary_device = _get_primary_device(request)
    latest_reading = (
        SensorReading.objects.filter(device=primary_device).order_by("-recorded_at").first()
        if primary_device
        else None
    )
    chart_readings = list(
        reversed(list(SensorReading.objects.filter(device=primary_device).order_by("-recorded_at")[:20]))
    )
    purifier = PurifierStatus.objects.filter(device=primary_device).first() if primary_device else None
    category_meta = classify_indian_aqi(latest_reading.aqi if latest_reading else 185)

    chart_payload = {
        "labels": [r.recorded_at.strftime("%H:%M:%S") for r in chart_readings],
        "aqi": [r.aqi for r in chart_readings],
        "pm25": [r.pm25 for r in chart_readings],
        "pm10": [r.pm10 for r in chart_readings],
        "co_ppm": [r.co_ppm for r in chart_readings],
        "no2_ppb": [r.no2_ppb for r in chart_readings],
        "mq135_ppm": [r.mq135_ppm for r in chart_readings],
    }

    return render(
        request,
        "monitoring.html",
        {
            "active_page": "monitoring",
            "devices": devices,
            "primary_device": primary_device,
            "latest_reading": latest_reading,
            "category_meta": category_meta,
            "purifier": purifier,
            "chart_payload_json": json.dumps(chart_payload),
            "aqi_legend": get_aqi_scale_legend(),
        },
    )


@login_required
@require_POST
def simulate_reading_view(request):
    """AJAX/Form endpoint to simulate a new sensor telemetry reading."""
    ensure_seed_data()
    device_id = request.POST.get("device_id") or "ESP8266-NODE-01"
    scenario = request.POST.get("scenario", "auto")
    device = get_object_or_404(IoTDevice, device_id=device_id)
    result = generate_simulated_reading(device, scenario=scenario, user=request.user)
    reading = result["reading"]
    prediction = result["prediction"]
    purifier = result["purifier"]
    cat = classify_indian_aqi(reading.aqi)

    if request.headers.get("X-Requested-With") == "XMLHttpRequest" or request.POST.get("format") == "json":
        return JsonResponse(
            {
                "status": "ok",
                "reading": {
                    "id": reading.id,
                    "aqi": reading.aqi,
                    "aqi_category": reading.aqi_category,
                    "color_hex": cat.color_hex,
                    "badge_bg": cat.badge_bg,
                    "badge_text": cat.badge_text,
                    "pm25": reading.pm25,
                    "pm10": reading.pm10,
                    "temperature": reading.temperature,
                    "humidity": reading.humidity,
                    "co_ppm": reading.co_ppm,
                    "no2_ppb": reading.no2_ppb,
                    "mq135_ppm": reading.mq135_ppm,
                    "timestamp": reading.recorded_at.strftime("%H:%M:%S"),
                },
                "prediction": {
                    "predicted_source": prediction.predicted_source,
                    "confidence_score": prediction.confidence_score,
                    "is_demo": prediction.is_demo,
                },
                "purifier": {
                    "is_on": purifier.is_on,
                    "mode": purifier.mode,
                    "fan_speed": purifier.fan_speed,
                    "aqi_threshold": purifier.aqi_threshold,
                },
            }
        )
    return redirect(request.META.get("HTTP_REFERER", "dashboard"))


@login_required
def health_insights_view(request):
    """Personalized medical/environmental health guidance tied to current AQI and user sensitivity."""
    ensure_seed_data()
    primary_device = _get_primary_device(request)
    latest_reading = (
        SensorReading.objects.filter(device=primary_device).order_by("-recorded_at").first()
        if primary_device
        else None
    )
    aqi_val = latest_reading.aqi if latest_reading else 185
    category_meta = classify_indian_aqi(aqi_val)

    exposure_tips = [
        {
            "group": "General Public",
            "risk": "Low" if aqi_val <= 100 else ("Moderate" if aqi_val <= 200 else "High"),
            "advice": category_meta.advisory_general,
            "icon": "bi-people-fill",
        },
        {
            "group": "Asthma & Respiratory Patients",
            "risk": "Moderate" if aqi_val <= 100 else ("Elevated" if aqi_val <= 200 else "Severe"),
            "advice": category_meta.advisory_sensitive,
            "icon": "bi-lungs-fill",
        },
        {
            "group": "Children & Older Adults",
            "risk": "Low" if aqi_val <= 100 else ("Caution" if aqi_val <= 200 else "Stay Indoors"),
            "advice": (
                "Keep indoor HEPA purifier active when AQI exceeds 150 and schedule outdoor play when AQI drops below 100."
            ),
            "icon": "bi-heart-pulse-fill",
        },
        {
            "group": "Outdoor Fitness & Commuters",
            "risk": "Safe" if aqi_val <= 100 else ("Use N95 Mask" if aqi_val <= 250 else "Avoid Exercise"),
            "advice": (
                "Prefer indoor workouts if AQI > 150. Wear a certified N95/FFP2 respirator along busy traffic routes."
            ),
            "icon": "bi-bicycle",
        },
    ]

    return render(
        request,
        "health_insights.html",
        {
            "active_page": "health_insights",
            "primary_device": primary_device,
            "latest_reading": latest_reading,
            "category_meta": category_meta,
            "aqi_legend": get_aqi_scale_legend(),
            "exposure_tips": exposure_tips,
            "user_sensitivity": request.user.get_health_sensitivity_display(),
        },
    )


@login_required
def reports_view(request):
    """Historical environmental analytics, summary aggregations, and CSV report download."""
    ensure_seed_data()
    devices = IoTDevice.objects.all()
    selected_device_id = request.GET.get("device", "ALL")
    selected_category = request.GET.get("category", "ALL")
    days = int(request.GET.get("days", 7))

    cutoff = timezone.now() - timedelta(days=days)
    qs = SensorReading.objects.select_related("device").filter(recorded_at__gte=cutoff)

    if selected_device_id != "ALL":
        qs = qs.filter(device__device_id=selected_device_id)
    if selected_category != "ALL":
        qs = qs.filter(aqi_category=selected_category)

    if request.GET.get("export") == "csv":
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = f'attachment; filename="smart_aqi_report_{days}d.csv"'
        writer = csv.writer(response)
        writer.writerow(
            [
                "Timestamp",
                "Device ID",
                "Location",
                "AQI",
                "Category",
                "PM2.5 (µg/m³)",
                "PM10 (µg/m³)",
                "Temp (°C)",
                "Humidity (%)",
                "CO (ppm)",
                "NO2 (ppb)",
                "MQ135 (ppm)",
                "Source",
                "Validated",
            ]
        )
        for row in qs.order_by("-recorded_at"):
            writer.writerow(
                [
                    row.recorded_at.strftime("%Y-%m-%d %H:%M:%S"),
                    row.device.device_id,
                    row.device.location,
                    row.aqi,
                    row.aqi_category,
                    row.pm25,
                    row.pm10,
                    row.temperature,
                    row.humidity,
                    row.co_ppm,
                    row.no2_ppb,
                    row.mq135_ppm,
                    row.source_type,
                    "Yes" if row.is_validated else "No (Simulated)",
                ]
            )
        return response

    stats = qs.aggregate(
        avg_aqi=Avg("aqi"),
        max_aqi=Max("aqi"),
        min_aqi=Min("aqi"),
        avg_pm25=Avg("pm25"),
        avg_pm10=Avg("pm10"),
    )

    chart_rows = list(reversed(list(qs.order_by("-recorded_at")[:25])))
    chart_payload = {
        "labels": [r.recorded_at.strftime("%d %b %H:%M") for r in chart_rows],
        "aqi": [r.aqi for r in chart_rows],
        "pm25": [r.pm25 for r in chart_rows],
        "pm10": [r.pm10 for r in chart_rows],
    }

    category_counts = {}
    for cat in get_aqi_scale_legend():
        category_counts[cat["label"]] = qs.filter(aqi_category=cat["label"]).count()

    return render(
        request,
        "reports.html",
        {
            "active_page": "reports",
            "devices": devices,
            "readings": qs.order_by("-recorded_at")[:60],
            "total_count": qs.count(),
            "stats": stats,
            "selected_device_id": selected_device_id,
            "selected_category": selected_category,
            "days": days,
            "aqi_legend": get_aqi_scale_legend(),
            "chart_payload_json": json.dumps(chart_payload),
            "category_counts_json": json.dumps(category_counts),
        },
    )
