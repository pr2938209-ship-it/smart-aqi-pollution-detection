from django.contrib import admin

from .models import IoTDevice, SensorReading


@admin.register(IoTDevice)
class IoTDeviceAdmin(admin.ModelAdmin):
    list_display = ("device_id", "name", "location", "connection_status", "is_active", "last_seen")
    list_filter = ("connection_status", "is_active", "device_type")
    search_fields = ("device_id", "name", "location")


@admin.register(SensorReading)
class SensorReadingAdmin(admin.ModelAdmin):
    list_display = ("device", "aqi", "aqi_category", "pm25", "pm10", "temperature", "humidity", "source_type", "is_validated", "recorded_at")
    list_filter = ("aqi_category", "source_type", "is_validated", "device")
    search_fields = ("device__device_id", "aqi_category")
    date_hierarchy = "recorded_at"
