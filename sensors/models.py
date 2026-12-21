import secrets
from django.conf import settings
from django.db import models
from django.utils import timezone

from .aqi_utils import classify_indian_aqi


def generate_device_api_key() -> str:
    return f"aqik_{secrets.token_hex(16)}"


class IoTDevice(models.Model):
    """Represents an ESP8266 air quality monitoring & purifier relay hardware node."""

    STATUS_CHOICES = [
        ("ONLINE", "Online (Live Hardware)"),
        ("SIMULATED", "Simulated Mode"),
        ("OFFLINE", "Offline"),
        ("MAINTENANCE", "Maintenance"),
    ]

    device_id = models.CharField(max_length=64, unique=True)
    name = models.CharField(max_length=120)
    location = models.CharField(max_length=150)
    device_type = models.CharField(max_length=80, default="ESP8266 NodeMCU v3")
    firmware_version = models.CharField(max_length=32, default="v2.4.1")
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    api_key = models.CharField(max_length=64, unique=True, default=generate_device_api_key)
    connection_status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="SIMULATED")
    is_active = models.BooleanField(default=True)

    # Hardware peripherals connected to the ESP8266 node
    has_pm25 = models.BooleanField(default=True, verbose_name="PM2.5 Laser Sensor")
    has_mq135 = models.BooleanField(default=True, verbose_name="MQ-135 Gas Sensor")
    has_dht = models.BooleanField(default=True, verbose_name="DHT22 Temp/Humidity")
    has_relay = models.BooleanField(default=True, verbose_name="Relay Purifier Control")
    has_lcd = models.BooleanField(default=True, verbose_name="16x2 I2C LCD")
    has_buzzer = models.BooleanField(default=True, verbose_name="Alert Buzzer & LEDs")

    wifi_rssi = models.IntegerField(default=-56, help_text="Wi-Fi signal strength in dBm")
    uptime_seconds = models.PositiveIntegerField(default=43200)
    last_seen = models.DateTimeField(null=True, blank=True)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="devices",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-is_active", "device_id"]
        verbose_name = "IoT Device"
        verbose_name_plural = "IoT Devices"

    @property
    def is_connected(self) -> bool:
        return self.connection_status in ("ONLINE", "SIMULATED")

    @property
    def latest_reading(self):
        return self.readings.order_by("-recorded_at").first()

    def __str__(self) -> str:
        return f"{self.name} [{self.device_id}]"


class SensorReading(models.Model):
    """Stores time-series air quality & environmental telemetry from IoT or simulated sensors."""

    SOURCE_CHOICES = [
        ("SIMULATED", "Simulated Telemetry"),
        ("ESP8266_LIVE", "ESP8266 Live Hardware"),
        ("MANUAL", "Manual Calibration Entry"),
    ]

    device = models.ForeignKey(IoTDevice, on_delete=models.CASCADE, related_name="readings")
    aqi = models.PositiveIntegerField()
    aqi_category = models.CharField(max_length=24, blank=True)
    pm25 = models.FloatField(help_text="Fine particulate matter PM2.5 (µg/m³)")
    pm10 = models.FloatField(help_text="Coarse particulate matter PM10 (µg/m³)")
    temperature = models.FloatField(help_text="Ambient temperature (°C)")
    humidity = models.FloatField(help_text="Relative humidity (%)")
    co_ppm = models.FloatField(default=2.1, help_text="Carbon Monoxide (ppm)")
    no2_ppb = models.FloatField(default=44.0, help_text="Nitrogen Dioxide (ppb)")
    mq135_ppm = models.FloatField(default=640.0, help_text="MQ-135 gas concentration (ppm)")
    source_type = models.CharField(max_length=20, choices=SOURCE_CHOICES, default="SIMULATED")
    is_validated = models.BooleanField(
        default=False,
        help_text="True only for field-validated physical sensor readings.",
    )
    recorded_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["-recorded_at"]
        verbose_name = "Sensor Reading"
        verbose_name_plural = "Sensor Readings"

    def save(self, *args, **kwargs):
        category_info = classify_indian_aqi(self.aqi)
        self.aqi_category = category_info.label
        super().save(*args, **kwargs)

    @property
    def category_meta(self):
        return classify_indian_aqi(self.aqi)

    def __str__(self) -> str:
        return f"{self.device.device_id} | AQI {self.aqi} ({self.aqi_category}) @ {self.recorded_at:%Y-%m-%d %H:%M}"
