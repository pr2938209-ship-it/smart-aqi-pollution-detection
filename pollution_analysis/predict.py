"""
Inference module for AI Pollution Source Detection.

Loads the trained Random Forest Classifier + StandardScaler, computes class
probabilities, generates transparent feature reasoning, and explicitly marks
whether a prediction is a DEMO prediction (synthetic training data and/or
simulated telemetry) or a VALIDATED prediction (validated hardware telemetry +
field-validated model).
"""

import json
from typing import Dict, Optional

import joblib

from pollution_analysis.evaluate import load_evaluation_report
from pollution_analysis.preprocessing import preprocess_single_reading
from pollution_analysis.train_model import (
    METADATA_PATH,
    MODEL_PATH,
    SCALER_PATH,
    train_and_save_model,
)

_CACHED_ARTIFACTS = {}


def ensure_model_loaded() -> Dict:
    """Load trained Random Forest model & metadata; auto-retrain on missing or version-mismatched artifacts."""
    if not (MODEL_PATH.exists() and SCALER_PATH.exists() and METADATA_PATH.exists()):
        train_and_save_model()

    if "model" not in _CACHED_ARTIFACTS:
        try:
            _CACHED_ARTIFACTS["model"] = joblib.load(MODEL_PATH)
            _CACHED_ARTIFACTS["scaler"] = joblib.load(SCALER_PATH)
            with open(METADATA_PATH, "r", encoding="utf-8") as f:
                _CACHED_ARTIFACTS["metadata"] = json.load(f)
        except Exception:
            # Handle scikit-learn pickle incompatibility across Python/library versions
            _CACHED_ARTIFACTS.clear()
            train_and_save_model()
            _CACHED_ARTIFACTS["model"] = joblib.load(MODEL_PATH)
            _CACHED_ARTIFACTS["scaler"] = joblib.load(SCALER_PATH)
            with open(METADATA_PATH, "r", encoding="utf-8") as f:
                _CACHED_ARTIFACTS["metadata"] = json.load(f)

    return _CACHED_ARTIFACTS


def reload_model_cache() -> Dict:
    """Clear in-memory model cache and reload artifacts after retraining."""
    _CACHED_ARTIFACTS.clear()
    return ensure_model_loaded()


def _build_reasoning(features: Dict, predicted_source: str) -> str:
    """Generate human-readable diagnostic explanation from sensor features."""
    pm25 = float(features.get("pm25", 0))
    pm10 = float(features.get("pm10", 0))
    co = float(features.get("co_ppm", 0))
    no2 = float(features.get("no2_ppb", 0))
    mq135 = float(features.get("mq135_ppm", 0))
    pm_ratio = pm25 / (pm10 + 1e-5)

    if predicted_source == "Fire-related smoke":
        return (
            f"Fine-particle dominance (PM2.5/PM10 ratio {pm_ratio:.2f}, PM2.5={pm25:.1f} µg/m³) "
            f"combined with elevated CO ({co:.1f} ppm) and thermal smoke signature."
        )
    if predicted_source == "Industrial emissions":
        return (
            f"Coarse+fine particulate load (PM10={pm10:.1f} µg/m³) alongside elevated NO₂ "
            f"({no2:.0f} ppb) and MQ-135 VOC/gas levels ({mq135:.0f} ppm)."
        )
    if predicted_source == "Vehicle pollution":
        return (
            f"Exhaust gas ratio dominated by CO ({co:.1f} ppm) and NO₂ ({no2:.0f} ppb) "
            f"with urban roadside particulate profile (PM2.5={pm25:.1f} µg/m³)."
        )
    return (
        f"Balanced background particulate distribution (PM2.5={pm25:.1f}, PM10={pm10:.1f} µg/m³) "
        f"with relatively low combustion gas indicators (CO={co:.1f} ppm, NO₂={no2:.0f} ppb)."
    )


def predict_pollution_source(
    pm25: float,
    pm10: float,
    temperature: float,
    humidity: float,
    co_ppm: float = 2.4,
    no2_ppb: float = 48.0,
    mq135_ppm: float = 690.0,
    is_validated_sensor: bool = False,
    source_type: str = "SIMULATED",
) -> Dict:
    """
    Classify the most likely pollution source using the trained Random Forest model.

    Explicitly separates DEMO predictions from VALIDATED predictions:
    - If the model was trained on synthetic data OR the input telemetry is simulated/unvalidated,
      `is_demo=True` and `prediction_mode='DEMO_SYNTHETIC'`.
    - Only when BOTH a field-validated model and calibrated/validated hardware telemetry
      are present is `is_demo=False` and `prediction_mode='VALIDATED_LIVE'`.
    """
    artifacts = ensure_model_loaded()
    model = artifacts["model"]
    scaler = artifacts["scaler"]
    metadata = artifacts["metadata"]

    raw_input = {
        "pm25": float(pm25),
        "pm10": float(pm10),
        "temperature": float(temperature),
        "humidity": float(humidity),
        "co_ppm": float(co_ppm),
        "no2_ppb": float(no2_ppb),
        "mq135_ppm": float(mq135_ppm),
    }

    scaled_vec, engineered_df = preprocess_single_reading(raw_input, scaler)
    probs = model.predict_proba(scaled_vec)[0]
    classes = list(model.classes_)

    class_probabilities = {
        cls: round(float(prob) * 100, 2)
        for cls, prob in sorted(zip(classes, probs), key=lambda item: item[1], reverse=True)
    }

    top_source = next(iter(class_probabilities.keys()))
    top_confidence = class_probabilities[top_source]

    is_synthetic_model = bool(metadata.get("is_synthetic_training", True))
    is_demo = is_synthetic_model or (not is_validated_sensor) or (source_type != "ESP8266_LIVE")

    if not is_demo:
        prediction_mode = "VALIDATED_LIVE"
        validation_badge = "Validated Prediction"
        validation_note = (
            "Generated from calibrated ESP8266 live telemetry using a field-validated Random Forest model."
        )
    else:
        prediction_mode = "DEMO_SYNTHETIC"
        validation_badge = "Demo Prediction"
        reasons = []
        if is_synthetic_model:
            reasons.append("model trained on synthetic demonstration sensor profiles")
        if not is_validated_sensor or source_type != "ESP8266_LIVE":
            reasons.append("input telemetry is simulated or uncalibrated")
        validation_note = (
            "Demo Prediction (" + "; ".join(reasons) + "). Not a field-certified source attribution."
        )

    return {
        "predicted_source": top_source,
        "confidence_score": top_confidence,
        "probabilities": class_probabilities,
        "input_features": {
            **raw_input,
            "pm_ratio": round(float(engineered_df["pm_ratio"].iloc[0]), 3),
            "gas_index": round(float(engineered_df["gas_index"].iloc[0]), 2),
        },
        "prediction_mode": prediction_mode,
        "is_demo": is_demo,
        "validation_badge": validation_badge,
        "validation_note": validation_note,
        "model_version": metadata.get("model_version", "RF-v1.0-SyntheticDemo"),
        "reasoning": _build_reasoning(raw_input, top_source),
    }


def get_model_status_summary() -> Dict:
    """Return current Random Forest model metadata + evaluation metrics for dashboard/UI display."""
    artifacts = ensure_model_loaded()
    eval_report = load_evaluation_report()
    return {
        "metadata": artifacts["metadata"],
        "evaluation": eval_report,
    }
