from django.urls import path

from . import views

urlpatterns = [
    path("health/", views.health),
    path("autocomplete/", views.autocomplete),
    path("plan/", views.plan),
    path("heatmap/", views.heatmap_view),
]
