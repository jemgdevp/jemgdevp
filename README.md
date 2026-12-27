<p align="center">
  <img src="./assets/hero.svg" width="560"
       alt="Terminal con la salida de fastfetch y el stack de trabajo. hardware: cpu AMD Ryzen 3 5300U · 8 hilos, mem 29 GiB; software: os Omarchy · Arch Linux, kernel Linux 7.3 · x86_64, wm Hyprland · Wayland, shell bash, editor zed, pkgs ~2000 paquetes; stack: back Laravel · PHP · Pest, front React · Inertia · TypeScript, data PostgreSQL · Valkey, also Rust · Python · React Native." />
</p>

<h1 align="center">Hola, soy jemgdevp</h1>

<p align="center"><strong>Desarrollador full-stack</strong> · Linux de diario · siempre con algo a medio construir</p>

<p align="center">
Hago aplicaciones web de punta a punta: del modelo de datos a la pantalla, y de ahí al servidor.<br>
Me gusta el software que se entiende a la primera y los tests que alguna vez vi fallar.<br>
Si algo se puede medir, prefiero medirlo antes que suponerlo.
</p>

### Con qué trabajo

- **Backend** — Laravel · PHP · PostgreSQL · Valkey · Pest
- **Frontend** — React · Vue · Inertia · TypeScript · Tailwind · Vitest
- **Móvil** — React Native
- **También** — Rust · Python · Docker · Linux (Arch)

### Cómo trabajo

- Tecnología aburrida y estable; lo novedoso, solo donde hace la diferencia.
- Monolito modular antes que microservicios, y un `if` claro antes que un patrón.
- Primero lo más pequeño que sirva, y cada cambio con su prueba.
- Código para quien lo lea dentro de seis meses.

### La tarjeta de arriba

Es un SVG sin scripts ni fuentes remotas. Lo dibuja [`assets/generar-hero.py`](./assets/generar-hero.py)
con lo que dice `fastfetch`, pero de esa salida solo pasa una lista blanca de campos y en valores
gruesos: ni nombres de equipo, ni rutas, ni fechas. Las pruebas miden que la letra se lea en un
teléfono, que cumpla contraste AA y que no se cuele nada con forma de dato personal.

```sh
python3 assets/generar-hero.py --capturar   # lee fastfetch y guarda solo lo publicable
python3 assets/generar-hero.py              # dibuja assets/hero.svg
python3 assets/test_hero.py                 # las pruebas
```

<p align="center"><sub>progreso y disciplina</sub></p>
