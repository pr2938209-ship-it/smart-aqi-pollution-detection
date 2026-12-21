"""
Unified Python Application Entrypoint for the AI-Based Smart AQI Monitoring
and Pollution Detection System (AeroSense AI).

Usage:
    python app.py            # Prepares DB/ML artifacts and starts the web server at http://127.0.0.1:8000/
    python app.py --check    # Runs Django system checks, ML model check, and seed verification without starting server
"""

import argparse
import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "smart_aqi.settings")

import django  # noqa: E402

django.setup()

from django.core.management import call_command  # noqa: E402
from smart_aqi.wsgi import application  # noqa: E402

app = application


def prepare_environment() -> None:
    """Ensure migrations, Random Forest model artifacts, and demo data are initialized."""
    from dashboard.services import ensure_seed_data
    from pollution_analysis.predict import ensure_model_loaded

    call_command("migrate", interactive=False, verbosity=0)
    ensure_model_loaded()
    ensure_seed_data()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="AeroSense AI — Smart AQI Monitoring & Pollution Detection Server"
    )
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port", default="8000", help="Bind port (default: 8000)")
    parser.add_argument(
        "--check",
        action="store_true",
        help="Validate configuration, ML pipeline, and database without starting the HTTP server",
    )
    args = parser.parse_args()

    prepare_environment()
    call_command("check")

    if args.check:
        print("app.py verification passed: Django app, ML Random Forest model, and database are ready.")
        return

    print(f"Starting AeroSense AI Smart AQI server at http://{args.host}:{args.port}/")
    print("Demo login: username 'demo' | password 'SmartAQI@2026'")
    call_command("runserver", f"{args.host}:{args.port}")


if __name__ == "__main__":
    main()
