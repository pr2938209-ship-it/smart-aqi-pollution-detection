from django.urls import path

from . import views

urlpatterns = [
    path("alerts/", views.alerts_view, name="alerts"),
]
