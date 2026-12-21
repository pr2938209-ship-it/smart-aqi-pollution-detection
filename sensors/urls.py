from django.urls import path

from . import views

urlpatterns = [
    path("devices/", views.devices_view, name="devices"),
    # ESP8266 & Live Telemetry REST APIs
    path("api/sensors/upload/", views.api_upload_reading, name="api_upload_reading"),
    path("api/sensors/latest/", views.api_latest_aqi, name="api_latest_aqi"),
    path("api/sensors/device-status/", views.api_update_device_status, name="api_update_device_status"),
]
