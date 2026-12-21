"""
Random Forest Classifier training script for Smart AQI Pollution Source Detection.

Run directly:
    python -m pollution_analysis.train_model
or call `train_and_save_model()` from Django management commands / views.
"""

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Optional

import joblib
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import cross_val_score

from pollution_analysis.evaluate import evaluate_classifier
from pollution_analysis.preprocessing import (
    ALL_FEATURE_COLUMNS,
    ML_ARTIFACTS_DIR,
    POLLUTION_CLASSES,
    load_and_preprocess_data,
)

MODEL_PATH = ML_ARTIFACTS_DIR / "pollution_rf_model.joblib"
SCALER_PATH = ML_ARTIFACTS_DIR / "feature_scaler.joblib"
METADATA_PATH = ML_ARTIFACTS_DIR / "model_metadata.json"


def train_and_save_model(
    csv_path: Optional[Path] = None,
    n_estimators: int = 200,
    max_depth: int = 14,
    random_state: int = 42,
) -> Dict:
    """
    Execute preprocessing, train a RandomForestClassifier, run evaluation,
    and persist model artifacts to disk.
    """
    ML_ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)

    data_bundle = load_and_preprocess_data(csv_path=csv_path, random_state=random_state)

    clf = RandomForestClassifier(
        n_estimators=n_estimators,
        max_depth=max_depth,
        min_samples_split=4,
        min_samples_leaf=2,
        class_weight="balanced",
        random_state=random_state,
        n_jobs=-1,
    )
    clf.fit(data_bundle["X_train_scaled"], data_bundle["y_train"])

    cv_scores = cross_val_score(
        clf,
        data_bundle["X_train_scaled"],
        data_bundle["y_train"],
        cv=5,
        scoring="accuracy",
    )

    # Save trained artifacts
    joblib.dump(clf, MODEL_PATH)
    joblib.dump(data_bundle["scaler"], SCALER_PATH)

    model_version = (
        "RF-v1.0-SyntheticDemo"
        if data_bundle["is_synthetic_dataset"]
        else "RF-v1.0-FieldValidated"
    )

    metadata = {
        "model_type": "RandomForestClassifier",
        "model_version": model_version,
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "dataset_origin": data_bundle["dataset_origin"],
        "is_synthetic_training": data_bundle["is_synthetic_dataset"],
        "train_samples": int(len(data_bundle["X_train"])),
        "test_samples": int(len(data_bundle["X_test"])),
        "feature_columns": ALL_FEATURE_COLUMNS,
        "classes": list(clf.classes_) if hasattr(clf, "classes_") else POLLUTION_CLASSES,
        "hyperparameters": {
            "n_estimators": n_estimators,
            "max_depth": max_depth,
            "min_samples_split": 4,
            "min_samples_leaf": 2,
        },
        "cv_accuracy_mean": round(float(cv_scores.mean()) * 100, 2),
        "cv_accuracy_std": round(float(cv_scores.std()) * 100, 2),
    }

    with open(METADATA_PATH, "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2)

    # Run separate model evaluation step
    eval_report = evaluate_classifier(
        model=clf,
        X_test_scaled=data_bundle["X_test_scaled"],
        y_test=data_bundle["y_test"],
        feature_columns=ALL_FEATURE_COLUMNS,
        metadata=metadata,
        save_report=True,
    )

    return {
        "metadata": metadata,
        "evaluation": eval_report,
        "model_path": str(MODEL_PATH),
    }


if __name__ == "__main__":
    result = train_and_save_model()
    print(f"Trained {result['metadata']['model_version']}")
    print(f"Test Accuracy: {result['evaluation']['accuracy_percent']}%")
    print(f"5-Fold CV Accuracy: {result['metadata']['cv_accuracy_mean']}%")
