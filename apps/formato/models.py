from django.conf import settings
from django.db import models

from .reglas import REGLAS


class VerificacionFormato(models.Model):
    """Una verificación de formato de un documento, con sus incumplimientos.

    No guarda el documento completo: solo el resultado de la verificación.
    """

    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                related_name="verificaciones_formato")
    documento_id = models.CharField("ID del documento", max_length=100)
    nombre_documento = models.CharField(max_length=255)
    cantidad_incumplimientos = models.PositiveIntegerField(default=0)
    creada = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-creada"]
        verbose_name = "verificación de formato"
        verbose_name_plural = "verificaciones de formato"

    def __str__(self):
        return f"{self.nombre_documento} – formato ({self.creada:%d/%m/%Y %H:%M})"

    @property
    def conteo(self):
        return {s: self.incumplimientos.filter(severidad=s).count() for s in IncumplimientoFormato.Severidad.values}

    @property
    def cumple(self):
        return self.cantidad_incumplimientos == 0


class IncumplimientoFormato(models.Model):
    """Un incumplimiento de una regla de la Guía UCB 2020 dentro de una verificación."""

    class Severidad(models.TextChoices):
        MAYOR = "MAYOR", "Mayor"
        MENOR = "MENOR", "Menor"

    verificacion = models.ForeignKey(VerificacionFormato, on_delete=models.CASCADE, related_name="incumplimientos")
    orden = models.PositiveIntegerField(default=0)
    regla = models.CharField(max_length=10)
    seccion = models.CharField(max_length=255)
    fragmento = models.TextField(blank=True)
    descripcion = models.TextField()
    severidad = models.CharField(max_length=10, choices=Severidad.choices)

    class Meta:
        ordering = ["orden"]
        verbose_name = "incumplimiento de formato"
        verbose_name_plural = "incumplimientos de formato"

    def __str__(self):
        return f"{self.regla} ({self.get_severidad_display()}) – {self.seccion}"

    @property
    def nombre_regla(self):
        return REGLAS.get(self.regla, ("",))[0]