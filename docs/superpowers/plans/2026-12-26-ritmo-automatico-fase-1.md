# Ritmo automático, fase 1 (frases por hora y avisos): plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Publicar desde el teléfono dedicado una frase nueva de sabiduriadebolsillo.net cada hora, de 08:00 a 23:00, y avisar una sola vez cuando el teléfono falte y otra cuando vuelva.

**Architecture:** Una tarea programada de la app lanza cada hora un encargo corto. Un comando nuevo, `lab.py ritmo`, decide si se puede publicar y qué avisos tocan, con el estado en un archivo local. Los pasos del teléfono son los que ya existen en `lab.py sitio`.

**Tech Stack:** Python (`.venv`), adb, tareas programadas de la app de Claude, `gh`.

**Spec:** `docs/superpowers/specs/2026-12-26-ritmo-automatico-telefono-design.md` (secciones 1, 2, 5 y 6)

## Global Constraints

- Horario: cada hora de 08:00 a 23:00, hora de Ciudad de México; 16 al día.
- Formatos: `feed`, `story` y `threads`. Sin Reel de frase, TikTok, LinkedIn ni cola antigua.
- La foto se copia en Facebook; su copia automática en Threads va apagada.
- Cita de dominio público, hasta 140 caracteres y nunca repetida.
- Solo el SM-S721B (`R5CXB1AWYNF`). Nunca se enciende, desbloquea ni se le introduce el PIN.
- Sin teléfono no se publica por ninguna otra vía. Lo perdido no se acumula.
- Ningún CAPTCHA se resuelve. Una red en pausa solo la reanuda el usuario.
- Nada se publica sin `VERDICT: PASS` de un revisor independiente.
- En una ejecución desatendida, cada comando va solo: sin `;`, `&&`, `|`, redirecciones ni `cd`.
- Código, textos y commits en español, como el resto del repo. Commits en `main`, solo con las rutas de la tarea:
  otras sesiones comitean en el mismo checkout.

## Review Focus

1. **El aviso no llega a enviarse:** debe volver a salir en la hora siguiente, no darse por hecho (tarea 4).
2. **Archivo de estado roto o vacío:** el ciclo sigue como si no hubiera estado; no se cae (tarea 4).
3. **Teléfono conectado pero «unauthorized» o bloqueado:** cuenta como no disponible y el aviso dice cuál es el caso (tarea 4).
4. **Frase retirada del sitio desde la última copia local:** se descarta antes de tocar el teléfono y se prueba otra (tarea 3).
5. **Dos ciclos solapados:** el segundo termina sin publicar ni soltar el cerrojo ajeno (tarea 5).

## Archivos

| Archivo | Responsabilidad |
|---|---|
| `experiments/media-lab/labkit/ritmo.py` (nuevo) | Estado, avisos y pausas. Funciones puras más lectura y escritura del archivo |
| `experiments/media-lab/ritmo/frase-prompt.md` (nuevo) | Encargo de cada hora |
| `experiments/media-lab/lab.py` | Comando `ritmo` y cambios en `sitio elegir` y `sitio pie` |
| `experiments/media-lab/labkit/sitio_instagram.py` | Cruces por red y frases nunca repetidas |
| `experiments/media-lab/labkit/telefono.py` | Un solo teléfono |
| `tests/test_media_lab.py` | Pruebas de todo lo anterior |

Suite: `.venv/bin/python tests/test_media_lab.py` (unos 16 s). Pasa si acaba en «El laboratorio cumple sus contratos.»

---

### Task 1: Solo el teléfono dedicado

**Files:** Modify `experiments/media-lab/labkit/telefono.py:25-28`; Test `tests/test_media_lab.py:825-835`

**Interfaces:** Produces `telefono.SERIALES == ("R5CXB1AWYNF",)`. `MEDIA_LAB_SERIAL` sigue mandando, para uso manual.

- [ ] **Step 1: Prueba que falla.** Sustituye la comprobación de la línea 832 y su etiqueta, que ya no aplican con un solo teléfono:

```python
check(T.SERIALES == ("R5CXB1AWYNF",), "serie: solo el teléfono dedicado a la IA")
solo_otro = "List of devices attached\nRFCW117Q7FA\tdevice\n"
check(T.elegir_serial(solo_otro) == "R5CXB1AWYNF", "serie: el otro móvil conectado no sustituye al dedicado")
```

- [ ] **Step 2:** Corre la suite. Esperado: falla «solo el teléfono dedicado a la IA».
- [ ] **Step 3:** Cambia `SERIALES` y su comentario: el SM-S918B muestra contactos reales del usuario y solo se usa a mano con `MEDIA_LAB_SERIAL`.
- [ ] **Step 4:** Corre la suite. Esperado: pasa.
- [ ] **Step 5:** Commit: `telefono: solo el móvil dedicado, sin relevo automático`

### Task 2: Facebook sí, Threads no

**Files:** Modify `experiments/media-lab/labkit/sitio_instagram.py:675-801`, `experiments/media-lab/lab.py:1256-1257`; Test: `seccion_sitio_instagram` en `tests/test_media_lab.py`

**Interfaces:** Produces
- `ajustar_cruces(redes: set[str]) -> dict` y `_fijar_sueltos(redes: set[str]) -> dict`: enciende las redes dadas y apaga el resto de `CRUCES`.
- `escribir_pie(superficie: str, pie: str, ev: Path, redes: set[str]) -> dict` (sustituye a `cruzar: bool`).
- `redes_de_cruce(pieza: str | None) -> set[str]`.

- [ ] **Step 1: Pruebas que fallan.**

```python
check(si.redes_de_cruce(None) == {"Facebook"}, "la frase se copia en Facebook y no en Threads")
check(si.redes_de_cruce("2026-11-29-re52-story") == set(), "una pieza de la cola no se copia en ninguna")
```

Añade una prueba de `_fijar_sueltos({"Facebook"})` con `si._volcar` y `si.telefono.tocar` sustituidos y restaurados en un `finally`: el volcado de partida tiene los dos interruptores encendidos y `tocar` cambia el que contiene el punto. Comprueba:

```python
check(estado == {"Threads": "apagado", "Facebook": "ya estaba"}, "apaga solo Threads")
check(toques == 1, "no toca el interruptor que ya está bien")
```

- [ ] **Step 2:** Corre la suite. Esperado: falla por `redes_de_cruce`.
- [ ] **Step 3:** Implementa las firmas. En `ajustar_cruces`, `quiero` pasa a ser `redes`. En `lab.py`, `cmd_sitio` llama a `si.escribir_pie(a.superficie, pie, ev, redes=si.redes_de_cruce(a.pieza))`. Actualiza los comentarios: la decisión del 4 de noviembre cambió el 26 de diciembre porque Threads sale en directo con enlace.
- [ ] **Step 4:** Corre la suite. Esperado: pasa.
- [ ] **Step 5:** Commit: `sitio: la foto se copia en Facebook y ya no en Threads`

### Task 3: Frases nunca repetidas y todavía publicadas

**Files:** Modify `experiments/media-lab/labkit/sitio_instagram.py:208-215,261-265`, `experiments/media-lab/lab.py:1206-1217`; Test: `tests/test_media_lab.py:6287-6297`

**Interfaces:** Produces
- `usadas_siempre(registro: list[dict], hilos: dict) -> set[str]`: slugs del registro y claves de `content/hilos_sitio.json`. Sustituye a `usadas_desde`, que se borra.
- `aptas(citas: list[dict], usadas: set[str], largo_max: int = 140) -> list[dict]`; `elegir_cita` la usa.
- `esta_publicada(url: str) -> bool | None`: GET con plazo de 15 s. `True` con 200, `False` con 404 o 410, `None` con cualquier otro resultado.
- `sitio elegir` añade `quedan: int` a su JSON.

- [ ] **Step 1: Pruebas que fallan.** Sustituye la de los 90 días:

```python
check(si.usadas_siempre(registro, {"en-hilos": {}}) == {"viejo", "nuevo", "en-hilos"},
      "una frase que ya salió no vuelve nunca, tampoco si salió por la API de Threads")
check([c["slug"] for c in si.aptas(citas, {"d"})] == ["a"], "aptas: dominio público, corta y sin usar")
```

Con `lab_cli._citas_del_corpus` devolviendo dos citas aptas, `a` y `d`, y `si.esta_publicada` sustituida:

```python
# a → False (404), d → True
check(emitido[0]["slug"] == "d" and emitido[0]["quedan"] == 1, "una frase retirada del sitio se descarta y se prueba otra")
# todas → None
check(codigo == 4, "si el sitio no responde no se elige a ciegas")
```

- [ ] **Step 2:** Corre la suite. Esperado: falla por `usadas_siempre`.
- [ ] **Step 3:** Implementa. `sitio elegir` prueba como mucho 5 frases; un `None` corta en el acto con salida 4 y `error: "sabiduriadebolsillo.net no responde"`. `quedan` cuenta las aptas menos las descartadas por 404.
- [ ] **Step 4:** Corre la suite. Esperado: pasa.
- [ ] **Step 5: Pon al día la copia del sitio.** `git -C ~/dev/sitio-sdb status --short` debe salir vacío; si no, para y avisa. Después `git -C ~/dev/sitio-sdb pull --ff-only`. Corre `lab.py sitio elegir` y anota `quedan` en el informe de la tarea (antes: 2.610).
- [ ] **Step 6:** Commit: `sitio: frases nunca repetidas y comprobadas en el sitio antes de elegirlas`

### Task 4: Comando `ritmo`: estado, avisos y pausas

**Files:** Create `experiments/media-lab/labkit/ritmo.py`; Modify `experiments/media-lab/lab.py`, `.gitignore`; Test: sección nueva `seccion_ritmo` en `tests/test_media_lab.py`, añadida a `SECCIONES`

**Interfaces:**
- Consumes: `telefono.estado() -> {"adb", "despierto", "bloqueado", "listo"}`; `quedan` de la tarea 3.
- Produces, en `ritmo.py`:
  - `leer(ruta: Path) -> dict`: `{}` si falta o es ilegible. `guardar(ruta: Path, estado: dict) -> None`: atómico.
  - `motivo_telefono(e: dict) -> str | None`: `None` si está listo.
  - `evaluar(estado: dict, tel: dict, ahora: datetime) -> tuple[dict, bool]`: nuevo estado y si se puede seguir.
  - `pendientes(estado: dict) -> list[dict]`: avisos `{"clave", "texto"}` sin enviar.
  - `marcar_avisado(estado: dict, clave: str) -> dict`.
  - `pausar(estado: dict, red: str, motivo: str, ahora: datetime) -> dict`, `reanudar(estado: dict, red: str) -> dict`.
  - `anotar_reserva(estado: dict, quedan: int, ahora: datetime) -> dict`, con `MINIMO_FRASES = 224` (14 días × 16).
- Produces, en la CLI:

| Comando | Qué hace |
|---|---|
| `ritmo estado` | JSON `{ok, seguir, motivo, pausadas, avisos}`. Sale con 0 si se puede seguir y con 4 si no |
| `ritmo avisado --clave C --via push\|mac` | Marca el aviso como enviado. Con `mac`, lo muestra antes con `osascript`; si falla, sale con 4 y no lo marca |
| `ritmo pausar --red instagram\|threads --motivo M` | Pausa la red y deja un aviso pendiente |
| `ritmo reanudar --red R` | Quita la pausa |
| `ritmo fin --resultado publicado\|parcial\|saltado --detalle D` | Añade una línea con la hora a la bitácora |

Archivos: `experiments/media-lab/ritmo/estado.json` y `experiments/media-lab/ritmo/bitacora.jsonl`, ambos en `.gitignore`. El texto del aviso va a `osascript` como argumento, nunca dentro del guion.

- [ ] **Step 1: Pruebas que fallan** (`LISTO`, `SIN`, `BLOQ` y `APAGADO` son salidas de `telefono.estado()`; `t` es una hora fija):

```python
e, seguir = R.evaluar({}, SIN, t)
check(not seguir and [a["clave"] for a in R.pendientes(e)] == ["telefono-falta"], "sin teléfono: no sigue y un aviso")
e2, _ = R.evaluar(e, SIN, t + H)
check(len(R.pendientes(e2)) == 1, "si el aviso no se envió, vuelve a salir; no se acumula")
e3 = R.marcar_avisado(e2, "telefono-falta")
check(R.pendientes(R.evaluar(e3, SIN, t + 2 * H)[0]) == [], "ya avisado: silencio mientras siga faltando")
e4, seguir = R.evaluar(e3, LISTO, t + 3 * H)
check(seguir and [a["clave"] for a in R.pendientes(e4)] == ["telefono-vuelve"], "al volver: sigue y un aviso")
check(R.pendientes(R.evaluar(R.marcar_avisado(e4, "telefono-vuelve"), LISTO, t + 4 * H)[0]) == [], "y luego silencio")
check(R.pendientes(R.evaluar(e, LISTO, t + H)[0]) == [], "si vuelve antes de haber avisado, no se avisa de nada")
check("bloqueado" in R.motivo_telefono(BLOQ) and "apagada" in R.motivo_telefono(APAGADO)
      and "conectado" in R.motivo_telefono(SIN), "el aviso dice qué le pasa al teléfono")
```

Más estas, cada una con su `check`:
  - `leer` de un archivo con `{"a":` y de uno vacío devuelve `{}`.
  - Tras `pausar(…, "instagram", "CAPTCHA", t)`, `ritmo estado` da `pausadas == ["instagram"]` y `seguir` es `True`; con las dos redes en pausa, `seguir` es `False`. Pausar dos veces deja un solo aviso. `reanudar` la quita.
  - `anotar_reserva(…, 223, t)` deja un aviso, repetirlo no añade otro y `anotar_reserva(…, 224, t)` no deja ninguno.
  - `ritmo avisado --via mac` con `osascript` sustituido por uno que falla: sale con 4 y el aviso sigue pendiente.

- [ ] **Step 2:** Corre la suite. Esperado: falla al importar `labkit.ritmo`.
- [ ] **Step 3:** Implementa. Textos de los avisos: «Sabiduría: no publico, el teléfono no está disponible (MOTIVO).», «Sabiduría: el teléfono ha vuelto, retomo las frases.», «Sabiduría: RED en pausa (MOTIVO). Dime «reanuda RED» cuando esté resuelto.» y «Sabiduría: quedan N frases sin publicar, menos de 14 días.» `sitio elegir` llama a `anotar_reserva` con `quedan`.
- [ ] **Step 4:** Corre la suite. Esperado: pasa. Corre también `.venv/bin/python experiments/media-lab/lab.py ritmo estado` con el teléfono conectado. Esperado: salida 0, `avisos: []`.
- [ ] **Step 5:** Commit: `ritmo: estado del teléfono, avisos sin repetir y redes en pausa`

### Task 5: El encargo de cada hora

**Files:** Create `experiments/media-lab/ritmo/frase-prompt.md`; Test: `seccion_ritmo`

**Interfaces:** Consumes los comandos de las tareas 3 y 4 y los pasos `sitio compartir|musica|enlace|pie|publicar|verificar|descartar`.

- [ ] **Step 1: Prueba que falla.** Lee el encargo y comprueba:

```python
for f in ("lab.py ritmo estado", "lock-tomar --dueno sitio --nuevo", "sitio elegir", "PushNotification", "--via mac",
          "ritmo pausar", "ritmo fin", "VERDICT: PASS", "run_in_background: false", "lock-soltar --dueno sitio",
          "visual-qa-gate.md"):
    check(f in texto, f"el encargo de la frase menciona {f}")
for f in ("sitio cola", "tiktok", "linkedin", "--superficie reel"):
    check(f not in texto.lower(), f"el encargo de la frase no usa {f}")
```

- [ ] **Step 2:** Corre la suite. Esperado: falla porque el archivo no existe.
- [ ] **Step 3:** Escribe el encargo a partir de `sitio-instagram/ciclo-prompt.md`: copia sus reglas, comandos, revisión y salidas de error de `feed`, `story` y `threads`, y nada del resto. Orden fijo:
  1. `ritmo estado`. Envía cada aviso con la herramienta PushNotification y márcalo con `--via push`; si la herramienta falla o no está, `--via mac`. Si `seguir` es false, `ritmo fin --resultado saltado` y termina sin tomar el cerrojo.
  2. `lock-tomar --dueno sitio --nuevo`. Con salida 3, `ritmo fin --resultado saltado` y termina **sin** soltar el cerrojo.
  3. `sitio elegir`.
  4. `feed`, `story`, `threads`, saltando los de una red en pausa (`feed` y `story` son de Instagram). Un fallo en un formato no impide el siguiente, salvo error del teléfono.
  5. Commit y push del registro, como en el ciclo antiguo, si salió algo.
  6. `lock-soltar --dueno sitio` y `ritmo fin`.

  Con `CuentaAjena` o un CAPTCHA: descarta el borrador si se puede, `ritmo pausar` esa red y sigue con la otra. Si un paso cae por el teléfono, vuelve a correr `ritmo estado` para que salga el aviso.
- [ ] **Step 4:** Corre la suite. Esperado: pasa.
- [ ] **Step 5:** Commit: `ritmo: encargo de la frase de cada hora`

### Task 6: Un ciclo real, supervisado

**Files:** ninguno, salvo arreglos con su prueba

- [ ] **Step 1: Aviso sin teléfono.** `MEDIA_LAB_SERIAL=NOEXISTE .venv/bin/python experiments/media-lab/lab.py ritmo estado`: salida 4 y un aviso. Envíalo por PushNotification y márcalo. Repite: `avisos: []`. Sin la variable: `telefono-vuelve`. Envíalo y márcalo. El usuario confirma que recibió los dos.
- [ ] **Step 2: Ciclo completo.** Con el teléfono desbloqueado y el cerrojo libre, sigue `frase-prompt.md` al pie de la letra en la sesión que construye. **Publica de verdad.**
- [ ] **Step 3: Comprueba.** En `registro.jsonl`, tres líneas con el mismo slug (`feed`, `story`, `threads`). En la salida de `sitio pie` del feed, Facebook encendido y Threads apagado. En el perfil de Threads, la frase una sola vez. En la Página de Facebook, la foto.
- [ ] **Step 4:** Si algo falla, arréglalo con su prueba y repite con otra frase. No sigas a la tarea 7 sin un ciclo completo bueno.

### Task 7: Arranque

**Files:** Modify `experiments/media-lab/historias-y-reels-desde-el-sitio.md` (sección corta: qué corre ahora, cómo pausarlo y cómo reanudar una red)

- [ ] **Step 1: Pantalla.** `adb -s R5CXB1AWYNF shell settings get global stay_on_while_plugged_in` debe dar un número distinto de 0. Si da 0, para: lo activa el usuario en Opciones de desarrollador, nunca este plan.
- [ ] **Step 2: Permisos.** Todos los comandos del encargo deben estar en `.claude/settings.local.json`; ya cubre `lab.py *`, `git add experiments/media-lab/*`, `git commit *`, fetch, rebase y push. Si `PushNotification` pide permiso, el usuario decide si añadirlo.
- [ ] **Step 3: GitHub.** `gh workflow disable publicar` y `gh workflow disable hilos`. Comprueba con `gh workflow list --all` que ambos dicen `disabled_manually`. Para volver: `gh workflow enable`.
- [ ] **Step 4: Tarea programada.** Crea `sabiduria-frase-hora` con cron `0 8-23 * * *` y el Mac en `America/Mexico_City`. Su texto solo manda leer y seguir `frase-prompt.md`, como `sabiduria-sitio-instagram-a`. La app puede retrasar cada inicio hasta unos 15 minutos.
- [ ] **Step 5: Primera ejecución.** Lánzala con «ejecutar ahora» y comprueba que termina sin pedir permisos.
- [ ] **Step 6:** Commit de la guía: `ritmo: arranca la frase de cada hora`
- [ ] **Step 7: Al día siguiente.** `ritmo/bitacora.jsonl` debe tener 16 horas publicadas o explicadas, y `registro.jsonl` ninguna frase repetida. Anota también cuánto límite de uso gastó el día, para decidir el ritmo de la fábrica de la fase 2.
