import json

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from dashboard.services import ensure_seed_data
from sensors.models import IoTDevice, SensorReading

from .models import PollutionPrediction
from .predict import get_model_status_summary, predict_pollution_source, reload_model_cache
from .train_model import train_and_save_model


@login_required
def pollution_analysis_view(request):
    """
    AI Pollution Source Detection UI:
    - Shows Random Forest model evaluation metrics (accuracy, CV, feature importances, confusion matrix).
    - Allows running on-demand Demo predictions with custom parameters or latest sensor reading.
    - Explicitly separates Demo Predictions from Validated Predictions.
    """
    ensure_seed_data()
    primary_device = IoTDevice.objects.filter(device_id="ESP8266-NODE-01").first() or IoTDevice.objects.first()
    latest_reading = (
        SensorReading.objects.filter(device=primary_device).order_by("-recorded_at").first()
        if primary_device
        else SensorReading.objects.order_by("-recorded_at").first()
    )

    active_prediction = None
    form_values = {
        "pm25": latest_reading.pm25 if latest_reading else 65.0,
        "pm10": latest_reading.pm10 if latest_reading else 110.0,
        "temperature": latest_reading.temperature if latest_reading else 30.0,
        "humidity": latest_reading.humidity if latest_reading else 55.0,
        "co_ppm": latest_reading.co_ppm if latest_reading else 2.4,
        "no2_ppb": latest_reading.no2_ppb if latest_reading else 48.0,
        "mq135_ppm": latest_reading.mq135_ppm if latest_reading else 690.0,
    }

    if request.method == "POST":
        action = request.POST.get("action", "predict")
        if action == "retrain":
            train_and_save_model()
            reload_model_cache()
            messages.success(
                request,
                "Random Forest Classifier retrained and re-evaluated on preprocessing pipeline.",
            )
            return redirect("pollution_analysis")

        try:
            form_values = {
                "pm25": float(request.POST.get("pm25", form_values["pm25"])),
                "pm10": float(request.POST.get("pm10", form_values["pm10"])),
                "temperature": float(request.POST.get("temperature", form_values["temperature"])),
                "humidity": float(request.POST.get("humidity", form_values["humidity"])),
                "co_ppm": float(request.POST.get("co_ppm", form_values["co_ppm"])),
                "no2_ppb": float(request.POST.get("no2_ppb", form_values["no2_ppb"])),
                "mq135_ppm": float(request.POST.get("mq135_ppm", form_values["mq135_ppm"])),
            }
            is_validated_input = request.POST.get("input_origin") == "VALIDATED"
            ml_result = predict_pollution_source(
                pm25=form_values["pm25"],
                pm10=form_values["pm10"],
                temperature=form_values["temperature"],
                humidity=form_values["humidity"],
                co_ppm=form_values["co_ppm"],
                no2_ppb=form_values["no2_ppb"],
                mq135_ppm=form_values["mq135_ppm"],
                is_validated_sensor=is_validated_input,
                source_type="ESP8266_LIVE" if is_validated_input else "SIMULATED",
            )
            saved_pred = PollutionPrediction.objects.create(
                device=primary_device,
                predicted_source=ml_result["predicted_source"],
                confidence_score=ml_result["confidence_score"],
                probabilities=ml_result["probabilities"],
                input_features=ml_result["input_features"],
                prediction_mode=ml_result["prediction_mode"],
                is_demo=ml_result["is_demo"],
                model_version=ml_result["model_version"],
                reasoning=ml_result["reasoning"],
            )
            active_prediction = {**ml_result, "id": saved_pred.id}
            messages.success(
                request,
                f"AI Source Analysis complete: {ml_result['predicted_source']} ({ml_result['confidence_score']:.1f}% confidence).",
            )
        except (TypeError, ValueError) as exc:
            messages.error(request, f"Invalid numeric feature input: {exc}")

    if active_prediction is None:
        latest_db_pred = PollutionPrediction.objects.order_by("-created_at").first()
        if latest_db_pred:
            active_prediction = {
                "predicted_source": latest_db_pred.predicted_source,
                "confidence_score": latest_db_pred.confidence_score,
                "probabilities": latest_db_pred.probabilities,
                "input_features": latest_db_pred.input_features,
                "prediction_mode": latest_db_pred.prediction_mode,
                "is_demo": latest_db_pred.is_demo,
                "validation_badge": "Demo Prediction" if latest_db_pred.is_demo else "Validated Prediction",
                "validation_note": (
                    "Demo Prediction (model trained on synthetic sensor profiles / simulated telemetry)."
                    if latest_db_pred.is_demo
                    else "Validated Prediction from calibrated live hardware."
                ),
                "model_version": latest_db_pred.model_version,
                "reasoning": latest_db_pred.reasoning,
            }
        else:
            active_prediction = predict_pollution_source(**form_values)

    model_summary = get_model_status_summary()
    recent_predictions = PollutionPrediction.objects.select_related("device").order_by("-created_at")[:10]

    return render(
        request,
        "pollution_analysis.html",
        {
            "active_page": "pollution_analysis",
            "form_values": form_values,
            "active_prediction": active_prediction,
            "probabilities_json": json.dumps(active_prediction["probabilities"]),
            "feature_importances_json": json.dumps(
                model_summary.get("evaluation", {}).get("feature_importances", [])
            ),
            "model_metadata": model_summary.get("metadata", {}),
            "evaluation_metrics": model_summary.get("evaluation", {}),
            "recent_predictions": recent_predictions,
        },
    )


@api_view(["POST"])
@permission_classes([AllowAny])
def api_predict_pollution(request):
    """REST endpoint for programmatic pollution source inference."""
    try:
        result = predict_pollution_source(
            pm25=float(request.data.get("pm25", 65.0)),
            pm10=float(request.data.get("pm10", 110.0)),
            temperature=float(request.data.get("temperature", 30.0)),
            humidity=float(request.data.get("humidity", 55.0)),
            co_ppm=float(request.data.get("co_ppm", 2.4)),
            no2_ppb=float(request.data.get("no2_ppb", 48.0)),
            mq135_ppm=float(request.data.get("mq135_ppm", 690.0)),
            is_validated_sensor=bool(request.data.get("is_validated", False)),
            source_type=str(request.data.get("source_type", "SIMULATED")),
        )
        return Response({"status": "ok", "prediction": result})
    except (TypeError, ValueError) as exc:
        return Response({"status": "error", "detail": str(exc)}, status=400)
