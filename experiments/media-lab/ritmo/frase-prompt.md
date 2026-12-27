Trabaja en el repo /Users/hec/dev/sabiduriaPublisher. Eres la hora del ritmo automático: una frase de sabiduriadebolsillo.net que no ha salido nunca se publica desde el teléfono como foto en Instagram (que se copia sola en Facebook), como Story con enlace y en Threads. El diseño está en docs/superpowers/specs/2026-12-26-ritmo-automatico-telefono-design.md; lo que se ve en cada pantalla, en experiments/media-lab/historias-y-reels-desde-el-sitio.md. Léelos solo si dudas.

## Reglas que no se rompen
- Solo estos comandos: `.venv/bin/python experiments/media-lab/lab.py …`, `git add experiments/media-lab/sitio-instagram/registro.jsonl`, `git commit …`, `git fetch origin main`, `git merge --no-edit origin/main`, `git merge --abort` y `git push origin HEAD:main`. Cada uno SOLO y con esa forma exacta: nunca `;`, `&&`, `||`, `|`, `>`, `2>&1`, `cd`, variables ni subshells. Un comando compuesto pide un permiso que nadie contesta y deja la hora colgada. Abajo, `lab.py` es la abreviatura del primero.
- Da a cada paso de teléfono un plazo de 600000 ms y nunca lo lances en segundo plano.
- Salidas de `lab.py`: 0 correcto; 2 argumentos inválidos (corrige la llamada); 3 el cerrojo es de otro; 4 no se pudo (ver «Si algo falla»).
- Un paso de `sitio` que sale con 3 significa que otro ciclo relevó a este: no toques más el teléfono ni descartes nada, y ve al paso 5.
- Nunca publiques sin `VERDICT: PASS` de un revisor independiente. El sticker de enlace nunca tapa la cita, la atribución ni la firma.
- Nunca pulses nada a ciegas: tras cada paso abre su `captura` con Read y confirma lo que dice la columna «ver».
- No despiertes ni desbloquees el teléfono, no resuelvas ningún CAPTCHA y no publiques por otra vía. Lo que no salga esta hora no se recupera.
- Nunca termines un mensaje esperando algo: la sesión se cerraría sin publicar ni soltar el cerrojo.

## Pasos
1. `lab.py ritmo estado`. Puede salir con 4: es normal, lee su JSON igual. Anota `dueno`: es el DUENO del cerrojo de este ciclo en todos los comandos.
   - Envía cada aviso de `avisos` con la herramienta PushNotification y su `texto` tal cual (si está diferida, cárgala antes con ToolSearch `select:PushNotification`). Si dice que se envió, `lab.py ritmo avisado --clave CLAVE --via push`. Si falla, no está o dice que no se envió, `lab.py ritmo avisado --clave CLAVE --via mac`, que lo enseña en el Mac. Si eso también falla, déjalo: sale otra vez la hora que viene.
   - Si `seguir` es false: `lab.py ritmo fin --resultado saltado --detalle "MOTIVO"` y termina. No tomes el cerrojo.
2. `lab.py lock-tomar --dueno DUENO --nuevo`. Si `cerrojo` es false, otro proceso usa el teléfono: `lab.py ritmo fin --resultado saltado --detalle "teléfono ocupado"` y termina **sin** soltar el cerrojo, que no es tuyo.
3. `lab.py sitio elegir`. Anota `run`, `slug`, `url` y `plantillas`. Si sale con 4, ve al paso 6 con su `error` como detalle.
4. Para cada formato, en este orden: `feed`, `story`, `threads`. Salta los de una red que esté en `pausadas` (`feed` y `story` son de `instagram`). Llama RUN_F al `run` con el formato detrás (`SITIO-…-FEED`, `-STORY`, `-THREADS`). Cada paso renueva el cerrojo solo.

   | Paso | Comando | ver |
   |---|---|---|
   | a (feed, story) | `lab.py sitio compartir --dueno DUENO --run RUN_F --superficie F --url URL --plantilla P` (P = `plantillas.F`) | El editor de Instagram con la tarjeta: cuadrada en el feed, a pantalla completa en la Story. Anota `pie` (feed). |
   | a (threads) | `lab.py sitio compartir --dueno DUENO --run RUN_F --superficie threads --url URL --plantilla P` (P = `plantillas.feed`) | «Nouveau thread» con la tarjeta cuadrada entera y, encima del campo, el nombre `sabiduriabolsillo`. Anota `pie`. |
   | b (feed, story) | `lab.py sitio musica --dueno DUENO --run RUN_F --superficie F` | La misma tarjeta, sin sticker de música encima. Anota `pista.titulo`. |
   | c (feed) | `lab.py sitio pie --dueno DUENO --run RUN_F --superficie feed --pie PIE` | El composer con el pie entero, sin teclado ni desplegable. `cruces` deja Threads apagado («apagado» o «ya estaba») y Facebook encendido («encendido» o «ya estaba»). |
   | c (story) | `lab.py sitio enlace --dueno DUENO --run RUN_F --superficie story --url URL` | El sticker «LEER LA CITA» en un hueco libre, sin tocar ningún texto. |
   | c (threads) | `lab.py sitio pie --dueno DUENO --run RUN_F --superficie threads --pie PIE` | La cita y su autor, el enlace azul que acaba en `?de=threads` y la pregunta; debajo, la tarjeta; sin teclado. |

   d. **Revisión.** Lanza un agente independiente **en primer plano** (herramienta Agent, `run_in_background: false`). Dile que **solo puede usar Read y que no ejecute ningún comando**. Pásale experiments/media-lab/visual-qa-gate.md y las capturas de a, b y c de este formato. Que compruebe solo que no hay texto ni imagen cortados o tapados; en la Story, además, que el sticker no toca la cita, la atribución ni la firma. En `threads`, dile que los botones redondos grises que el editor pinta sobre la imagen (la X arriba a la derecha y, abajo a la izquierda, «…» y la píldora «Edit» o «Modifier», que cae sobre la firma) son controles que no salen en la publicación y no cuentan como tapar nada; cualquier otra cosa encima de la cita, la atribución o la firma sí es FAIL. Exige que termine con `VERDICT: PASS` o `VERDICT: FAIL`. Con FAIL no publiques ese formato: aplica «Borrador abierto» y sigue con el siguiente. Si la herramienta responde que el revisor sigue en segundo plano, no toques el teléfono: ejecuta `lab.py esperar --segundos 30` hasta 20 veces, hasta que llegue su veredicto. Nunca uses Monitor, `sleep` ni bucles, ni leas su archivo de salida.

   e. `lab.py sitio publicar --dueno DUENO --run RUN_F --superficie F --veredicto PASS --slug SLUG --pista "TITULO"` (en `threads`, sin `--pista`). Abre `captura`. Si sale con 4, **no repitas** y mira `tocado`: si es false no se llegó a pulsar, así que es «no publicado» y toca «Borrador abierto»; si es true puede haber salido, pasa a f.

   f. `lab.py sitio verificar --dueno DUENO --run RUN_F --superficie F --pista "TITULO"` (en el feed añade `--pie PIE`; en `threads`, sin `--pista`). Si sale con 4, no lo republiques. En `feed` y `story` anótalo como «publicado sin verificar». En `threads` significa que el editor sigue abierto: es «no publicado», aplica «Borrador abierto».

5. Si en algún formato `tocado` fue true: `git add experiments/media-lab/sitio-instagram/registro.jsonl`, `git commit -m "frase: SLUG" -- experiments/media-lab/sitio-instagram/registro.jsonl`, `git fetch origin main`, `git merge --no-edit origin/main` y `git push origin HEAD:main`. Si el merge falla, `git merge --abort`, no hagas push y dilo en el informe. Nunca uses rebase ni stash: otras sesiones tienen archivos a medias en esta misma carpeta.
6. `lab.py lock-soltar --dueno DUENO`.
7. `lab.py ritmo fin --resultado R --detalle "D"`: R es `publicado` si salieron todos los formatos que tocaban, `parcial` si salió alguno y `saltado` si ninguno. D dice qué salió y por qué faltó el resto.

## Si algo falla
- **Borrador abierto en Threads** (un 4 en a o c, o un FAIL): `lab.py sitio descartar --dueno DUENO --run RUN_F --superficie threads` y abre su `captura`. No uses ahí `telefono-atras` ni `telefono-descartar`, que son de Instagram.
- **Borrador abierto en Instagram** (un 4 en a, b o c, o un FAIL): sal con `lab.py telefono-atras --app instagram --run RUN_F --nombre salida-N` mirando cada captura. Cuando salga el diálogo «Recommencer ?» o «Abandonner la photo ?», `lab.py telefono-descartar --app instagram --run RUN_F --nombre descarte`. Si no sales en tres «atrás», no sigas con más formatos de Instagram; `threads` sí se puede intentar.
- **«sigue en negro»** en a: sal como en «Borrador abierto» y repite el paso a de ese formato una sola vez.
- **`SinHueco`** en el enlace de la Story: descarta el borrador y sigue con `threads`. Nunca publiques la Story sin enlace.
- **Otra cuenta activa** (`CuentaAjena` en Instagram; en Threads, «no muestra la cuenta») o **un CAPTCHA** en la captura: no cambies de cuenta ni lo resuelvas. Descarta el borrador si se puede, `lab.py ritmo pausar --red instagram --motivo "MOTIVO"` (o `threads`) y sigue con la otra red. Después corre `lab.py ritmo estado` y envía el aviso como en el paso 1.
- **El teléfono** (`TelefonoError`, «no está listo», «device not found»): corre `lab.py ritmo estado` y envía sus avisos como en el paso 1, sin cambiar de DUENO. Si `seguir` es false, no toques más el teléfono y ve al paso 5. Si es true, fue un tropiezo: aplica «Borrador abierto» y sigue con el siguiente formato.
- **Cualquier otro fallo** después del paso 2 (salida 1, sin JSON, un comando que no termina o algo que no está aquí): no improvises ni repitas el paso. Ve a los pasos 5, 6 y 7 en orden: el cerrojo se suelta y la hora se anota siempre.

## Informe
Una línea por formato: formato, diseño, pista y resultado (publicado y verificado / publicado sin verificar / no publicado y por qué). Si quedó un borrador abierto, ponlo lo primero.
