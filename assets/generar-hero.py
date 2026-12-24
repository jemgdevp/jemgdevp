#!/usr/bin/env python3
"""Genera assets/hero.svg — la tarjeta fastfetch del perfil de GitHub.

El SVG resultante es auto-contenido: sin scripts, sin hojas de estilo externas
y sin fuentes remotas, que es lo único que el proxy de imágenes de GitHub deja
pasar. El logotipo va en rectángulos y no en arte ASCII para que no dependa de
que la fuente del visitante tenga los caracteres de bloque.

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

AQUI = Path(__file__).parent
CAPTURA = AQUI / "sistema.json"

ANCHO = 900
PANEL_ALTO = 424

FONDO = "#0b0e14"
BORDE = "#1c222c"
TENUE = "#5c6773"
TEXTO = "#c8d1dc"
ACENTO = "#4d9fd6"
VERDE = "#7ec699"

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

# Lo que no sabe fastfetch: con qué se trabaja. Sin versiones, que caducan solas.
STACK = [
    ("back", "Laravel · PHP · Pest"),
    ("front", "React · Vue · Inertia · TypeScript"),
    ("mobile", "React Native"),
    ("data", "PostgreSQL · Valkey"),
    ("also", "Rust · Python · Docker"),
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
    """Corre fastfetch y devuelve las líneas publicables; el JSON crudo no sale de la memoria."""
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


def leer_campos() -> list[tuple[str, str]]:
    """Las filas del panel: el sistema, de la captura versionada; después, el stack."""
    sistema: dict[str, str] = json.loads(CAPTURA.read_text(encoding="utf-8"))
    return [*sistema.items(), *STACK]


LOGO_X = 48
COL_X = 300  # columna derecha: etiquetas
PUNTOS_X1, PUNTOS_X2 = 366, 392  # tramo de la línea punteada
VALOR_X = 404
HOST_Y = 120
# La cabecera es el usuario público del perfil, no el de la máquina ni su nombre de red.
CABECERA = "jemgdevp@github"
CAMPO_Y0, CAMPO_PASO = 176, 28


def logo(logo_y: int, texto: str = "JEMG") -> tuple[str, int]:
    """Devuelve (rects, ancho) del logotipo en píxeles."""
    partes, x = [], LOGO_X
    # El retardo crece en diagonal para que el logo entre con un barrido.
    for letra in texto:
        filas = LETRAS[letra]
        for fila, bits in enumerate(filas):
            for col, bit in enumerate(bits):
                if bit != "1":
                    continue
                retardo = 0.02 * (col + fila) + 0.10 * texto.index(letra)
                partes.append(
                    f'<rect class="px" x="{x + col * PIXEL}" y="{logo_y + fila * PIXEL}"'
                    f' width="{LADO}" height="{LADO}" rx="1"'
                    f' style="animation-delay:{retardo:.2f}s"/>'
                )
        x += 5 * PIXEL + PIXEL  # ancho de la letra + una columna de aire
    return "\n    ".join(partes), x - PIXEL - LOGO_X


def campos(filas: list[tuple[str, str]]) -> str:
    partes = []
    for i, (etiqueta, valor) in enumerate(filas):
        y = CAMPO_Y0 + i * CAMPO_PASO
        retardo = 0.55 + i * 0.07
        partes.append(
            f'<g class="linea" style="animation-delay:{retardo:.2f}s">'
            f'<text class="et" x="{COL_X}" y="{y}">{etiqueta}</text>'
            f'<line class="pt" x1="{PUNTOS_X1}" y1="{y - 5}" x2="{PUNTOS_X2}" y2="{y - 5}"/>'
            f'<text class="vl" x="{VALOR_X}" y="{y}">{valor}</text>'
            f"</g>"
        )
    return "\n    ".join(partes)


def construir() -> str:
    filas = leer_campos()
    campo_yn = CAMPO_Y0 + (len(filas) - 1) * CAMPO_PASO
    # El logotipo se centra contra la columna derecha en vez de fijarse a ojo, para
    # que añadir o quitar un campo no descuadre la composición.
    rects, _ = logo(round((HOST_Y + campo_yn) / 2 - (7 * PIXEL) / 2))
    prompt_y = campo_yn + 52
    alto = prompt_y + 30
    resumen = ", ".join(f"{etiqueta}: {valor}" for etiqueta, valor in filas)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {ANCHO} {alto}"
     width="{ANCHO}" height="{alto}" role="img"
     aria-labelledby="titulo descripcion">
  <title id="titulo">{CABECERA}</title>
  <desc id="descripcion">Tarjeta de terminal con el sistema y el stack de trabajo:
    {resumen}.</desc>
  <style>
    text {{ font-family: {MONO}; }}
    /* Sin `opacity: 0` de base a propósito: un renderizador que ignore las
       animaciones CSS debe ver la tarjeta completa, no una vacía. */
    .px {{ fill: {TEXTO}; animation: aparecer .28s ease-out both; }}
    .linea {{ animation: aparecer .3s ease-out both; }}
    .et {{ fill: {ACENTO}; font-size: 16px; }}
    .vl {{ fill: {TEXTO}; font-size: 16px; }}
    .pt {{ stroke: {TENUE}; stroke-width: 2; stroke-linecap: round; stroke-dasharray: 0 6; }}
    .prompt {{ fill: {VERDE}; font-size: 15px; }}
    .cmd {{ fill: {TENUE}; font-size: 15px; }}
    .host {{ fill: {ACENTO}; font-size: 17px; font-weight: 600; }}
    .regla {{ stroke: {BORDE}; stroke-width: 1; }}
    .cursor {{ fill: {VERDE}; animation: latir 1.06s steps(1) infinite; }}
    @keyframes aparecer {{ from {{ opacity: 0; }} to {{ opacity: 1; }} }}
    @keyframes latir {{ 0%, 50% {{ opacity: 1; }} 50.01%, 100% {{ opacity: 0; }} }}
    @media (prefers-reduced-motion: reduce) {{
      .px, .linea {{ opacity: 1; animation: none; }}
      .cursor {{ animation: none; }}
    }}
  </style>

  <rect x="1" y="1" width="{ANCHO - 2}" height="{alto - 2}" rx="12"
        fill="{FONDO}" stroke="{BORDE}"/>

  <text class="prompt" x="{LOGO_X}" y="58">~$ <tspan class="cmd">fastfetch</tspan></text>

  <g>
    {rects}
  </g>

  <text class="host" x="{COL_X}" y="{HOST_Y}">{CABECERA}</text>
  <line class="regla" x1="{COL_X}" y1="136" x2="{ANCHO - 48}" y2="136"/>

  <g>
    {campos(filas)}
  </g>

  <text class="prompt" x="{LOGO_X}" y="{prompt_y}">~$ <tspan class="cursor">█</tspan></text>
</svg>
"""


def exigir_vacia(hallazgos: list[str], que: str) -> None:
    """Afirma sobre la lista y no sobre el conteo: el fallo dice cuáles."""
    assert not hallazgos, f"{que}: {hallazgos}"


def probar_lista_blanca() -> None:
    """De una salida inventada de fastfetch solo pasan los campos permitidos."""
    cebos = ["equipo-falso", "alguien", "2024"]
    crudo: list[Campos] = [
        {
            "type": "Title",
            "result": {
                "hostName": "equipo-falso",
                "homeDir": "/home/alguien/",
                "userShell": "/usr/bin/fish",
            },
        },
        {"type": "Disk", "result": {"mountFrom": "/dev/equipo-falso"}},
        {"type": "Editor", "result": {"name": "vim", "path": "/home/alguien/bin/vim"}},
        {
            "type": "Kernel",
            "result": {
                "name": "Linux",
                "release": "6.1.7-2-x",
                "architecture": "x86_64",
                "version": "#1 SMP Mon, 01 Jan 2024",
            },
        },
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


def probar() -> None:
    """Comprobaciones mínimas: lo que rompería el SVG en GitHub."""
    probar_lista_blanca()
    svg = construir()
    probar_privacidad(svg)
    assert "<script" not in svg, "GitHub descarta los SVG con script"
    assert "@import" not in svg and "https://" not in svg.replace(
        'xmlns="http://www.w3.org/2000/svg"', ""
    ), "sin recursos remotos: el proxy de GitHub no los sigue"
    assert (
        svg.count("<rect")
        == sum(fila.count("1") for letra in "JEMG" for fila in LETRAS[letra]) + 1
    ), "un rect por píxel encendido, más el panel"
    filas = leer_campos()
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
        f"ok — {len(svg)} bytes, {svg.count('<rect') - 1} píxeles, {len(filas)} campos"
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
        destino = Path(__file__).parent / "hero.svg"
        destino.write_text(construir(), encoding="utf-8")
        print(f"escrito {destino} ({destino.stat().st_size} bytes)")
