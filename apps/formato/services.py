from dataclasses import dataclass, field

from apps.documentos.services import obtener_documento_json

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