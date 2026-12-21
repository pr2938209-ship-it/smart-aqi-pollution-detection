from django.conf import settings
from django.db import models
from sensors.models import IoTDevice


class PurifierStatus(models.Model):
    """Represents the relay-controlled air purifier state and automation threshold."""

    MODE_CHOICES = [
        ("AUTO", "Automatic Mode"),
        ("MANUAL", "Manual Mode"),
    ]

    FAN_SPEED_CHOICES = [
        ("STANDBY", "Standby"),
        ("LOW", "Low"),
        ("MEDIUM", "Medium"),
        ("HIGH", "High"),
        ("TURBO", "Turbo"),
    ]

    device = models.OneToOneField(
        IoTDevice,
        on_delete=models.CASCADE,
        related_name="purifier_status",
    )
    mode = models.CharField(max_length=16, choices=MODE_CHOICES, default="AUTO")
    is_on = models.BooleanField(default=True)
    fan_speed = models.CharField(max_length=16, choices=FAN_SPEED_CHOICES, default="MEDIUM")
    aqi_threshold = models.PositiveIntegerField(
        default=150,
        help_text="AQI value at or above which Automatic Mode turns the purifier relay ON.",
    )
    simulation_mode = models.BooleanField(
        default=True,
        help_text="True for simulated relay control; False when connected to physical ESP8266 relay.",
    )
    relay_pin = models.CharField(max_length=32, default="GPIO5 (D1)")
    last_command = models.CharField(max_length=24, default="ON")
    last_command_source = models.CharField(max_length=40, default="AUTO_THRESHOLD")
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Purifier Status"
        verbose_name_plural = "Purifier Statuses"

    @property
    def status_label(self) -> str:
        return "ON" if self.is_on else "OFF"

    def __str__(self) -> str:
        return f"{self.device.device_id} Purifier: {self.status_label} ({self.mode}, Threshold {self.aqi_threshold})"


class PurifierCommandLog(models.Model):
    """Historical audit log of manual, automatic, and ESP8266 purifier control transitions."""

    purifier = models.ForeignKey(
        PurifierStatus, on_delete=models.CASCADE, related_name="logs"
    )
    command = models.CharField(max_length=24)
    mode = models.CharField(max_length=16)
    fan_speed = models.CharField(max_length=16)
    trigger_reason = models.CharField(max_length=160)
    aqi_at_trigger = models.IntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Purifier Command Log"
        verbose_name_plural = "Purifier Command Logs"

    def __str__(self) -> str:
        return f"{self.purifier.device.device_id}: {self.command} ({self.mode}) - {self.trigger_reason}"
