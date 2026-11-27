"""Buscador de /docs/: busca en el texto de las guías, sección por sección.

El índice se arma una vez por proceso renderizando cada guía y leyendo su
`<main>`: cada `<section id>` es un resultado (con el título de su `<h2>`) y cada
pregunta frecuente con id (`<details class="faq" id>`) es otro. Sin base de datos:
las guías son templates y no cambian sin un deploy.
"""

import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from html.parser import HTMLParser

from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.html import escape
from django.utils.safestring import SafeString, mark_safe

from .guias import GUIAS, Guia

# Etiquetas que no cortan palabras; las demas separan con un espacio. La negrita
# si separa: en los pasos es el titulo del paso, pegado al texto que sigue.
EN_LINEA = {"a", "abbr", "code", "em", "i", "kbd", "mark", "small", "span", "sub", "sup"}
PALABRAS_VACIAS = {
    "a", "al", "como", "con", "de", "del", "el", "en", "es", "hay", "la", "las", "lo", "los", "me", "mi",
    "no", "o", "para", "por", "que", "se", "si", "su", "un", "una", "y", "ya",
}
LARGO_DEL_FRAGMENTO = 220
MAXIMO_DE_RESULTADOS = 30


@dataclass(frozen=True)
class Entrada:
    guia: Guia
    ancla: str
    titulo: str
    texto: str
    es_pregunta: bool

    @property
    def url(self) -> str:
        base = reverse("ayuda:guia", args=[self.guia.slug])
        return f"{base}#{self.ancla}" if self.ancla else base


@dataclass(frozen=True)
class Resultado:
    entrada: Entrada
    fragmento: SafeString


class _Lector(HTMLParser):
    """Junta el texto del `<main>` de una guía en entradas."""

    def __init__(self, guia: Guia):
        super().__init__(convert_charrefs=True)
        self.guia = guia
        self.entradas: list[Entrada] = []
        self._en_main = False
        self._ignorar = 0  # dentro de <script>, <style> o del numero de un <h2>
        self._abiertas: list[dict] = []  # entrada de seccion y, adentro, la de una pregunta
        self._titulo = None  # adonde va el texto de un <h2> o un <summary>
        self._inicio = self._nueva("", guia.titulo, False)

    @staticmethod
    def _nueva(ancla, titulo, es_pregunta):
        return {"ancla": ancla, "titulo": titulo, "texto": [], "es_pregunta": es_pregunta, "titulo_partes": []}

    def _actual(self):
        return self._abiertas[-1] if self._abiertas else self._inicio

    def _cerrar(self, entrada):
        titulo = _limpio("".join(entrada["titulo_partes"])) or entrada["titulo"]
        texto = _limpio("".join(entrada["texto"]))
        # Una seccion entra aunque solo tenga preguntas: se la encuentra por el titulo.
        if texto or entrada["ancla"]:
            self.entradas.append(Entrada(self.guia, entrada["ancla"], titulo, texto, entrada["es_pregunta"]))

    def handle_starttag(self, tag, attrs):
        atributos = dict(attrs)
        clases = (atributos.get("class") or "").split()
        if tag == "main":
            self._en_main = True
            return
        if not self._en_main:
            return
        if tag in ("script", "style") or (tag == "span" and "n" in clases and self._titulo is not None):
            self._ignorar += 1
            return
        if tag == "section" and atributos.get("id"):
            self._abiertas = [self._nueva(atributos["id"], self.guia.titulo, False)]
        elif tag == "details" and "faq" in clases and atributos.get("id"):
            self._abiertas.append(self._nueva(atributos["id"], "", True))
        elif tag == "h2" and len(self._abiertas) == 1:
            self._titulo = self._abiertas[0]
        elif tag == "summary" and self._actual()["es_pregunta"]:
            self._titulo = self._actual()
        if tag not in EN_LINEA:
            self._actual()["texto"].append(" ")

    def handle_endtag(self, tag):
        if tag == "main":
            self._en_main = False
            for entrada in reversed(self._abiertas):
                self._cerrar(entrada)
            self._abiertas = []
            self._cerrar(self._inicio)
            return
        if not self._en_main:
            return
        if self._ignorar and tag in ("script", "style", "span"):
            self._ignorar -= 1
            return
        if tag in ("h2", "summary"):
            self._titulo = None
        if tag == "details" and self._abiertas and self._abiertas[-1]["es_pregunta"]:
            self._cerrar(self._abiertas.pop())
        elif tag == "section" and self._abiertas:
            self._cerrar(self._abiertas.pop())
        if tag not in EN_LINEA and self._abiertas:
            self._actual()["texto"].append(" ")

    def handle_data(self, data):
        if not self._en_main or self._ignorar:
            return
        if self._titulo is not None:
            self._titulo["titulo_partes"].append(data)
        else:
            self._actual()["texto"].append(data)


def _limpio(texto: str) -> str:
    texto = re.sub(r"\s+", " ", texto).strip()
    # El espacio que dejo una negrita antes de una coma o un punto.
    return re.sub(r" ([,.;:)»])", r"\1", texto)


def _base(caracter: str) -> str:
    """Un caracter sin acento y en minuscula, siempre de largo 1: asi el texto
    normalizado tiene las mismas posiciones que el original."""
    simple = unicodedata.normalize("NFKD", caracter)[:1] or caracter
    return simple.lower()[:1] or simple


def normalizar(texto: str) -> str:
    return "".join(_base(c) for c in texto)


def _raiz(termino: str) -> str:
    # Plural simple: "horarios" busca "horario" y "locales" busca "local".
    if len(termino) > 4 and termino.endswith("es"):
        return termino[:-2]
    if len(termino) > 3 and termino.endswith("s"):
        return termino[:-1]
    return termino


def terminos(consulta: str) -> list[str]:
    todos = [t for t in re.split(r"[^0-9a-z]+", normalizar(consulta)) if t]
    utiles = [t for t in todos if t not in PALABRAS_VACIAS] or todos
    vistos = []
    for termino in (_raiz(t) for t in utiles):
        if termino not in vistos:
            vistos.append(termino)
    return vistos


def _patron(termino: str) -> re.Pattern:
    """La palabra entera, en singular o plural: "hora" encuentra "horas" pero no
    "horarios"."""
    return re.compile(r"(?<![0-9a-z])" + re.escape(termino) + r"(?:es|s)?(?![0-9a-z])")


@lru_cache(maxsize=1)
def indice() -> tuple[Entrada, ...]:
    entradas = []
    for guia in GUIAS:
        lector = _Lector(guia)
        lector.feed(render_to_string(guia.template, {"guia": guia}))
        lector.close()
        entradas.extend(lector.entradas)
    return tuple(entradas)


def _fragmento(texto: str, patrones: list[re.Pattern]) -> SafeString:
    normal = normalizar(texto)
    posiciones = [m.start() for m in (p.search(normal) for p in patrones) if m]
    inicio = 0
    if posiciones:
        primera = min(posiciones)
        inicio = max(0, primera - 60)
        if inicio:
            espacio = texto.find(" ", inicio)
            inicio = espacio + 1 if 0 <= espacio < primera else inicio
    fin = min(len(texto), inicio + LARGO_DEL_FRAGMENTO)
    if fin < len(texto):
        espacio = texto.rfind(" ", inicio, fin)
        fin = espacio if espacio > inicio else fin
    # Marcas sobre el pedazo, con las posiciones del texto normalizado (mismo largo).
    marcado = [False] * (fin - inicio)
    pedazo_normal = normal[inicio:fin]
    for patron in patrones:
        for m in patron.finditer(pedazo_normal):
            for i in range(m.start(), m.end()):
                marcado[i] = True
    partes, i = [], 0
    while i < len(marcado):
        j = i
        while j < len(marcado) and marcado[j] == marcado[i]:
            j += 1
        trozo = escape(texto[inicio + i : inicio + j])
        partes.append(f"<mark>{trozo}</mark>" if marcado[i] else trozo)
        i = j
    return mark_safe(("… " if inicio else "") + "".join(partes) + (" …" if fin < len(texto) else ""))


def buscar(consulta: str) -> list[Resultado]:
    buscados = terminos(consulta)
    if not buscados:
        return []
    patrones = [_patron(t) for t in buscados]
    # La frase entera ("dias sin horario") pesa mas que sus palabras sueltas.
    frase = " ".join(t for t in re.split(r"[^0-9a-z]+", normalizar(consulta)) if t)
    puntajes = []
    for orden, entrada in enumerate(indice()):
        titulo, texto = normalizar(entrada.titulo), normalizar(entrada.texto)
        if not all(p.search(titulo) or p.search(texto) for p in patrones):
            continue
        puntaje = sum(5 * bool(p.search(titulo)) + min(len(p.findall(texto)), 5) for p in patrones)
        if len(buscados) > 1 and (frase in titulo or frase in texto):
            puntaje += 10
        puntajes.append((-puntaje, orden, entrada))
    puntajes.sort(key=lambda fila: (fila[0], fila[1]))
    return [Resultado(entrada, _fragmento(entrada.texto, patrones)) for _, _, entrada in puntajes[:MAXIMO_DE_RESULTADOS]]


def preguntas() -> list[Entrada]:
    """Las preguntas frecuentes de todas las guias, en el orden de las guias."""
    return [entrada for entrada in indice() if entrada.es_pregunta]
