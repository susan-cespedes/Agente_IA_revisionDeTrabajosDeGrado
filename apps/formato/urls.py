from django.urls import path

from . import views

app_name = "formato"

urlpatterns = [
    path("verificar/", views.verificar, name="verificar"),
]