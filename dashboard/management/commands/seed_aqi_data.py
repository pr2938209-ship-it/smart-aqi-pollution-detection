from django.core.management.base import BaseCommand

from dashboard.services import ensure_seed_data
from pollution_analysis.train_model import MODEL_PATH, train_and_save_model


class Command(BaseCommand):
    help = "Seed initial Smart AQI devices, sample readings (AQI 185 baseline), alerts, and train ML model."

    def handle(self, *args, **options):
        if not MODEL_PATH.exists():
            self.stdout.write("Training Random Forest pollution detection model...")
            train_and_save_model()
        ensure_seed_data()
        self.stdout.write(
            self.style.SUCCESS(
                "Smart AQI demo data seeded successfully (Demo Login: demo / SmartAQI@2026)."
            )
        )
