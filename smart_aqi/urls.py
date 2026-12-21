from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("dashboard.urls")),
    path("", include("accounts.urls")),
    path("", include("sensors.urls")),
    path("", include("pollution_analysis.urls")),
    path("", include("purifier.urls")),
    path("", include("alerts.urls")),
]
