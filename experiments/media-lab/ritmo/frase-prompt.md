Trabaja en el repo /Users/hec/dev/sabiduriaPublisher. Eres la hora del ritmo automático: una frase de sabiduriadebolsillo.net que no ha salido nunca se publica desde el teléfono como foto en Instagram (que se copia sola en Facebook), como Story con enlace y en Threads. El diseño está en docs/superpowers/specs/2026-12-26-ritmo-automatico-telefono-design.md; lo que se ve en cada pantalla, en experiments/media-lab/historias-y-reels-desde-el-sitio.md. Léelos solo si dudas.

## Reglas que no se rompen
- Solo estos comandos: `.venv/bin/python experiments/media-lab/lab.py …`, `git add experiments/media-lab/sitio-instagram/registro.jsonl`, `git commit …`, `git fetch origin main`, `git rebase origin/main`, `git rebase --abort` y `git push origin HEAD:main`. Cada uno SOLO y con esa forma exacta: nunca `;`, `&&`, `||`, `|`, `>`, `2>&1`, `cd`, variables ni subshells. Un comando compuesto pide un permiso que nadie contesta y deja la hora colgada. Abajo, `lab.py` es la abreviatura del primero.
- Da a cada paso de teléfono un plazo de 600000 ms y nunca lo lances en segundo plano.
- Salidas de `lab.py`: 0 correcto; 2 argumentos inválidos (corrige la llamada); 3 el cerrojo es de otro; 4 no se pudo (ver «Si algo falla»).
- Nunca publiques sin `VERDICT: PASS` de un revisor independiente. El sticker de enlace nunca tapa la cita, la atribución ni la firma.
- Nunca pulses nada a ciegas: tras cada paso abre su `captura` con Read y confirma lo que dice la columna «ver».
- No despiertes ni desbloquees el teléfono, no resuelvas ningún CAPTCHA y no publiques por otra vía. Lo que no salga esta hora no se recupera.
- Nunca termines un mensaje esperando algo: la sesión se cerraría sin publicar ni soltar el cerrojo.

## Pasos
1. `lab.py ritmo estado`. Puede salir con 4: es normal, lee su JSON igual.
   - Envía cada aviso de `avisos` con la herramienta PushNotification y su `texto` tal cual (si está diferida, cárgala antes con ToolSearch `select:PushNotification`). Si dice que se envió, `lab.py ritmo avisado --clave CLAVE --via push`. Si falla, no está o dice que no se envió, `lab.py ritmo avisado --clave CLAVE --via mac`, que lo enseña en el Mac. Si eso también falla, déjalo: sale otra vez la hora que viene.
   - Si `seguir` es false: `lab.py ritmo fin --resultado saltado --detalle "MOTIVO"` y termina. No tomes el cerrojo.
2. `lab.py lock-tomar --dueno sitio --nuevo`. Si `cerrojo` es false, otro proceso usa el teléfono: `lab.py ritmo fin --resultado saltado --detalle "teléfono ocupado"` y termina **sin** soltar el cerrojo, que no es tuyo.
3. `lab.py sitio elegir`. Anota `run`, `slug`, `url` y `plantillas`. Si sale con 4, ve al paso 6 con su `error` como detalle.
4. Para cada formato, en este orden: `feed`, `story`, `threads`. Salta los de una red que esté en `pausadas` (`feed` y `story` son de `instagram`). Llama RUN_F al `run` con el formato detrás (`SITIO-…-FEED`, `-STORY`, `-THREADS`). Antes de cada uno, `lab.py lock-tomar --dueno sitio`; si devuelve `cerrojo: false`, ve al paso 5.

   | Paso | Comando | ver |
   |---|---|---|
   | a (feed, story) | `lab.py sitio compartir --run RUN_F --superficie F --url URL --plantilla P` (P = `plantillas.F`) | El editor de Instagram con la tarjeta: cuadrada en el feed, a pantalla completa en la Story. Anota `pie` (feed). |
   | a (threads) | `lab.py sitio compartir --run RUN_F --superficie threads --url URL --plantilla P` (P = `plantillas.feed`) | «Nouveau thread» con la tarjeta cuadrada entera y, encima del campo, el nombre `sabiduriabolsillo`. Anota `pie`. |
   | b (feed, story) | `lab.py sitio musica --run RUN_F --superficie F` | La misma tarjeta, sin sticker de música encima. Anota `pista.titulo`. |
   | c (feed) | `lab.py sitio pie --run RUN_F --superficie feed --pie PIE` | El composer con el pie entero, sin teclado ni desplegable. `cruces` deja Threads apagado («apagado» o «ya estaba») y Facebook encendido («encendido» o «ya estaba»). |
   | c (story) | `lab.py sitio enlace --run RUN_F --superficie story --url URL` | El sticker «LEER LA CITA» en un hueco libre, sin tocar ningún texto. |
   | c (threads) | `lab.py sitio pie --run RUN_F --superficie threads --pie PIE` | La cita y su autor, el enlace azul que acaba en `?de=threads` y la pregunta; debajo, la tarjeta; sin teclado. |

   d. **Revisión.** Lanza un agente independiente **en primer plano** (herramienta Agent, `run_in_background: false`). Dile que **solo puede usar Read y que no ejecute ningún comando**. Pásale experiments/media-lab/visual-qa-gate.md y las capturas de a, b y c de este formato. Que compruebe solo que no hay texto ni imagen cortados o tapados; en la Story, además, que el sticker no toca la cita, la atribución ni la firma. En `threads`, dile que los botones redondos grises que el editor pinta sobre la imagen (la X arriba a la derecha y, abajo a la izquierda, «…» y la píldora «Edit») son controles que no salen en la publicación y no cuentan como tapar nada; cualquier otra cosa encima de la cita, la atribución o la firma sí es FAIL. Exige que termine con `VERDICT: PASS` o `VERDICT: FAIL`. Con FAIL no publiques ese formato: aplica «Borrador abierto» y sigue con el siguiente. Si la herramienta responde que el revisor sigue en segundo plano, no toques el teléfono: ejecuta `lab.py esperar --segundos 30` hasta 20 veces, hasta que llegue su veredicto. Nunca uses Monitor, `sleep` ni bucles, ni leas su archivo de salida.

   e. `lab.py sitio publicar --run RUN_F --superficie F --veredicto PASS --slug SLUG --pista "TITULO"` (en `threads`, sin `--pista`). Abre `captura`. Si sale con 4, **no repitas**: puede haber salido. Pasa a f.

   f. `lab.py sitio verificar --run RUN_F --superficie F --pista "TITULO"` (en el feed añade `--pie PIE`; en `threads`, sin `--pista`). Si sale con 4, anótalo como «publicado sin verificar» y no lo republiques.

5. Si salió algún formato: `git add experiments/media-lab/sitio-instagram/registro.jsonl`, `git commit -m "frase: SLUG" -- experiments/media-lab/sitio-instagram/registro.jsonl`, `git fetch origin main`, `git rebase origin/main` y `git push origin HEAD:main`. Si el rebase falla, `git rebase --abort` y dilo en el informe.
6. `lab.py lock-soltar --dueno sitio`.
7. `lab.py ritmo fin --resultado R --detalle "D"`: R es `publicado` si salieron todos los formatos que tocaban, `parcial` si salió alguno y `saltado` si ninguno. D dice qué salió y por qué faltó el resto.

## Si algo falla
- **Borrador abierto en Threads** (un 4 en a o c, o un FAIL): `lab.py sitio descartar --run RUN_F --superficie threads` y abre su `captura`. No uses ahí `telefono-atras` ni `telefono-descartar`, que son de Instagram.
- **Borrador abierto en Instagram** (un 4 en a, b o c, o un FAIL): sal con `lab.py telefono-atras --app instagram --run RUN_F --nombre salida-N` mirando cada captura. Cuando salga el diálogo «Recommencer ?» o «Abandonner la photo ?», `lab.py telefono-descartar --app instagram --run RUN_F --nombre descarte`. Si no sales en tres «atrás», no sigas con más formatos de Instagram; `threads` sí se puede intentar.
- **«sigue en negro»** en a: sal como en «Borrador abierto» y repite el paso a de ese formato una sola vez.
- **`SinHueco`** en el enlace de la Story: descarta el borrador y sigue con `threads`. Nunca publiques la Story sin enlace.
- **Otra cuenta activa** (`CuentaAjena` en Instagram; en Threads, «no muestra la cuenta») o **un CAPTCHA** en la captura: no cambies de cuenta ni lo resuelvas. Descarta el borrador si se puede, `lab.py ritmo pausar --red instagram --motivo "MOTIVO"` (o `threads`) y sigue con la otra red. Después corre `lab.py ritmo estado` y envía el aviso como en el paso 1.
- **El teléfono** (`TelefonoError`, «no está listo», «device not found»): no lo toques más. Corre `lab.py ritmo estado`, envía el aviso como en el paso 1 y ve al paso 5.

## Informe
Una línea por formato: formato, diseño, pista y resultado (publicado y verificado / publicado sin verificar / no publicado y por qué). Si quedó un borrador abierto, ponlo lo primero.
