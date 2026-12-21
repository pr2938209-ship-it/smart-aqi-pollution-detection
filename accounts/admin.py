from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ("username", "email", "role", "location", "aqi_alert_threshold", "is_staff")
    list_filter = ("role", "health_sensitivity", "is_staff", "is_active")
    fieldsets = BaseUserAdmin.fieldsets + (
        (
            "Smart AQI Preferences",
            {
                "fields": (
                    "role",
                    "phone",
                    "organization",
                    "location",
                    "health_sensitivity",
                    "aqi_alert_threshold",
                    "email_alerts",
                    "browser_notifications",
                    "preferred_temp_unit",
                )
            },
        ),
    )
