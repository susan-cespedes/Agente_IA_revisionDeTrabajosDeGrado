from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from apps.usuarios.services import obtener_token_google

from .reglas import REGLAS
from .services import verificar_formato_documento


@require_POST
@login_required
def verificar(request):
    """Vuelve a leer el documento desde Google Docs y muestra los incumplimientos de formato."""
    documento_id = request.POST.get("documento_id", "").strip()
    if not documento_id:
        messages.error(request, "Primero lee el documento que quieres verificar.")
        return redirect("documentos:nueva_revision")
    try:
        resultado = verificar_formato_documento(documento_id, obtener_token_google(request.session))
    except ValueError as error:
        messages.error(request, str(error))
        return redirect("documentos:nueva_revision")
    return render(request, "formato/resultado.html", {"resultado": resultado, "reglas": REGLAS})