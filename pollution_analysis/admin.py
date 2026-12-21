from django.contrib import admin

from .models import PollutionPrediction


@admin.register(PollutionPrediction)
class PollutionPredictionAdmin(admin.ModelAdmin):
    list_display = ("predicted_source", "confidence_score", "prediction_mode", "is_demo", "device", "created_at")
    list_filter = ("predicted_source", "prediction_mode", "is_demo")
    readonly_fields = ("created_at",)
