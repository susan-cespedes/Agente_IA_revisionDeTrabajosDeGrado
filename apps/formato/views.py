from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.text import slugify
from django.views.decorators.http import require_POST

from apps.usuarios.services import obtener_token_google

from .models import VerificacionFormato
from .pdf import generar_pdf
from .reglas import REGLAS
from .services import guardar_verificacion, verificar_formato_documento


@require_POST
@login_required
def verificar(request):
    """Vuelve a leer el documento, verifica su formato, guarda el resultado y lleva a su detalle."""
    documento_id = request.POST.get("documento_id", "").strip()
    if not documento_id:
        messages.error(request, "Primero lee el documento que quieres verificar.")
        return redirect("documentos:nueva_revision")
    try:
        resultado = verificar_formato_documento(documento_id, obtener_token_google(request.session))
    except ValueError as error:
        messages.error(request, str(error))
        return redirect("documentos:nueva_revision")
    verificacion = guardar_verificacion(request.user, documento_id, resultado)
    messages.success(request, "Verificación guardada en tus reportes.")
    return redirect("formato:detalle", pk=verificacion.pk)


@login_required
def detalle(request, pk):
    """Muestra una verificación guardada. Cada usuario solo puede ver las suyas."""
    verificacion = get_object_or_404(VerificacionFormato, pk=pk, usuario=request.user)
    return render(request, "formato/resultado.html", {"verificacion": verificacion, "reglas": REGLAS})


@login_required
def descargar_pdf(request, pk):
    """Descarga la verificación de formato en PDF."""
    verificacion = get_object_or_404(VerificacionFormato, pk=pk, usuario=request.user)
    nombre = f"formato-{slugify(verificacion.nombre_documento) or 'documento'}-{verificacion.pk}.pdf"
    respuesta = HttpResponse(generar_pdf(verificacion), content_type="application/pdf")
    respuesta["Content-Disposition"] = f'attachment; filename="{nombre}"'
    return respuesta