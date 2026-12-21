"""
Dataset preprocessing and feature engineering module for AI Pollution Source Detection.

Supports loading a physical sensor CSV dataset (when available) or generating a
realistic synthetic environmental telemetry dataset covering four target classes:
- Industrial emissions
- Vehicle pollution
- Fire-related smoke
- General environmental pollution
"""

from pathlib import Path
from typing import Dict, Optional, Tuple

import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler

ML_ARTIFACTS_DIR = Path(__file__).resolve().parent / "ml_artifacts"
DEFAULT_DATASET_PATH = ML_ARTIFACTS_DIR / "synthetic_pollution_dataset.csv"

POLLUTION_CLASSES = [
    "Industrial emissions",
    "Vehicle pollution",
    "Fire-related smoke",
    "General environmental pollution",
]

RAW_FEATURE_COLUMNS = [
    "pm25",
    "pm10",
    "temperature",
    "humidity",
    "co_ppm",
    "no2_ppb",
    "mq135_ppm",
]

ENGINEERED_FEATURE_COLUMNS = [
    "pm_ratio",
    "gas_index",
    "thermal_dryness",
]

ALL_FEATURE_COLUMNS = RAW_FEATURE_COLUMNS + ENGINEERED_FEATURE_COLUMNS


def generate_synthetic_dataset(
    samples_per_class: int = 600,
    random_state: int = 42,
    save_csv: bool = True,
) -> pd.DataFrame:
    """
    Generate realistic labeled air-quality sensor profiles with natural sensor noise
    and boundary overlap so model evaluation reflects realistic field conditions.
    """
    rng = np.random.default_rng(random_state)
    records = []

    # 1. Industrial emissions: coarse + fine particulate mix, heavy NO2 & MQ-135 VOC/SOx load
    for _ in range(samples_per_class):
        pm25 = rng.normal(115, 32)
        pm10 = pm25 * rng.uniform(1.65, 2.35) + rng.normal(18, 12)
        temperature = rng.normal(32.5, 4.0)
        humidity = rng.normal(48.0, 11.0)
        co_ppm = rng.normal(3.2, 1.1)
        no2_ppb = rng.normal(115.0, 26.0)
        mq135_ppm = rng.normal(1020.0, 180.0)
        records.append(
            {
                "pm25": pm25,
                "pm10": pm10,
                "temperature": temperature,
                "humidity": humidity,
                "co_ppm": co_ppm,
                "no2_ppb": no2_ppb,
                "mq135_ppm": mq135_ppm,
                "pollution_source": "Industrial emissions",
                "dataset_origin": "SYNTHETIC_DEMO",
            }
        )

    # 2. Vehicle pollution: elevated CO & NO2 exhaust signature with moderate PM2.5/PM10
    for _ in range(samples_per_class):
        pm25 = rng.normal(76, 22)
        pm10 = pm25 * rng.uniform(1.45, 1.85) + rng.normal(8, 8)
        temperature = rng.normal(30.5, 4.2)
        humidity = rng.normal(53.0, 12.0)
        co_ppm = rng.normal(6.8, 2.1)
        no2_ppb = rng.normal(86.0, 20.0)
        mq135_ppm = rng.normal(760.0, 115.0)
        records.append(
            {
                "pm25": pm25,
                "pm10": pm10,
                "temperature": temperature,
                "humidity": humidity,
                "co_ppm": co_ppm,
                "no2_ppb": no2_ppb,
                "mq135_ppm": mq135_ppm,
                "pollution_source": "Vehicle pollution",
                "dataset_origin": "SYNTHETIC_DEMO",
            }
        )

    # 3. Fire-related smoke: extreme PM2.5 spike (high PM2.5/PM10 ratio), high CO, warmer/drier air
    for _ in range(samples_per_class):
        pm25 = rng.normal(210, 52)
        pm10 = pm25 * rng.uniform(1.08, 1.32) + rng.normal(6, 7)
        temperature = rng.normal(38.0, 4.8)
        humidity = rng.normal(32.0, 10.0)
        co_ppm = rng.normal(12.5, 3.8)
        no2_ppb = rng.normal(52.0, 18.0)
        mq135_ppm = rng.normal(1150.0, 210.0)
        records.append(
            {
                "pm25": pm25,
                "pm10": pm10,
                "temperature": temperature,
                "humidity": humidity,
                "co_ppm": co_ppm,
                "no2_ppb": no2_ppb,
                "mq135_ppm": mq135_ppm,
                "pollution_source": "Fire-related smoke",
                "dataset_origin": "SYNTHETIC_DEMO",
            }
        )

    # 4. General environmental pollution: ambient dust, seasonal background haze, low toxic gases
    for _ in range(samples_per_class):
        pm25 = rng.normal(42, 16)
        pm10 = pm25 * rng.uniform(1.55, 2.25) + rng.normal(10, 8)
        temperature = rng.normal(27.5, 4.5)
        humidity = rng.normal(60.0, 13.0)
        co_ppm = rng.normal(1.3, 0.65)
        no2_ppb = rng.normal(28.0, 11.0)
        mq135_ppm = rng.normal(510.0, 95.0)
        records.append(
            {
                "pm25": pm25,
                "pm10": pm10,
                "temperature": temperature,
                "humidity": humidity,
                "co_ppm": co_ppm,
                "no2_ppb": no2_ppb,
                "mq135_ppm": mq135_ppm,
                "pollution_source": "General environmental pollution",
                "dataset_origin": "SYNTHETIC_DEMO",
            }
        )

    df = pd.DataFrame(records)

    # Clamp physical sensor ranges
    df["pm25"] = df["pm25"].clip(4.0, 480.0).round(2)
    df["pm10"] = np.maximum(df["pm10"], df["pm25"] + 2.0).clip(8.0, 580.0).round(2)
    df["temperature"] = df["temperature"].clip(8.0, 55.0).round(2)
    df["humidity"] = df["humidity"].clip(10.0, 95.0).round(2)
    df["co_ppm"] = df["co_ppm"].clip(0.1, 35.0).round(2)
    df["no2_ppb"] = df["no2_ppb"].clip(4.0, 350.0).round(2)
    df["mq135_ppm"] = df["mq135_ppm"].clip(320.0, 2200.0).round(2)

    df = df.sample(frac=1.0, random_state=random_state).reset_index(drop=True)

    if save_csv:
        ML_ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
        df.to_csv(DEFAULT_DATASET_PATH, index=False)

    return df


def engineer_features(df: pd.DataFrame) -> pd.DataFrame:
    """Create domain-specific pollution ratio and interaction features without mutating input."""
    cleaned = df.copy()
    for col in RAW_FEATURE_COLUMNS:
        if col not in cleaned.columns:
            raise ValueError(f"Missing required sensor column: {col}")
        cleaned[col] = pd.to_numeric(cleaned[col], errors="coerce")

    # Impute missing numeric values safely using column medians (or physical fallbacks)
    fallback_medians = {
        "pm25": 65.0,
        "pm10": 110.0,
        "temperature": 30.0,
        "humidity": 55.0,
        "co_ppm": 2.4,
        "no2_ppb": 48.0,
        "mq135_ppm": 690.0,
    }
    for col, fallback in fallback_medians.items():
        median_val = cleaned[col].median()
        cleaned[col] = cleaned[col].fillna(fallback if pd.isna(median_val) else median_val)

    cleaned["pm_ratio"] = (cleaned["pm25"] / (cleaned["pm10"] + 1e-5)).clip(0.05, 1.0)
    cleaned["gas_index"] = cleaned["co_ppm"] * 12.0 + cleaned["no2_ppb"] * 0.65
    cleaned["thermal_dryness"] = cleaned["temperature"] / (cleaned["humidity"] + 5.0)
    return cleaned


def load_and_preprocess_data(
    csv_path: Optional[Path] = None,
    test_size: float = 0.2,
    random_state: int = 42,
) -> Dict:
    """
    Load dataset (CSV or synthetic), clean and engineer features, split train/test,
    and fit a StandardScaler strictly on X_train.
    """
    if csv_path and Path(csv_path).exists():
        raw_df = pd.read_csv(csv_path)
        dataset_origin = (
            raw_df["dataset_origin"].iloc[0]
            if "dataset_origin" in raw_df.columns and len(raw_df) > 0
            else "EXTERNAL_VALIDATED"
        )
    elif DEFAULT_DATASET_PATH.exists():
        raw_df = pd.read_csv(DEFAULT_DATASET_PATH)
        dataset_origin = (
            raw_df["dataset_origin"].iloc[0]
            if "dataset_origin" in raw_df.columns and len(raw_df) > 0
            else "SYNTHETIC_DEMO"
        )
    else:
        raw_df = generate_synthetic_dataset(random_state=random_state, save_csv=True)
        dataset_origin = "SYNTHETIC_DEMO"

    raw_df = raw_df.dropna(subset=["pollution_source"]).reset_index(drop=True)
    processed_df = engineer_features(raw_df)

    X = processed_df[ALL_FEATURE_COLUMNS]
    y = processed_df["pollution_source"]

    X_train, X_test, y_train, y_test = train_test_split(
        X,
        y,
        test_size=test_size,
        random_state=random_state,
        stratify=y,
    )

    scaler = StandardScaler()
    X_train_scaled = scaler.fit_transform(X_train)
    X_test_scaled = scaler.transform(X_test)

    return {
        "raw_df": raw_df,
        "processed_df": processed_df,
        "X_train": X_train,
        "X_test": X_test,
        "X_train_scaled": X_train_scaled,
        "X_test_scaled": X_test_scaled,
        "y_train": y_train,
        "y_test": y_test,
        "scaler": scaler,
        "feature_columns": ALL_FEATURE_COLUMNS,
        "classes": POLLUTION_CLASSES,
        "dataset_origin": str(dataset_origin),
        "is_synthetic_dataset": str(dataset_origin).upper().startswith("SYNTHETIC"),
    }


def preprocess_single_reading(reading_dict: Dict, scaler: StandardScaler) -> Tuple[np.ndarray, pd.DataFrame]:
    """Transform a single sensor payload into a scaled feature vector for inference."""
    single_df = pd.DataFrame([reading_dict])
    engineered_df = engineer_features(single_df)
    feature_frame = engineered_df[ALL_FEATURE_COLUMNS]
    scaled_array = scaler.transform(feature_frame)
    return scaled_array, feature_frame


if __name__ == "__main__":
    bundle = load_and_preprocess_data()
    print(
        f"Dataset ready ({bundle['dataset_origin']}): "
        f"Train={len(bundle['X_train'])}, Test={len(bundle['X_test'])}, "
        f"Features={len(bundle['feature_columns'])}"
    )
