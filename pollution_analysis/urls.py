from django.urls import path

from . import views

urlpatterns = [
    path("pollution-analysis/", views.pollution_analysis_view, name="pollution_analysis"),
    path("api/ml/predict/", views.api_predict_pollution, name="api_predict_pollution"),
]
