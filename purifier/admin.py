from django.contrib import admin

from .models import PurifierCommandLog, PurifierStatus


@admin.register(PurifierStatus)
class PurifierStatusAdmin(admin.ModelAdmin):
    list_display = ("device", "mode", "is_on", "fan_speed", "aqi_threshold", "simulation_mode", "updated_at")
    list_filter = ("mode", "is_on", "simulation_mode")


@admin.register(PurifierCommandLog)
class PurifierCommandLogAdmin(admin.ModelAdmin):
    list_display = ("purifier", "command", "mode", "fan_speed", "aqi_at_trigger", "created_at")
    list_filter = ("command", "mode")
