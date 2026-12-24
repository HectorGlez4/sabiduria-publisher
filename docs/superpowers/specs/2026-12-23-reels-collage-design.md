# Plantilla «collage» para los reels narrados

Fecha: 2026-12-23. Estado: aprobado por el usuario el 2026-12-23. Tamaño: proyecto.
Amplía `2026-11-19-reels-narrados-design.md`; lo que aquí no se cambia sigue como allí.

## Intención

Los reels narrados actuales son texto sobre fondo liso, y el usuario ve los reels hechos con IA de otras
cuentas «bastante superiores». El 23 de diciembre eligió el collage de papel y aprobó escena a escena un
reel de prueba (Frankl/Nietzsche, 30,2 s, `experiments/media-lab/results/collage-prueba/`). Está hecho a
mano: sus tiempos y posiciones solo sirven para esa cita. Este proyecto lo convierte en un diseño más del
constructor, para que otra cita verificada salga con el mismo acabado sin volver a programarlo.

## Objetivos

- `lab.py narrado construir` produce un reel collage a partir de `guion.json` y unas figuras aprobadas.
- El de Frankl/Nietzsche, reconstruido así, queda a la altura del hecho a mano a juicio del usuario.
- Una segunda cita sale sin tocar el código, solo con su guion y sus figuras.
- Todos los controles actuales siguen en vigor, con el mismo rigor.

## Fuera de alcance

- Publicar, programar una rutina diaria o tocar los pasos del móvil.
- Música. El diseño anterior publica el Reel con su audio original y ningún paso añade una pista;
  cambiarlo es una decisión aparte.
- Vídeo generado, 3D, voz de pago y versiones distintas para TikTok o Shorts.
- Retirar los diseños `papel`, `tinta` y `siena`: siguen igual.
- Arreglar `codex_rescate.py`.

## Lo que no puede pasar

- Que la imagen afirme algo que la pieza no dice: una cita verdadera con su autor tachado, o un retrato
  inventado presentado como el de una persona real.
- Que un tema de dolor reciba golpes, rebotes o adornos.
- Que un efecto de sonido tape una palabra.
- Que se rebaje un control para que un reel pase.

## Enfoques

- **A. Un diseño más dentro del constructor (recomendado).** `diseno: "collage"` elige otro generador de
  página; guion, voz, tiempos, controles, informe y publicación son los que ya existen. Contra: las escenas
  se ajustan a unos moldes, y un gesto único exige añadir un molde.
- **B. Copiar el proyecto de prueba y adaptarlo a mano en cada cita.** Máxima libertad y nada que programar.
  Contra: horas por reel, sin controles comunes ni posibilidad de automatizarlo.
- **C. Que un agente escriba la animación completa de cada reel.** Más variedad. Contra: calidad irregular,
  cada resultado es código nuevo que revisar y dos construcciones de la misma cita no coinciden.

Se recomienda A: lo que costó en la prueba fue la forma de las escenas, que se repite; lo que cambia de
una cita a otra son textos, tiempos y figuras, y eso ya son datos.

## Diseño

### 1. Guion

Se mantienen los seis tipos de escena y el límite de 5 a 7. Solo con `diseno: "collage"` se añade:

- `figura`: id de una figura (en `tachado`, `nombre_ano` y `texto`). En `contraste`, `figura_claro` y
  `figura_oscuro`. Opcional: sin ella, la escena lleva solo papel y texto.
- `decorado`: lista de decorados que acompañan a la figura, p. ej. `["sol", "alambrada"]`. En `contraste` se
  aplica a la mitad oscura.
- `tono`: `normal` (por defecto) o `sobrio`, por escena.
- `pantalla.rotulos` (opcional, en `tachado`, `nombre_ano`, `texto` y `contraste`): los papelitos que salen al
  ritmo de la voz, en orden, p. ej. `["Esta", "frase", "NO", "es de", "Viktor", "Frankl"]`. Juntos deben decir
  la `voz` palabra por palabra. Con `rotulos`, los demás campos se ven en los objetos de la escena (etiqueta,
  cifras del año) y no se repiten. `pantalla.destacar` lista los rótulos que van en color.
- `pantalla.ano` pasa a ser opcional en `nombre_ano`: hay autores sin fecha verificada, como Píndaro.

Los demás diseños rechazan estos campos. La pantalla sigue saliendo solo de `pantalla`,
nunca de `voz`; los rótulos pasan los mismos controles que cualquier otro texto.

### 2. Moldes de escena

| Tipo | Qué se ve | Movimiento |
|---|---|---|
| `tachado` | Hoja con la cita y etiqueta amarilla con el nombre falso | Una mano arranca la etiqueta; cae el sello «¿DE QUIÉN?» |
| `cita` | La misma hoja si viene tras `tachado`; si no, una hoja nueva | Un rotulador marca cada palabra cuando se oye |
| `nombre_ano` | Fondo de color, disco, figura, etiqueta con el nombre | El año, si lo hay, entra cifra a cifra; si no, solo la etiqueta |
| `texto` | Continúa el decorado de la escena anterior con otro rótulo | Fundido; si el decorado tiene un gesto propio, ocurre aquí |
| `contraste` | Una mitad clara y otra oscura, cada una con su figura | La hoja oscura rasgada entra por la derecha |
| `pregunta` | Vuelve la hoja, con la etiqueta en blanco | Se dibuja la línea vacía; entra la firma |

- «¿DE QUIÉN?» es texto fijo de la plantilla, como la firma.
- **Primer fotograma:** ya lleva texto completo, porque es la portada.
- **Paletas:** verde azulado para la hoja, terracota para el primer `nombre_ano`, azul noche para `sobrio` y
  para la mitad oscura. Si hay dos `nombre_ano` normales seguidos, el segundo usa verde azulado.
- **`sobrio`:** solo fundidos y desplazamientos lentos; sin sellos, golpes, rebotes ni efectos de impacto.
- **Pausas:** tras un `tachado` hay 1,3 s antes de la frase siguiente, para que el gesto de arrancar y el
  sello no pisen la voz (en la prueba duraban eso). El resto de huecos es el actual, y el total sigue en 25–40 s.
- **Tiempos:** cada rótulo o campo entra cuando la voz dice su primera palabra, según Whisper sobre el wav de esa
  frase. Si un campo no se oye tal cual, entra repartido por la duración de la frase y el informe lo anota.
- **Tamaños:** los textos se ajustan a su papel por medida. Si no caben ni al mínimo legible, `NoCabe`.

### 3. La hoja con etiqueta no puede mentir

`tachado` en collage enseña `core.quote.text` junto a un nombre arrancado, es decir, afirma que esa cita no
es de esa persona. Es verdad solo si a esa persona se le atribuye **ese texto**. Dos
ejemplos reales de lo contrario:

- Darwin (`2026-10-04-extra88`): la cita verificada sí es suya; la falsa es otra.
- Píndaro (`2026-10-17-extra82`): a Nietzsche se le atribuye «Llega a ser el que eres», no la frase entera.

El control automático rechaza un nombre que aparezca en `core.quote.author`: detiene el primer caso, no el
segundo. Por eso, en collage, `tachado` exige además que el id esté en `narrados/etiqueta_arrancada.json`, una
lista cerrada que empieza solo con `2026-08-23-tarde`. Las demás abren con `texto` o `cita` y la figura.

### 4. Figuras y decorados

- **Figura:** recorte con fondo transparente en `narrados/figuras/<id>.png`, con una entrada en
  `narrados/figuras/figuras.json`: qué muestra, de quién, origen, instrucciones usadas, `sha256`,
  `aprobada_por` y `fecha`. Se reutilizan entre reels.
- **Decorado:** papel dibujado por código. Lista cerrada en la primera versión: `sol` y `alambrada`.
  `alambrada` se abre en una escena `texto` y está quieta en las demás; solo se admite en escenas de tono
  `sobrio` o en la mitad oscura de un `contraste`, que siempre se anima como sobria.
- **Piezas fijas de la plantilla:** la mano, los libros, el tintero y la textura de fondo son imágenes de la
  prueba, no dibujos por código. Se guardan con la plantilla y no necesitan nueva aprobación.
- El constructor **no genera imágenes ni sale a la red**. Si falta una figura, no está aprobada o su `sha256`
  no coincide, se detiene antes de sintetizar la voz (fase nueva `figuras`) y lista lo que falta.
- Las figuras se generan aparte, en una sesión con el conector de Canva, sobre fondo verde; un comando
  `lab.py narrado figura --id ID --imagen RUTA` recorta, reduce y crea la entrada **sin aprobar**.
- **Aprobación:** cada figura nueva la mira y aprueba el usuario, como los nombres de la pronunciación. Las de Nietzsche y
  Frankl de la prueba entran ya como aprobadas (documento aprobado el 2026-12-23).
- **Personas:** retrato grabado solo de quien murió hace más de 100 años y tiene un aspecto documentado
  (Nietzsche: bigote, sin barba). En los demás casos, silueta anónima de espaldas o un objeto. Nunca se
  parte de una foto real. Sin letras, banderas ni insignias en la imagen.

### 5. Texturas

Los papeles y bordes rasgados se crean por código con semilla fija, a partir de los scripts de la prueba y de
la textura de fondo. Se generan una vez y se guardan como parte de la plantilla, porque construir no debe depender de
numpy. Los papeles de los rótulos se estiran a la medida del texto sin deformar el borde rasgado.

### 6. Sonido

- Efectos creados por código (roce, rasgado, golpe de papel, viento), sin archivos de terceros.
- Suenan en los huecos entre frases. Si uno coincide con la voz, queda al menos 18 dB por debajo de ella.
- La mezcla completa se normaliza como hoy: −16 LUFS, pico −1,5 dB.

### 7. Controles

- Todos los actuales siguen, sin excepciones. El de zona segura exige **cero avisos**: el texto debe quedar
  en x 120–780, y 288–1248. El reel de prueba no lo cumple (rótulos de Nietzsche, del contraste y de la
  pregunta), así que la plantilla estrecha y recoloca textos. Las figuras y el papel sí pueden salirse.
- La ida y vuelta de la voz transcribe solo hasta 0,3 s después de la última frase: en la prueba, Whisper
  inventó una frase en el silencio final. El tramo recortado no puede contener voz, porque el constructor
  sabe dónde acaba cada wav.
- Nuevos: los de la sección 3, el de figuras, el de `rotulos` contra la `voz` y el de `alambrada`.
- `hoja.jpg` pasa a llevar dos capturas por escena, porque en collage importa también el gesto a medias.
- El mp4 final no pasa de 30 MB, el límite para enviarlo al móvil del usuario; el de la prueba pesa 53. Se
  comprime tras el render y antes de medir el audio y calcular el `sha256`.

### 8. Pruebas

Se añaden a `tests/test_narrados.py` las partes puras: campos nuevos del guion, regla de la sección 3,
manifiesto de figuras, instantes de entrada, HTML de cada molde y recorte de la ida y vuelta. Los HTML de
`papel`, `tinta` y `siena` deben quedar idénticos byte a byte a los de hoy.

## Fases

1. **Plantilla.** Generador, texturas, sonido, figuras y controles. Se reconstruye `2026-08-23-tarde` y el
   usuario lo compara con el hecho a mano. Se construye en una raíz
   temporal, con copia de la pieza y otro guion: el `guion.json` y el `build` actuales no se tocan hasta que él decida.
2. **Prueba con otra cita.** `2026-10-17-extra82`, de Píndaro. Pone a prueba lo que la primera no toca: abre
   con `texto` y la figura de Nietzsche («Llega a ser el que eres suele atribuirse a Nietzsche») y presenta a un
   autor sin año. Pide una o dos figuras nuevas. Si obliga a tocar el código, el molde se corrige antes de seguir.
3. **Decidir** con los dos reels delante si collage pasa a ser el diseño habitual, y publicar el primero con
   el usuario mirando, por el proceso ya existente.

## Límites conocidos

- La apertura de la etiqueta arrancada, la más vistosa, hoy solo es segura para una de las 11 candidatas: la de
  Frankl. Las demás hay que mirarlas una a una antes de añadirlas a la lista. Por eso la apertura con `texto` y
  figura tiene que funcionar igual de bien, y la fase 2 la juzga.
- La cita de Birri supera el máximo de 200 caracteres del constructor y no se puede hacer entera.
- Un reel de plantilla será algo menos singular que uno hecho a mano.
- Cada cita cuesta unas pocas imágenes de la cuenta de Canva del usuario, más su aprobación.

## Decidido por el usuario

- Estilo collage de papel y las cinco escenas de la prueba.
- Tono sobrio, con Frankl de espaldas, para los campos de concentración.
- El vídeo collage no lleva el aviso «Voz sintética» (23 de diciembre). El aviso sigue en el pie de la publicación,
  y la etiqueta de IA de cada red sigue activada.
- Publicar el reel de Frankl en Instagram, LinkedIn y TikTok cuando esté aprobado, en un plan aparte.
- La voz dice la cita, después del sello «¿DE QUIÉN?» y antes de Nietzsche.

## Propuesto por Claude y aprobado con este documento

- Enfoque A.
- Aprobación humana de cada figura nueva.
- Retratos solo a partir de 100 años de la muerte; silueta u objeto en lo demás.
- Mantener el control de márgenes estricto aunque obligue a textos más estrechos que en la prueba.
- Píndaro como segunda cita, con otra apertura.
- La lista cerrada de piezas que pueden usar la etiqueta arrancada.

## A criterio de quien lo construya

Reparto en módulos, curvas y duraciones exactas, formato y tamaño de las imágenes guardadas, y cómo se
ajusta el papel a su texto.
