from django.contrib import admin

from .models import Alert


@admin.register(Alert)
class AlertAdmin(admin.ModelAdmin):
    list_display = ("title", "severity", "category", "aqi_value", "is_read", "is_acknowledged", "created_at")
    list_filter = ("severity", "category", "is_read", "is_acknowledged")
    search_fields = ("title", "message")
