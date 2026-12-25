#!/usr/bin/env python3
"""Genera assets/hero.svg — la tarjeta fastfetch del perfil de GitHub.

El SVG resultante es auto-contenido: sin scripts, sin hojas de estilo externas
y sin fuentes remotas, que es lo único que el proxy de imágenes de GitHub deja
pasar. El logotipo, las cajas y los puntos van en figuras y no en arte ASCII
para que no dependan de que la fuente del visitante tenga esos caracteres.

La composición copia la de fastfetch en la máquina donde se captura (cajas con
el título montado en el borde y una fila de puntos de color), pero en una sola
columna angosta: un perfil se mira casi siempre desde un teléfono, y a 900 de
ancho la letra quedaba en 6 px.

Los campos del sistema no se escriben a mano: salen de assets/sistema.json, una
captura de `fastfetch` recortada con lista blanca. La lista va por campo y no
por módulo porque un mismo módulo mezcla lo publicable con lo que no (la ruta
del ejecutable junto al nombre del editor, la fecha de compilación junto a la
versión del kernel). Lo que fastfetch entrega en crudo nunca se guarda.

    python3 assets/generar-hero.py --capturar   # refresca sistema.json (pide fastfetch)
    python3 assets/generar-hero.py              # escribe hero.svg
    python3 assets/generar-hero.py --probar
"""

import getpass
import json
import re
import socket
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any
from xml.etree import ElementTree
from xml.sax.saxutils import escape

AQUI = Path(__file__).parent
CAPTURA = AQUI / "sistema.json"

FONDO = "#0b0e14"
BORDE = "#1c222c"
TENUE = "#5c6773"
TEXTO = "#c8d1dc"
ACENTO = "#4d9fd6"
VERDE = "#7ec699"
# La fila de puntos de fastfetch: los colores de la terminal, solo de adorno.
PUNTOS = ["#e06c75", "#d19a66", "#e5c07b", VERDE, "#56b6c2", ACENTO, "#c678dd", TEXTO]

MONO = "ui-monospace, SFMono-Regular, 'SF Mono', Menlo, Consolas, 'Liberation Mono', monospace"

# Mapa de bits 5x7 por letra. Una fila por cadena, '1' = píxel encendido.
LETRAS = {
    "J": ["00111", "00010", "00010", "00010", "00010", "10010", "01100"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "G": ["01110", "10001", "10000", "10111", "10001", "10001", "01111"],
}

PIXEL = 9  # paso de la rejilla
LADO = 8  # lado del rectángulo pintado (deja 1px de aire)

Campos = dict[str, Any]
Filas = list[tuple[str, str]]
Cajas = list[tuple[str, Filas]]

# Lo único que se lee de fastfetch: módulo → campos. Lo que no esté aquí no existe
# para el resto del script, así que no puede acabar en la tarjeta por descuido.
PERMITIDOS: dict[str, tuple[str, ...]] = {
    "OS": ("name", "idLike"),
    "Kernel": ("name", "release", "architecture"),
    "WM": ("prettyName", "protocolName"),
    # Del módulo Title solo el shell de sesión: el módulo Shell describe al proceso
    # que lanzó a fastfetch, que aquí es este script. Lo demás de Title (equipo,
    # usuario, carpeta personal) es justo lo que no se publica.
    "Title": ("userShell",),
    "Editor": ("name",),
    "Packages": ("all",),
    "CPU": ("cpu", "cores"),
    "Memory": ("total",),
}


def gruesa(version: str) -> str:
    """6.1.7-2-x → 6.1: el parche y la compilación dicen cuándo se actualizó."""
    partes = re.match(r"(\d+)\.(\d+)", version)
    return f"{partes[1]}.{partes[2]}" if partes else ""


# Etiqueta de la tarjeta → (módulo, cómo se escribe). Valores gruesos a propósito:
# sin parches, sin uso de memoria y con los paquetes redondeados a la centena.
LINEAS: dict[str, tuple[str, Callable[[Campos], str]]] = {
    "os": ("OS", lambda r: f"{r['name']} · {str(r['idLike']).capitalize()} Linux"),
    "kernel": (
        "Kernel",
        lambda r: f"{r['name']} {gruesa(r['release'])} · {r['architecture']}",
    ),
    "wm": ("WM", lambda r: f"{r['prettyName']} · {r['protocolName']}"),
    "shell": ("Title", lambda r: Path(r["userShell"]).name),
    "editor": ("Editor", lambda r: str(r["name"])),
    "pkgs": ("Packages", lambda r: f"~{round(r['all'], -2)} paquetes"),
    "cpu": ("CPU", lambda r: f"{r['cpu']} · {r['cores']['logical']} hilos"),
    "mem": ("Memory", lambda r: f"{round(r['total'] / 2**30)} GiB"),
}
HARDWARE = ("cpu", "mem")

# Lo que no sabe fastfetch: con qué se trabaja. Sin versiones, que caducan solas.
STACK: Filas = [
    ("back", "Laravel · PHP · Pest"),
    ("front", "React · Inertia · TypeScript"),
    ("data", "PostgreSQL · Valkey"),
    ("also", "Rust · Python · React Native"),
]


def recortar(crudo: list[Campos]) -> dict[str, Campos]:
    """Deja de la salida de fastfetch solo los módulos y campos de PERMITIDOS."""
    limpio: dict[str, Campos] = {}
    for modulo in crudo:
        tipo, resultado = modulo.get("type"), modulo.get("result")
        if tipo in PERMITIDOS and isinstance(resultado, dict):
            limpio[tipo] = {c: resultado[c] for c in PERMITIDOS[tipo] if c in resultado}
    return limpio


def resumir(limpio: dict[str, Campos]) -> dict[str, str]:
    """Convierte los campos permitidos en las líneas de la tarjeta."""
    return {
        etiqueta: escribir(limpio[modulo])
        for etiqueta, (modulo, escribir) in LINEAS.items()
        if modulo in limpio
    }


# Lo que una tarjeta pública no lleva, descrito por su forma y nunca por su valor:
# este archivo también es público, y una lista de «mis datos» los publicaría.
FORMAS_PRIVADAS: dict[str, str] = {
    "correo": r"[\w.+-]+@[\w-]+\.[a-z]{2,}",
    "carpeta personal": r"(?:/home/|/Users/|[A-Z]:\\Users\\)[\w.-]+",
    "dominio": r"\b[a-z0-9-]+\.(?:dev|com|net|org|io|co|me|app)\b",
    "dirección IP": r"\b(?:\d{1,3}\.){3}\d{1,3}\b",
}
ESPACIO_SVG = 'xmlns="http://www.w3.org/2000/svg"'


def fugas(texto: str) -> list[str]:
    """Lo que en el texto tiene forma de dato personal, como «forma: hallazgo»."""
    limpio = texto.replace(ESPACIO_SVG, "")
    return [
        f"{forma}: {hallazgo}"
        for forma, patron in FORMAS_PRIVADAS.items()
        for hallazgo in re.findall(patron, limpio, flags=re.IGNORECASE)
    ]


def delatan(lineas: dict[str, str]) -> list[str]:
    """Etiquetas cuyo valor nombra a este equipo, a su usuario o su carpeta personal.

    Las señas se leen del sistema al correr, así que no quedan escritas en ningún lado.
    """
    senas = [socket.gethostname(), getpass.getuser(), str(Path.home())]
    return [
        etiqueta
        for etiqueta, valor in lineas.items()
        if any(sena and sena.lower() in valor.lower() for sena in senas)
    ]


def capturar() -> dict[str, str]:
    """Corre fastfetch y devuelve las líneas publicables; el JSON crudo no se guarda."""
    salida = subprocess.run(
        ["fastfetch", "--structure", ":".join(PERMITIDOS), "--format", "json"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    lineas = resumir(recortar(json.loads(salida)))
    if problemas := [*delatan(lineas), *fugas(json.dumps(lineas, ensure_ascii=False))]:
        raise SystemExit(f"no se guarda la captura, delata al equipo: {problemas}")
    return lineas


def leer_cajas() -> Cajas:
    """Las cajas de la tarjeta, en el orden de fastfetch; al final, el stack."""
    sistema: dict[str, str] = json.loads(CAPTURA.read_text(encoding="utf-8"))
    return [
        ("hardware", [(e, v) for e, v in sistema.items() if e in HARDWARE]),
        ("software", [(e, v) for e, v in sistema.items() if e not in HARDWARE]),
        ("stack", STACK),
    ]


# Geometría, en unidades del viewBox. Un solo cuerpo de letra, como en una terminal.
ANCHO = 460
MARGEN = 16  # del borde de la tarjeta a las cajas
RELLENO = 14  # del borde de una caja a su texto
LETRA = 15
# Avance de un carácter. Las fuentes de MONO avanzan 0,60 em; se mide con 0,62
# para que lo que cabe aquí quepa también en la más ancha.
AVANCE = 0.62 * LETRA
PASO = 22  # de una línea a la siguiente
ETIQUETA_X = MARGEN + RELLENO
PUNTOS_X1, PUNTOS_X2 = 94, 114  # tramo de la línea punteada
VALOR_X = 124
LOGO_X, LOGO_Y = 24, 84
COL_X = 250  # columna a la derecha del logotipo
CAJAS_Y = 176
MOVIL = 340  # ancho útil de un README en un teléfono
LETRA_MINIMA = 10  # px reales por debajo de los cuales ya no se lee

# La cabecera es el usuario público del perfil, no el de la máquina ni su nombre de red.
CABECERA = "jemgdevp@github"
LEMA = "construyo y aprendo"


def logo(texto: str = "JEMG") -> str:
    """Los rectángulos del logotipo, un píxel encendido cada uno."""
    partes = []
    for n, letra in enumerate(texto):
        x = LOGO_X + n * 6 * PIXEL  # cinco columnas de letra y una de aire
        for fila, bits in enumerate(LETRAS[letra]):
            for col, bit in enumerate(bits):
                if bit != "1":
                    continue
                # El retardo crece en diagonal para que el logo entre con un barrido.
                retardo = 0.02 * (col + fila) + 0.10 * n
                partes.append(
                    f'<rect class="px" x="{x + col * PIXEL}" y="{LOGO_Y + fila * PIXEL}"'
                    f' width="{LADO}" height="{LADO}" rx="1"'
                    f' style="animation-delay:{retardo:.2f}s"/>'
                )
    return "\n    ".join(partes)


def puntos() -> str:
    """La fila de colores de la terminal, bajo la cabecera."""
    return "".join(
        f'<circle cx="{COL_X + 6 + i * 22}" cy="142" r="6" fill="{color}"/>'
        for i, color in enumerate(PUNTOS)
    )


def caja(titulo: str, filas: Filas, y: int, retardo: float) -> tuple[str, int]:
    """Una caja con el título montado en el borde; devuelve (svg, alto)."""
    alto = PASO * len(filas) + 24
    partes = [
        (
            f'<rect class="caja" x="{MARGEN}" y="{y}" width="{ANCHO - 2 * MARGEN}"'
            f' height="{alto}" rx="8"/>'
        ),
        # Un parche del color del fondo corta el borde donde va el título.
        (
            f'<rect class="tapa" x="{ETIQUETA_X - 6}" y="{y - 8}"'
            f' width="{round(len(titulo) * AVANCE) + 12}" height="16"/>'
        ),
        f'<text class="ti" x="{ETIQUETA_X}" y="{y + 5}">{escape(titulo)}</text>',
    ]
    for i, (etiqueta, valor) in enumerate(filas):
        linea_y = y + 30 + i * PASO
        partes.append(
            f'<g class="linea" style="animation-delay:{retardo + i * 0.06:.2f}s">'
            f'<text class="et" x="{ETIQUETA_X}" y="{linea_y}">{escape(etiqueta)}</text>'
            f'<line class="pt" x1="{PUNTOS_X1}" y1="{linea_y - 5}"'
            f' x2="{PUNTOS_X2}" y2="{linea_y - 5}"/>'
            f'<text class="vl" x="{VALOR_X}" y="{linea_y}">{escape(valor)}</text></g>'
        )
    return "\n    ".join(partes), alto


def construir(cajas: Cajas | None = None) -> str:
    cajas = leer_cajas() if cajas is None else cajas
    y, retardo, cuerpos = CAJAS_Y, 0.5, []
    for titulo, filas in cajas:
        cuerpo, alto = caja(titulo, filas, y, retardo)
        cuerpos.append(cuerpo)
        y += alto + 18
        retardo += 0.06 * len(filas)
    prompt_y = y + 10
    alto_total = prompt_y + 22
    resumen = "; ".join(
        f"{titulo}: " + ", ".join(f"{etiqueta} {valor}" for etiqueta, valor in filas)
        for titulo, filas in cajas
    )
    cuerpo = "\n    ".join(cuerpos)
    botones = "".join(
        f'<circle class="bt" cx="{24 + i * 16}" cy="21" r="5"/>' for i in range(3)
    )
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {ANCHO} {alto_total}"
     width="{ANCHO}" height="{alto_total}" role="img"
     aria-labelledby="titulo descripcion">
  <title id="titulo">{CABECERA}</title>
  <desc id="descripcion">Tarjeta de terminal con la salida de fastfetch y el stack de
    trabajo. {escape(resumen)}.</desc>
  <style>
    text {{ font-family: {MONO}; font-size: {LETRA}px; }}
    /* Sin `opacity: 0` de base a propósito: un renderizador que ignore las
       animaciones CSS debe ver la tarjeta completa, no una vacía. */
    .px {{ fill: {TEXTO}; animation: aparecer .28s ease-out both; }}
    .linea {{ animation: aparecer .3s ease-out both; }}
    .et {{ fill: {ACENTO}; }}
    .vl {{ fill: {TEXTO}; }}
    .ti {{ fill: {TENUE}; }}
    .pt {{ stroke: {TENUE}; stroke-width: 2; stroke-linecap: round; stroke-dasharray: 0 6; }}
    .prompt {{ fill: {VERDE}; }}
    .host {{ fill: {ACENTO}; font-weight: 600; }}
    .caja {{ fill: none; stroke: {BORDE}; }}
    .tapa {{ fill: {FONDO}; }}
    .bt {{ fill: {BORDE}; }}
    .regla {{ stroke: {BORDE}; stroke-width: 1; }}
    .cursor {{ fill: {VERDE}; animation: latir 1.06s steps(1) infinite; }}
    @keyframes aparecer {{ from {{ opacity: 0; }} to {{ opacity: 1; }} }}
    @keyframes latir {{ 0%, 50% {{ opacity: 1; }} 50.01%, 100% {{ opacity: 0; }} }}
    @media (prefers-reduced-motion: reduce) {{
      .px, .linea {{ opacity: 1; animation: none; }}
      .cursor {{ animation: none; }}
    }}
  </style>

  <rect x="1" y="1" width="{ANCHO - 2}" height="{alto_total - 2}" rx="12"
        fill="{FONDO}" stroke="{BORDE}"/>
  {botones}
  <line class="regla" x1="1" y1="40" x2="{ANCHO - 1}" y2="40"/>

  <text class="prompt" x="{LOGO_X}" y="66">~ $ <tspan class="vl">fastfetch</tspan></text>

  <g>
    {logo()}
  </g>

  <text class="host" x="{COL_X}" y="98">{CABECERA}</text>
  <line class="regla" x1="{COL_X}" y1="108" x2="{ANCHO - LOGO_X}" y2="108"/>
  <text class="vl" x="{COL_X}" y="128">{LEMA}</text>
  {puntos()}

  <g>
    {cuerpo}
  </g>

  <text class="prompt" x="{LOGO_X}" y="{prompt_y}">~ $</text>
  <rect class="cursor" x="{LOGO_X + round(4 * AVANCE)}" y="{prompt_y - 12}" width="9" height="15"/>
</svg>
"""


def letra_en_movil(letra: float, ancho: int) -> float:
    """Alto real de la letra cuando la tarjeta se encoge al ancho de un teléfono."""
    return letra * MOVIL / ancho


def desbordes(cajas: Cajas) -> list[str]:
    """Textos que no caben en su sitio, medidos con el avance más ancho."""
    filas = [fila for _, grupo in cajas for fila in grupo]
    tope = ANCHO - MARGEN - RELLENO
    return [
        *(
            f"etiqueta {e}"
            for e, _ in filas
            if ETIQUETA_X + len(e) * AVANCE > PUNTOS_X1 - 4
        ),
        *(f"valor de {e}" for e, v in filas if VALOR_X + len(v) * AVANCE > tope),
        *(t for t in (CABECERA, LEMA) if COL_X + len(t) * AVANCE > ANCHO - LOGO_X),
    ]


def exigir_vacia(hallazgos: list[str], que: str) -> None:
    """Afirma sobre la lista y no sobre el conteo: el fallo dice cuáles."""
    assert not hallazgos, f"{que}: {hallazgos}"


def probar_lista_blanca() -> None:
    """De una salida inventada de fastfetch solo pasan los campos permitidos."""
    cebos = ["equipo-falso", "alguien", "2024"]
    titulo = {
        "hostName": "equipo-falso",
        "homeDir": "/home/alguien/",
        "userShell": "/usr/bin/fish",
    }
    kernel = {
        "name": "Linux",
        "release": "6.1.7-2-x",
        "architecture": "x86_64",
        "version": "#1 SMP Mon, 01 Jan 2024",
    }
    crudo: list[Campos] = [
        {"type": "Title", "result": titulo},
        {"type": "Disk", "result": {"mountFrom": "/dev/equipo-falso"}},
        {"type": "Editor", "result": {"name": "vim", "path": "/home/alguien/bin/vim"}},
        {"type": "Kernel", "result": kernel},
    ]
    # Control: los cebos están en la entrada; si no, el filtro no demostraría nada.
    exigir_vacia(
        [c for c in cebos if c not in json.dumps(crudo)], "la entrada perdió un cebo"
    )
    limpio = recortar(crudo)
    exigir_vacia(
        [c for c in cebos if c in json.dumps(limpio)], "pasó un campo fuera de la lista"
    )
    esperado = {"kernel": "Linux 6.1 · x86_64", "shell": "fish", "editor": "vim"}
    assert resumir(limpio) == esperado, resumir(limpio)
    sistema = json.loads(CAPTURA.read_text(encoding="utf-8"))
    assert sistema, "la captura está vacía"
    exigir_vacia([e for e in sistema if e not in LINEAS], "etiquetas que nadie escribe")
    # Ya pasó: fastfetch toma por shell al proceso que lo lanza, o sea, a este script.
    propio = Path(__file__).stem
    exigir_vacia(
        [e for e, v in sistema.items() if propio in v],
        "la captura se describe a sí misma",
    )


def probar_privacidad(svg: str) -> None:
    """Ni la tarjeta ni la captura llevan nada con forma de dato personal."""
    # Control negativo: cada forma tiene que saltar con un ejemplo inventado.
    cebos = {
        "correo": "escríbele a alguien@ejemplo.com",
        "carpeta personal": "vive en /home/alguien/proyectos",
        "dominio": "más en ejemplo.dev",
        "dirección IP": "el servidor es 10.0.0.7",
    }
    exigir_vacia(
        [forma for forma, cebo in cebos.items() if not fugas(cebo)],
        "formas que no detectan su cebo",
    )
    exigir_vacia(sorted(set(FORMAS_PRIVADAS) - set(cebos)), "formas sin cebo")
    exigir_vacia(fugas(svg), "la tarjeta delata")
    sistema: dict[str, str] = json.loads(CAPTURA.read_text(encoding="utf-8"))
    exigir_vacia(fugas(json.dumps(sistema, ensure_ascii=False)), "la captura delata")
    # El mismo par para las señas del equipo: una línea que lo nombra DEBE saltar.
    assert delatan({"cebo": f"corre en {socket.gethostname()}"}) == ["cebo"]
    exigir_vacia(delatan(sistema), "la captura nombra a este equipo")


def probar_composicion(svg: str, cajas: Cajas) -> None:
    """La tarjeta es XML válido, se lee en un teléfono y nada se sale de su caja."""
    ElementTree.fromstring(svg)
    # Un valor con signos de marcado se escapa; sin escapar, el SVG no abriría.
    raro = construir([("x", [("a", "<b> & c")])])
    assert "&lt;b&gt; &amp; c" in raro, "el valor llegó sin escapar"
    ElementTree.fromstring(raro)
    # Control negativo: la geometría anterior (16 px a 900 de ancho) no se leía.
    assert letra_en_movil(16, 900) < LETRA_MINIMA, "el control dejó de fallar"
    assert letra_en_movil(LETRA, ANCHO) >= LETRA_MINIMA, (
        "la letra no se lee en un teléfono"
    )
    larga: Cajas = [("x", [("etiquetalarga", "v" * 60)])]
    assert desbordes(larga) == ["etiqueta etiquetalarga", "valor de etiquetalarga"]
    exigir_vacia(desbordes(cajas), "textos que se salen de su sitio")


def probar() -> None:
    """Comprobaciones mínimas: lo que rompería el SVG en GitHub."""
    probar_lista_blanca()
    cajas = leer_cajas()
    svg = construir(cajas)
    probar_privacidad(svg)
    probar_composicion(svg, cajas)
    assert "<script" not in svg, "GitHub descarta los SVG con script"
    assert "@import" not in svg and "https://" not in svg, (
        "sin recursos remotos: el proxy de GitHub no los sigue"
    )
    encendidos = sum(fila.count("1") for letra in "JEMG" for fila in LETRAS[letra])
    assert svg.count('class="px"') == encendidos, "un rect por píxel encendido"
    filas = [fila for _, grupo in cajas for fila in grupo]
    assert filas, "la tarjeta no tiene campos"
    exigir_vacia(
        [e for e, _ in filas if f">{e}</text>" not in svg],
        "etiquetas que no llegaron al SVG",
    )
    assert "prefers-reduced-motion" in svg, "la animación debe poder apagarse"
    # El contenido no puede depender de que la animación corra: un renderizador
    # que ignore las animaciones CSS dejaría la tarjeta en blanco.
    for regla in (".px", ".linea"):
        cuerpo = svg.split(regla + " {")[1].split("}")[0]
        assert "opacity: 0" not in cuerpo, f"{regla} se esconde sin animación"
    # Control negativo: una letra sin definir tiene que reventar, no pasar en silencio.
    try:
        LETRAS["Z"]
    except KeyError:
        pass
    else:
        raise AssertionError("LETRAS['Z'] no debería existir")
    print(
        f"ok — {len(svg)} bytes, {encendidos} píxeles, {len(filas)} campos,"
        f" letra de {letra_en_movil(LETRA, ANCHO):.1f} px en un teléfono"
    )


if __name__ == "__main__":
    if "--probar" in sys.argv:
        probar()
    elif "--capturar" in sys.argv:
        CAPTURA.write_text(
            json.dumps(capturar(), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"escrito {CAPTURA} — vuelve a generar la tarjeta")
    else:
        destino = AQUI / "hero.svg"
        destino.write_text(construir(), encoding="utf-8")
        print(f"escrito {destino} ({destino.stat().st_size} bytes)")
