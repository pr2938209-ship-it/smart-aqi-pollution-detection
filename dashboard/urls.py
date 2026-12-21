from django.urls import path

from . import views

urlpatterns = [
    path("", views.home_view, name="home"),
    path("dashboard/", views.dashboard_view, name="dashboard"),
    path("monitoring/", views.monitoring_view, name="monitoring"),
    path("monitoring/simulate/", views.simulate_reading_view, name="simulate_reading"),
    path("health-insights/", views.health_insights_view, name="health_insights"),
    path("reports/", views.reports_view, name="reports"),
]
