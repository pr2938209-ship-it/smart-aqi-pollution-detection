"""
Indian National Air Quality Index (NAQI / CPCB) classification and calculation utilities.

Categories:
- Good: 0 - 50
- Satisfactory: 51 - 100
- Moderate: 101 - 200
- Poor: 201 - 300
- Very Poor: 301 - 400
- Severe: 401 - 500
"""

from dataclasses import dataclass
from typing import Dict, List, Optional


@dataclass(frozen=True)
class AQICategoryInfo:
    key: str
    label: str
    min_aqi: int
    max_aqi: int
    color_hex: str
    badge_bg: str
    badge_text: str
    bootstrap_color: str
    health_summary: str
    advisory_general: str
    advisory_sensitive: str
    recommended_purifier_speed: str


INDIAN_AQI_CATEGORIES: List[AQICategoryInfo] = [
    AQICategoryInfo(
        key="GOOD",
        label="Good",
        min_aqi=0,
        max_aqi=50,
        color_hex="#16A34A",
        badge_bg="#DCFCE7",
        badge_text="#15803D",
        bootstrap_color="success",
        health_summary="Minimal health impact. Clean ambient air quality.",
        advisory_general="Ideal air quality for outdoor exercise, ventilation, and normal daily activities.",
        advisory_sensitive="Safe for children, elderly individuals, and people with respiratory conditions.",
        recommended_purifier_speed="STANDBY",
    ),
    AQICategoryInfo(
        key="SATISFACTORY",
        label="Satisfactory",
        min_aqi=51,
        max_aqi=100,
        color_hex="#0EA5E9",
        badge_bg="#E0F2FE",
        badge_text="#0369A1",
        bootstrap_color="info",
        health_summary="Minor breathing discomfort to unusually sensitive people.",
        advisory_general="Acceptable air quality for most activities; keep indoor spaces ventilated.",
        advisory_sensitive="Individuals with severe asthma should monitor prolonged outdoor exertion.",
        recommended_purifier_speed="LOW",
    ),
    AQICategoryInfo(
        key="MODERATE",
        label="Moderate",
        min_aqi=101,
        max_aqi=200,
        color_hex="#EAB308",
        badge_bg="#FEF9C3",
        badge_text="#A16207",
        bootstrap_color="warning",
        health_summary="Breathing discomfort to people with lung, asthma, and heart diseases.",
        advisory_general="Limit heavy outdoor exertion near traffic corridors; run indoor HEPA filtration.",
        advisory_sensitive="Children, elderly, and asthma patients should reduce prolonged outdoor exposure.",
        recommended_purifier_speed="MEDIUM",
    ),
    AQICategoryInfo(
        key="POOR",
        label="Poor",
        min_aqi=201,
        max_aqi=300,
        color_hex="#F97316",
        badge_bg="#FFEDD5",
        badge_text="#C2410C",
        bootstrap_color="orange",
        health_summary="Breathing discomfort to most people on prolonged exposure.",
        advisory_general="Keep windows closed, wear N95 masks outdoors, and activate air purifiers continuously.",
        advisory_sensitive="Avoid outdoor physical activity; keep rescue inhalers accessible.",
        recommended_purifier_speed="HIGH",
    ),
    AQICategoryInfo(
        key="VERY_POOR",
        label="Very Poor",
        min_aqi=301,
        max_aqi=400,
        color_hex="#EF4444",
        badge_bg="#FEE2E2",
        badge_text="#B91C1C",
        bootstrap_color="danger",
        health_summary="Respiratory illness on prolonged exposure. Pronounced effect on lung and heart conditions.",
        advisory_general="Avoid outdoor exertion completely; operate air purifier on High/Turbo indoors.",
        advisory_sensitive="Stay indoors with sealed windows and active HEPA + carbon filtration.",
        recommended_purifier_speed="TURBO",
    ),
    AQICategoryInfo(
        key="SEVERE",
        label="Severe",
        min_aqi=401,
        max_aqi=500,
        color_hex="#991B1B",
        badge_bg="#FECACA",
        badge_text="#7F1D1D",
        bootstrap_color="dark-red",
        health_summary="Affects healthy people and seriously impacts individuals with existing respiratory/cardiac diseases.",
        advisory_general="Health emergency conditions. Remain indoors, seal drafts, and run maximum purification.",
        advisory_sensitive="Seek medical advice if experiencing wheezing, chest tightness, or persistent coughing.",
        recommended_purifier_speed="TURBO",
    ),
]


def classify_indian_aqi(aqi_value: float) -> AQICategoryInfo:
    """Return the Indian CPCB AQI category metadata for a numeric AQI value."""
    clamped = max(0, min(500, round(float(aqi_value))))
    for category in INDIAN_AQI_CATEGORIES:
        if category.min_aqi <= clamped <= category.max_aqi:
            return category
    return INDIAN_AQI_CATEGORIES[-1]


def _linear_subindex(concentration: float, breakpoints: list) -> float:
    """Compute CPCB linear interpolation sub-index from (c_low, c_high, i_low, i_high)."""
    if concentration <= 0:
        return 0.0
    for c_low, c_high, i_low, i_high in breakpoints:
        if c_low <= concentration <= c_high:
            return ((i_high - i_low) / (c_high - c_low)) * (concentration - c_low) + i_low
    return 500.0


PM25_BREAKPOINTS = [
    (0, 30, 0, 50),
    (30, 60, 51, 100),
    (60, 90, 101, 200),
    (90, 120, 201, 300),
    (120, 250, 301, 400),
    (250, 500, 401, 500),
]

PM10_BREAKPOINTS = [
    (0, 50, 0, 50),
    (50, 100, 51, 100),
    (100, 250, 101, 200),
    (250, 350, 201, 300),
    (350, 430, 301, 400),
    (430, 600, 401, 500),
]

NO2_BREAKPOINTS = [
    (0, 40, 0, 50),
    (40, 80, 51, 100),
    (80, 180, 101, 200),
    (180, 280, 201, 300),
    (280, 400, 301, 400),
    (400, 800, 401, 500),
]

CO_BREAKPOINTS = [
    (0.0, 1.0, 0, 50),
    (1.0, 2.0, 51, 100),
    (2.0, 10.0, 101, 200),
    (10.0, 17.0, 201, 300),
    (17.0, 34.0, 301, 400),
    (34.0, 50.0, 401, 500),
]


def calculate_indian_aqi(
    pm25: float,
    pm10: float,
    co_ppm: Optional[float] = None,
    no2_ppb: Optional[float] = None,
    mq135_ppm: Optional[float] = None,
) -> int:
    """
    Compute an overall Indian AQI (0-500) using CPCB sub-index maximum across available pollutants.
    """
    sub_indices = [
        _linear_subindex(float(pm25), PM25_BREAKPOINTS),
        _linear_subindex(float(pm10), PM10_BREAKPOINTS),
    ]
    if co_ppm is not None:
        # Approximate mg/m3 from ppm for CO (~1.145 mg/m3 per ppm at 25C)
        sub_indices.append(_linear_subindex(float(co_ppm) * 1.145, CO_BREAKPOINTS))
    if no2_ppb is not None:
        # Approximate ug/m3 from ppb for NO2 (~1.88 ug/m3 per ppb)
        sub_indices.append(_linear_subindex(float(no2_ppb) * 1.88, NO2_BREAKPOINTS))
    if mq135_ppm is not None:
        # MQ-135 combined VOC/NH3/CO2-equivalent index scaled into 0-500 band
        gas_index = max(0.0, min(500.0, (float(mq135_ppm) - 350.0) * 0.28))
        sub_indices.append(gas_index)

    return max(0, min(500, round(max(sub_indices))))


def get_aqi_scale_legend() -> List[Dict]:
    """Return serializable list of Indian AQI categories for charts and legends."""
    return [
        {
            "key": c.key,
            "label": c.label,
            "range": f"{c.min_aqi}–{c.max_aqi}",
            "min": c.min_aqi,
            "max": c.max_aqi,
            "color": c.color_hex,
            "badge_bg": c.badge_bg,
            "badge_text": c.badge_text,
            "health_summary": c.health_summary,
            "advisory_general": c.advisory_general,
            "advisory_sensitive": c.advisory_sensitive,
        }
        for c in INDIAN_AQI_CATEGORIES
    ]
