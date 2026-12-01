"""Reglas de formato de la Guía UCB 2020, verificadas sin modelo de lenguaje.

Recibe el JSON que devuelve la API de Google Docs (el mismo que lee el módulo documentos)
y devuelve la lista de incumplimientos. Cada regla tiene un código (FOR-1 a FOR-13).
Las medidas de Google Docs vienen en puntos (PT): 1 cm = 28,35 pt.
"""

import re
from dataclasses import dataclass

PT_POR_CM = 28.3465
TOLERANCIA_PT = 1.5  # Google Docs redondea las medidas; se acepta una diferencia pequeña.

REGLAS = {
    "FOR-1": ("Hoja tamaño carta", "2.1", "MAYOR"),
    "FOR-2": ("Márgenes: izquierdo 3,5 cm; derecho, superior e inferior 3 cm", "2.3", "MAYOR"),
    "FOR-3": ("Letra Times New Roman", "2.1", "MAYOR"),
    "FOR-4": ("Tamaño de letra 12", "2.1", "MAYOR"),
    "FOR-5": ("Interlineado 1,5 (sencillo solo en citas en bloque)", "2.2", "MAYOR"),
    "FOR-6": ("Espaciado entre párrafos de máximo 12 mm", "2.2", "MENOR"),
    "FOR-7": ("Párrafos sin sangría al inicio", "2.2", "MENOR"),
    "FOR-8": ("Número de página en la parte inferior derecha", "2.4", "MENOR"),
    "FOR-9": ("Títulos sin sangría en el cuerpo del texto", "3.5", "MENOR"),
    "FOR-10": ("Sin texto subrayado en el cuerpo", "2.6", "MENOR"),
    "FOR-11": ("Tablas y figuras: título arriba, centrado, en negrita y con numeración correlativa", "4.4", "MENOR"),
    "FOR-12": ("Tablas y figuras: fuente abajo y centrada", "4.4", "MENOR"),
    "FOR-13": ("Sin símbolos de otros sistemas (& o @ dentro de palabras)", "2.6", "MENOR"),
}

SECCION_DOCUMENTO = "Configuración del documento"
SECCION_INICIO = "Inicio del documento"
ENCABEZADOS = {"TITLE", "SUBTITLE"} | {f"HEADING_{n}" for n in range(1, 7)}
LEYENDA = re.compile(r"^\s*(Tabla|Figura)\s+(\d+)\b", re.IGNORECASE)
CORREO = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


@dataclass
class Incumplimiento:
    regla: str
    seccion: str
    fragmento: str
    descripcion: str

    @property
    def severidad(self):
        return REGLAS[self.regla][2]

    @property
    def nombre_regla(self):
        return REGLAS[self.regla][0]


# ---------------------------------------------------------------- utilidades

def _pt(dimension):
    """Convierte una medida de Google ({'magnitude': 12, 'unit': 'PT'}) a puntos. Sin magnitud es 0."""
    return float((dimension or {}).get("magnitude", 0) or 0)


def _cm(puntos):
    return f"{puntos / PT_POR_CM:.2f}".rstrip("0").rstrip(".").replace(".", ",")


def _texto(parrafo):
    return "".join(e.get("textRun", {}).get("content", "") for e in parrafo.get("elements", [])).strip()


def _tiene_imagen(parrafo):
    return any("inlineObjectElement" in e for e in parrafo.get("elements", []))


def _recorte(texto, largo=120):
    texto = " ".join(texto.split())
    return texto if len(texto) <= largo else texto[:largo].rstrip() + "…"


class Estilos:
    """Calcula el estilo efectivo: estilo con nombre (Normal, Título 1…) + lo que el usuario cambió."""

    def __init__(self, documento_json):
        estilos = documento_json.get("namedStyles", {}).get("styles", [])
        self.con_nombre = {e.get("namedStyleType"): e for e in estilos}

    def _base(self, tipo, clave):
        normal = self.con_nombre.get("NORMAL_TEXT", {}).get(clave, {})
        propio = self.con_nombre.get(tipo, {}).get(clave, {}) if tipo != "NORMAL_TEXT" else {}
        return {**normal, **propio}

    def parrafo(self, parrafo):
        explicito = parrafo.get("paragraphStyle", {})
        tipo = explicito.get("namedStyleType", "NORMAL_TEXT")
        return {**self._base(tipo, "paragraphStyle"), **explicito}

    def texto(self, parrafo, run):
        tipo = parrafo.get("paragraphStyle", {}).get("namedStyleType", "NORMAL_TEXT")
        return {**self._base(tipo, "textStyle"), **run.get("textStyle", {})}


class Acumulador:
    """Agrupa los incumplimientos repetidos: una observación por regla y sección, con la cantidad."""

    def __init__(self):
        self.grupos = {}

    def agregar(self, regla, seccion, fragmento, detalle):
        clave = (regla, seccion)
        if clave not in self.grupos:
            self.grupos[clave] = {"fragmento": fragmento, "detalle": detalle, "cantidad": 0}
        self.grupos[clave]["cantidad"] += 1

    def resultado(self):
        lista = []
        for (regla, seccion), g in self.grupos.items():
            veces = "" if g["cantidad"] == 1 else f" ({g['cantidad']} casos en esta sección)"
            lista.append(Incumplimiento(regla, seccion, g["fragmento"], g["detalle"] + veces))
        return lista


def _recorrer_parrafos(contenido, dentro_de_tabla=False):
    """Devuelve (parrafo, dentro_de_tabla) de todo el contenido, incluidas las celdas de las tablas."""
    for elemento in contenido:
        if "paragraph" in elemento:
            yield elemento["paragraph"], dentro_de_tabla
        elif "table" in elemento:
            for fila in elemento["table"].get("tableRows", []):
                for celda in fila.get("tableCells", []):
                    yield from _recorrer_parrafos(celda.get("content", []), True)


# ---------------------------------------------------------------- reglas del documento (FOR-1, FOR-2, FOR-8)

def regla_hoja(documento_json):
    tamano = documento_json.get("documentStyle", {}).get("pageSize", {})
    ancho, alto = _pt(tamano.get("width")), _pt(tamano.get("height"))
    if abs(ancho - 612) > TOLERANCIA_PT or abs(alto - 792) > TOLERANCIA_PT:
        return [Incumplimiento("FOR-1", SECCION_DOCUMENTO, "",
                               f"La hoja mide {_cm(ancho)} × {_cm(alto)} cm; el tamaño carta es 21,59 × 27,94 cm.")]
    return []


def regla_margenes(documento_json):
    estilo = documento_json.get("documentStyle", {})
    esperados = {"marginLeft": ("izquierdo", 3.5), "marginRight": ("derecho", 3),
                 "marginTop": ("superior", 3), "marginBottom": ("inferior", 3)}
    errores = []
    for clave, (nombre, cm) in esperados.items():
        actual = _pt(estilo.get(clave))
        if abs(actual - cm * PT_POR_CM) > TOLERANCIA_PT:
            errores.append(f"{nombre} {_cm(actual)} cm (debe ser {_cm(cm * PT_POR_CM)} cm)")
    if errores:
        return [Incumplimiento("FOR-2", SECCION_DOCUMENTO, "", "Márgenes incorrectos: " + "; ".join(errores) + ".")]
    return []


def regla_numero_de_pagina(documento_json):
    id_pie = documento_json.get("documentStyle", {}).get("defaultFooterId")
    pie = documento_json.get("footers", {}).get(id_pie, {}) if id_pie else {}
    for parrafo, _ in _recorrer_parrafos(pie.get("content", [])):
        tiene_numero = any(e.get("autoText", {}).get("type") == "PAGE_NUMBER" for e in parrafo.get("elements", []))
        if tiene_numero:
            if parrafo.get("paragraphStyle", {}).get("alignment", "START") != "END":
                return [Incumplimiento("FOR-8", SECCION_DOCUMENTO, "",
                                       "El número de página no está alineado a la derecha.")]
            return []
    return [Incumplimiento("FOR-8", SECCION_DOCUMENTO, "", "El pie de página no tiene el número de página.")]


# ---------------------------------------------------------------- reglas del contenido (FOR-3 a FOR-7, FOR-9, FOR-10, FOR-13)

def reglas_del_contenido(documento_json, estilos):
    acumulador = Acumulador()
    seccion = SECCION_INICIO
    for parrafo, en_tabla in _recorrer_parrafos(documento_json.get("body", {}).get("content", [])):
        texto = _texto(parrafo)
        tipo = parrafo.get("paragraphStyle", {}).get("namedStyleType", "NORMAL_TEXT")
        if tipo in ENCABEZADOS and texto and not en_tabla:
            seccion = texto
        if not texto:
            continue
        fragmento = _recorte(texto)
        estilo_p = estilos.parrafo(parrafo)

        # Texto: letra, tamaño, subrayado y símbolos.
        for elemento in parrafo.get("elements", []):
            run = elemento.get("textRun")
            if not run or not run.get("content", "").strip():
                continue
            estilo_t = estilos.texto(parrafo, run)
            fuente = estilo_t.get("weightedFontFamily", {}).get("fontFamily")
            if fuente and fuente != "Times New Roman":
                acumulador.agregar("FOR-3", seccion, fragmento, f"Texto en letra {fuente}.")
            tamano = _pt(estilo_t.get("fontSize"))
            if tamano and abs(tamano - 12) > 0.1:
                acumulador.agregar("FOR-4", seccion, fragmento, f"Texto en tamaño {tamano:g}.")
            if estilo_t.get("underline") and "link" not in estilo_t:
                acumulador.agregar("FOR-10", seccion, _recorte(run["content"]), "Texto subrayado.")
            contenido = run["content"]
            if "&" in contenido or "@" in CORREO.sub("", contenido):
                acumulador.agregar("FOR-13", seccion, fragmento, "Uso de «&» o de «@» fuera de un correo electrónico.")

        if en_tabla:
            continue

        # Párrafo: espaciado, interlineado y sangrías (fuera de las tablas).
        for clave in ("spaceAbove", "spaceBelow"):
            espacio = _pt(estilo_p.get(clave))
            if espacio > 12 / 10 * PT_POR_CM + TOLERANCIA_PT:
                acumulador.agregar("FOR-6", seccion, fragmento,
                                   f"Espaciado de {espacio / PT_POR_CM * 10:.0f} mm entre párrafos (máximo 12 mm).")
                break

        if tipo in ENCABEZADOS:
            if _pt(estilo_p.get("indentStart")) > TOLERANCIA_PT or _pt(estilo_p.get("indentFirstLine")) > TOLERANCIA_PT:
                acumulador.agregar("FOR-9", seccion, fragmento, "El título tiene sangría.")
            continue

        interlineado = estilo_p.get("lineSpacing")
        cita_en_bloque = _pt(estilo_p.get("indentStart")) >= 1.5 * PT_POR_CM
        if interlineado is not None and not _tiene_imagen(parrafo):
            if not (abs(interlineado - 150) <= 1 or (cita_en_bloque and abs(interlineado - 100) <= 1)):
                acumulador.agregar("FOR-5", seccion, fragmento,
                                   f"Interlineado {interlineado / 100:g}".replace(".", ",") + " (debe ser 1,5).")

        if "bullet" not in parrafo and _pt(estilo_p.get("indentFirstLine")) > TOLERANCIA_PT:
            acumulador.agregar("FOR-7", seccion, fragmento, "El párrafo tiene sangría en la primera línea.")

    return acumulador.resultado()


# ---------------------------------------------------------------- tablas y figuras (FOR-11, FOR-12)

def reglas_de_tablas_y_figuras(documento_json, estilos):
    contenido = documento_json.get("body", {}).get("content", [])
    incumplimientos, numeros = [], {"tabla": [], "figura": []}
    seccion = SECCION_INICIO

    def es_objeto(elemento, tipo):
        if tipo == "tabla":
            return "table" in elemento
        return "paragraph" in elemento and _tiene_imagen(elemento["paragraph"])

    for i, elemento in enumerate(contenido):
        parrafo = elemento.get("paragraph")
        if not parrafo:
            continue
        texto = _texto(parrafo)
        if parrafo.get("paragraphStyle", {}).get("namedStyleType") in ENCABEZADOS and texto:
            seccion = texto
        coincidencia = LEYENDA.match(texto)
        if not coincidencia:
            continue
        tipo, numero = coincidencia.group(1).lower(), int(coincidencia.group(2))
        # Es una leyenda solo si la tabla o la figura aparece en los 3 elementos siguientes.
        objeto = next((j for j in range(i + 1, min(i + 4, len(contenido))) if es_objeto(contenido[j], tipo)), None)
        if objeto is None:
            continue
        numeros[tipo].append(numero)
        nombre = f"{coincidencia.group(1).capitalize()} {numero}"

        # Título: la leyenda y, si solo dice "Figura N", también la línea del título.
        parrafos_titulo = [parrafo]
        if texto.strip() == coincidencia.group(0).strip() and i + 1 < objeto:
            siguiente = contenido[i + 1].get("paragraph")
            if siguiente and _texto(siguiente):
                parrafos_titulo.append(siguiente)
        problemas = []
        for p in parrafos_titulo:
            if estilos.parrafo(p).get("alignment") != "CENTER":
                problemas.append("el título no está centrado")
            runs = [e["textRun"] for e in p.get("elements", []) if e.get("textRun", {}).get("content", "").strip()]
            if not all(estilos.texto(p, r).get("bold") for r in runs):
                problemas.append("el título no está completo en negrita")
        if tipo == "figura" and estilos.parrafo(contenido[objeto]["paragraph"]).get("alignment") != "CENTER":
            problemas.append("la figura no está centrada")
        if problemas:
            incumplimientos.append(Incumplimiento("FOR-11", seccion, _recorte(texto),
                                                  f"{nombre}: " + ", ".join(dict.fromkeys(problemas)) + "."))

        # Fuente: el primer párrafo con texto después de la tabla o figura.
        fuente = next((contenido[j]["paragraph"] for j in range(objeto + 1, len(contenido))
                       if "paragraph" in contenido[j] and _texto(contenido[j]["paragraph"])), None)
        if fuente is None or not _texto(fuente).lower().startswith("fuente"):
            incumplimientos.append(Incumplimiento("FOR-12", seccion, _recorte(texto),
                                                  f"{nombre}: no tiene la fuente debajo."))
        elif estilos.parrafo(fuente).get("alignment") != "CENTER":
            incumplimientos.append(Incumplimiento("FOR-12", seccion, _recorte(_texto(fuente)),
                                                  f"{nombre}: la fuente no está centrada."))

    for tipo, lista in numeros.items():
        for esperado, actual in enumerate(lista, start=1):
            if actual != esperado:
                incumplimientos.append(Incumplimiento(
                    "FOR-11", SECCION_DOCUMENTO, "",
                    f"Numeración de {tipo}s no correlativa: se esperaba {tipo.capitalize()} {esperado} "
                    f"y aparece {tipo.capitalize()} {actual}."))
                break
    return incumplimientos


# ---------------------------------------------------------------- todas las reglas

ORDEN_SEVERIDAD = {"MAYOR": 0, "MENOR": 1}


def verificar_formato(documento_json):
    """Aplica las 13 reglas y devuelve los incumplimientos, primero los mayores."""
    estilos = Estilos(documento_json)
    incumplimientos = (regla_hoja(documento_json) + regla_margenes(documento_json)
                       + regla_numero_de_pagina(documento_json)
                       + reglas_del_contenido(documento_json, estilos)
                       + reglas_de_tablas_y_figuras(documento_json, estilos))
    numero_regla = lambda i: int(i.regla.split("-")[1])
    return sorted(incumplimientos, key=lambda i: (ORDEN_SEVERIDAD[i.severidad], numero_regla(i)))