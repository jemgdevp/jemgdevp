#!/usr/bin/env python3
"""Pruebas de generar-hero.py: lo que rompería la tarjeta en GitHub o delataría al equipo.

Viven aparte para que el generador sea solo el generador. Las que podrían pasar
en vacío llevan su control negativo: un caso inventado que DEBE fallar junto al
real que DEBE pasar, porque una prueba que nunca se vio en rojo no demuestra nada.

    python3 assets/test_hero.py
"""

import getpass
import importlib.util
import json
import re
import socket
import sys
import unittest
from pathlib import Path
from types import ModuleType
from xml.etree import ElementTree

GENERADOR = Path(__file__).parent / "generar-hero.py"
MOVIL = 340  # ancho útil de un README en un teléfono
LETRA_MINIMA = 10  # px reales por debajo de los cuales ya no se lee
ESPACIO = "http://www.w3.org/2000/svg"
AA = 4.5  # razón mínima de WCAG 2.x para texto de tamaño normal


def cargar_generador() -> ModuleType:
    """El generador lleva guion en el nombre (es un comando): se carga por ruta."""
    spec = importlib.util.spec_from_file_location("generar_hero", GENERADOR)
    assert spec and spec.loader, "no se encontró generar-hero.py"
    sys.dont_write_bytecode = True  # cargar por ruta dejaría un __pycache__ en assets/
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


hero = cargar_generador()
SISTEMA: dict[str, str] = json.loads(hero.CAPTURA.read_text(encoding="utf-8"))


def textos(svg: str) -> list[str | None]:
    """Lo que dice cada texto del SVG, ya abierto como XML: sin marcado ni escapes."""
    raiz = ElementTree.fromstring(svg)
    return [texto.text for texto in raiz.iter(f"{{{ESPACIO}}}text")]


# Las únicas etiquetas que la tarjeta necesita; cualquier otra es sospechosa.
ETIQUETAS = {
    "svg",
    "title",
    "desc",
    "style",
    "rect",
    "circle",
    "line",
    "text",
    "tspan",
    "g",
}


def marcado_descartable(raiz: ElementTree.Element) -> list[str]:
    """Etiquetas y atributos que el saneador de GitHub quita o que esconden algo."""
    hallazgos = []
    for elemento in raiz.iter():
        nombre = elemento.tag.removeprefix(f"{{{ESPACIO}}}")
        if nombre not in ETIQUETAS:
            hallazgos.append(f"etiqueta {nombre}")
        for atributo, valor in elemento.attrib.items():
            corto = atributo.rsplit("}", 1)[-1]
            if corto in ("href", "opacity") or corto.startswith("on"):
                hallazgos.append(f"atributo {corto} en {nombre}")
            elif corto == "style" and "opacity" in valor:
                hallazgos.append(f"opacidad en línea en {nombre}")
    return hallazgos


def estilo_descartable(raiz: ElementTree.Element) -> list[str]:
    """Recursos remotos en el CSS y reglas que esconden algo fuera de una animación."""
    estilo = "".join(hoja.text or "" for hoja in raiz.iter(f"{{{ESPACIO}}}style"))
    estilo = re.sub(r"/\*.*?\*/", "", estilo, flags=re.DOTALL)
    hallazgos = [
        f"estilo con {resto}" for resto in ("url(", "@import") if resto in estilo
    ]
    # Un renderizador que ignore las animaciones CSS debe ver la tarjeta completa.
    sin_animar = re.sub(r"@keyframes[^{]*\{(?:[^{}]*\{[^{}]*\})*[^{}]*\}", "", estilo)
    if re.search(r"opacity:\s*0(?![.\d])", sin_animar):
        hallazgos.append("regla que esconde sin animación")
    return hallazgos


def descartable(svg: str) -> list[str]:
    """Todo lo que haría que GitHub o un renderizador simple no mostrara la tarjeta."""
    raiz = ElementTree.fromstring(svg)
    return [*marcado_descartable(raiz), *estilo_descartable(raiz)]


def letra_en_movil(letra: float, ancho: int) -> float:
    """Alto real de la letra cuando la tarjeta se encoge al ancho de un teléfono."""
    return letra * MOVIL / ancho


def desbordes(cajas: list[tuple[str, list[tuple[str, str]]]]) -> list[str]:
    """Textos que no caben en su sitio, medidos con el avance más ancho."""
    filas = [fila for _, grupo in cajas for fila in grupo]
    fin_etiqueta = hero.PUNTOS_X1 - 4
    fin_valor = hero.ANCHO - hero.MARGEN - hero.RELLENO
    fin_columna = hero.ANCHO - hero.LOGO_X

    def llega(x: int, texto: str) -> float:
        return x + len(texto) * hero.AVANCE

    return [
        *(
            f"etiqueta {e}"
            for e, _ in filas
            if llega(hero.ETIQUETA_X, e) > fin_etiqueta
        ),
        *(f"valor de {e}" for e, v in filas if llega(hero.VALOR_X, v) > fin_valor),
        *(t for t in (hero.CABECERA, hero.LEMA) if llega(hero.COL_X, t) > fin_columna),
    ]


def luminancia(color: str) -> float:
    """Luminancia relativa de WCAG, de 0 (negro) a 1 (blanco), con sRGB linealizado."""

    def lineal(canal: int) -> float:
        c = canal / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (int(color[i : i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * lineal(r) + 0.7152 * lineal(g) + 0.0722 * lineal(b)


def razon(a: str, b: str) -> float:
    """Razón de contraste entre dos colores, de 1 (iguales) a 21 (negro y blanco)."""
    clara, oscura = sorted((luminancia(a), luminancia(b)), reverse=True)
    return (clara + 0.05) / (oscura + 0.05)


class ListaBlanca(unittest.TestCase):
    def test_de_fastfetch_solo_pasan_los_campos_permitidos(self) -> None:
        cebos = ["equipo-falso", "alguien", "2024"]
        crudo = [
            {
                "type": "Title",
                "result": {
                    "hostName": "equipo-falso",
                    "homeDir": "/home/alguien/",
                    "userShell": "/usr/bin/fish",
                },
            },
            {"type": "Disk", "result": {"mountFrom": "/dev/equipo-falso"}},
            # fastfetch da el editor tal cual está en $EDITOR: puede venir con su ruta.
            {
                "type": "Editor",
                "result": {"name": "/usr/local/bin/vim", "path": "/home/alguien/x"},
            },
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
        self.assertEqual([c for c in cebos if c not in json.dumps(crudo)], [])
        limpio = hero.recortar(crudo)
        self.assertEqual([c for c in cebos if c in json.dumps(limpio)], [])
        self.assertEqual(
            hero.resumir(limpio),
            {"kernel": "Linux 6.1 · x86_64", "shell": "fish", "editor": "vim"},
        )

    def test_la_captura_versionada_solo_trae_lo_que_el_generador_escribe(self) -> None:
        self.assertTrue(SISTEMA, "la captura está vacía")
        self.assertEqual([e for e in SISTEMA if e not in hero.LINEAS], [])

    def test_la_captura_versionada_esta_completa(self) -> None:
        # El par: a una captura a medias le faltan etiquetas; a la versionada, ninguna.
        self.assertEqual(hero.ausentes({"os": "x", "mem": "y"})[:2], ["kernel", "wm"])
        self.assertEqual(hero.ausentes(SISTEMA), [])

    def test_la_captura_no_se_describe_a_si_misma(self) -> None:
        # Ya pasó: fastfetch toma por shell al proceso que lo lanza, o sea, al generador.
        propio = GENERADOR.stem
        self.assertEqual([e for e, v in SISTEMA.items() if propio in v], [])


class Privacidad(unittest.TestCase):
    def test_cada_forma_privada_detecta_sus_cebos(self) -> None:
        cebos = {
            "correo": ["escríbele a alguien@ejemplo.xyz"],
            "carpeta personal": [
                "vive en /home/alguien/proyectos",
                "guardado en ~/notas",
                "está en /root/x",
            ],
            "dominio": ["más en ejemplo.dev", "el equipo es caja.lan"],
            "dirección IP": ["el servidor es 10.0.0.7"],
        }
        self.assertEqual(sorted(cebos), sorted(hero.FORMAS_PRIVADAS), "formas sin cebo")
        # Cada cebo salta por SU forma: un correo también tiene pinta de dominio.
        sordos = [
            cebo
            for forma, lista in cebos.items()
            for cebo in lista
            if not any(h.startswith(f"{forma}:") for h in hero.fugas(cebo))
        ]
        self.assertEqual(sordos, [])

    def test_un_nombre_de_archivo_no_es_una_fuga(self) -> None:
        orden = "python3 assets/generar-hero.py dibuja assets/hero.svg con sistema.json"
        self.assertEqual(hero.fugas(orden), [])

    def test_ni_la_tarjeta_ni_la_captura_llevan_datos_personales(self) -> None:
        self.assertEqual(hero.fugas(hero.construir()), [])
        self.assertEqual(hero.fugas("\n".join(SISTEMA.values())), [])

    def test_el_readme_tampoco(self) -> None:
        # El README se escribe a mano: es donde más fácil vuelve a colarse un contacto.
        readme = (GENERADOR.parent.parent / "README.md").read_text(encoding="utf-8")
        self.assertIn("assets/hero.svg", readme, "no es el README del perfil")
        self.assertEqual(hero.fugas(readme), [])

    def test_el_alt_del_readme_dice_lo_mismo_que_la_tarjeta(self) -> None:
        # El alt se copiaba a mano: con otra captura se quedaba contando la anterior.
        readme = (GENERADOR.parent.parent / "README.md").read_text(encoding="utf-8")
        alt = re.search(r'alt="([^"]*)"', readme)
        self.assertEqual(alt and alt[1], hero.descripcion(hero.leer_cajas()))

    def test_la_captura_no_nombra_a_este_equipo(self) -> None:
        # El par: una línea con cada seña DEBE saltar; la captura real, no. El fallo
        # dice cuál por su número: la seña misma no se imprime.
        senas = (socket.gethostname(), getpass.getuser(), str(Path.home()))
        for numero, sena in enumerate(senas):
            with self.subTest(sena=numero):
                self.assertEqual(hero.delatan({"cebo": f"corre en {sena}"}), ["cebo"])
        self.assertEqual(hero.delatan(SISTEMA), [])


class Composicion(unittest.TestCase):
    def setUp(self) -> None:
        self.cajas = hero.leer_cajas()
        self.svg = hero.construir(self.cajas)
        self.filas = [fila for _, grupo in self.cajas for fila in grupo]

    def test_es_xml_valido_aunque_un_texto_traiga_marcado(self) -> None:
        ElementTree.fromstring(self.svg)
        # Ida y vuelta: sin escapar, el SVG no abre; escapado, el texto vuelve intacto.
        raro = textos(hero.construir([("<t>", [("&e", "<b> & c")])]))
        self.assertEqual([t for t in ("<t>", "&e", "<b> & c") if t not in raro], [])

    def test_la_tarjeta_versionada_es_la_que_dibuja_el_generador(self) -> None:
        # Capturar y no regenerar publicaría el SVG viejo con todo lo demás en verde.
        en_disco = (GENERADOR.parent / "hero.svg").read_text(encoding="utf-8")
        self.assertTrue(en_disco == self.svg, "hero.svg está desfasado: regenéralo")

    def test_una_caja_sin_filas_no_se_dibuja(self) -> None:
        svg = hero.construir([("vacia", []), ("llena", [("a", "b")])])
        self.assertIn("llena", textos(svg))
        self.assertNotIn("vacia", textos(svg))

    def test_la_letra_se_lee_en_un_telefono(self) -> None:
        # Control negativo: la geometría anterior (16 px a 900 de ancho) no se leía.
        self.assertLess(letra_en_movil(16, 900), LETRA_MINIMA)
        self.assertGreaterEqual(letra_en_movil(hero.LETRA, hero.ANCHO), LETRA_MINIMA)

    def test_ningun_texto_se_sale_de_su_sitio(self) -> None:
        larga = [("x", [("etiquetalarga", "v" * 60)])]
        self.assertEqual(
            desbordes(larga), ["etiqueta etiquetalarga", "valor de etiquetalarga"]
        )
        self.assertEqual(desbordes(self.cajas), [])

    def test_todas_las_etiquetas_llegan_a_la_tarjeta(self) -> None:
        self.assertTrue(self.filas, "la tarjeta no tiene campos")
        self.assertEqual(
            [e for e, _ in self.filas if f">{e}</text>" not in self.svg], []
        )

    def test_el_logotipo_pinta_un_rect_por_pixel_encendido(self) -> None:
        encendidos = sum(
            fila.count("1") for letra in "JEMG" for fila in hero.LETRAS[letra]
        )
        self.assertEqual(self.svg.count('class="px"'), encendidos)
        with self.assertRaises(KeyError):  # una letra sin mapa revienta, no se calla
            hero.logo("Z")

    def test_github_no_tiene_nada_que_descartar(self) -> None:
        plantado = (
            f'<svg xmlns="{ESPACIO}"><style>.a {{ opacity: 0; }} .b {{ fill: url(#x); }}'
            '</style><script/><image href="http://ejemplo.xyz/a.png"/>'
            '<g onclick="x()" opacity="0"/><g style="opacity:0"/></svg>'
        )
        esperado = [
            "etiqueta script",
            "etiqueta image",
            "atributo href en image",
            "atributo onclick en g",
            "atributo opacity en g",
            "opacidad en línea en g",
            "estilo con url(",
            "regla que esconde sin animación",
        ]
        self.assertEqual(descartable(plantado), esperado)
        self.assertEqual(descartable(self.svg), [])
        self.assertNotIn("https://", self.svg)  # su proxy no sigue recursos remotos

    def test_la_animacion_se_puede_apagar(self) -> None:
        self.assertIn("prefers-reduced-motion", self.svg)


class Contraste(unittest.TestCase):
    def test_la_formula_da_los_extremos_conocidos(self) -> None:
        self.assertAlmostEqual(razon("#ffffff", "#000000"), 21)
        self.assertAlmostEqual(razon("#777777", "#777777"), 1)

    def test_todo_color_de_letra_cumple_aa_sobre_el_fondo(self) -> None:
        # Los colores se leen de la tarjeta generada, no de una lista que se desfase:
        # cada clase que viste un texto tiene que traer su color, y ese color, leerse.
        svg = hero.construir()
        letras = (f"{{{ESPACIO}}}text", f"{{{ESPACIO}}}tspan")
        raiz = ElementTree.fromstring(svg)
        clases = sorted({el.get("class", "") for el in raiz.iter() if el.tag in letras})
        self.assertTrue(clases, "no se encontró ningún texto")
        flojos = []
        for clase in clases:
            regla = re.search(rf"\.{clase} {{ fill: (#[0-9a-f]{{6}});", svg)
            medida = razon(regla[1], hero.FONDO) if regla else 0.0
            if medida < AA:
                flojos.append(f".{clase} {medida:.2f}:1")
        # Control negativo: el gris con que nacieron los títulos no llegaba.
        self.assertLess(razon("#5c6773", hero.FONDO), AA)
        self.assertEqual(flojos, [])


if __name__ == "__main__":
    unittest.main()
