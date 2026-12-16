from django.urls import path
from .retailiq_views import page_view

app_name = "retailiq"
urlpatterns = [path("", page_view, name="home"), path("<slug:page>/", page_view, name="page")]
