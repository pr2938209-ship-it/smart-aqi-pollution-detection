from django.db import models
from sensors.models import IoTDevice, SensorReading


class PollutionPrediction(models.Model):
    """Stores Random Forest pollution source inference outputs and demo/validated status."""

    SOURCE_CATEGORIES = [
        ("Industrial emissions", "Industrial emissions"),
        ("Vehicle pollution", "Vehicle pollution"),
        ("Fire-related smoke", "Fire-related smoke"),
        ("General environmental pollution", "General environmental pollution"),
    ]

    PREDICTION_MODE_CHOICES = [
        ("DEMO_SYNTHETIC", "Demo Prediction (Synthetic Training / Simulated Input)"),
        ("VALIDATED_LIVE", "Validated Prediction (Calibrated Sensor Input)"),
    ]

    reading = models.ForeignKey(
        SensorReading,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="predictions",
    )
    device = models.ForeignKey(
        IoTDevice,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="predictions",
    )
    predicted_source = models.CharField(max_length=64, choices=SOURCE_CATEGORIES)
    confidence_score = models.FloatField(help_text="Prediction probability in % (0-100)")
    probabilities = models.JSONField(default=dict)
    input_features = models.JSONField(default=dict)
    prediction_mode = models.CharField(
        max_length=24, choices=PREDICTION_MODE_CHOICES, default="DEMO_SYNTHETIC"
    )
    is_demo = models.BooleanField(
        default=True,
        help_text="Explicitly flags whether this prediction is a demonstration estimate or validated.",
    )
    model_version = models.CharField(max_length=48, default="RF-Classifier-v1.0")
    reasoning = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Pollution Prediction"
        verbose_name_plural = "Pollution Predictions"

    def __str__(self) -> str:
        mode_tag = "DEMO" if self.is_demo else "VALIDATED"
        return f"[{mode_tag}] {self.predicted_source} ({self.confidence_score:.1f}%)"
