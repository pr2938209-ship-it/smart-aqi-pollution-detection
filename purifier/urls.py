from django.urls import path

from . import views

urlpatterns = [
    path("purifier/", views.purifier_view, name="purifier"),
    path("api/purifier/command/", views.api_get_purifier_command, name="api_get_purifier_command"),
    path("api/purifier/control/", views.api_purifier_control, name="api_purifier_control"),
]
