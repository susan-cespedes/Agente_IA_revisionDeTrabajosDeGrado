"""Pruebas del módulo formato: reglas de la Guía UCB 2020, servicio, vistas y 'Mis reportes'.

No se conecta a Google: se usa un JSON de ejemplo con la misma forma que devuelve la API de Google Docs.
"""

import copy
from unittest.mock import patch

from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from apps.usuarios.services import guardar_token_google, obtener_o_crear_usuario

from .models import VerificacionFormato
from .reglas import PT_POR_CM, REGLAS, verificar_formato
from .services import ResultadoFormato, guardar_verificacion, resumen_verificaciones


# ---------------------------------------------------------------- documento de ejemplo

def medida(puntos):
    return {"magnitude": puntos, "unit": "PT"}


def texto(contenido, **estilo):
    return {"textRun": {"content": contenido, "textStyle": estilo}}


def parrafo(elementos, **estilo):
    return {"paragraph": {"elements": elementos, "paragraphStyle": estilo}}


def imagen():
    return {"inlineObjectElement": {"inlineObjectId": "img1"}}


def documento_correcto():
    """Documento que cumple las 13 reglas: carta, márgenes, Times 12, interlineado 1,5, tabla y figura bien rotuladas."""
    return {
        "title": "Perfil de prueba",
        "documentStyle": {
            "pageSize": {"width": medida(612), "height": medida(792)},
            "marginLeft": medida(3.5 * PT_POR_CM), "marginRight": medida(3 * PT_POR_CM),
            "marginTop": medida(3 * PT_POR_CM), "marginBottom": medida(3 * PT_POR_CM),
            "defaultFooterId": "pie",
        },
        "footers": {"pie": {"content": [parrafo([{"autoText": {"type": "PAGE_NUMBER"}}], alignment="END")]}},
        "namedStyles": {"styles": [
            {"namedStyleType": "NORMAL_TEXT",
             "textStyle": {"weightedFontFamily": {"fontFamily": "Times New Roman"}, "fontSize": medida(12)},
             "paragraphStyle": {"lineSpacing": 150, "spaceAbove": medida(0), "spaceBelow": medida(12)}},
            {"namedStyleType": "HEADING_1", "textStyle": {"bold": True}, "paragraphStyle": {}},
        ]},
        "body": {"content": [
            parrafo([texto("1. ANTECEDENTES\n")], namedStyleType="HEADING_1"),
            parrafo([texto("La unidad recibe cuarenta perfiles por semestre.\n")]),
            parrafo([texto("Tabla 1: Perfiles por semestre.\n", bold=True)], alignment="CENTER"),
            {"table": {"tableRows": [{"tableCells": [{"content": [parrafo([texto("celda\n")])]}]}]}},
            parrafo([texto("Fuente: Elaboración propia (2026).\n")], alignment="CENTER"),
            parrafo([texto("Figura 1: Flujo de revisión.\n", bold=True)], alignment="CENTER"),
            parrafo([imagen()], alignment="CENTER"),
            parrafo([texto("Fuente: Elaboración propia (2026).\n")], alignment="CENTER"),
        ]},
    }


def reglas_de(documento):
    return {i.regla for i in verificar_formato(documento)}


def parrafo_normal(documento):
    """Devuelve el párrafo de texto normal del ejemplo para modificarlo en cada prueba."""
    return documento["body"]["content"][1]["paragraph"]


# ---------------------------------------------------------------- reglas (sin base de datos)

class ReglasTests(SimpleTestCase):

    def test_hay_13_reglas(self):
        self.assertEqual(len(REGLAS), 13)

    def test_documento_correcto_no_tiene_incumplimientos(self):
        self.assertEqual(verificar_formato(documento_correcto()), [])

    def test_for1_hoja_a4(self):
        d = documento_correcto()
        d["documentStyle"]["pageSize"] = {"width": medida(595.3), "height": medida(841.9)}
        self.assertIn("FOR-1", reglas_de(d))

    def test_for2_margen_izquierdo_incorrecto(self):
        d = documento_correcto()
        d["documentStyle"]["marginLeft"] = medida(72)
        incumplimientos = verificar_formato(d)
        self.assertEqual([i.regla for i in incumplimientos], ["FOR-2"])
        self.assertIn("izquierdo", incumplimientos[0].descripcion)

    def test_for3_otra_letra(self):
        d = documento_correcto()
        parrafo_normal(d)["elements"][0]["textRun"]["textStyle"] = {"weightedFontFamily": {"fontFamily": "Arial"}}
        self.assertIn("FOR-3", reglas_de(d))

    def test_for4_otro_tamano(self):
        d = documento_correcto()
        parrafo_normal(d)["elements"][0]["textRun"]["textStyle"] = {"fontSize": medida(11)}
        self.assertIn("FOR-4", reglas_de(d))

    def test_for5_interlineado_sencillo(self):
        d = documento_correcto()
        parrafo_normal(d)["paragraphStyle"]["lineSpacing"] = 100
        self.assertIn("FOR-5", reglas_de(d))

    def test_for5_cita_en_bloque_puede_ser_sencilla(self):
        d = documento_correcto()
        parrafo_normal(d)["paragraphStyle"].update(lineSpacing=100, indentStart=medida(1.5 * PT_POR_CM))
        self.assertNotIn("FOR-5", reglas_de(d))

    def test_for6_espaciado_mayor_a_12_mm(self):
        d = documento_correcto()
        parrafo_normal(d)["paragraphStyle"]["spaceBelow"] = medida(48)
        self.assertIn("FOR-6", reglas_de(d))

    def test_for7_sangria_en_primera_linea(self):
        d = documento_correcto()
        parrafo_normal(d)["paragraphStyle"]["indentFirstLine"] = medida(36)
        self.assertIn("FOR-7", reglas_de(d))

    def test_for8_sin_numero_de_pagina(self):
        d = documento_correcto()
        d["footers"]["pie"]["content"] = [parrafo([texto("Pie\n")])]
        self.assertIn("FOR-8", reglas_de(d))

    def test_for8_numero_no_alineado_a_la_derecha(self):
        d = documento_correcto()
        d["footers"]["pie"]["content"][0]["paragraph"]["paragraphStyle"]["alignment"] = "CENTER"
        self.assertIn("FOR-8", reglas_de(d))

    def test_for9_titulo_con_sangria(self):
        d = documento_correcto()
        d["body"]["content"][0]["paragraph"]["paragraphStyle"]["indentStart"] = medida(36)
        self.assertIn("FOR-9", reglas_de(d))

    def test_for10_texto_subrayado(self):
        d = documento_correcto()
        parrafo_normal(d)["elements"][0]["textRun"]["textStyle"] = {"underline": True}
        self.assertIn("FOR-10", reglas_de(d))

    def test_for10_enlace_subrayado_esta_permitido(self):
        d = documento_correcto()
        parrafo_normal(d)["elements"][0]["textRun"]["textStyle"] = {"underline": True, "link": {"url": "https://ucb.edu.bo"}}
        self.assertNotIn("FOR-10", reglas_de(d))

    def test_for11_titulo_de_tabla_sin_negrita(self):
        d = documento_correcto()
        d["body"]["content"][2]["paragraph"]["elements"][0]["textRun"]["textStyle"] = {}
        self.assertIn("FOR-11", reglas_de(d))

    def test_for11_numeracion_no_correlativa(self):
        d = documento_correcto()
        d["body"]["content"][5]["paragraph"]["elements"][0]["textRun"]["content"] = "Figura 3: Flujo de revisión.\n"
        incumplimientos = [i for i in verificar_formato(d) if i.regla == "FOR-11"]
        self.assertTrue(any("no correlativa" in i.descripcion for i in incumplimientos))

    def test_for11_figura_no_centrada(self):
        d = documento_correcto()
        d["body"]["content"][6]["paragraph"]["paragraphStyle"]["alignment"] = "START"
        self.assertIn("FOR-11", reglas_de(d))

    def test_for12_tabla_sin_fuente(self):
        d = documento_correcto()
        del d["body"]["content"][4]
        self.assertIn("FOR-12", reglas_de(d))

    def test_for13_ampersand(self):
        d = documento_correcto()
        parrafo_normal(d)["elements"][0]["textRun"]["content"] = "Análisis & diseño.\n"
        self.assertIn("FOR-13", reglas_de(d))

    def test_for13_correo_electronico_esta_permitido(self):
        d = documento_correcto()
        parrafo_normal(d)["elements"][0]["textRun"]["content"] = "Contacto: susan@ucb.edu.bo\n"
        self.assertNotIn("FOR-13", reglas_de(d))

    def test_repeticiones_se_agrupan_por_seccion(self):
        d = documento_correcto()
        repetido = copy.deepcopy(d["body"]["content"][1])
        repetido["paragraph"]["paragraphStyle"]["lineSpacing"] = 100
        d["body"]["content"][1:2] = [repetido, copy.deepcopy(repetido)]
        for5 = [i for i in verificar_formato(d) if i.regla == "FOR-5"]
        self.assertEqual(len(for5), 1)
        self.assertIn("2 casos", for5[0].descripcion)

    def test_mayores_aparecen_primero(self):
        d = documento_correcto()
        d["footers"]["pie"]["content"] = []                       # FOR-8, menor
        d["documentStyle"]["marginLeft"] = medida(72)             # FOR-2, mayor
        severidades = [i.severidad for i in verificar_formato(d)]
        self.assertEqual(severidades, sorted(severidades, key=["MAYOR", "MENOR"].index))


# ---------------------------------------------------------------- servicio y vistas (con base de datos)

def resultado_con_errores():
    d = documento_correcto()
    d["documentStyle"]["marginLeft"] = medida(72)
    d["footers"]["pie"]["content"] = []
    return ResultadoFormato(d["title"], verificar_formato(d))


class GuardarVerificacionTests(TestCase):

    def setUp(self):
        self.usuario = obtener_o_crear_usuario("susan.cespedez@ucb.edu.bo")

    def test_guarda_la_verificacion_con_sus_incumplimientos(self):
        verificacion = guardar_verificacion(self.usuario, "doc123", resultado_con_errores())
        self.assertEqual(verificacion.cantidad_incumplimientos, 2)
        self.assertEqual(list(verificacion.incumplimientos.values_list("regla", flat=True)), ["FOR-2", "FOR-8"])
        self.assertEqual(verificacion.conteo, {"MAYOR": 1, "MENOR": 1})
        self.assertFalse(verificacion.cumple)

    def test_resumen_para_mis_reportes(self):
        guardar_verificacion(self.usuario, "doc123", resultado_con_errores())
        resumen = resumen_verificaciones(self.usuario)
        self.assertEqual(len(resumen), 1)
        self.assertEqual(resumen[0]["tipo"], "formato")
        self.assertEqual(resumen[0]["conteo"], [("mayor", 1), ("menor", 1)])


class VistasFormatoTests(TestCase):

    def setUp(self):
        self.usuario = obtener_o_crear_usuario("susan.cespedez@ucb.edu.bo")
        self.client.force_login(self.usuario)
        sesion = self.client.session
        guardar_token_google(sesion, "token-de-prueba", 3600)
        sesion.save()

    @patch("apps.formato.services.obtener_documento_json")
    def test_verificar_guarda_y_redirige_al_detalle(self, obtener):
        obtener.return_value = documento_correcto()
        respuesta = self.client.post(reverse("formato:verificar"), {"documento_id": "doc123"})
        verificacion = VerificacionFormato.objects.get(usuario=self.usuario)
        self.assertRedirects(respuesta, reverse("formato:detalle", args=[verificacion.pk]))
        self.assertTrue(verificacion.cumple)

    def test_verificar_sin_documento_vuelve_a_nueva_revision(self):
        respuesta = self.client.post(reverse("formato:verificar"), {"documento_id": ""})
        self.assertRedirects(respuesta, reverse("documentos:nueva_revision"), fetch_redirect_response=False)
        self.assertFalse(VerificacionFormato.objects.exists())

    @patch("apps.formato.services.obtener_documento_json", side_effect=ValueError("No tienes acceso al documento."))
    def test_error_de_google_se_muestra_y_no_guarda(self, obtener):
        respuesta = self.client.post(reverse("formato:verificar"), {"documento_id": "doc123"}, follow=True)
        self.assertContains(respuesta, "No tienes acceso al documento.")
        self.assertFalse(VerificacionFormato.objects.exists())

    def test_verificar_no_acepta_get(self):
        self.assertEqual(self.client.get(reverse("formato:verificar")).status_code, 405)

    def test_detalle_muestra_la_barra_de_acciones(self):
        verificacion = guardar_verificacion(self.usuario, "doc123", resultado_con_errores())
        respuesta = self.client.get(reverse("formato:detalle", args=[verificacion.pk]))
        self.assertContains(respuesta, "barra-acciones")
        self.assertContains(respuesta, "FOR-2")

    def test_no_puede_ver_verificaciones_de_otro_usuario(self):
        otro = obtener_o_crear_usuario("otro.estudiante@ucb.edu.bo")
        ajena = guardar_verificacion(otro, "doc999", resultado_con_errores())
        self.assertEqual(self.client.get(reverse("formato:detalle", args=[ajena.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("formato:pdf", args=[ajena.pk])).status_code, 404)

    def test_descarga_el_pdf(self):
        verificacion = guardar_verificacion(self.usuario, "doc123", resultado_con_errores())
        respuesta = self.client.get(reverse("formato:pdf", args=[verificacion.pk]))
        self.assertEqual(respuesta["Content-Type"], "application/pdf")
        self.assertTrue(respuesta.content.startswith(b"%PDF"))

    def test_mis_reportes_muestra_la_verificacion(self):
        guardar_verificacion(self.usuario, "doc123", resultado_con_errores())
        respuesta = self.client.get(reverse("usuarios:reportes") + "?tipo=formato")
        self.assertContains(respuesta, "Verificación de formato")
        self.assertContains(respuesta, "Perfil de prueba")