"""
Model evaluation module for the Random Forest Pollution Source Classifier.

Computes held-out accuracy, macro/weighted precision/recall/F1, confusion matrix,
per-class classification metrics, and feature importances, persisting the evaluation
report to JSON for inspection in the Django UI.
"""

import json
from pathlib import Path
from typing import Dict, List, Optional

import joblib
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)

from pollution_analysis.preprocessing import (
    ALL_FEATURE_COLUMNS,
    ML_ARTIFACTS_DIR,
    POLLUTION_CLASSES,
    load_and_preprocess_data,
)

EVAL_REPORT_PATH = ML_ARTIFACTS_DIR / "evaluation_metrics.json"


def evaluate_classifier(
    model,
    X_test_scaled,
    y_test,
    feature_columns: List[str],
    metadata: Optional[Dict] = None,
    save_report: bool = True,
) -> Dict:
    """Compute comprehensive evaluation metrics on the held-out test split."""
    y_pred = model.predict(X_test_scaled)
    labels = list(model.classes_) if hasattr(model, "classes_") else POLLUTION_CLASSES

    acc = accuracy_score(y_test, y_pred)
    precision_macro = precision_score(y_test, y_pred, average="macro", zero_division=0)
    recall_macro = recall_score(y_test, y_pred, average="macro", zero_division=0)
    f1_macro = f1_score(y_test, y_pred, average="macro", zero_division=0)

    cm = confusion_matrix(y_test, y_pred, labels=labels)
    cls_report = classification_report(
        y_test, y_pred, labels=labels, output_dict=True, zero_division=0
    )

    per_class = []
    for label in labels:
        row = cls_report.get(label, {})
        per_class.append(
            {
                "label": label,
                "precision": round(float(row.get("precision", 0.0)) * 100, 2),
                "recall": round(float(row.get("recall", 0.0)) * 100, 2),
                "f1_score": round(float(row.get("f1-score", 0.0)) * 100, 2),
                "support": int(row.get("support", 0)),
            }
        )

    importances = []
    if hasattr(model, "feature_importances_"):
        pairs = sorted(
            zip(feature_columns, model.feature_importances_),
            key=lambda x: x[1],
            reverse=True,
        )
        importances = [
            {"feature": feat, "importance_percent": round(float(val) * 100, 2)}
            for feat, val in pairs
        ]

    report = {
        "accuracy_percent": round(float(acc) * 100, 2),
        "precision_macro_percent": round(float(precision_macro) * 100, 2),
        "recall_macro_percent": round(float(recall_macro) * 100, 2),
        "f1_macro_percent": round(float(f1_macro) * 100, 2),
        "labels": labels,
        "confusion_matrix": cm.tolist(),
        "per_class_metrics": per_class,
        "feature_importances": importances,
        "evaluation_scope": (
            "Held-out test split (20% of synthetic demo dataset)"
            if (metadata or {}).get("is_synthetic_training", True)
            else "Held-out test split (20% of field-validated dataset)"
        ),
        "is_synthetic_evaluation": bool((metadata or {}).get("is_synthetic_training", True)),
    }

    if save_report:
        ML_ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
        with open(EVAL_REPORT_PATH, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)

    return report


def load_evaluation_report() -> Dict:
    """Load persisted evaluation report JSON if present."""
    if EVAL_REPORT_PATH.exists():
        with open(EVAL_REPORT_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


if __name__ == "__main__":
    model_file = ML_ARTIFACTS_DIR / "pollution_rf_model.joblib"
    metadata_file = ML_ARTIFACTS_DIR / "model_metadata.json"
    if not model_file.exists():
        raise FileNotFoundError("Model artifact not found. Run train_model.py first.")

    clf = joblib.load(model_file)
    meta = json.loads(metadata_file.read_text(encoding="utf-8")) if metadata_file.exists() else {}
    bundle = load_and_preprocess_data()
    metrics = evaluate_classifier(
        clf,
        bundle["X_test_scaled"],
        bundle["y_test"],
        ALL_FEATURE_COLUMNS,
        metadata=meta,
        save_report=True,
    )
    print(json.dumps(metrics, indent=2))
