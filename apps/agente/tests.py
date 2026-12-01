import json
from unittest.mock import patch

from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from apps.documentos.lector import DocumentoLeido
from apps.usuarios.services import guardar_api_key, guardar_token_google, obtener_o_crear_usuario

from .cargador import armar_instrucciones, listar_skills, skills_para_etapa
from .models import Revision
from .proveedores import ErrorProveedor, ProveedorClaude, ProveedorSimulado, RespuestaModelo, obtener_proveedor
from .services import armar_mensaje, fragmento_existe, guardar_revision, revisar_documento

KEY_PRUEBA = "sk-ant-api03-" + "x" * 40  # key falsa, solo para pruebas
MODELO = "claude-sonnet-5-5"
DOCUMENTO = DocumentoLeido(
    titulo="Perfil de prueba",
    texto="# 1. ANTECEDENTES\nLa unidad recibe cuarenta perfiles por semestre y cada revisión tarda dos semanas.\n",
)


class ProveedorFalso:
    """Reemplaza a Claude en las pruebas: devuelve la respuesta que se le indique."""

    def __init__(self, datos=None, texto=None, motivo_fin="end_turn"):
        self.texto = texto if texto is not None else json.dumps(datos)
        self.motivo_fin = motivo_fin

    def revisar(self, instrucciones, documento, modelo):
        return RespuestaModelo(self.texto, 1000, 200, self.motivo_fin)


def respuesta_de_ejemplo():
    return {
        "datos_generales": {"tipo_documento": "Perfil", "objeto_estudio": "x", "campo_accion": "y",
                            "causas": ["c"], "termino_relacion": "t", "efectos": ["e"]},
        "observaciones": [
            {"seccion": "3.1", "regla": "OG-5", "fragmento": "", "descripcion": "d", "severidad": "MENOR"},
            {"seccion": "1.1", "regla": "ANT-1", "fragmento": "La unidad recibe cuarenta perfiles por semestre",
             "descripcion": "d", "severidad": "MAYOR"},
            {"seccion": "2.2", "regla": "FP-4", "fragmento": "Un texto que el documento no contiene",
             "descripcion": "d", "severidad": "CRITICA"},
        ],
    }


# ---------------------------------------------------------------- Cargador de instrucciones

class CargadorTests(SimpleTestCase):

    def test_encuentra_los_dos_skills(self):
        nombres = {skill.nombre for skill in listar_skills()}
        self.assertEqual(nombres, {"revision-perfil", "revision-documento-final"})

    def test_el_perfil_usa_un_solo_skill(self):
        self.assertEqual([s.nombre for s in skills_para_etapa("PERFIL")], ["revision-perfil"])

    def test_el_documento_final_usa_dos_skills(self):
        self.assertEqual(len(skills_para_etapa("DOCUMENTO_FINAL")), 2)

    def test_el_perfil_no_incluye_reglas_de_la_introduccion(self):
        instrucciones = armar_instrucciones("PERFIL")
        self.assertIn("ANT-1", instrucciones)
        self.assertNotIn("INT-1", instrucciones)

    def test_el_documento_final_incluye_introduccion_y_pruebas(self):
        instrucciones = armar_instrucciones("DOCUMENTO_FINAL")
        for regla in ("INT-1", "ANT-1", "PV-1"):
            with self.subTest(regla=regla):
                self.assertIn(regla, instrucciones)

    def test_etapa_sin_skill_da_error(self):
        with self.assertRaises(LookupError):
            skills_para_etapa("TESIS")


# ---------------------------------------------------------------- Verificación de fragmentos

class FragmentoTests(SimpleTestCase):
    texto = "La unidad recibe “cuarenta perfiles”   por semestre."

    def test_fragmento_literal(self):
        self.assertTrue(fragmento_existe("La unidad recibe", self.texto))

    def test_ignora_mayusculas_comillas_y_espacios(self):
        self.assertTrue(fragmento_existe('LA UNIDAD RECIBE "cuarenta perfiles" por semestre', self.texto))

    def test_detecta_fragmento_inventado(self):
        self.assertFalse(fragmento_existe("La unidad rechaza todos los perfiles", self.texto))

    def test_fragmento_vacio_es_una_ausencia(self):
        self.assertTrue(fragmento_existe("", self.texto))


# ---------------------------------------------------------------- Servicio de revisión

class RevisarDocumentoTests(SimpleTestCase):

    def revisar(self, proveedor, modelo=MODELO):
        return revisar_documento(DOCUMENTO, "PERFIL", "PROYECTO_GRADO", modelo, KEY_PRUEBA, proveedor=proveedor)

    def test_el_mensaje_incluye_etapa_modalidad_y_documento(self):
        mensaje = armar_mensaje(DOCUMENTO, "PERFIL", "TRABAJO_DIRIGIDO")
        self.assertIn("Etapa del trabajo de grado: Perfil", mensaje)
        self.assertIn("Modalidad: Trabajo dirigido", mensaje)
        self.assertIn("<documento>", mensaje)

    def test_ordena_las_observaciones_por_severidad(self):
        resultado = self.revisar(ProveedorFalso(respuesta_de_ejemplo()))
        self.assertEqual([o.severidad for o in resultado.observaciones], ["CRITICA", "MAYOR", "MENOR"])

    def test_marca_los_fragmentos_inventados(self):
        resultado = self.revisar(ProveedorFalso(respuesta_de_ejemplo()))
        encontrados = {o.regla: o.fragmento_encontrado for o in resultado.observaciones}
        self.assertEqual(encontrados, {"FP-4": False, "ANT-1": True, "OG-5": True})

    def test_severidad_desconocida_pasa_a_menor(self):
        datos = respuesta_de_ejemplo()
        datos["observaciones"] = [{"seccion": "s", "regla": "r", "fragmento": "", "descripcion": "d",
                                   "severidad": "URGENTE"}]
        resultado = self.revisar(ProveedorFalso(datos))
        self.assertEqual(resultado.observaciones[0].severidad, "MENOR")

    def test_calcula_tokens_conteo_y_costo(self):
        resultado = self.revisar(ProveedorFalso(respuesta_de_ejemplo()))
        self.assertEqual(resultado.conteo, {"CRITICA": 1, "MAYOR": 1, "MENOR": 1})
        # Sonnet: 1000 tokens de entrada a 2 USD/MTok + 200 de salida a 10 USD/MTok
        self.assertAlmostEqual(resultado.costo_estimado, 0.004)

    def test_rechaza_un_modelo_no_configurado(self):
        with self.assertRaises(ValueError):
            self.revisar(ProveedorFalso(respuesta_de_ejemplo()), modelo="modelo-inexistente")

    def test_respuesta_sin_formato_json(self):
        with self.assertRaises(ErrorProveedor):
            self.revisar(ProveedorFalso(texto="esto no es JSON"))

    def test_respuesta_incompleta(self):
        with self.assertRaises(ErrorProveedor):
            self.revisar(ProveedorFalso(respuesta_de_ejemplo(), motivo_fin="max_tokens"))


# ---------------------------------------------------------------- Proveedores

class ProveedoresTests(SimpleTestCase):

    @override_settings(AGENTE_SIMULADO=True)
    def test_modo_simulado_usa_el_proveedor_simulado(self):
        self.assertIsInstance(obtener_proveedor(KEY_PRUEBA), ProveedorSimulado)

    @override_settings(AGENTE_SIMULADO=False)
    def test_modo_real_usa_claude(self):
        self.assertIsInstance(obtener_proveedor(KEY_PRUEBA), ProveedorClaude)

    def test_el_simulador_cita_una_oracion_real_del_documento(self):
        resultado = revisar_documento(DOCUMENTO, "PERFIL", "PROYECTO_GRADO", MODELO, KEY_PRUEBA,
                                      proveedor=ProveedorSimulado())
        self.assertEqual(len(resultado.observaciones), 3)
        self.assertTrue(resultado.simulado)
        self.assertTrue(all(o.fragmento_encontrado for o in resultado.observaciones))


# ---------------------------------------------------------------- Historial (base de datos)

class GuardarRevisionTests(TestCase):

    def test_guarda_la_revision_con_sus_observaciones_en_orden(self):
        usuario = obtener_o_crear_usuario("susan.cespedez@ucb.edu.bo")
        resultado = revisar_documento(DOCUMENTO, "PERFIL", "PROYECTO_GRADO", MODELO, KEY_PRUEBA,
                                      proveedor=ProveedorFalso(respuesta_de_ejemplo()))
        revision = guardar_revision(usuario, "doc123", DOCUMENTO.titulo, "PERFIL", "PROYECTO_GRADO", resultado)

        self.assertEqual(revision.cantidad_observaciones, 3)
        self.assertEqual([o.regla for o in revision.observaciones.all()], ["FP-4", "ANT-1", "OG-5"])
        self.assertEqual(revision.conteo, {"CRITICA": 1, "MAYOR": 1, "MENOR": 1})
        self.assertEqual(revision.datos_generales["tipo_documento"], "Perfil")


# ---------------------------------------------------------------- Controladores (vistas)

@override_settings(AGENTE_SIMULADO=True)
class VistasAgenteTests(TestCase):

    def setUp(self):
        self.usuario = obtener_o_crear_usuario("susan.cespedez@ucb.edu.bo")
        self.client.force_login(self.usuario)
        guardar_api_key(self.client.session, KEY_PRUEBA)
        guardar_token_google(self.client.session, "token-de-prueba", 3600)
        self.datos = {"documento_id": "doc123", "etapa": "PERFIL", "modalidad": "PROYECTO_GRADO", "modelo": MODELO}

    def revisar(self, datos=None):
        with patch("apps.agente.views.leer_documento", return_value=DOCUMENTO):
            return self.client.post(reverse("agente:revisar"), datos or self.datos)

    def test_revisar_exige_iniciar_sesion(self):
        self.client.logout()
        respuesta = self.client.post(reverse("agente:revisar"), self.datos)
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(Revision.objects.count(), 0)

    def test_revisar_no_acepta_get(self):
        self.assertEqual(self.client.get(reverse("agente:revisar")).status_code, 405)

    def test_revisar_guarda_y_lleva_al_detalle(self):
        respuesta = self.revisar()
        revision = Revision.objects.get()
        self.assertRedirects(respuesta, reverse("agente:detalle", args=[revision.pk]))
        self.assertEqual(revision.observaciones.count(), 3)

    def test_formulario_incompleto_no_revisa(self):
        respuesta = self.revisar({"documento_id": "doc123"})
        self.assertRedirects(respuesta, reverse("documentos:nueva_revision"), fetch_redirect_response=False)
        self.assertEqual(Revision.objects.count(), 0)

    def test_error_del_agente_se_muestra_y_no_guarda(self):
        with patch("apps.agente.views.revisar_documento", side_effect=ErrorProveedor("La API key no es válida.")):
            respuesta = self.revisar()
        self.assertRedirects(respuesta, reverse("documentos:nueva_revision"), fetch_redirect_response=False)
        self.assertEqual(Revision.objects.count(), 0)

    def test_historial_muestra_solo_mis_revisiones(self):
        self.revisar()
        otro = obtener_o_crear_usuario("wilner.mena@ucb.edu.bo")
        Revision.objects.create(usuario=otro, documento_id="x", nombre_documento="Documento ajeno",
                                etapa="PERFIL", modalidad="PROYECTO_GRADO", modelo=MODELO)
        contenido = self.client.get(reverse("usuarios:reportes")).content.decode()
        self.assertIn("Perfil de prueba", contenido)
        self.assertNotIn("Documento ajeno", contenido)

    def test_otro_usuario_no_puede_ver_mi_revision_ni_su_pdf(self):
        self.revisar()
        revision = Revision.objects.get()
        self.client.force_login(obtener_o_crear_usuario("wilner.mena@ucb.edu.bo"))
        self.assertEqual(self.client.get(reverse("agente:detalle", args=[revision.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("agente:pdf", args=[revision.pk])).status_code, 404)

    def test_descarga_el_pdf(self):
        self.revisar()
        revision = Revision.objects.get()
        respuesta = self.client.get(reverse("agente:pdf", args=[revision.pk]))
        self.assertEqual(respuesta["Content-Type"], "application/pdf")
        self.assertTrue(respuesta.content.startswith(b"%PDF"))