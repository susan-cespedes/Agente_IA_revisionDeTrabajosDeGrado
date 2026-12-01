from django.urls import path

from . import views

app_name = "formato"

urlpatterns = [
    path("verificar/", views.verificar, name="verificar"),
    path("verificacion/<int:pk>/", views.detalle, name="detalle"),
    path("verificacion/<int:pk>/pdf/", views.descargar_pdf, name="pdf"),
]