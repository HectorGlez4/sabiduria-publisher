# Ritmo automático desde el teléfono: reels narrados y una frase por hora

Fecha: 2026-12-26. Estado: aprobado por el usuario el 2026-12-26. Tamaño: proyecto, en tres fases.
Amplía `2026-11-19-reels-narrados-design.md` y `2026-12-23-reels-collage-design.md`; lo que aquí no se cambia
sigue como allí.

## Intención

El usuario pidió (26 dic 2026): «quiero publicar un 3-4 reels por dia animados de un minuto y quiero publicar 1
frase por hora de sabiduriadebolsillo.net todo dependiente del telefono si el telefono no esta disponible solo
notificame». Preguntado por la aprobación de los reels, eligió «Todo automático».

No ha dicho qué resultado espera (alcance, seguidores o visitas). Este diseño no lo da por supuesto.

## Objetivos

- 3 reels animados y narrados al día, de 50 a 60 s, que suben a 4 cuando la reserva aguante.
- Una frase de sabiduriadebolsillo.net cada hora dentro del horario.
- **Todo el contenido, frases y reels, sale en las cinco redes:** Instagram, Facebook, Threads, LinkedIn y TikTok
  (decisión del usuario, 26 dic 2026).
- Ningún paso espera a una persona, ni para crear ni para publicar.
- Todo sale desde el teléfono. Sin teléfono no sale nada y el usuario recibe un aviso.

## Fuera de alcance

- Publicar por API, por Chrome o por GitHub Actions cuando falte el teléfono.
- Encender, desbloquear o introducir el PIN del teléfono, y cambiar sus ajustes.
- Música mezclada dentro del vídeo, voz de pago, vídeo generado. (La música de la app sí: ver la sección 4.)
- Renovar el token de Threads: publicar desde el móvil no lo necesita.
- Vaciar la cola antigua o borrar las tareas pausadas.

## Lo que no puede pasar

- Publicar dos veces el mismo reel o la misma frase.
- Un dato sin fuente, una cita mal atribuida o un retrato inventado que pase por real.
- Una aprobación automática firmada como si fuera del usuario.
- Rebajar un control para llegar al número del día. Si no hay reel bueno, ese hueco queda vacío.
- Un aviso por hora mientras el teléfono no esté.

## Enfoques considerados

- **A. Reserva aprobada por el usuario.** Era la recomendación. Más segura, a cambio de unos minutos diarios.
- **B. Todo automático (elegido por el usuario).** Un revisor independiente sustituye su visto bueno. A cambio,
  puede salir un dibujo malo o un dato mal contado que el revisor no vea.
- **C. Solo con dibujos ya aprobados.** La más rápida, pero repetitiva. Se conserva como recurso dentro de B
  para cuando Canva no deje generar.

## Diseño

### 1. Horario (hora de Ciudad de México)

Es la hora que ya usa el publicador para su cadencia. Las tareas de la app siguen el reloj del Mac: si el Mac cambia de
zona horaria, hay que ajustar sus horas.

| Qué | Cuándo |
|---|---|
| Frase | Cada hora en punto, de 08:00 a 23:00: 16 al día |
| Reel | 10:30, 14:30 y 19:30; el cuarto, a las 21:30 |
| Fábrica de reels | 4 pasadas al día, de un reel cada una, sin usar el teléfono |

- Sin publicaciones de madrugada: decisión del usuario de noviembre, por riesgo de bloqueo de las cuentas.
- El cuarto reel se activa solo tras 7 días seguidos con 4 o más reels en reserva al terminar el día. Se
  apaga si la reserva baja de 2, y vuelve con la misma condición.
- La reserva tiene un tope de 8. Con 8, la fábrica termina sin hacer nada.
- Un solo proceso usa el teléfono cada vez, con el cerrojo actual. Si está ocupado, el reel espera hasta 20
  minutos; la frase deja pasar su hora.
- Lo perdido no se acumula: una frase perdida se salta y un reel no publicado sigue en la reserva para el
  siguiente hueco. Nunca salen dos seguidos para recuperar.

### 2. La frase de cada hora

Reutiliza el ciclo `sitio` (`experiments/media-lab/sitio-instagram/ciclo-prompt.md`), con estos cambios:

- **Solo frases del sitio.** No consulta la cola antigua (`sitio cola`).
- **Cinco formatos:** foto en Instagram, Story con el sticker de enlace, Threads directo con `?de=threads`, foto en la
  Página de LinkedIn y tarjeta vertical con música en TikTok. La foto
  de Instagram se copia sola en la Página de Facebook. Su copia automática en Threads se **apaga**: con el
  directo encendido, cada frase saldría allí dos veces. Cambia la decisión del 4 de noviembre de dejar los dos
  cruces encendidos, anterior al Threads directo. El código usa hoy un solo interruptor para ambos.
- **Sin Reel de frase**, para no competir con los narrados. Se renuncia a unas 188 visualizaciones de mediana por
  Reel, medidas en noviembre, frente a 11 de la foto.
- **TikTok y LinkedIn, 16 veces al día.** El primer diseño las dejaba fuera por parecer demasiadas; el usuario decidió
  incluirlas. En noviembre TikTok sacó un CAPTCHA con un ritmo mayor. Cada red se pausa por separado: si una falla,
  las demás siguen.
- Dominio público, hasta 140 caracteres y **nunca repetida**: hoy el código solo mira 90 días y las piezas
  publicadas; pasa a mirar todo el registro y también `content/hilos_sitio.json`. Medido el 26 dic: 2.611 frases aptas
  sin usar, unos 163 días. De las 11.052 del sitio, 6.628 son «atribuidas» y no de dominio público: no se usan. Con menos de 14 días de frases, un aviso.
- La revisión visual independiente de cada captura se mantiene.

### 3. La fábrica de reels

Cada pasada hace un reel, y cada paso falla cerrado:

1. **Tema.** Se alternan dos orígenes, y si uno se agota sigue el otro. Ninguno repite un tema de reel de los
   últimos 90 días ni una cita ya usada en un reel:
   - una pieza ya publicada con cita verificada y fuentes. Quedan 129 citas distintas. Deja de exigirse que sea una
     falsa atribución (`candidatas.json`);
   - un tema original investigado por el agente, como los de Gonzalo Guerrero y Séneca, con una cita verificada en
     su fuente. Las piezas publicadas solas durarían entre 32 y 43 días.
2. **Pieza del reel.** Las tarjetas suelen dar para menos de un minuto. El agente puede ampliar con datos nuevos,
   cada uno con su fuente en `sources`. El guion sigue sin poder decir nada que la pieza no diga.
3. **Revisor de datos.** Otro agente, sin ver las razones del primero, abre cada fuente y comprueba cada afirmación
   y la cita. Un solo dato sin confirmar devuelve la pieza. Tras dos rechazos se abandona el tema.
4. **Guion.** Pasa dos controles por código antes de gastar dibujos ni voz (aprobados por el usuario el 26 dic 2026):
   - **Frases gastadas.** Una lista propia en español, editable, con los giros que suenan a IA: «no es solo X, es Y»,
     «lo que nadie te cuenta», «esto lo cambia todo» y parecidos. Se busca en la voz, los rótulos y el pie, sin
     distinguir mayúsculas ni tildes. Una coincidencia devuelve el guion con la frase señalada. La cita verificada
     queda exenta, porque no se puede retocar. Negar una atribución («Esta frase no es de…») sigue valiendo.
   - **Rotación de ganchos.** `guion.json` declara la fórmula usada, de las de `ganchos.md`. Se rechaza si falta, si no
     está en la lista o si es la misma que la del último reel que entró en la reserva. Como la reserva sale por orden,
     tampoco se repite en reels publicados seguidos.
   - La fórmula «Nadie te cuenta» se retira de `ganchos.md`, porque choca con el primer control.
   - Tras tres guiones rechazados, la pasada termina y lo anota. Nunca se afloja la lista para que uno pase.
   - No se usa la nota de ganchos de instagram-agent-skill: está hecha para inglés y no mide retención. La fórmula se
     guarda con cada reel para compararla más adelante con las métricas propias.
5. **Dibujos.** Primero los ya aprobados que encajen. Los que falten, en Canva, en láminas de cuatro.
6. **Revisor de dibujos.** Mira cada uno con las reglas actuales: sin letras, banderas ni insignias, sin halo, sin
   partir de una foto real; retrato solo de quien murió hace más de 100 años y tiene aspecto documentado.
7. **Nombres.** Para cada nombre nuevo se sintetiza una frase y Whisper la transcribe. Vale si se parece al nombre
   (≥ 0,6, el umbral actual). Tras tres grafías fallidas, el guion se reescribe sin ese nombre.
8. **Construir.** `narrado construir`, con todos sus controles, incluidos el volumen y la ida y vuelta de la voz. La
   duración pasa a exigir de 50 a 60 s para los reels de la fábrica.
9. **Revisor final.** Mira `hoja.jpg` y fotogramas del vídeo. Con PASS, el reel entra en la reserva.

**Firma de las aprobaciones.** Las automáticas se firman `revisor-automatico`, con la fecha y el veredicto. Las que ya
existen, firmadas por el usuario con su nombre o como `usuario`, siguen valiendo sin tocarlas. El agente que crea algo nunca firma su propia aprobación. `etiqueta_arrancada.json` sigue siendo
una lista del usuario: la fábrica usa `tachado` solo con las piezas que ya están en ella.

**Lo que ningún revisor hace:** escuchar. La voz la comprueban Whisper y las medidas de audio, así que una
entonación rara puede pasar.

**Si Canva se niega por límite:** se intenta con dibujos aprobados. Si no bastan, la pasada termina y guarda el
trabajo para la siguiente.

### 4. Publicar el reel

- Se toma el más antiguo de la reserva y se siguen los pasos actuales: `subir`, `abrir`, `pie`, `publicar`,
  `verificar`.
- **Instagram, Facebook y Threads** salen de una vez, dejando encendidos los cruces de Instagram, que hoy el código
  apaga. Con la etiqueta de IA activada.
- **TikTok y LinkedIn** salen también con cada reel, por sus propios pasos, que hoy solo se han hecho a mano. LinkedIn lleva la línea «Voz e imágenes
  creadas con IA.», aprobada por el usuario para Frankl, porque no se encontró etiqueta.
- **Música a volumen 1 en Instagram y TikTok** (decisión del usuario, 26 dic 2026: ayuda a que se comparta más y no
  tapa la voz). Se añade en el editor de cada app, nunca en el mp4: así cuenta como canción de la plataforma y el
  máster sirve para las demás redes.
  - Canción de tendencia, no explícita y distinta de la anterior, con las reglas de `elegir_pista`.
  - Música en **1 de 100** y audio original del vídeo en **100**. Se fija siempre, porque la app puede recordar el
    último valor o empezar en otro.
  - Antes de publicar se leen los dos volúmenes en la pantalla. Si no se pueden leer o no son 1 y 100, se quita la
    música y el reel sale solo con su voz: una canción alta estropea el reel, y que falte no.
  - La etiqueta de la canción no puede tapar rótulos ni subtítulos; lo mira el revisor de la captura.
  - Facebook y Threads reciben lo que copie Instagram. Se comprueba en el primer reel que la voz no llega silenciada.
- El registro se comitea y se sube antes de `verificar`, como protección contra duplicados.
- **«Incierto».** Hoy detiene todo hasta que mire una persona. Pasa a ser: la cita queda bloqueada para siempre, el
  vídeo se conserva, el usuario recibe un aviso y nunca se republica. La misma sesión conserva el cerrojo 15 minutos,
  para no cortar una subida, y luego mira la pantalla sin pulsar nada. Si el editor está cerrado, suelta el cerrojo y
  todo sigue. Si el editor sigue abierto o no se puede leer la pantalla, **Instagram queda en pausa** hasta que el
  usuario lo cierre; Threads continúa.

### 5. Teléfono y avisos

El teléfono es solo el SM-S721B (`R5CXB1AWYNF`), el dedicado a la IA. El código sabe usar también el SM-S918B y hoy lo
prefiere si está conectado; eso se desactiva para este ritmo, porque ese móvil muestra contactos reales del usuario. Si
falta el dedicado, cuenta como «teléfono no disponible» aunque el otro esté conectado.

Antes de cada publicación se comprueba, sin tocar nada: conectado por USB, encendido y sin bloquear.

| Situación | Qué pasa |
|---|---|
| El teléfono falta, está apagado o bloqueado | No se publica. **Un aviso** al detectarlo, con el motivo |
| Sigue faltando | Silencio |
| Vuelve | Un aviso y se retoma en el siguiente hueco |
| Otra cuenta activa que el flujo no logra corregir, o un CAPTCHA | Esa red se pausa y sale un aviso. Nunca se resuelve el CAPTCHA |
| Reel «incierto» | Un aviso, que dice si Instagram queda en pausa |
| Reserva vacía a la hora de un reel | Un aviso, uno al día como mucho |

El estado se guarda en un archivo local fuera de git, para que cada ejecución sepa si ya avisó. El aviso llega como
notificación push de Claude y, si no se puede, como notificación del Mac. Si el Mac duerme o la app está cerrada, no
corre nada y **tampoco puede haber aviso**.

### 6. Lo que se apaga

- Los workflows `publicar` y `hilos` de GitHub, al arrancar la fase 1: publican sin el teléfono. Se deshabilitan, no
  se borran. Las piezas de la cola quedan guardadas.
- Las tareas pausadas el 26 de diciembre siguen pausadas. Las nuevas son tareas distintas.

## Fases

1. **Frases y avisos.** Ciclo de cinco formatos, comprobación del teléfono, avisos, apagado de GitHub y arranque.
2. **Reels.** Fábrica, firmas automáticas, reserva y publicación en Instagram, Facebook y Threads. Antes de
   programarla, una pasada completa supervisada por la sesión que la construye. Empieza por una sonda sin publicar del
   control de volumen de Instagram, que nunca se ha usado en este proyecto.
3. **TikTok y LinkedIn** para los reels, con la misma sonda del volumen en TikTok. Hasta entonces los reels no cumplen
   el objetivo de las cinco redes, así que esta fase va justo detrás de la 2.

Cada fase tiene su propio plan y funciona sin la siguiente.

## Lo que hace falta del usuario

- Activar en el teléfono «Mantener pantalla activa» (Opciones de desarrollador). Hoy está apagado y la pantalla se
  bloquea a los 2 minutos; fue la causa principal de ciclos perdidos en noviembre.
- Tener el Mac enchufado y despierto, y la app de Claude abierta.

## Riesgos

- **Límite de uso del plan.** En noviembre, un ciclo cada 15 minutos lo agotó. Uno por hora es mucho menos, pero la
  fábrica suma un gasto sin medir. Se mide en la primera semana; si no cabe, se reduce antes la fábrica que la frase.
- **Límite de Canva.** Puede impedir llegar a 3 reels diarios. La fase 2 lo mide antes de prometer el cuarto.
- **Bloqueo de cuentas.** 16 frases en cinco formatos más los reels en cinco redes son cerca de 100 publicaciones diarias.
- **Cambios en las apps.** Ya rompieron pasos en diciembre. Una pantalla inesperada detiene ese paso y no publica.

## Cómo se sabe que funciona

- Fase 1: un día entero con las 16 horas atendidas o explicadas en el registro. Al desconectar el teléfono llega un
  solo aviso, y otro al reconectarlo.
- Fase 2: siete días sin duplicados ni intervención del usuario, con 3 reels diarios. Un hueco vacío no la invalida si
  el registro explica la causa (Canva, teléfono o un FAIL del revisor); si Canva causa más de 3 en la semana, se
  le propone al usuario otra fuente de dibujos o un ritmo menor.
- Fase 3: cada reel nuevo aparece en las cinco redes.

## A criterio de quien construya

Nombres de comandos y archivos, formato del estado y de la reserva, minutos exactos de la fábrica y cómo se reparten
los pasos entre código y agentes. Con una preferencia: código para todo lo que no requiera juicio.
