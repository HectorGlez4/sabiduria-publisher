# Plantilla «collage» para los reels narrados: plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** que `lab.py narrado construir` produzca, con `diseno: "collage"`, un reel de papel recortado como el de la prueba del 23 de diciembre, para cualquier cita con guion y figuras aprobadas.

**Architecture:** el guion gana campos que solo admite `collage`. Módulos nuevos y pequeños calculan figuras, tiempos y maquetación (puros, sin red) y un generador hermano de `narrado_proyecto.py` escribe la página. `construir` elige generador según el diseño; voz, controles, informe y publicación siguen siendo los mismos.

**Tech Stack:** Python 3 del repo (`.venv`, Pillow, sin numpy), HyperFrames 0.10.67 con GSAP local, ffmpeg, Kokoro en `.venv-voz`.

**Spec:** `docs/superpowers/specs/2026-12-23-reels-collage-design.md`. Léela antes; amplía `2026-11-19-reels-narrados-design.md`.

**Alcance:** fases 1 y 2 de la especificación. La fase 3 (decidir y publicar) es del usuario.

## Global Constraints

- Ningún control existente se relaja. `hyperframes check` sin errores y con **cero** avisos `outside_safe_zone` y `text_below_floor`.
- Texto en x 120–780, y 288–1248, **con la cámara ya aplicada**. Figuras y papel pueden salirse.
- Duración 25–40 s; −17…−15 LUFS; pico ≤ −1,5 dB; ningún silencio de más de 1,2 s antes del final de la voz.
- Los HTML de `papel`, `tinta` y `siena` quedan idénticos byte a byte.
- La pantalla sale solo de `pantalla`, nunca de `voz`. Textos fijos de la plantilla: «¿DE QUIÉN?», «Sabiduría de Bolsillo» y la raya «—» de las etiquetas.
- `construir` no usa red, numpy ni generación de imágenes. Todo es determinista: sin `Date.now()` ni `Math.random()`.
- `sobrio`: solo fundidos y desplazamientos lentos; ni sellos, ni golpes, ni rebotes, ni escalas de más de 1,0 al entrar.
- Solo el usuario aprueba una figura o un nombre. Ningún código ni agente rellena `aprobada_por` o `aprobado_por`.
- Código, mensajes y documentación en español. Pruebas en `tests/test_narrados.py`, con su estilo de `check(...)`; se corren con `.venv/bin/python tests/test_narrados.py` (sin pytest).
- No se tocan `src/`, `.github/`, `content/`, el móvil ni `narrado_movil.py`. No se hace push.
- Otro proceso comitea en este checkout: siempre `git add <rutas>` y `git commit -m "…" -- <rutas>`, con `Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>` al final.

## Review Focus

1. **Whisper parte o junta palabras** («por qué» por «porqué», un nombre extranjero mal escrito): el rótulo entra igual en su sitio, no se reparte toda la frase. → Tarea 3.
2. **Pregunta larga** (la de Píndaro tiene 82 caracteres): cabe en varias líneas dentro de la zona segura, o `NoCabe` con la escena. → Tarea 4.
3. **Nombre largo** («Domingo Faustino Sarmiento», «Johann Wolfgang von Goethe») en la etiqueta: baja de tamaño sin salirse del papel. → Tarea 4.
4. **`tachado` que no va seguido de `cita`**: la hoja no desaparece ni se duplica, y la cita se ve bien cuando llega. → Tarea 5.
5. **Figura muy ancha o muy alta**: se encaja sin deformarse ni tapar los rótulos. → Tarea 5.

## Estructura de archivos

```
experiments/media-lab/
  labkit/narrado_guion.py        campos de collage y sus reglas
  labkit/narrado_figuras.py      NUEVO: manifiesto, controles y recorte del fondo verde
  labkit/narrado_ritmos.py       NUEVO: cuándo entra cada rótulo, palabra y campo (puro)
  labkit/narrado_papel.py        NUEVO: medir texto y ajustarlo a su papel (Pillow, puro)
  labkit/narrado_collage.py      NUEVO: bloques, moldes de escena, página y proyecto
  labkit/narrado_efectos.py      NUEVO: qué efecto suena y cuándo (puro)
  labkit/narrado_voz.py          pausa por escena; efectos en la mezcla
  labkit/narrado_chequeos.py     comprimir y recortar el audio de la ida y vuelta
  labkit/narrado.py              elegir generador, fase `figuras`, dos capturas por escena
  lab.py                         `narrado figura`
  narrados/etiqueta_arrancada.json, narrados/figuras/, narrados/plantilla/collage/
tests/test_narrados.py           secciones 9 a 14
```

---

### Task 1: Recursos fijos de la plantilla

**Files:**
- Create: `experiments/media-lab/narrados/plantilla/collage/{imagenes/*.webp,sonidos/*.wav,referencia.html,crear_papeles.py,crear_sonidos.py}`
- Create: `experiments/media-lab/narrados/figuras/{nietzsche-escritorio.webp,hombre-maleta.webp,figuras.json}`
- Modify: `labkit/narrado_chequeos.py:31` y `narrados/README.md` (la subida a 0.10.67, ya hecha y sin comitear)

**Interfaces:**
- Consumes: `experiments/media-lab/results/collage-prueba/{proyecto,fuentes}` (sin comitear; `fuentes/papel1.py` es el script de la escena 1).
- Produces: los nombres de archivo de abajo. `referencia.html` es el `index.html` de la prueba: de ahí salen movimientos, curvas y sombras.

- [ ] **Step 1: Comitear lo ya hecho**, en dos commits: la subida de versión (dos archivos), `lab: hyperframes 0.10.67`; la especificación y este plan, `docs: diseño y plan de los reels collage`.
- [ ] **Step 2: Imágenes.** Pasar a WebP (calidad 88, con transparencia) desde `proyecto/assets`, sin cambiar el dibujo:
  `fondo fondo2 fondo5 cielo suelo1 suelo2 suelo3 noche_v grano hoja celo hueco etiqueta etiqueta2 etiqueta5 disco rayos alba alambre_i alambre_d mano libros tintero`. Ancho máximo 1160 px; `mano`, 760.
- [ ] **Step 3: Papeles estirables.** `crear_papeles.py`, con las funciones de `fuentes/papel1.py` y semilla fija, genera `papel-{crema,amarillo,rojo,gris}-{1,2}.webp` (700×150, borde rasgado de 40 px o menos) y `cifra-{crema,gris}-{1,2}.webp` (190×230). Se usan con `border-image: url(...) 40 fill / 40px stretch`, que no deforma el borde.
- [ ] **Step 4: Sonidos.** `crear_sonidos.py` (con `.venv-voz`) reutiliza `toque`, `rasgar`, `soplo` y `filt` de `fuentes/son.py` y escribe WAV mono de 48 kHz con RMS de −20 dBFS: `toque roce rasgado golpe soplo linea` (0,2 a 0,8 s) y `viento` (12 s con fundidos).
- [ ] **Step 5: Figuras aprobadas.** Convertir `nietzsche.png` y `hombre.png` a WebP (alto máximo 1600 px) y escribir `figuras.json` con el formato de la Tarea 2 y `"aprobada_por": "usuario"`, `"fecha": "2026-12-23"`. El usuario las aprobó con la especificación.
- [ ] **Step 6: Comprobar.** `du -sk` de `plantilla/collage` ≤ 12 000 y de cada figura ≤ 1 500. Mirar una hoja de contactos de todas las imágenes sobre fondo oscuro: sin halos verdes ni bordes cortados.
- [ ] **Step 7: Commit** `narrados: recursos de la plantilla collage`.

---

### Task 2: Guion y figuras

**Files:**
- Modify: `labkit/narrado_guion.py`
- Create: `labkit/narrado_figuras.py`, `narrados/etiqueta_arrancada.json` (`["2026-08-23-tarde"]`)
- Modify: `lab.py` (paso `figura`)
- Test: `tests/test_narrados.py`, sección 9 «Guion collage y figuras»

**Interfaces:**
- Produces:
  - `ng.validar(guion, pieza, es_falsa_atribucion, etiqueta_arrancada: bool = False) -> list[str]`
  - `ng.tono(escenas: list[dict], i: int) -> str`: el de la escena; un `texto` sin `figura`, `decorado` ni `tono` hereda el de la anterior.
  - `narrado_figuras.cargar(carpeta: Path) -> dict`
  - `narrado_figuras.usadas(guion: dict) -> list[str]`, sin repetir y en orden
  - `narrado_figuras.problemas(guion: dict, carpeta: Path) -> list[str]`
  - `narrado_figuras.recortar(imagen: Path) -> PIL.Image.Image`
  - `narrado_figuras.anadir(carpeta: Path, id: str, imagen: Path, datos: dict) -> dict`
  - Entrada del manifiesto: `{"archivo", "muestra", "tipo": "retrato|silueta|objeto", "encuadre": "medio|entero", "persona", "murio", "origen", "prompt", "sha256", "aprobada_por", "fecha"}`

- [ ] **Step 1: Pruebas del guion.** `_guion_collage()` devuelve el de `2026-08-23-tarde` con `diseno: "collage"`, rótulos, figuras `nietzsche-escritorio` y `hombre-maleta`, `decorado: ["sol", "alambrada"]` y `tono: "sobrio"` en Frankl. Aserciones:

```python
check(ng.validar(ok, pieza, True, True) == [], "guion collage válido")
check(ng.validar(ok, pieza, True, False) != [], "tachado en collage exige estar en etiqueta_arrancada")
# cada caso cambia una sola cosa del guion válido y debe dar exactamente un problema que la nombre:
#   rotulos que no dicen la voz ("rotulos") · destacar algo que no está en rotulos ("destacar")
#   figura en diseno "papel" ("solo en collage") · figura en una escena `cita` ("figura")
#   tono "alegre" ("tono") · decorado ["volcan"] ("volcan")
#   alambrada en nombre_ano de tono normal ("alambrada")
#   rotulo con un nombre que la pieza no trae ("no aparece en la pieza")
#   tachado cuyo nombre sale en core.quote.author ("autor de la cita")
#   rotulos en una escena `texto` que abre el reel ("portada")
check(ng.validar(sin_ano, pieza, True, True) == [], "nombre_ano sin ano vale en collage")
check(ng.validar(sin_ano_papel, pieza, True) != [], "y sigue siendo obligatorio en papel")
check(ng.validar(contraste_alambrada, pieza, True, True) == [], "alambrada en contraste sin tono sobrio")
check(ng.tono(ok["escenas"], 4) == "sobrio", "texto hereda el tono de la escena anterior")
```

- [ ] **Step 2: Pruebas de figuras.** Con una carpeta temporal: válida → `[]`; id ausente, sin aprobar, `sha256` distinto, archivo que falta y `retrato` con `murio` a 100 años o menos de `fecha` → un problema cada una, con el id. `recortar` sobre una imagen verde con un círculo rojo y una mota suelta: esquinas transparentes, centro opaco y la mota fuera. `anadir` deja `aprobada_por` vacío siempre, aunque `datos` lo traiga.
- [ ] **Step 3: Ejecutar** y ver fallar la sección 9.
- [ ] **Step 4: Implementar.** Los rótulos se comparan con `clave(" ".join(rotulos)) == clave(voz)` y cada uno pasa `_problemas_texto`. `destacar` se admite también en `cita` (palabras del texto que van en rojo). `recortar` porta `clave()` de `fuentes/recorta-figura.py` a Pillow puro; la pieza mayor se obtiene por relleno de vecinos a 1/4 de tamaño. Reduce a 1600 px de alto y recorta al contenido.
- [ ] **Step 5: `lab.py narrado figura --id ID --imagen RUTA --muestra TEXTO --tipo T --encuadre E [--persona P --murio AÑO --prompt TEXTO]`**: llama a `anadir` y emite JSON. Salida 2 si el id ya existe.
- [ ] **Step 6: Ejecutar** todo el archivo: `Los reels narrados cumplen sus contratos.`
- [ ] **Step 7: Commit** `narrados: guion collage y figuras aprobadas`.

---

### Task 3: Cuándo entra cada cosa

**Files:**
- Create: `labkit/narrado_ritmos.py`
- Modify: `labkit/narrado_voz.py` (`linea_de_tiempo`)
- Test: `tests/test_narrados.py`, sección 10 «Ritmos del collage»

**Interfaces:**
- Consumes: palabras de `nc.transcribir`: `[{"palabra", "inicio"}]`, relativas al wav.
- Produces:
  - `narrado_ritmos.instantes(trozos: list[str], palabras: list[dict], inicio: float, fin: float) -> tuple[list[float], bool]`: segundos absolutos y si salen de la transcripción.
  - `narrado_ritmos.de_escena(escena: dict, palabras: list[dict], tiempo: dict) -> dict`: `{"rotulos": [...], "palabras": [...], "campos": {"nombre": t, "ano": t, "oscuro": t}, "transcritos": bool}`; claves vacías cuando no aplican.
  - `nv.linea_de_tiempo(tipos, duraciones, huecos: dict[str, float] | None = None)`: pausa mínima tras cada tipo. Collage pasa `{"tachado": 1.3}`.

- [ ] **Step 1: Pruebas**

```python
P = lambda *ps: [{"palabra": w, "inicio": t} for w, t in ps]
ts, ok = nri.instantes(["Quien", "tiene", "un", "porqué"], P(("quien", 0), ("tiene", .34), ("un", .69), ("por", .81), ("qué", 1.01)), 3.6, 5.0)
check(ok and ts == [3.6, 3.94, 4.29, 4.41], "«por qué» partido casa con «porqué»")
ts, ok = nri.instantes(["Viktor", "Frankl"], P(("Víctor", 0), ("Franklin", .4)), 1, 2)
check(ok and ts == [1.0, 1.4], "nombre mal transcrito, mismo sitio")
ts, ok = nri.instantes(["hola", "mundo"], P(("nada", 0), ("que", .5)), 0, 1)
check(not ok and ts[0] == 0 and 0 < ts[1] < 1, "sin parecido: repartidos por longitud")
check(ts == sorted(ts), "nunca retroceden")
t = nv.linea_de_tiempo(["tachado", "cita"], [2.0, 3.0], {"tachado": 1.3})
check(round(t[1]["inicio"] - t[0]["fin"], 3) == 1.3, "pausa de 1,3 s tras tachado")
check(nv.linea_de_tiempo(["tachado", "cita"], [2.0, 3.0]) == antes, "sin huecos, igual que hoy")
# de_escena: el año «1888» entra con su palabra; `oscuro` con la primera palabra de pantalla.oscuro
```

- [ ] **Step 2: Ejecutar** y ver el fallo.
- [ ] **Step 3: Implementar.** `instantes` junta las letras (sin tildes ni signos, en minúscula) de los trozos y de la transcripción y las alinea con `SequenceMatcher(autojunk=False)`. El instante de un trozo es el de la palabra transcrita que contiene su primera letra casada; si esa letra no casa, se interpola entre las vecinas. Con menos del 60 % de letras casadas, reparte por longitud y devuelve `False`.
- [ ] **Step 4: Ejecutar** y ver que pasa.
- [ ] **Step 5: Commit** `narrados: ritmos del collage`.

---

### Task 4: Textos que caben en su papel

**Files:**
- Create: `labkit/narrado_papel.py`
- Test: `tests/test_narrados.py`, sección 11 «Papeles»

**Interfaces:**
- Consumes: `narrado_proyecto.NoCabe`, `narrado_proyecto.FUENTES`.
- Produces:
  - `ancho(texto: str, px: int, fuente: str = "lora") -> float`; fuentes `lora` (peso 700), `lora-cursiva` (600) y `poppins` (500)
  - `ajustar(texto, ancho_max, px_max, px_min, campo, escena, fuente="lora") -> int`: una línea; si no cabe, `NoCabe`
  - `parrafo(texto, ancho_max, alto_max, px_max, px_min, interlineado, campo, escena) -> tuple[int, list[str]]`
  - `filas(rotulos: list[str], px: int, ancho_max: int = 610, hueco: int = 14, margen: int = 36) -> list[list[int]]`: grupos que se ven juntos.
- Límites: cita 70→44 px en 600×440; pregunta 62→44 px en 620×230; nombre 70→40 px en 600; rótulo 78→48 px en 610 (papel incluido) y, en `contraste`, 54→34 px en 280.

- [ ] **Step 1: Pruebas:** `ajustar` da 70 para «Nietzsche» y entre 40 y 69 para «Johann Wolfgang von Goethe» y «Domingo Faustino Sarmiento», con `ancho(...) <= 600`; `parrafo` de la pregunta de `2026-10-17-extra82` y de una cita de 200 caracteres respetan ancho y alto; un texto de 400 caracteres lanza `NoCabe` con el número de escena; `filas(["Esta","frase","NO","es de","Viktor","Frankl"], 78)` conserva el orden, no pierde ninguno y ninguna fila pasa de 610; un rótulo solo más ancho que 610 va en su propia fila.
- [ ] **Step 2: Ejecutar**, ver el fallo, **implementar** con `ImageFont.truetype` y `set_variation_by_axes`, y ver que pasa.
- [ ] **Step 3: Commit** `narrados: textos ajustados a su papel`.

---

### Task 5: Moldes y página

**Files:**
- Create: `labkit/narrado_collage.py`
- Test: `tests/test_narrados.py`, sección 12 «Página collage»

**Interfaces:**
- Consumes: Tareas 2, 3 y 4; `referencia.html` para capas, sombras y curvas.
- Produces:
  - `bloques(escenas: list[dict]) -> list[dict]`: `{"molde": "hoja|retrato|contraste|cierre|texto", "escenas": [i, ...], "tono", "figura", "decorado"}`
  - `html(guion, tiempos, total, ritmos: list[dict], figuras: dict) -> str`
  - `escribir(destino, guion, tiempos, total, ritmos, voz: Path, carpeta_figuras: Path) -> Path`

Decisiones que fijan el resultado:

- **Bloques.** Un bloque es una sola sección con un solo decorado. `tachado` y la primera `cita` forman bloque aunque haya un `texto` en medio. Un `texto` sin `figura` ni `decorado` y con el mismo tono se une al bloque anterior; si no, abre uno. Los demás tipos abren bloque; si alguno
  separa `tachado` de `cita`, la cita abre su propia hoja.
- **Paletas.** Hoja y cierre, verde azulado; primer `nombre_ano` normal, terracota; el siguiente normal seguido, verde azulado; sobrio y mitad oscura, azul noche; `texto` que abre el reel, terracota.
- **Paso entre bloques.** La hoja nueva sube desde y=2060 en 0,5 s (0,8 s y `sine.inOut` si es sobria) y termina 0,1 s después de empezar su frase como tarde. El bloque anterior sigue visible hasta que queda tapado.
- **Coordenadas.** Los textos viven en x 140–760, y 300–1220. La cámara escala con origen (450, 768) y no pasa de 1,05; no hay más desplazamiento de cámara que el del propio origen.
- **Hoja:** papel en x 60–840, y 250–940; cita desde (150, 330); etiqueta y sello en y 790–930; rótulos en y 1000–1140.
- **Retrato:** etiqueta con el nombre en y 300–440; figura de `encuadre: medio` centrada en x 450 y apoyada en y 1700; `entero`, con los pies en y 1010 y 730 px de alto; siempre `object-fit: contain`, ancho máximo 860. Año en y 1000–1210; rótulos en y 1060–1190.
- **Rótulos.** Se muestran por filas de `narrado_papel.filas`; una fila sustituye a la anterior. En `nombre_ano`, el rótulo que es solo palabras del nombre hace aparecer la etiqueta, y el que es el año lanza las cifras; ninguno de los dos se repite como rótulo. Sin rótulos, entran etiqueta, nombre y nota como en `papel`.
- **Contraste.** Lo que empieza en el rótulo que contiene la primera palabra de `oscuro` va a la derecha. Dos papeles visibles por lado como máximo, en y 980–1200: x 140–440 a la izquierda y x 460–760 a la derecha. La mitad oscura se anima siempre sobria.
- **`texto` que abre el reel:** `pantalla.texto` completo en papel grande desde el primer fotograma, con la figura; el rotulador marca cada palabra al oírse.
- **Cierre:** la hoja con la cita, la etiqueta en blanco, la pregunta en papeles por línea en y 920–1150 (la última en amarillo) y una sola tira «Sabiduría de Bolsillo» a 31 px, **sin** «Voz sintética» (decisión del usuario; `referencia.html` aún lo trae) en y 1160–1220.
- **`alambrada`:** quieta en su bloque; se abre al empezar un `texto` que continúa ese bloque. Una figura `entero` da entonces cinco pasos hacia el fondo.

- [ ] **Step 1: Guardar la referencia de los otros diseños.** Antes de tocar nada, calcular el sha256 de `np_.html(guion_ok con cada diseño, tiempos_ok, 28.52, None)` y fijar los tres valores en una prueba.
- [ ] **Step 2: Pruebas de `bloques`:** el guion de Frankl da 5 bloques, `hoja, retrato, retrato, contraste, cierre`, con escenas `[[0,1],[2],[3,4],[5],[6]]`; `tachado, texto, cita` da un único bloque `hoja` y una sola hoja en el HTML; `texto` con figura abre bloque `texto`.
- [ ] **Step 3: Pruebas de `html`:** misma entrada, mismo resultado; ningún `http`, `Date.now` ni `Math.random`; en el bloque de la hoja, el primer fotograma trae cita y nombre sin `opacity: 0` inicial; «Voz sintética» no aparece en ningún sitio; en todo bloque sobrio no hay `back.out`, `sello` ni entradas con escala mayor que 1 (la cámara lenta, hasta 1,05, sí se admite); ningún rótulo repite nombre ni año; un texto con `<` y `&` sale escapado; sin `ano` no hay cifras; figura de 2000×400 y de 400×2000 llevan `object-fit:contain`; «¿DE QUIÉN?» solo aparece si hay `tachado`.
- [ ] **Step 4: Ejecutar** y ver el fallo.
- [ ] **Step 5: Implementar** los cinco moldes, cada uno como un par marcado/animación, como `ESCENAS` en `narrado_proyecto.py`. Los objetos se mueven a 12 poses por segundo con la función `st()` de la referencia; la cámara y todo lo sobrio, seguidos.
- [ ] **Step 6: `escribir`** copia solo las imágenes que cita la página, las fuentes, GSAP, las figuras usadas y la voz como `voz.wav`.
- [ ] **Step 7: Ejecutar** todo el archivo de pruebas.
- [ ] **Step 8: Mirarlo.** Con las voces ya existentes de `narrados/2026-08-23-tarde/build/voces`, escribir el proyecto en la carpeta temporal, pasar `hyperframes check` y ver una hoja de contactos junto a la de la prueba. Corregir hasta cero avisos bloqueantes. Los números de «Coordenadas» pueden moverse si hace falta; la zona segura, no.
- [ ] **Step 9: Commit** `narrados: moldes del collage`.

---

### Task 6: Sonido

**Files:**
- Create: `labkit/narrado_efectos.py`
- Modify: `labkit/narrado_voz.py` (`mezclar`)
- Test: `tests/test_narrados.py`, sección 13 «Efectos»

**Interfaces:**
- Produces:
  - `narrado_efectos.eventos(guion, tiempos, ritmos) -> list[tuple[str, float, float]]`: sonido, segundo y dB respecto a la voz
  - `nv.mezclar(wavs, inicios, total, salida, efectos: list[tuple[Path, float, float]] = ())`

- [ ] **Step 1: Pruebas.** Todo evento que se solape con una frase va a −18 dB o menos; los de los huecos, a −6 o menos; ningún bloque sobrio tiene `golpe`, `rasgado` ni `toque`; `rasgado` cae en la pausa tras `tachado`; ningún evento termina después de `total`; sin efectos, la orden de ffmpeg de `mezclar` es la de hoy. Con ffmpeg real, una voz sintética (tono de 3 s) y un efecto encima a −18: la RMS del efecto solo, medida en la mezcla, queda al menos 18 dB por debajo de la voz.
- [ ] **Step 2: Ejecutar**, ver el fallo e **implementar.** La ganancia parte de la RMS media de las voces (`volumedetect`) y de los −20 dBFS de los sonidos. La mezcla entera pasa por las dos pasadas de `loudnorm` actuales.
- [ ] **Step 3: Comprobar la pausa de 1,3 s.** El control de 1,2 s de silencio no se toca: el rasgado y el sello deben llenarla por encima de −40 dB. Prueba con ffmpeg real: `nc.silencios` no da ninguno de más de 1,2 s en ella.
- [ ] **Step 4: Ejecutar** todo y **commit** `narrados: efectos del collage`.

---

### Task 7: Conectar con `construir`

**Files:**
- Modify: `labkit/narrado.py`, `labkit/narrado_chequeos.py`, `narrados/README.md`
- Test: `tests/test_narrados.py`, sección 14 «construir en collage»

**Interfaces:**
- Consumes: todas las anteriores.
- Produces:
  - `nc.comprimir(mp4: Path, destino: Path, total: float, max_mb: float = 30.0) -> Path`
  - `nc.recortar_audio(mp4: Path, hasta: float, destino: Path) -> Path`
  - `Herramientas.comprimir` y `Herramientas.recortar_audio`

- [ ] **Step 1: Pruebas** con las herramientas falsas de la sección 7, ampliadas:
  - Figura sin aprobar: fase `figuras`, nada sintetizado, el id en `problemas`.
  - Corrida limpia en collage: `ok`; orden `mezclar, render, comprimir, audio, recortar, transcribir, fotogramas`, con una transcripción por frase antes de `mezclar`; 14 capturas para 7 escenas, crecientes.
  - `sha256_mp4` es el del archivo comprimido.
  - La ida y vuelta recibe el audio recortado en `fin de la última frase + 0.3`, en todos los diseños.
  - `cita_tiempos` es `repartidos` si alguna escena no se pudo alinear, y `avisos` dice cuál.
  - En `papel` no se comprime ni cambian las capturas; las pruebas de la sección 7 siguen pasando; sus herramientas falsas solo ganan un `recortar_audio` que devuelve el mp4 recibido.
- [ ] **Step 2: Ejecutar**, ver el fallo e **implementar.** `_guion_de` pasa a `validar` si la pieza está en `etiqueta_arrancada.json`. Orden de compuertas: guion, figuras, pronunciación, nombres. `comprimir` usa H.264 `yuv420p`, `+faststart`, audio copiado y `maxrate` = el menor de 7 Mb/s y lo que quepa en `max_mb` con un 8 % de margen; si aun así se pasa, `ChequeoFallido`.
- [ ] **Step 3: Pruebas reales** de `comprimir` y `recortar_audio` con un vídeo de 2 s hecho con ffmpeg: duración ±0,1 s y tamaño dentro del límite.
- [ ] **Step 4: README:** sección «Diseño collage»: campos nuevos, figuras y su aprobación, `etiqueta_arrancada.json` y cuándo es verdad, y la fase `figuras`.
- [ ] **Step 5: Ejecutar a la vez** los diez archivos de `tests/`. Si `docs/feed.xml` cambia solo de fecha, restaurarlo.
- [ ] **Step 6: Commit** `narrados: construir en collage`.

---

### Task 8: Reconstruir el reel de Frankl y compararlo

**Files:** ninguno del repo; raíz temporal en el scratchpad con `content/published/2026-08-23-tarde.json` y, bajo `experiments/media-lab/narrados/`, `candidatas.json`, `pronunciacion.json`, `etiqueta_arrancada.json`, `figuras/` y el `guion.json` collage.

- [ ] **Step 1: Construir** con `labkit.narrado.construir("2026-08-23-tarde", raiz=<raíz temporal>)`. Esperado: `ok: true`, `fase: "completo"`. Si algo falla, se corrige el código o el guion, nunca el control.
- [ ] **Step 2: Mirar** `hoja.jpg` y fotogramas a tamaño completo: textos enteros dentro de su papel, transiciones sin huecos, Frankl sin golpes.
- [ ] **Step 3: Comprobar** que `git status` no muestra cambios en `narrados/2026-08-23-tarde/` y que su `build/` conserva fecha y sha256.
- [ ] **Step 4: Enviar al usuario** el mp4 y el hecho a mano. **Parada:** no se sigue sin su visto bueno. Sus cambios se aplican en los moldes, no en el resultado.

---

### Task 9: Píndaro, sin tocar el código

**Files:**
- Create: `experiments/media-lab/narrados/2026-10-17-extra82/guion.json`
- Modify: `narrados/figuras/`, `narrados/pronunciacion.json` (solo tras la aprobación del usuario)

- [ ] **Step 1: Escribir el guion** desde el `core` de la pieza: abre con `texto` y `nietzsche-escritorio`; `cita`; `nombre_ano` de Píndaro **sin año** (la pieza prohíbe fechar la oda); lo que hizo Nietzsche con la frase; «En el viaje se cayó el aprendizaje»; `pregunta`. Sin `tachado`. `validar` devuelve `[]`.
- [ ] **Step 2: Generar una o dos figuras** con el conector de Canva sobre fondo verde liso: una figura griega de espaldas, anónima, u objetos (lira, carro). Píndaro no tiene aspecto documentado, así que no lleva retrato. Añadirlas con `lab.py narrado figura`.
- [ ] **Step 3: Parada: aprobación del usuario** de las figuras (imagen) y de los nombres nuevos (audio con la voz real). Él dice sí en la conversación y entonces se anotan con su aprobación y la fecha.
- [ ] **Step 4: Construir** con `lab.py narrado construir --pieza 2026-10-17-extra82`. Criterio de la fase: `git diff --stat -- experiments/media-lab/labkit` vacío. Si hay que tocar el código, volver a la tarea dueña del molde, añadir la prueba y repetir también la Tarea 8.
- [ ] **Step 5: Mirar, enviar al usuario** y anotar en este plan una sección «Outcome»: qué cambió, qué falta y qué decidió.
- [ ] **Step 6: Commit** `narrados: guion collage de Píndaro` con rutas explícitas. El `veredicto` lo pone el usuario.
