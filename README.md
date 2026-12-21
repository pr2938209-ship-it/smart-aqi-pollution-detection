# AI-Based Smart AQI Monitoring and Pollution Detection System

A full-stack Python & Django environmental monitoring platform featuring Indian NAQI classification, live simulated & ESP8266 IoT telemetry, Random Forest pollution source detection, automated relay air purifier control, health insights, alerts, and historical CSV reporting.

## Live Links
- **GitHub Pages UI**: [https://pr2938209-ship-it.github.io/smart-aqi-pollution-detection/](https://pr2938209-ship-it.github.io/smart-aqi-pollution-detection/)
- **All-Python Streamlit App**: [https://smart-aqi-pollution-detection.streamlit.app/](https://smart-aqi-pollution-detection.streamlit.app/)
- **GitHub Repository**: [https://github.com/pr2938209-ship-it/smart-aqi-pollution-detection](https://github.com/pr2938209-ship-it/smart-aqi-pollution-detection)

## Key Features
- **100% Python + Django Full Stack**: Django Templates, Bootstrap 5, Chart.js, Django REST Framework, SQLite (development) & MySQL-ready settings.
- **Indian NAQI Engine (CPCB 0–500)**:
  - Good (`0–50`, Green)
  - Satisfactory (`51–100`, Blue)
  - Moderate (`101–200`, Yellow)
  - Poor (`201–300`, Orange)
  - Very Poor (`301–400`, Red)
  - Severe (`401–500`, Crimson)
- **Random Forest Pollution Source Classifier** (`pollution_analysis/`):
  - Separate modules: `preprocessing.py`, `train_model.py`, `evaluate.py`, `predict.py`
  - Estimates: *Industrial emissions*, *Vehicle pollution*, *Fire-related smoke*, and *General environmental pollution*
  - Explicitly distinguishes **Demo Predictions** (synthetic training data / simulated sensor input) from **Validated Predictions**
- **Air Purifier Control**: Automatic threshold mode (with 15-AQI hysteresis), Manual ON/OFF, fan speed selection, simulated control out of the box, and ESP8266 relay polling endpoint.
- **12 Django Web Pages**: Home, Login, Register, Main Dashboard, Live AQI Monitoring, AI Source Detection, Health Insights, Air Purifier Control, Alerts & Notifications, Historical Reports, Device Management, and User Settings.

## Project Structure
```text
smart_aqi/
├── manage.py
├── requirements.txt
├── README.md
├── smart_aqi/
│   ├── __init__.py
│   ├── settings.py
│   ├── urls.py
│   └── wsgi.py
├── accounts/
├── dashboard/
├── sensors/
├── pollution_analysis/
│   ├── preprocessing.py
│   ├── train_model.py
│   ├── evaluate.py
│   └── predict.py
├── purifier/
├── alerts/
├── esp8266/
│   ├── smart_aqi_esp8266.ino
│   └── HARDWARE_WIRING.md
├── templates/
└── static/
```

## Installation & Quick Start

1. **Create / Activate Virtual Environment & Install Dependencies**:
```bash
cd smart_aqi
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux/macOS:
# source .venv/bin/activate

pip install -r requirements.txt
```

2. **Apply Database Migrations**:
```bash
python manage.py makemigrations accounts sensors pollution_analysis purifier alerts
python manage.py migrate
```

3. **Train Random Forest Model & Seed Sample Data (Optional — auto-runs on first visit)**:
```bash
python -m pollution_analysis.train_model
python manage.py seed_aqi_data
```

4. **Start Django Development Server**:
```bash
python manage.py runserver
```

Open `http://127.0.0.1:8000/` in your browser.
- **Demo Account**: Username `demo` | Password `SmartAQI@2026` (also available via the 1-click fill button on `/login/`).

## MySQL Configuration (Optional)
Set the following environment variables before running `migrate` and `runserver`:
```bash
set DB_ENGINE=mysql
set DB_NAME=smart_aqi_db
set DB_USER=root
set DB_PASSWORD=your_password
set DB_HOST=127.0.0.1
set DB_PORT=3306
```

## ESP8266 REST API Endpoints
- `POST /api/sensors/upload/` — Upload PM2.5, PM10, temperature, humidity, CO, NO₂, MQ-135 telemetry
- `GET /api/sensors/latest/?device_id=ESP8266-NODE-01` — Fetch latest AQI & rolling chart history
- `GET /api/purifier/command/?device_id=ESP8266-NODE-01` — Poll relay `ON`/`OFF` command and threshold
- `POST /api/sensors/device-status/` — Update ESP8266 Wi-Fi RSSI, IP, firmware version, and online heartbeat
