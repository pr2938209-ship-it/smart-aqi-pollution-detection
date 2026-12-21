from rest_framework import serializers

from .models import IoTDevice, SensorReading


class IoTDeviceSerializer(serializers.ModelSerializer):
    class Meta:
        model = IoTDevice
        fields = [
            "id",
            "device_id",
            "name",
            "location",
            "device_type",
            "firmware_version",
            "ip_address",
            "connection_status",
            "is_active",
            "wifi_rssi",
            "uptime_seconds",
            "last_seen",
        ]
        read_only_fields = ["id", "last_seen"]


class SensorReadingSerializer(serializers.ModelSerializer):
    device_id = serializers.CharField(source="device.device_id", read_only=True)
    device_name = serializers.CharField(source="device.name", read_only=True)
    color_hex = serializers.SerializerMethodField()

    class Meta:
        model = SensorReading
        fields = [
            "id",
            "device_id",
            "device_name",
            "aqi",
            "aqi_category",
            "color_hex",
            "pm25",
            "pm10",
            "temperature",
            "humidity",
            "co_ppm",
            "no2_ppb",
            "mq135_ppm",
            "source_type",
            "is_validated",
            "recorded_at",
        ]

    def get_color_hex(self, obj):
        return obj.category_meta.color_hex


class ESP8266ReadingUploadSerializer(serializers.Serializer):
    """Validates incoming HTTP JSON telemetry posted by ESP8266 hardware nodes."""

    device_id = serializers.CharField(max_length=64)
    pm25 = serializers.FloatField(min_value=0, max_value=1000)
    pm10 = serializers.FloatField(min_value=0, max_value=1200)
    temperature = serializers.FloatField(min_value=-20, max_value=80)
    humidity = serializers.FloatField(min_value=0, max_value=100)
    aqi = serializers.IntegerField(min_value=0, max_value=500, required=False)
    co_ppm = serializers.FloatField(min_value=0, max_value=100, required=False, default=2.2)
    no2_ppb = serializers.FloatField(min_value=0, max_value=600, required=False, default=45.0)
    mq135_ppm = serializers.FloatField(min_value=100, max_value=5000, required=False, default=650.0)
    ip_address = serializers.IPAddressField(required=False, allow_null=True)
    wifi_rssi = serializers.IntegerField(required=False, default=-58)
    is_validated = serializers.BooleanField(required=False, default=True)


class DeviceStatusUpdateSerializer(serializers.Serializer):
    """Validates heartbeat & peripheral status updates from ESP8266 nodes."""

    device_id = serializers.CharField(max_length=64)
    connection_status = serializers.ChoiceField(
        choices=["ONLINE", "SIMULATED", "OFFLINE", "MAINTENANCE"],
        required=False,
        default="ONLINE",
    )
    firmware_version = serializers.CharField(max_length=32, required=False)
    ip_address = serializers.IPAddressField(required=False, allow_null=True)
    wifi_rssi = serializers.IntegerField(required=False)
    uptime_seconds = serializers.IntegerField(min_value=0, required=False)
