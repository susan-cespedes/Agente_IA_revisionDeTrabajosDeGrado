"""Genera el PDF de una verificación de formato guardada."""

from io import BytesIO
from xml.sax.saxutils import escape

from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .reglas import REGLAS

COLOR_SEVERIDAD = {"MAYOR": "#e08a00", "MENOR": "#1f4e8c"}


def _texto(valor):
    return escape(str(valor or ""))


def generar_pdf(verificacion):
    """Devuelve el contenido (bytes) del PDF con los incumplimientos y las reglas verificadas."""
    estilos = getSampleStyleSheet()
    normal = ParagraphStyle("normal", parent=estilos["Normal"], fontSize=10, leading=13)
    nota = ParagraphStyle("nota", parent=normal, fontSize=9, textColor=colors.HexColor("#5b6475"))
    cita = ParagraphStyle("cita", parent=normal, fontName="Helvetica-Oblique", leftIndent=12,
                          backColor=colors.HexColor("#f5f6f8"), borderPadding=4, spaceBefore=4, spaceAfter=4)

    conteo = verificacion.conteo
    elementos = [
        Paragraph("Verificación de formato", estilos["Title"]),
        Paragraph(f"<b>{_texto(verificacion.nombre_documento)}</b>", normal),
        Paragraph(f"Guía UCB 2020 · Verificado el {timezone.localtime(verificacion.creada):%d/%m/%Y %H:%M}", nota),
        Spacer(1, 10),
    ]
    if verificacion.cumple:
        elementos.append(Paragraph(f"El documento cumple las {len(REGLAS)} reglas de formato verificadas.", normal))
    else:
        elementos.append(Paragraph(f"{verificacion.cantidad_incumplimientos} incumplimientos: "
                                   f"{conteo['MAYOR']} mayores, {conteo['MENOR']} menores", normal))
        elementos += [Spacer(1, 10), Paragraph("Incumplimientos", estilos["Heading2"])]
        for numero, i in enumerate(verificacion.incumplimientos.all(), start=1):
            color = COLOR_SEVERIDAD.get(i.severidad, "#5b6475")
            bloque = [Paragraph(f'{numero}. <font color="{color}"><b>{i.get_severidad_display()}</b></font> · '
                                f"<b>{_texto(i.regla)}</b> · {_texto(i.nombre_regla)} · {_texto(i.seccion)}", normal)]
            if i.fragmento:
                bloque.append(Paragraph(f"\"{_texto(i.fragmento)}\"", cita))
            bloque += [Paragraph(_texto(i.descripcion), normal), Spacer(1, 8)]
            elementos.append(KeepTogether(bloque))

    elementos += [Spacer(1, 10), Paragraph("Reglas verificadas", estilos["Heading2"])]
    tabla = Table([[Paragraph(f"<b>{codigo}</b>", normal),
                    Paragraph(f"{_texto(nombre)} (punto {punto})", normal)]
                   for codigo, (nombre, punto, _) in REGLAS.items()], colWidths=[2.2 * cm, 14.3 * cm])
    tabla.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                               ("LINEBELOW", (0, 0), (-1, -1), 0.5, colors.HexColor("#d9dde5"))]))
    elementos += [tabla, Spacer(1, 12), Paragraph(
        "Verificación generada automáticamente a partir de la Guía para la presentación de trabajos académicos "
        "de la UCB, sin modelo de lenguaje.", nota)]

    buffer = BytesIO()
    SimpleDocTemplate(buffer, pagesize=letter, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=2 * cm,
                      bottomMargin=2 * cm, title=f"Formato - {verificacion.nombre_documento}").build(elementos)
    return buffer.getvalue()