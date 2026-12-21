import json
from pathlib import Path

import pandas as pd
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.staticfiles import finders
from django.test import Client, TestCase
from django.urls import reverse

from alerts.models import Alert
from dashboard.services import ensure_seed_data
from pollution_analysis.models import PollutionPrediction
from pollution_analysis.predict import predict_pollution_source
from purifier.models import PurifierStatus
from sensors.aqi_utils import calculate_indian_aqi, classify_indian_aqi
from sensors.models import IoTDevice


class SmartAQISystemTests(TestCase):
    def setUp(self):
        ensure_seed_data()
        self.client = Client()
        self.user = get_user_model().objects.get(username="demo")

    def test_indian_aqi_classification_bands(self):
        self.assertEqual(classify_indian_aqi(35).label, "Good")
        self.assertEqual(classify_indian_aqi(85).label, "Satisfactory")
        self.assertEqual(classify_indian_aqi(185).label, "Moderate")
        self.assertEqual(classify_indian_aqi(245).label, "Poor")
        self.assertEqual(classify_indian_aqi(355).label, "Very Poor")
        self.assertEqual(classify_indian_aqi(460).label, "Severe")
        computed = calculate_indian_aqi(pm25=65.0, pm10=110.0, co_ppm=2.4, no2_ppb=48.0, mq135_ppm=690.0)
        self.assertGreaterEqual(computed, 101)
        self.assertLessEqual(computed, 200)

    def test_static_assets_discoverable(self):
        self.assertIsNotNone(finders.find("css/style.css"))
        self.assertIsNotNone(finders.find("js/dashboard.js"))

    def test_public_pages_render_200_and_anonymous_redirect(self):
        for url_name in ("home", "login", "register"):
            resp = self.client.get(reverse(url_name))
            self.assertEqual(resp.status_code, 200, f"{url_name} did not return 200")
        dash_resp = self.client.get(reverse("dashboard"))
        self.assertEqual(dash_resp.status_code, 302)
        self.assertIn(reverse("login"), dash_resp.url)

    def test_auth_registration_login_and_logout_flow(self):
        reg_resp = self.client.post(
            reverse("register"),
            {
                "username": "student_test",
                "first_name": "Test",
                "last_name": "Student",
                "email": "student@silveroakuni.ac.in",
                "organization": "Silver Oak University",
                "location": "Ahmedabad",
                "health_sensitivity": "STANDARD",
                "password1": "StrongPass#2026",
                "password2": "StrongPass#2026",
            },
        )
        self.assertEqual(reg_resp.status_code, 302)
        self.assertTrue(get_user_model().objects.filter(username="student_test").exists())

        logout_resp = self.client.get(reverse("logout"))
        self.assertEqual(logout_resp.status_code, 302)

        login_resp = self.client.post(
            reverse("login"),
            {"username": "student_test", "password": "StrongPass#2026"},
        )
        self.assertEqual(login_resp.status_code, 302)
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 200)

    def test_all_authenticated_pages_render_200(self):
        self.client.force_login(self.user)
        protected_urls = [
            "dashboard",
            "monitoring",
            "pollution_analysis",
            "health_insights",
            "purifier",
            "alerts",
            "reports",
            "devices",
            "settings",
        ]
        for url_name in protected_urls:
            resp = self.client.get(reverse(url_name))
            self.assertEqual(resp.status_code, 200, f"{url_name} returned {resp.status_code}")

    def test_dashboard_displays_sample_baseline_values(self):
        self.client.force_login(self.user)
        resp = self.client.get(reverse("dashboard"))
        content = resp.content.decode("utf-8")
        for expected in ("185", "65", "110", "30°C", "55%", "Moderate"):
            self.assertIn(expected, content)

    def test_all_four_ml_pollution_categories_and_api(self):
        scenarios = [
            ("General environmental pollution", dict(pm25=65, pm10=110, temperature=30, humidity=55, co_ppm=2.4, no2_ppb=48, mq135_ppm=690)),
            ("Vehicle pollution", dict(pm25=82, pm10=132, temperature=31, humidity=52, co_ppm=7.8, no2_ppb=96, mq135_ppm=780)),
            ("Industrial emissions", dict(pm25=135, pm10=278, temperature=33, humidity=46, co_ppm=3.1, no2_ppb=132, mq135_ppm=1160)),
            ("Fire-related smoke", dict(pm25=224, pm10=256, temperature=39, humidity=27, co_ppm=14.5, no2_ppb=52, mq135_ppm=1220)),
        ]
        for expected_label, params in scenarios:
            pred = predict_pollution_source(**params, is_validated_sensor=False, source_type="SIMULATED")
            self.assertEqual(pred["predicted_source"], expected_label)
            self.assertTrue(pred["is_demo"])
            self.assertEqual(pred["prediction_mode"], "DEMO_SYNTHETIC")
            self.assertIn("Demo Prediction", pred["validation_badge"])

        api_resp = self.client.post(
            reverse("api_predict_pollution"),
            data=json.dumps({"pm25": 220, "pm10": 250, "temperature": 39, "humidity": 28, "co_ppm": 14, "no2_ppb": 50, "mq135_ppm": 1200}),
            content_type="application/json",
        )
        self.assertEqual(api_resp.status_code, 200)
        self.assertEqual(api_resp.json()["prediction"]["predicted_source"], "Fire-related smoke")

    def test_interactive_simulator_and_ai_form_post(self):
        self.client.force_login(self.user)
        for scenario in ("good", "baseline", "traffic", "industrial", "fire"):
            sim_resp = self.client.post(
                reverse("simulate_reading"),
                {"device_id": "ESP8266-NODE-01", "scenario": scenario, "format": "json"},
            )
            self.assertEqual(sim_resp.status_code, 200)
            sim_data = sim_resp.json()
            self.assertEqual(sim_data["status"], "ok")
            self.assertTrue(sim_data["prediction"]["is_demo"])

        ai_resp = self.client.post(
            reverse("pollution_analysis"),
            {
                "action": "predict",
                "pm25": "140",
                "pm10": "280",
                "temperature": "33",
                "humidity": "46",
                "co_ppm": "3.1",
                "no2_ppb": "135",
                "mq135_ppm": "1160",
                "input_origin": "SIMULATED",
            },
        )
        self.assertEqual(ai_resp.status_code, 200)
        latest_pred = PollutionPrediction.objects.order_by("-created_at").first()
        self.assertEqual(latest_pred.predicted_source, "Industrial emissions")

    def test_device_registration_alerts_and_settings(self):
        self.client.force_login(self.user)
        dev_resp = self.client.post(
            reverse("devices"),
            {
                "action": "add_device",
                "device_id": "ESP8266-NODE-99",
                "name": "Auditorium Sensor",
                "location": "Main Hall",
                "device_type": "ESP8266 NodeMCU v3",
                "connection_status": "SIMULATED",
            },
        )
        self.assertEqual(dev_resp.status_code, 302)
        new_dev = IoTDevice.objects.get(device_id="ESP8266-NODE-99")

        toggle_resp = self.client.post(
            reverse("devices"),
            {"action": "toggle_status", "device_pk": new_dev.pk, "next_status": "OFFLINE"},
        )
        self.assertEqual(toggle_resp.status_code, 302)
        new_dev.refresh_from_db()
        self.assertEqual(new_dev.connection_status, "OFFLINE")

        self.client.post(reverse("alerts"), {"action": "mark_all_read"})
        self.assertEqual(Alert.objects.filter(is_read=False).count(), 0)

        unread_alert = Alert.objects.filter(is_acknowledged=False).first()
        if unread_alert:
            ack_resp = self.client.post(
                reverse("alerts"),
                {"action": "acknowledge", "alert_id": unread_alert.pk},
            )
            self.assertEqual(ack_resp.status_code, 302)
            unread_alert.refresh_from_db()
            self.assertTrue(unread_alert.is_acknowledged)

        set_resp = self.client.post(
            reverse("settings"),
            {
                "first_name": "Priya",
                "last_name": "Rathod",
                "email": "2401031000024@silveroakuni.ac.in",
                "phone": "+91 7990845005",
                "organization": "Silver Oak College of Engineering & Technology",
                "location": "Ahmedabad, Gujarat",
                "health_sensitivity": "SENSITIVE",
                "aqi_alert_threshold": 160,
                "preferred_temp_unit": "C",
                "email_alerts": "on",
            },
        )
        self.assertEqual(set_resp.status_code, 302)
        self.user.refresh_from_db()
        self.assertEqual(self.user.aqi_alert_threshold, 160)

    def test_esp8266_rest_api_endpoints(self):
        device = IoTDevice.objects.get(device_id="ESP8266-NODE-01")
        upload_resp = self.client.post(
            reverse("api_upload_reading"),
            data=json.dumps({
                "device_id": device.device_id,
                "pm25": 95.0,
                "pm10": 150.0,
                "temperature": 31.5,
                "humidity": 52.0,
                "co_ppm": 6.8,
                "no2_ppb": 88.0,
                "mq135_ppm": 790.0,
                "wifi_rssi": -50,
            }),
            content_type="application/json",
            HTTP_X_DEVICE_API_KEY=device.api_key,
        )
        self.assertEqual(upload_resp.status_code, 201)
        body = upload_resp.json()
        self.assertEqual(body["status"], "ok")
        self.assertIn("purifier_command", body)

        latest_resp = self.client.get(reverse("api_latest_aqi") + f"?device_id={device.device_id}")
        self.assertEqual(latest_resp.status_code, 200)
        self.assertEqual(latest_resp.json()["latest"]["pm25"], 95.0)

        cmd_resp = self.client.get(reverse("api_get_purifier_command") + f"?device_id={device.device_id}")
        self.assertEqual(cmd_resp.status_code, 200)
        self.assertIn(cmd_resp.json()["command"], ("ON", "OFF"))

        status_resp = self.client.post(
            reverse("api_update_device_status"),
            data=json.dumps({
                "device_id": device.device_id,
                "connection_status": "ONLINE",
                "wifi_rssi": -49,
                "uptime_seconds": 3600,
            }),
            content_type="application/json",
            HTTP_X_DEVICE_API_KEY=device.api_key,
        )
        self.assertEqual(status_resp.status_code, 200)
        self.assertEqual(status_resp.json()["device"]["connection_status"], "ONLINE")

    def test_purifier_manual_auto_threshold_and_hysteresis(self):
        self.client.force_login(self.user)
        self.client.post(reverse("purifier"), {"device_id": "ESP8266-NODE-01", "action": "turn_off"})
        purifier = PurifierStatus.objects.get(device__device_id="ESP8266-NODE-01")
        self.assertFalse(purifier.is_on)
        self.assertEqual(purifier.mode, "MANUAL")

        self.client.post(reverse("purifier"), {"device_id": "ESP8266-NODE-01", "action": "set_mode_auto"})
        purifier.refresh_from_db()
        self.assertEqual(purifier.mode, "AUTO")
        self.assertTrue(purifier.is_on)

        # Raise threshold to 250 while AQI is 185 (<= 250 - 15) -> auto hysteresis turns OFF
        self.client.post(
            reverse("purifier"),
            {
                "device_id": "ESP8266-NODE-01",
                "action": "update_config",
                "aqi_threshold": "250",
                "simulation_mode": "on",
            },
        )
        purifier.refresh_from_db()
        self.assertEqual(purifier.aqi_threshold, 250)
        self.assertFalse(purifier.is_on)

        # Remote REST purifier control
        ctrl_resp = self.client.post(
            reverse("api_purifier_control"),
            data=json.dumps({"device_id": "ESP8266-NODE-01", "command": "ON", "mode": "MANUAL", "fan_speed": "HIGH"}),
            content_type="application/json",
        )
        self.assertEqual(ctrl_resp.status_code, 200)
        self.assertTrue(ctrl_resp.json()["is_on"])

    def test_reports_csv_export_and_filters(self):
        self.client.force_login(self.user)
        filtered = self.client.get(reverse("reports") + "?device=ESP8266-NODE-01&category=Moderate&days=7")
        self.assertEqual(filtered.status_code, 200)

        resp = self.client.get(reverse("reports") + "?export=csv")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp["Content-Type"], "text/csv")
        self.assertIn("ESP8266-NODE-01", resp.content.decode("utf-8"))

    def test_submission_deliverables_present_and_valid(self):
        base = Path(settings.BASE_DIR)
        app_path = base / "app.py"
        csv_path = base / "dataset" / "smart_aqi_pollution_dataset.csv"
        req_path = base / "requirements.txt"
        nb_path = base / "Smart_AQI_ML_Pipeline.ipynb"
        pdf_path = base / "Project_Report_Smart_AQI.pdf"
        ino_path = base / "esp8266" / "smart_aqi_esp8266.ino"

        for p in (app_path, csv_path, req_path, nb_path, pdf_path, ino_path):
            self.assertTrue(p.exists(), f"Missing submission deliverable: {p}")

        import app as root_app

        self.assertTrue(callable(root_app.main))
        self.assertIsNotNone(root_app.application)

        df = pd.read_csv(csv_path)
        self.assertEqual(df.shape, (2400, 9))
        self.assertEqual(df["pollution_source"].nunique(), 4)

        nb = json.loads(nb_path.read_text(encoding="utf-8"))
        self.assertEqual(nb["nbformat"], 4)
        self.assertGreaterEqual(len(nb["cells"]), 4)

        self.assertTrue(pdf_path.read_bytes().startswith(b"%PDF-"))
