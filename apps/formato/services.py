from dataclasses import dataclass, field

from django.db import transaction
from django.db.models import Count, Q
from django.urls import reverse

from apps.documentos.services import obtener_documento_json

from .models import IncumplimientoFormato, VerificacionFormato
from .reglas import verificar_formato


@dataclass
class ResultadoFormato:
    titulo: str
    incumplimientos: list = field(default_factory=list)

    @property
    def conteo(self):
        return {s: sum(1 for i in self.incumplimientos if i.severidad == s) for s in ("MAYOR", "MENOR")}

    @property
    def cumple(self):
        return not self.incumplimientos


def verificar_formato_documento(documento_id, access_token):
    """Obtiene el documento desde Google Docs y le aplica las reglas de la Guía UCB 2020."""
    documento_json = obtener_documento_json(documento_id, access_token)
    return ResultadoFormato(documento_json.get("title", ""), verificar_formato(documento_json))


def guardar_verificacion(usuario, documento_id, resultado):
    """Guarda la verificación con todos sus incumplimientos y la devuelve."""
    with transaction.atomic():
        verificacion = VerificacionFormato.objects.create(
            usuario=usuario, documento_id=documento_id, nombre_documento=resultado.titulo[:255],
            cantidad_incumplimientos=len(resultado.incumplimientos),
        )
        IncumplimientoFormato.objects.bulk_create([
            IncumplimientoFormato(
                verificacion=verificacion, orden=posicion, regla=i.regla, seccion=i.seccion[:255],
                fragmento=i.fragmento, descripcion=i.descripcion, severidad=i.severidad,
            )
            for posicion, i in enumerate(resultado.incumplimientos, start=1)
        ])
    return verificacion


def resumen_verificaciones(usuario):
    """Interfaz pública para 'Mis reportes': las verificaciones del usuario en un formato común."""
    verificaciones = usuario.verificaciones_formato.annotate(
        mayores=Count("incumplimientos", filter=Q(incumplimientos__severidad="MAYOR")),
        menores=Count("incumplimientos", filter=Q(incumplimientos__severidad="MENOR")),
    )
    return [{
        "tipo": "formato",
        "tipo_texto": "Verificación de formato",
        "fecha": v.creada,
        "documento": v.nombre_documento,
        "detalle": "Guía UCB 2020",
        "conteo": [("mayor", v.mayores), ("menor", v.menores)],
        "simulado": False,
        "url": reverse("formato:detalle", args=[v.pk]),
        "url_pdf": reverse("formato:pdf", args=[v.pk]),
    } for v in verificaciones]