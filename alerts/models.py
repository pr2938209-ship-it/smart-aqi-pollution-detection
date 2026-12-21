from django.db import models
from django.utils import timezone
from sensors.models import IoTDevice, SensorReading


class Alert(models.Model):
    """Environmental threshold alerts, AI pollution detection notices, and device health alerts."""

    SEVERITY_CHOICES = [
        ("INFO", "Info"),
        ("WARNING", "Warning"),
        ("HIGH", "High"),
        ("CRITICAL", "Critical"),
    ]

    CATEGORY_CHOICES = [
        ("AQI_THRESHOLD", "AQI Threshold Breach"),
        ("AI_SOURCE", "AI Source Detection"),
        ("PURIFIER", "Air Purifier Action"),
        ("DEVICE", "IoT Device Status"),
        ("SYSTEM", "System Notice"),
    ]

    device = models.ForeignKey(
        IoTDevice, null=True, blank=True, on_delete=models.SET_NULL, related_name="alerts"
    )
    reading = models.ForeignKey(
        SensorReading, null=True, blank=True, on_delete=models.SET_NULL, related_name="alerts"
    )
    title = models.CharField(max_length=160)
    message = models.TextField()
    severity = models.CharField(max_length=16, choices=SEVERITY_CHOICES, default="WARNING")
    category = models.CharField(max_length=24, choices=CATEGORY_CHOICES, default="AQI_THRESHOLD")
    aqi_value = models.IntegerField(null=True, blank=True)
    is_read = models.BooleanField(default=False)
    is_acknowledged = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)
    acknowledged_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Alert"
        verbose_name_plural = "Alerts"

    def __str__(self) -> str:
        return f"[{self.severity}] {self.title}"
