"""
Centralized domain orchestration, initial database seeding, and live sensor simulation services.
"""

import random
from datetime import timedelta
from typing import Dict, Optional

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from alerts.models import Alert
from pollution_analysis.models import PollutionPrediction
from pollution_analysis.predict import predict_pollution_source
from purifier.models import PurifierCommandLog, PurifierStatus
from sensors.aqi_utils import calculate_indian_aqi, classify_indian_aqi
from sensors.models import IoTDevice, SensorReading


def evaluate_purifier_automation(
    device: IoTDevice,
    aqi_value: int,
    user=None,
) -> Optional[PurifierStatus]:
    """
    Apply automatic purifier relay threshold logic if device purifier is in AUTO mode.
    Uses a 15-point hysteresis band when turning OFF to prevent rapid relay chatter.
    """
    purifier, _ = PurifierStatus.objects.get_or_create(
        device=device,
        defaults={
            "mode": "AUTO",
            "is_on": aqi_value >= 150,
            "fan_speed": classify_indian_aqi(aqi_value).recommended_purifier_speed,
            "aqi_threshold": 150,
            "simulation_mode": device.connection_status != "ONLINE",
            "updated_by": user,
        },
    )

    if purifier.mode != "AUTO":
        return purifier

    category = classify_indian_aqi(aqi_value)
    prev_on = purifier.is_on
    prev_speed = purifier.fan_speed

    if aqi_value >= purifier.aqi_threshold:
        target_on = True
        target_speed = (
            category.recommended_purifier_speed
            if category.recommended_purifier_speed != "STANDBY"
            else "LOW"
        )
    elif aqi_value <= max(0, purifier.aqi_threshold - 15):
        target_on = False
        target_speed = "STANDBY"
    else:
        target_on = prev_on
        target_speed = prev_speed if prev_on else "STANDBY"

    if target_on != prev_on or target_speed != prev_speed:
        purifier.is_on = target_on
        purifier.fan_speed = target_speed
        purifier.last_command = "ON" if target_on else "OFF"
        purifier.last_command_source = "AUTO_THRESHOLD"
        if user:
            purifier.updated_by = user
        purifier.save()

        reason = (
            f"Auto-activated: AQI {aqi_value} reached threshold {purifier.aqi_threshold}"
            if target_on
            else f"Auto-standby: AQI {aqi_value} dropped below hysteresis floor {max(0, purifier.aqi_threshold - 15)}"
        )
        PurifierCommandLog.objects.create(
            purifier=purifier,
            command=purifier.last_command,
            mode=purifier.mode,
            fan_speed=purifier.fan_speed,
            trigger_reason=reason,
            aqi_at_trigger=aqi_value,
        )

        Alert.objects.create(
            device=device,
            title=f"Air Purifier {'Activated' if target_on else 'Standby'} (Auto)",
            message=f"{device.name}: {reason}. Fan speed set to {purifier.fan_speed}.",
            severity="INFO",
            category="PURIFIER",
            aqi_value=aqi_value,
        )

    return purifier


def process_new_reading(
    device: IoTDevice,
    aqi: int,
    pm25: float,
    pm10: float,
    temperature: float,
    humidity: float,
    co_ppm: float = 2.4,
    no2_ppb: float = 48.0,
    mq135_ppm: float = 690.0,
    source_type: str = "SIMULATED",
    is_validated: bool = False,
    recorded_at=None,
    user=None,
) -> Dict:
    """
    Persist a new sensor reading, run Random Forest source classification,
    evaluate purifier automation, and generate threshold alerts.
    """
    reading = SensorReading.objects.create(
        device=device,
        aqi=int(aqi),
        pm25=round(float(pm25), 2),
        pm10=round(float(pm10), 2),
        temperature=round(float(temperature), 2),
        humidity=round(float(humidity), 2),
        co_ppm=round(float(co_ppm), 2),
        no2_ppb=round(float(no2_ppb), 2),
        mq135_ppm=round(float(mq135_ppm), 2),
        source_type=source_type,
        is_validated=is_validated,
        recorded_at=recorded_at or timezone.now(),
    )

    device.last_seen = reading.recorded_at
    device.save(update_fields=["last_seen"])

    ml_output = predict_pollution_source(
        pm25=reading.pm25,
        pm10=reading.pm10,
        temperature=reading.temperature,
        humidity=reading.humidity,
        co_ppm=reading.co_ppm,
        no2_ppb=reading.no2_ppb,
        mq135_ppm=reading.mq135_ppm,
        is_validated_sensor=is_validated,
        source_type=source_type,
    )

    prediction = PollutionPrediction.objects.create(
        reading=reading,
        device=device,
        predicted_source=ml_output["predicted_source"],
        confidence_score=ml_output["confidence_score"],
        probabilities=ml_output["probabilities"],
        input_features=ml_output["input_features"],
        prediction_mode=ml_output["prediction_mode"],
        is_demo=ml_output["is_demo"],
        model_version=ml_output["model_version"],
        reasoning=ml_output["reasoning"],
    )

    purifier = evaluate_purifier_automation(device, reading.aqi, user=user)

    # Alert generation on elevated AQI or fire smoke detection
    alert_created = None
    if reading.aqi > 300:
        alert_created = Alert.objects.create(
            device=device,
            reading=reading,
            title=f"Critical AQI Alert: {reading.aqi} ({reading.aqi_category})",
            message=(
                f"{device.name} reported severe particulate pollution (PM2.5: {reading.pm25} µg/m³, "
                f"PM10: {reading.pm10} µg/m³). Keep indoors and run purifier on Turbo."
            ),
            severity="CRITICAL",
            category="AQI_THRESHOLD",
            aqi_value=reading.aqi,
        )
    elif reading.aqi > 200:
        alert_created = Alert.objects.create(
            device=device,
            reading=reading,
            title=f"Poor Air Quality Alert: AQI {reading.aqi}",
            message=(
                f"{device.name} crossed 200 AQI threshold (PM2.5: {reading.pm25} µg/m³). "
                f"Estimated source: {prediction.predicted_source} ({prediction.confidence_score:.0f}%)."
            ),
            severity="HIGH",
            category="AQI_THRESHOLD",
            aqi_value=reading.aqi,
        )
    elif prediction.predicted_source == "Fire-related smoke" and prediction.confidence_score >= 70:
        alert_created = Alert.objects.create(
            device=device,
            reading=reading,
            title="AI Warning: Potential Fire-Related Smoke Signature",
            message=(
                f"Random Forest classifier flagged fire-related smoke ({prediction.confidence_score:.1f}% confidence, "
                f"Demo Mode) at {device.location}. Verify area immediately."
            ),
            severity="HIGH",
            category="AI_SOURCE",
            aqi_value=reading.aqi,
        )

    return {
        "reading": reading,
        "prediction": prediction,
        "purifier": purifier,
        "alert": alert_created,
    }


def generate_simulated_reading(device: IoTDevice, scenario: str = "auto", user=None) -> Dict:
    """
    Generate realistic simulated ESP8266 telemetry without requiring physical sensors.
    Supports targeted scenarios: 'auto', 'good', 'moderate', 'traffic', 'industrial', 'fire', 'baseline'.
    """
    if scenario == "baseline":
        pm25, pm10, temp, hum, co, no2, mq135, aqi = 65.0, 110.0, 30.0, 55.0, 2.4, 48.0, 690.0, 185
    elif scenario == "good":
        pm25 = random.uniform(14.0, 26.0)
        pm10 = random.uniform(32.0, 48.0)
        temp = random.uniform(24.0, 28.0)
        hum = random.uniform(52.0, 68.0)
        co = random.uniform(0.4, 0.9)
        no2 = random.uniform(14.0, 26.0)
        mq135 = random.uniform(400.0, 490.0)
        aqi = calculate_indian_aqi(pm25, pm10, co, no2, mq135)
    elif scenario == "traffic":
        pm25 = random.uniform(72.0, 108.0)
        pm10 = random.uniform(118.0, 172.0)
        temp = random.uniform(29.0, 34.0)
        hum = random.uniform(44.0, 58.0)
        co = random.uniform(5.8, 9.6)
        no2 = random.uniform(75.0, 115.0)
        mq135 = random.uniform(740.0, 920.0)
        aqi = calculate_indian_aqi(pm25, pm10, co, no2, mq135)
    elif scenario == "industrial":
        pm25 = random.uniform(105.0, 155.0)
        pm10 = random.uniform(220.0, 310.0)
        temp = random.uniform(31.0, 36.0)
        hum = random.uniform(40.0, 54.0)
        co = random.uniform(2.6, 4.4)
        no2 = random.uniform(102.0, 155.0)
        mq135 = random.uniform(960.0, 1280.0)
        aqi = calculate_indian_aqi(pm25, pm10, co, no2, mq135)
    elif scenario == "fire":
        pm25 = random.uniform(180.0, 265.0)
        pm10 = pm25 * random.uniform(1.10, 1.26)
        temp = random.uniform(36.0, 43.0)
        hum = random.uniform(22.0, 36.0)
        co = random.uniform(10.5, 17.5)
        no2 = random.uniform(44.0, 68.0)
        mq135 = random.uniform(1050.0, 1450.0)
        aqi = calculate_indian_aqi(pm25, pm10, co, no2, mq135)
    elif scenario == "moderate":
        pm25 = random.uniform(56.0, 74.0)
        pm10 = random.uniform(98.0, 132.0)
        temp = random.uniform(28.5, 31.5)
        hum = random.uniform(50.0, 60.0)
        co = random.uniform(2.0, 3.1)
        no2 = random.uniform(42.0, 58.0)
        mq135 = random.uniform(620.0, 740.0)
        aqi = max(135, min(198, calculate_indian_aqi(pm25, pm10, co, no2, mq135) + random.randint(25, 55)))
    else:
        # Smooth organic drift from previous reading
        prev = device.readings.order_by("-recorded_at").first()
        if prev:
            pm25 = max(12.0, min(320.0, prev.pm25 + random.uniform(-6.5, 7.5)))
            pm10 = max(pm25 + 12.0, min(420.0, prev.pm10 + random.uniform(-10.0, 12.0)))
            temp = max(18.0, min(45.0, prev.temperature + random.uniform(-0.6, 0.7)))
            hum = max(22.0, min(85.0, prev.humidity + random.uniform(-2.0, 2.0)))
            co = max(0.4, min(18.0, prev.co_ppm + random.uniform(-0.35, 0.4)))
            no2 = max(12.0, min(190.0, prev.no2_ppb + random.uniform(-4.5, 5.0)))
            mq135 = max(380.0, min(1550.0, prev.mq135_ppm + random.uniform(-28.0, 32.0)))
            aqi = max(25, min(480, prev.aqi + random.randint(-9, 11)))
        else:
            return generate_simulated_reading(device, scenario="baseline", user=user)

    return process_new_reading(
        device=device,
        aqi=aqi,
        pm25=pm25,
        pm10=pm10,
        temperature=temp,
        humidity=hum,
        co_ppm=co,
        no2_ppb=no2,
        mq135_ppm=mq135,
        source_type="SIMULATED",
        is_validated=False,
        user=user,
    )


@transaction.atomic
def ensure_seed_data() -> None:
    """
    Idempotently seed demo user, ESP8266 nodes, purifier status, 24h historical readings
    ending on the exact sample baseline (AQI 185, PM2.5 65, PM10 110, Temp 30°C, Humidity 55%),
    AI predictions, and sample alerts.
    """
    User = get_user_model()
    demo_user, created = User.objects.get_or_create(
        username="demo",
        defaults={
            "email": "demo@aerosense.ai",
            "first_name": "Priya",
            "last_name": "Sharma",
            "role": "ADMIN",
            "organization": "AeroSense Smart Environment Lab",
            "location": "Ahmedabad, Gujarat",
            "health_sensitivity": "STANDARD",
            "aqi_alert_threshold": 180,
            "is_staff": True,
            "is_superuser": True,
        },
    )
    if created:
        demo_user.set_password("SmartAQI@2026")
        demo_user.save()

    if IoTDevice.objects.exists():
        return

    now = timezone.now()

    node1 = IoTDevice.objects.create(
        device_id="ESP8266-NODE-01",
        name="Indoor Smart Lab Station",
        location="IT Block Lab 302, Campus Wing A",
        device_type="ESP8266 NodeMCU v3 + PMS5003 + MQ135 + DHT22",
        firmware_version="v2.4.1",
        ip_address="192.168.1.104",
        api_key="aqik_demo_esp8266_node01_2026",
        connection_status="SIMULATED",
        is_active=True,
        wifi_rssi=-52,
        uptime_seconds=129600,
        last_seen=now,
        owner=demo_user,
    )
    node2 = IoTDevice.objects.create(
        device_id="ESP8266-NODE-02",
        name="Main Gate Roadside Monitor",
        location="North Traffic Corridor, Gate 1",
        device_type="ESP8266 Wemos D1 Mini + GP2Y1010 + MQ135",
        firmware_version="v2.4.0",
        ip_address="192.168.1.118",
        api_key="aqik_demo_esp8266_node02_2026",
        connection_status="SIMULATED",
        is_active=True,
        has_relay=False,
        wifi_rssi=-64,
        uptime_seconds=86400,
        last_seen=now - timedelta(minutes=2),
        owner=demo_user,
    )
    node3 = IoTDevice.objects.create(
        device_id="ESP8266-NODE-03",
        name="Industrial Perimeter Edge Node",
        location="Estate East Boundary Sensor",
        device_type="ESP8266 NodeMCU v3 + PMS5003 + MQ135",
        firmware_version="v2.3.8",
        ip_address="192.168.1.142",
        api_key="aqik_demo_esp8266_node03_2026",
        connection_status="OFFLINE",
        is_active=False,
        has_lcd=False,
        wifi_rssi=-79,
        uptime_seconds=0,
        last_seen=now - timedelta(hours=5),
        owner=demo_user,
    )

    purifier1 = PurifierStatus.objects.create(
        device=node1,
        mode="AUTO",
        is_on=True,
        fan_speed="MEDIUM",
        aqi_threshold=150,
        simulation_mode=True,
        relay_pin="GPIO5 (D1)",
        last_command="ON",
        last_command_source="AUTO_THRESHOLD",
        updated_by=demo_user,
    )
    PurifierStatus.objects.create(
        device=node2,
        mode="MANUAL",
        is_on=False,
        fan_speed="STANDBY",
        aqi_threshold=180,
        simulation_mode=True,
        relay_pin="GPIO5 (D1)",
        last_command="OFF",
        last_command_source="USER",
        updated_by=demo_user,
    )

    # Seed 24-hour trajectory on Node 1 culminating in exact sample values (185, 65, 110, 30, 55)
    trajectory = [
        (23, 88, 34.0, 62.0, 26.2, 66.0, 1.1, 24.0, 480.0),
        (20, 96, 38.0, 68.0, 26.5, 64.0, 1.3, 28.0, 505.0),
        (17, 112, 42.0, 76.0, 27.0, 63.0, 1.6, 32.0, 540.0),
        (14, 128, 47.0, 84.0, 27.8, 61.0, 1.9, 36.0, 575.0),
        (11, 146, 52.0, 92.0, 28.4, 59.0, 2.2, 40.0, 610.0),
        (8, 168, 58.0, 102.0, 29.0, 58.0, 2.6, 46.0, 645.0),
        (6, 198, 70.0, 122.0, 29.6, 56.0, 3.8, 62.0, 725.0),
        (4, 212, 76.0, 134.0, 30.2, 54.0, 4.4, 70.0, 760.0),
        (2, 192, 68.0, 116.0, 30.1, 55.0, 2.8, 52.0, 705.0),
        (1, 188, 66.5, 112.0, 30.0, 55.0, 2.5, 49.0, 695.0),
        (0, 185, 65.0, 110.0, 30.0, 55.0, 2.4, 48.0, 690.0),
    ]

    latest_node1_reading = None
    for hours_ago, aqi, pm25, pm10, temp, hum, co, no2, mq135 in trajectory:
        rec_time = now - timedelta(hours=hours_ago)
        r = SensorReading.objects.create(
            device=node1,
            aqi=aqi,
            pm25=pm25,
            pm10=pm10,
            temperature=temp,
            humidity=hum,
            co_ppm=co,
            no2_ppb=no2,
            mq135_ppm=mq135,
            source_type="SIMULATED",
            is_validated=False,
            recorded_at=rec_time,
        )
        latest_node1_reading = r

    # Seed readings on Node 2 and Node 3 for multi-device dashboard & reports
    node2_reading = SensorReading.objects.create(
        device=node2,
        aqi=218,
        pm25=82.0,
        pm10=138.0,
        temperature=31.2,
        humidity=51.0,
        co_ppm=7.4,
        no2_ppb=92.0,
        mq135_ppm=790.0,
        source_type="SIMULATED",
        is_validated=False,
        recorded_at=now - timedelta(minutes=2),
    )
    SensorReading.objects.create(
        device=node3,
        aqi=246,
        pm25=98.0,
        pm10=214.0,
        temperature=32.8,
        humidity=47.0,
        co_ppm=3.1,
        no2_ppb=118.0,
        mq135_ppm=1040.0,
        source_type="SIMULATED",
        is_validated=False,
        recorded_at=now - timedelta(hours=5),
    )

    # Seed ML Predictions (clearly marked as Demo predictions)
    ml_node1 = predict_pollution_source(65.0, 110.0, 30.0, 55.0, 2.4, 48.0, 690.0, is_validated_sensor=False)
    PollutionPrediction.objects.create(
        reading=latest_node1_reading,
        device=node1,
        predicted_source=ml_node1["predicted_source"],
        confidence_score=ml_node1["confidence_score"],
        probabilities=ml_node1["probabilities"],
        input_features=ml_node1["input_features"],
        prediction_mode=ml_node1["prediction_mode"],
        is_demo=ml_node1["is_demo"],
        model_version=ml_node1["model_version"],
        reasoning=ml_node1["reasoning"],
    )

    ml_node2 = predict_pollution_source(82.0, 138.0, 31.2, 51.0, 7.4, 92.0, 790.0, is_validated_sensor=False)
    PollutionPrediction.objects.create(
        reading=node2_reading,
        device=node2,
        predicted_source=ml_node2["predicted_source"],
        confidence_score=ml_node2["confidence_score"],
        probabilities=ml_node2["probabilities"],
        input_features=ml_node2["input_features"],
        prediction_mode=ml_node2["prediction_mode"],
        is_demo=ml_node2["is_demo"],
        model_version=ml_node2["model_version"],
        reasoning=ml_node2["reasoning"],
    )

    # Seed Purifier audit logs
    PurifierCommandLog.objects.create(
        purifier=purifier1,
        command="ON",
        mode="AUTO",
        fan_speed="MEDIUM",
        trigger_reason="Auto-activated: AQI 185 exceeded configured threshold 150",
        aqi_at_trigger=185,
    )

    # Seed Alerts
    Alert.objects.create(
        device=node1,
        reading=latest_node1_reading,
        title="Moderate AQI Advisory: Indoor Station at 185",
        message="Indoor Smart Lab Station crossed 150 AQI. Simulated Auto Purifier engaged at MEDIUM speed.",
        severity="WARNING",
        category="AQI_THRESHOLD",
        aqi_value=185,
        is_read=False,
        created_at=now - timedelta(minutes=8),
    )
    Alert.objects.create(
        device=node2,
        reading=node2_reading,
        title="Poor Air Quality at North Traffic Corridor (AQI 218)",
        message="Peak morning traffic elevated CO (7.4 ppm) and NO₂ (92 ppb). Random Forest flagged Vehicle pollution.",
        severity="HIGH",
        category="AI_SOURCE",
        aqi_value=218,
        is_read=False,
        created_at=now - timedelta(minutes=25),
    )
    Alert.objects.create(
        device=node3,
        title="Heartbeat Lost: Industrial Perimeter Edge Node",
        message="ESP8266-NODE-03 has not transmitted telemetry for 5 hours. Check Wi-Fi RSSI or power supply.",
        severity="WARNING",
        category="DEVICE",
        is_read=True,
        is_acknowledged=True,
        created_at=now - timedelta(hours=3),
        acknowledged_at=now - timedelta(hours=2),
    )
