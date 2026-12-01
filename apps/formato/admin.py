from django.contrib import admin

from .models import IncumplimientoFormato, VerificacionFormato


class IncumplimientoInline(admin.TabularInline):
    model = IncumplimientoFormato
    extra = 0
    fields = ("orden", "severidad", "regla", "seccion", "fragmento", "descripcion")


@admin.register(VerificacionFormato)
class VerificacionFormatoAdmin(admin.ModelAdmin):
    list_display = ("nombre_documento", "usuario", "cantidad_incumplimientos", "creada")
    inlines = [IncumplimientoInline]