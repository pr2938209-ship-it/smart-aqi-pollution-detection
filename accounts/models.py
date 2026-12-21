from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """Custom platform user with environmental monitoring preferences and health profile."""

    ROLE_CHOICES = [
        ("ADMIN", "Administrator"),
        ("OPERATOR", "Station Operator"),
        ("VIEWER", "Analyst / Viewer"),
    ]

    SENSITIVITY_CHOICES = [
        ("STANDARD", "Standard Adult"),
        ("SENSITIVE", "Sensitive Group"),
        ("ASTHMA_COPD", "Asthma / Respiratory Condition"),
        ("ELDERLY_CHILD", "Elderly / Children"),
    ]

    TEMP_UNIT_CHOICES = [
        ("C", "Celsius (°C)"),
        ("F", "Fahrenheit (°F)"),
    ]

    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default="OPERATOR")
    phone = models.CharField(max_length=20, blank=True)
    organization = models.CharField(max_length=120, blank=True, default="AeroSense Environmental Lab")
    location = models.CharField(max_length=120, blank=True, default="Ahmedabad, Gujarat")
    health_sensitivity = models.CharField(
        max_length=20, choices=SENSITIVITY_CHOICES, default="STANDARD"
    )
    aqi_alert_threshold = models.PositiveIntegerField(default=180)
    email_alerts = models.BooleanField(default=True)
    browser_notifications = models.BooleanField(default=True)
    preferred_temp_unit = models.CharField(max_length=2, choices=TEMP_UNIT_CHOICES, default="C")

    class Meta:
        verbose_name = "User"
        verbose_name_plural = "Users"

    @property
    def avatar_initials(self) -> str:
        if self.first_name and self.last_name:
            return f"{self.first_name[0]}{self.last_name[0]}".upper()
        if self.first_name:
            return self.first_name[:2].upper()
        return (self.username[:2] or "AQ").upper()

    def __str__(self) -> str:
        return f"{self.username} ({self.get_role_display()})"
