from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from apps.agente.forms import RevisionForm
from apps.usuarios.services import obtener_token_google, tiene_api_key

from .forms import EnlaceDocumentoForm
from .services import extraer_id_documento, leer_documento


@login_required
def nueva_revision(request):
    """Recibe el enlace, verifica y lee el documento, y muestra las acciones disponibles.

    Leer el documento y verificar el formato no necesitan API key; solo la revisión con el agente la pide.
    """
    documento = None
    revision_form = None
    if request.method == "POST":
        form = EnlaceDocumentoForm(request.POST)
        if form.is_valid():
            try:
                documento_id = extraer_id_documento(form.cleaned_data["enlace"])
                documento = leer_documento(documento_id, obtener_token_google(request.session))
                revision_form = RevisionForm(initial={"documento_id": documento_id})
            except ValueError as error:
                form.add_error("enlace", str(error))
    else:
        form = EnlaceDocumentoForm()
    return render(request, "documentos/nueva_revision.html", {
        "form": form,
        "documento": documento,
        "revision_form": revision_form,
        "tiene_api_key": tiene_api_key(request.session),
    })