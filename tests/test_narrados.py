"""
Pruebas de los reels narrados (experiments/media-lab/labkit/narrado_*.py).

    .venv/bin/python tests/test_narrados.py
"""
from __future__ import annotations

import contextlib
import copy
import hashlib
import io
import json
import os
import pathlib
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
GUION_PAPEL = ROOT / "tests" / "datos" / "guion-papel-frankl.json"  # copia: el guion vivo cambia de diseño
sys.path.insert(0, str(ROOT / "experiments" / "media-lab"))

FALLOS: list[str] = []


def check(cond: bool, label: str) -> None:
    print(f"  {'✓' if cond else '✗'} {label}")
    if not cond:
        FALLOS.append(label)


def tiene_todos(problemas: list[str], *trozos: str) -> bool:
    return all(any(t in p for p in problemas) for t in trozos)


def sembrada_tabla() -> dict:
    return json.loads((ROOT / "experiments" / "media-lab" / "narrados" / "pronunciacion.json")
                      .read_text(encoding="utf-8"))


def _guion_ok() -> dict:
    return {
        "pieza": "2026-11-10-re55-reel",
        "diseno": "papel",
        "escenas": [
            {"tipo": "tachado", "voz": "Esta frase no es de Viktor Frankl.",
             "pantalla": {"etiqueta": "No es de", "nombre": "Viktor Frankl"}},
            {"tipo": "cita",
             "voz": "Quien tiene un porqué para vivir soporta casi cualquier cómo.",
             "pantalla": {"texto": "Quien tiene un porqué para vivir soporta casi cualquier cómo."}},
            {"tipo": "nombre_ano",
             "voz": "La escribió Friedrich Nietzsche en 1888, como una intuición.",
             "pantalla": {"etiqueta": "La escribió", "nombre": "Friedrich Nietzsche",
                          "ano": "1888"}},
            {"tipo": "nombre_ano",
             "voz": "Frankl la citó con su nombre en 1946, al salir de los campos de concentración.",
             "pantalla": {"etiqueta": "La citó", "nombre": "Viktor Frankl", "ano": "1946",
                          "nota": "al salir de los campos"}},
            {"tipo": "contraste",
             "voz": "Una frase pensada en un escritorio y comprobada en el infierno.",
             "pantalla": {"claro": "pensada en un escritorio", "oscuro": "comprobada en el infierno"}},
            {"tipo": "pregunta", "voz": "¿Cuál es hoy tu porqué?",
             "pantalla": {"texto": "¿Cuál es hoy tu porqué?"}},
        ],
    }


def seccion_guion() -> None:
    print("\n1. Esquema y validador del guion")
    from labkit import narrado_guion as ng

    pieza = json.loads((ROOT / "content" / "published" / "2026-11-10-re55-reel.json")
                       .read_text(encoding="utf-8"))
    ok = _guion_ok()

    def con_tipo(t):
        g = _guion_ok()
        g["escenas"][2]["tipo"] = t
        return g

    def sin(t):
        g = _guion_ok()
        g["escenas"] = [e for e in g["escenas"] if e["tipo"] != t]
        return g

    def con_voz(v):
        g = _guion_ok()
        g["escenas"][4]["voz"] = v
        return g

    pregunta_en_medio = _guion_ok()
    pregunta_en_medio["escenas"].insert(3, pregunta_en_medio["escenas"][-1])
    def con_n_escenas(n):
        """n escenas con cita y pregunta final: se rellena con contrastes antes de la pregunta."""
        g = _guion_ok()
        relleno = copy.deepcopy(g["escenas"][4])
        cuerpo = g["escenas"][:-1]
        pregunta = g["escenas"][-1]
        while len(cuerpo) + 1 < n:
            cuerpo.append(copy.deepcopy(relleno))
        g["escenas"] = cuerpo[:n - 1] + [pregunta]
        return g

    cita_cambiada = _guion_ok()
    cita_cambiada["escenas"][1]["pantalla"]["texto"] = "Quien tiene un porqué soporta todo."
    tres = _guion_ok()
    tres["escenas"][2]["tipo"] = "baile"
    tres["escenas"][3]["voz"] = "Lo dijo Goethe en 1889."
    tres["escenas"][4]["voz"] = ""

    check(ng.TIPOS == ("tachado", "cita", "nombre_ano", "texto", "contraste", "pregunta"),
          "TIPOS exactos")
    check(ng.validar(ok, pieza, True) == [], "el guion del spike es válido")
    abre_contraste = copy.deepcopy(ok)
    abre_contraste["escenas"][0] = {"tipo": "contraste", "voz": ok["escenas"][0]["voz"],
                                    "pantalla": {"claro": "pensada", "oscuro": "comprobada"}}
    check(any("primera escena" in p and "contraste" in p for p in ng.validar(abre_contraste, pieza, True)),
          "una contraste no puede abrir el reel")
    check(any("tipo" in p for p in ng.validar(con_tipo("baile"), pieza, True)), "tipo desconocido")
    check(any("cita" in p for p in ng.validar(sin("cita"), pieza, True)), "falta la escena cita")
    check(any("última" in p for p in ng.validar(pregunta_en_medio, pieza, True)),
          "pregunta no es la última")
    for n in (4, 15):
        g = con_n_escenas(n)
        check(len(g["escenas"]) == n, f"el guion de prueba tiene {n} escenas")
        check(g["escenas"][-1]["tipo"] == "pregunta"
              and any(e["tipo"] == "cita" for e in g["escenas"]),
              f"{n} escenas con cita y pregunta final")
        pr = ng.validar(g, pieza, True)
        check(len(pr) == 1 and "escenas" in pr[0], f"{n} escenas: solo falla el recuento")
    for n in (5, 7):
        check(ng.validar(con_n_escenas(n), pieza, True) == [], f"{n} escenas es válido")
    falso_nombre = _guion_ok()
    falso_nombre["escenas"][0]["pantalla"]["nombre"] = "Viktor Goethe"
    check(any("Goethe" in p and "pantalla.nombre" in p
              for p in ng.validar(falso_nombre, pieza, True)), "pantalla.nombre que la pieza no contiene")
    falso_ano = _guion_ok()
    falso_ano["escenas"][2]["pantalla"]["ano"] = "1889"
    check(any("1889" in p and "pantalla.ano" in p
              for p in ng.validar(falso_ano, pieza, True)), "pantalla.ano que la pieza no contiene")
    check(any("188" in p for p in ng.validar(con_voz("La escribió en 188."), pieza, True)),
          "188 no cuenta como 1888 (palabra completa)")
    check(any("Lo dijo Dios" not in p and "Dios" in p
              for p in ng.validar(con_voz("Lo dijo Dios."), {**pieza, "core": {
                  **pieza["core"], "hook": "", "body": ["Habló la Diosa."],
                  "question": "", "quote": {"text": "", "author": ""}}}, True)),
          "Dios no cuenta como parte de Diosa")
    check(ng.validar([], pieza, True) != [] and ng.validar("x", pieza, True) != [],
          "guion que no es objeto: problema, no excepción")
    check(any("1889" in p for p in ng.validar(con_voz("La escribió en 1889."), pieza, True)),
          "año que la pieza no contiene")
    check(any("Goethe" in p for p in ng.validar(con_voz("Lo dijo Goethe."), pieza, True)),
          "nombre que la pieza no contiene")
    check(any("cita" in p for p in ng.validar(cita_cambiada, pieza, True)),
          "la cita difiere de core.quote.text")
    con_comillas = _guion_ok()
    con_comillas["escenas"][1]["pantalla"]["texto"] = (
        "  «Quien tiene un porqué para vivir soporta casi cualquier cómo.»  ")
    check(ng.validar(con_comillas, pieza, True) == [], "la cita ignora comillas y espacios")
    check(any("tachado" in p for p in ng.validar(ok, pieza, False)),
          "tachado solo en falsas atribuciones")
    check(len(ng.validar(tres, pieza, True)) >= 3, "devuelve todos los problemas, no el primero")
    check(any("vacía" in p for p in ng.validar(con_voz(""), pieza, True)), "voz vacía")
    prohibida = copy.deepcopy(pieza)
    prohibida["do_not_use"] = ["infierno"]
    check(any("infierno" in p for p in ng.validar(ok, prohibida, True)),
          "término de do_not_use en una voz")

    # Hallazgo 1: la voz de la cita debe ser core.quote.text (solo letras y dígitos cuentan)
    def con_escena(i, voz=None, **pantalla):
        g = _guion_ok()
        if voz is not None:
            g["escenas"][i]["voz"] = voz
        g["escenas"][i]["pantalla"].update(pantalla)
        return g

    cambiada = ng.validar(con_escena(1, "Quien tiene un cómo para vivir soporta casi cualquier porqué."), pieza, True)
    check(any("voz" in p and "core.quote.text" in p for p in cambiada),
          f"hallazgo 1: la voz de la cita con palabras cambiadas de sitio falla ({cambiada})")
    check(ng.validar(con_escena(1, "Quien tiene un porqué para vivir, soporta casi cualquier cómo…"), pieza, True) == [],
          "hallazgo 1: la puntuación añadida a la voz de la cita se admite")
    check(any("core.quote.text" in p for p in ng.validar(
              con_escena(1, "Quien tiene un porqué para vivir soporta cualquier cómo."), pieza, True)),
          "hallazgo 1: a la voz de la cita le falta una palabra")

    # Hallazgo 2: todo texto de pantalla pasa los mismos controles que la voz
    def tiene(problemas, *trozos):
        return all(any(t in p for p in problemas) for t in trozos)

    pr = ng.validar(con_escena(5, texto="¿Qué pensaría Einstein en 1950?"), pieza, True)
    check(tiene(pr, "Einstein", "1950", "core.question"), f"hallazgo 2: pregunta en pantalla inventada ({pr})")
    pr = ng.validar(con_escena(5, voz="¿Qué pensaría Einstein en 1950?"), pieza, True)
    check(tiene(pr, "Einstein", "1950", "core.question"), f"hallazgo 2: pregunta en la voz inventada ({pr})")
    pr = ng.validar(con_escena(4, claro="Lo dijo Goethe", oscuro="en 1750"), pieza, True)
    check(tiene(pr, "pantalla.claro", "Goethe", "pantalla.oscuro", "1750"), f"hallazgo 2: contraste inventado ({pr})")
    pr = ng.validar(con_escena(3, nota="en Auschwitz en 1944"), pieza, True)
    check(tiene(pr, "pantalla.nota", "Auschwitz", "1944"), f"hallazgo 2: nota inventada ({pr})")
    pr = ng.validar(con_escena(0, etiqueta="Lo robó Jung"), pieza, True)
    check(tiene(pr, "pantalla.etiqueta", "Jung"), f"hallazgo 2: etiqueta inventada ({pr})")
    pr = ng.validar(con_escena(0, nombre="Viktor Frankl el plagiario"), pieza, True)
    check(tiene(pr, "pantalla.nombre", "plagiario"), f"hallazgo 2: comentario dentro de pantalla.nombre ({pr})")
    prohibida_pantalla = copy.deepcopy(pieza)
    prohibida_pantalla["do_not_use"] = ["escritorio"]
    check(any("pantalla.claro" in p and "escritorio" in p for p in ng.validar(ok, prohibida_pantalla, True)),
          "do_not_use también vale para la pantalla")

    # Hallazgo 3: nombre al principio de frase
    pr = ng.validar(con_voz("Goethe la habría firmado en 1888. Einstein también."), pieza, True)
    check(tiene(pr, "«Goethe» abre una frase", "«Einstein» abre una frase"),
          f"hallazgo 3: nombres que abren frase y no están en la pieza ({pr})")
    check(any("«Jung» abre una frase" in p for p in ng.validar(con_escena(4, claro="Jung, en un escritorio"),
                                                               pieza, True)),
          "hallazgo 3: también en la pantalla")
    check(ng.validar(con_voz("Nietzsche la escribió en 1888."), pieza, True) == [],
          "un nombre de la pieza puede abrir frase")
    check(ng.validar(con_voz("Frase pensada en un escritorio."), pieza, True) == [],
          "una palabra que abre frase y la pieza trae en minúscula es ordinaria")
    check(ng.validar(con_voz("Hoy, también, una frase."), pieza, True) == [], "las palabras funcionales abren frase")
    check(80 <= len(ng.FUNCIONALES) <= 120 and all(w == w.lower() for w in ng.FUNCIONALES),
          f"lista cerrada de palabras funcionales ({len(ng.FUNCIONALES)})")
    muestra = ng.cargar(GUION_PAPEL)
    pieza_tarde = json.loads((ROOT / "content" / "published" / "2026-08-23-tarde.json").read_text(encoding="utf-8"))
    check(ng.validar(muestra, pieza_tarde, True) == [], "el guion de muestra comiteado es válido")

    # Hallazgo 5: cifras solo para años
    pr = ng.validar(con_voz("La citó 40 veces en 12 libros, el 99 por ciento."), pieza, True)
    check(sum("escribe el número con letras" in p for p in pr) == 3, f"hallazgo 5: 40, 12 y 99 ({pr})")
    for malo in ("Tenía 21 años.", "Vendió 1.500 libros.", "El 40% de la frase.", "En el 12º libro.",
                 "Lo leyeron 15000 veces.", "Hacia el 3000 antes de Cristo."):
        check(any("escribe el número con letras" in p for p in ng.validar(con_voz(malo), pieza, True)),
              f"hallazgo 5: «{malo}» no pasa")
    check(any("pantalla.nota" in p and "con letras" in p for p in ng.validar(con_escena(3, nota="21 años"), pieza, True)),
          "hallazgo 5: también en la pantalla")
    check(ng.validar(con_voz("En 1888, y otra vez en (1946)."), pieza, True) == [], "años de la pieza con puntuación")

    with tempfile.TemporaryDirectory() as d:
        ruta = pathlib.Path(d) / "guion.json"
        ruta.write_text(json.dumps(ok, ensure_ascii=False), encoding="utf-8")
        check(ng.cargar(ruta) == ok, "cargar lee el guion")
        ruta.write_text("{no es json", encoding="utf-8")
        try:
            ng.cargar(ruta)
            check(False, "cargar con JSON roto lanza ValueError")
        except ValueError as e:
            check(str(ruta) in str(e), "cargar con JSON roto lanza ValueError con la ruta")
        ruta.write_text("[1, 2]", encoding="utf-8")
        try:
            ng.cargar(ruta)
            check(False, "cargar con raíz que no es objeto lanza ValueError")
        except ValueError as e:
            check(str(ruta) in str(e), "cargar con raíz que no es objeto lanza ValueError con la ruta")


def seccion_pronuncia() -> None:
    print("\n2. Pronunciación y aprobación de nombres")
    from labkit import narrado_pronuncia as npr

    num = npr.numero_en_palabras
    casos = {
        0: "cero", 16: "dieciséis", 21: "veintiuno", 22: "veintidós", 30: "treinta",
        31: "treinta y uno", 100: "cien", 101: "ciento uno", 115: "ciento quince",
        500: "quinientos", 700: "setecientos", 900: "novecientos", 1000: "mil",
        1001: "mil uno", 1500: "mil quinientos", 1888: "mil ochocientos ochenta y ocho",
        1946: "mil novecientos cuarenta y seis", 2000: "dos mil", 2001: "dos mil uno",
        2999: "dos mil novecientos noventa y nueve",
    }
    for n, esperado in casos.items():
        check(num(n) == esperado, f"{n} -> {esperado}")
    for n in (-1, 3000):
        try:
            num(n)
            check(False, f"{n} fuera de rango lanza ValueError")
        except ValueError:
            check(True, f"{n} fuera de rango lanza ValueError")

    guion_ok = _guion_ok()
    tabla_sin_aprobar = {n: {"dicho": n, "aprobado_por": "", "fecha": ""}
                         for n in ("Nietzsche", "Friedrich", "Viktor", "Frankl")}
    tabla_aprobada = {n: {"dicho": n, "aprobado_por": "hec", "fecha": "2026-11-20"}
                      for n in tabla_sin_aprobar}
    tabla_aprobada["Nietzsche"]["dicho"] = "Niche"
    check(npr.pendientes(guion_ok, {}) == ["Frankl", "Friedrich", "Nietzsche", "Viktor"],
          "sin tabla, todos pendientes")
    check(npr.pendientes(guion_ok, tabla_sin_aprobar) != [], "una entrada sin aprobado_por no cuenta")
    check(npr.pendientes(guion_ok, tabla_aprobada) == [], "aprobada, nada pendiente")
    check(npr.para_la_voz("La escribió Nietzsche en 1888.", tabla_aprobada)
          == "La escribió Niche en mil ochocientos ochenta y ocho.", "reescribe solo para la voz")
    check(npr.para_la_voz("Dijo Nietzsche.", tabla_sin_aprobar) == "Dijo Nietzsche.",
          "no reescribe nombres sin aprobar")
    check(npr.para_la_voz("Dijo Nietzschean.", tabla_aprobada) == "Dijo Nietzschean.", "palabra completa intacta")
    from labkit import narrado_guion as ng
    ctx = ng.contexto(guion_ok)
    check("Frankl" in ng.nombres_propios("Frankl la citó.", ctx), "inicial de frase: nombre si va con mayúscula en otra parte")
    check(npr.para_la_voz("Frankl la citó.", {"Frankl": {"dicho": "Franklo", "aprobado_por": "hec"}}, ctx)
          == "Franklo la citó.", "inicial de frase: la voz usa el dicho del nombre")
    check(ng.nombres_propios("Esta frase la citó.", ctx) == [], "una palabra funcional que abre frase no es nombre")

    # Hallazgo 3: el nombre que abre frase no se salta la compuerta
    goethe = _guion_ok()
    goethe["escenas"][4]["voz"] = "Goethe la habría firmado en 1888. Einstein también."
    faltan = npr.pendientes(goethe, {})
    check("Goethe" in faltan and "Einstein" in faltan, f"hallazgo 3: pendientes ve los nombres que abren frase ({faltan})")
    muestra = ng.cargar(GUION_PAPEL)
    check(npr.pendientes(muestra, {}) == ["Frankl", "Friedrich", "Nietzsche", "Viktor"],
          "el guion de muestra con la tabla vacía: los cuatro nombres")

    # Hallazgo 5: solo los años se leen; cualquier otra cifra es un error, no una adivinanza
    check(npr.para_la_voz("Vale (1888), y en 1946.", {}) == "Vale (mil ochocientos ochenta y ocho), y en mil novecientos cuarenta y seis.",
          "los años se leen con su puntuación")
    for malo in ("Vendió 1.500 libros.", "40 veces en 12 libros, el 99 por ciento.", "Tenía 21 años.",
                 "Dijo Nietzschean y 3000 veces.", "El 40%.", "Fue el 12º."):
        try:
            npr.para_la_voz(malo, tabla_aprobada)
            check(False, f"hallazgo 5: para_la_voz(«{malo}») lanza ValueError")
        except ValueError:
            check(True, f"hallazgo 5: para_la_voz(«{malo}») lanza ValueError")

    # Hallazgo 6a: la tabla solo reescribe nombres
    no_si = {"no": {"dicho": "sí", "aprobado_por": "hec", "fecha": "2026-11-20"}}
    check(npr.para_la_voz("Esta frase no es de Viktor Frankl.", no_si) == "Esta frase no es de Viktor Frankl.",
          "hallazgo 6: una entrada en minúscula no reescribe la voz")
    pt = npr.problemas_de_tabla({**no_si, "Paz": {"dicho": " ", "aprobado_por": "hec"}, "Luz": "Lus",
                                 "Viktor": {"dicho": "Víktor", "aprobado_por": ""}})
    check(len(pt) == 3 and tiene_todos(pt, "«no»", "«Paz»", "«Luz»"), f"problemas_de_tabla: minúscula, dicho vacío, no objeto ({pt})")
    check(npr.problemas_de_tabla(sembrada_tabla()) == [], "la tabla comiteada no tiene problemas")
    check(npr.problemas_de_tabla([]) != [], "una tabla que no es objeto es un problema")
    check(npr.para_la_voz("La escribió Nietzsche.", {"Nietzsche": {"dicho": "", "aprobado_por": "hec"}})
          == "La escribió Nietzsche.", "un dicho vacío no se honra")

    sembrada = json.loads((ROOT / "experiments" / "media-lab" / "narrados" / "pronunciacion.json")
                          .read_text(encoding="utf-8"))
    check({"Frankl", "Friedrich", "Nietzsche", "Viktor"} <= set(sembrada), "la tabla comiteada tiene los cuatro nombres del ejemplo")
    # Una aprobación es de una persona y lleva fecha; una entrada sin aprobar no lleva ninguna de las dos.
    check(all(e["dicho"] and bool(e["aprobado_por"].strip()) == bool(e["fecha"].strip()) for e in sembrada.values()),
          "en la tabla comiteada, aprobado_por y fecha van juntos o no van")


def seccion_voz() -> None:
    print("\n3. Voz por frases, línea de tiempo y mezcla")
    import shutil
    import subprocess
    from labkit import narrado_voz as nv

    t = nv.linea_de_tiempo(["tachado", "cita", "nombre_ano", "nombre_ano", "contraste", "pregunta"],
                           [2.217, 3.872, 5.223, 6.24, 4.111, 1.207])
    check([round(x["inicio"], 2) for x in t] == [0.6, 3.52, 7.84, 13.51, 20.2, 25.01],
          "inicios con huecos 0,45 y 0,7")
    check(round(t[-1]["fin"] + 2.3, 2) == 28.52, "duración total con cola")
    check(nv.duracion_total(t) == 28.52, "duracion_total suma la cola")
    check(nv.duracion_total(t) == t[-1]["escena_hasta"], "duracion_total == escena_hasta final")
    raro = nv.linea_de_tiempo(["tachado", "cita", "pregunta"], [0.3333333, 1.0005, 0.7777777])
    check(nv.duracion_total(raro) == raro[-1]["escena_hasta"], "duracion_total == escena_hasta con decimales raros")
    try:
        nv.duracion_total([])
        check(False, "duracion_total([]) lanza ValueError")
    except ValueError as e:
        check("vacía" in str(e), "duracion_total([]) lanza ValueError claro")
    check(t[1]["escena_desde"] == round(t[1]["inicio"] - 0.2, 2), "la escena entra 0,2 s antes")
    check(t[0]["escena_desde"] == 0.0 and t[-1]["escena_hasta"] == 28.52,
          "la primera escena arranca en 0 y la última acaba en el total")
    check(all(t[i]["escena_hasta"] == t[i + 1]["escena_desde"] for i in range(len(t) - 1)),
          "cada escena acaba donde empieza la siguiente")

    with tempfile.TemporaryDirectory() as d:
        d = pathlib.Path(d)

        def motor_corto(frase: str, salida: pathlib.Path) -> None:
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                            "sine=frequency=440:duration=0.1", str(salida)], check=True)

        # Tope de tiempo y fallo de ffprobe, sin esperas reales.
        orig_lim = nv.LIMITE_HERRAMIENTA
        nv.LIMITE_HERRAMIENTA = 0.2
        try:
            nv._correr([sys.executable, "-c", "import time; time.sleep(5)"], "herramienta-lenta",
                       nv.LIMITE_HERRAMIENTA, "Frase lenta.")
            check(False, "el tope de tiempo lanza VozFallida")
        except nv.VozFallida as e:
            check("herramienta-lenta" in e.motivo and "0.2" in e.motivo and e.frase == "Frase lenta.",
                  "el tope de tiempo nombra herramienta y límite")
        finally:
            nv.LIMITE_HERRAMIENTA = orig_lim
        if shutil.which("ffprobe"):
            try:
                nv._duracion(d / "no-existe.wav", "Frase.")
                check(False, "ffprobe fallido lanza VozFallida")
            except nv.VozFallida as e:
                check("ffprobe" in e.motivo and "0.00" not in e.motivo, "ffprobe fallido se dice como fallo de la herramienta")

        if shutil.which("ffmpeg") and shutil.which("ffprobe"):
            nv.MOTORES["corto"] = motor_corto
            try:
                nv.sintetizar("Frase de prueba muy breve.", d / "corto.wav", motor="corto")
                check(False, "VozFallida con un audio de 0,1 s")
            except nv.VozFallida as e:
                check("Frase de prueba muy breve." in str(e) and e.frase == "Frase de prueba muy breve.",
                      "VozFallida nombra la frase")
            finally:
                del nv.MOTORES["corto"]
        else:
            print("  (omitido: falta ffmpeg)")

        if shutil.which("say") and shutil.which("ffmpeg"):
            dur = nv.sintetizar("Hola, esta es una frase de prueba.", d / "hola.wav", motor="say")
            check(dur > 0.3, f"sintetizar con say dura {dur:.2f} s")
            mezcla = d / "mezcla.wav"
            nv.mezclar([d / "hola.wav", d / "hola.wav"], [0.6, 3.0], 6.0, mezcla)
            check(mezcla.exists() and abs(nv._duracion(mezcla) - 6.0) < 0.1, "mezclar respeta el total")
            from labkit import narrado_chequeos as nc_
            medido = nc_.medidas(mezcla)
            check(-16.5 <= medido["lufs"] <= -15.5 and medido["pico"] <= -2.0,
                  f"mezclar clava -16 LUFS en estéreo ({medido['lufs']:.1f}, pico {medido['pico']:.1f})")
        else:
            print("  (omitido: falta say o ffmpeg)")


def seccion_proyecto() -> None:
    print("\n4. Generador del proyecto HyperFrames")
    from labkit import narrado_proyecto as np_
    from labkit.narrado_voz import duracion_total, linea_de_tiempo

    guion_ok = _guion_ok()
    tipos = [e["tipo"] for e in guion_ok["escenas"]]
    tiempos_ok = linea_de_tiempo(tipos, [3.0, 4.0, 5.0, 6.0, 4.0, 2.0])
    total = duracion_total(tiempos_ok)
    h = np_.html(guion_ok, tiempos_ok, 28.52, None)
    check('data-duration="28.52"' in h and 'data-width="1080"' in h, "raíz con duración y tamaño")
    check(h.count("<section") == 6, "una sección por escena")
    check("cdn.jsdelivr" not in h and "http" not in h.split("<body")[0], "sin red: gsap y fuentes locales")
    check("Voz sintética" in h and "Sabiduría de Bolsillo" in h, "firma y aviso")
    import re as re_
    for nombre_diseno in np_._disenos():
        g_d = _guion_ok()
        g_d["diseno"] = nombre_diseno
        h_d = np_.html(g_d, tiempos_ok, 28.52, None)
        color = lambda i: re_.search(rf"#{i} \{{[^}}]*?color: ([^;]+);", h_d).group(1)
        tam = int(re_.search(r"#aviso \{[^}]*?font-size: (\d+)px", h_d).group(1))
        check(color("firma") == color("aviso") and tam >= 28,
              f"{nombre_diseno}: firma y aviso del mismo color y aviso de 28 px o más")
    check(h.count('class="p"') == 10, "la cita va palabra a palabra")
    check("Niche" not in h, "la pantalla no lleva la pronunciación")
    check('window.__timelines["main"]' in h and "tl.seek(0)" in h, "línea de tiempo registrada")
    check('data-composition-id="main"' in h and 'id="voz"' in h and "Math.random" not in h
          and "Date.now" not in h, "raíz de HyperFrames, voz y determinismo")
    s1 = tiempos_ok[1]
    check(f'data-start="{s1["escena_desde"]:g}"' in h, "la sección usa escena_desde")
    check(np_.tamano_cita("x" * 60) == 84 and np_.tamano_cita("x" * 140) >= 56,
          "la cita larga encoge sin bajar de 56")
    check(np_.tamano_cita("x" * 70) == 84 and np_.tamano_cita("x" * 200) == 56, "extremos de tamano_cita")
    try:
        np_.tamano_cita("x" * 201)
        check(False, "201 caracteres lanza NoCabe")
    except np_.NoCabe as e:
        check(e.args[:2] == ("cita", 201), "201 caracteres lanza NoCabe")

    guion_largo = copy.deepcopy(guion_ok)
    guion_largo["escenas"][1]["pantalla"]["texto"] = "x" * 201
    try:
        np_.html(guion_largo, tiempos_ok, total, None)
        check(False, "html() con cita de 201 caracteres lanza NoCabe")
    except np_.NoCabe as e:
        check("escena 2" in str(e) and "201" in str(e) and "200" in str(e),
              "NoCabe nombra la escena, la longitud y el máximo")
    guion_140 = copy.deepcopy(guion_ok)
    guion_140["escenas"][1]["pantalla"]["texto"] = ("palabra " * 20)[:140]
    check(len(guion_140["escenas"][1]["pantalla"]["texto"]) == 140, "la cita de prueba mide exactamente 140")
    px = np_.tamano_cita(guion_140["escenas"][1]["pantalla"]["texto"])
    h140 = np_.html(guion_140, tiempos_ok, total, None)
    check(f'style="font-size:{px}px"' in h140 and 56 <= px < 84, f"cita de 140 caracteres a {px} px en el HTML")
    script = h.split("<script>", 1)[1]
    check("scale" not in script and "rotation" not in script.lower()
          and "Math.random" not in script, "el guion de animación no escala ni rota")

    g = copy.deepcopy(guion_ok)
    g["escenas"][0]["pantalla"]["nombre"] = "A<b> & C\nD"
    h2 = np_.html(g, tiempos_ok, total, None)
    check("A&lt;b&gt; &amp; C<br />D" in h2 and "A<b>" not in h2, "la pantalla se escapa y \\n pasa a <br />")

    palabras = [round(1 + k * 0.1, 3) for k in range(10)]
    h3 = np_.html(guion_ok, tiempos_ok, total, palabras)
    check("1.9" in h3, "usa los tiempos de palabra dados")
    h4 = np_.html(guion_ok, tiempos_ok, total, palabras[:4])
    check(h4.count('class="p"') == 10, "palabras de otra longitud: reparto uniforme")
    for d in ("tinta", "siena"):
        gd = copy.deepcopy(guion_ok)
        gd["diseno"] = d
        check(np_.html(gd, tiempos_ok, total, None).count("<section") == 6, f"diseño {d}")
    gd = copy.deepcopy(guion_ok)
    gd["diseno"] = "inexistente"
    try:
        np_.html(gd, tiempos_ok, total, None)
        check(False, "diseño desconocido lanza ValueError")
    except ValueError:
        check(True, "diseño desconocido lanza ValueError")

    # Portada: el primer fotograma lleva todo el texto de la primera escena, sin entrada animada.
    def animado(js: str, sel: str) -> bool:
        return f'"{sel}"' in js and any(
            f'"{sel}"' in linea and ("sube(" in linea or "fromTo(" in linea) for linea in js.splitlines())

    def guion_con_primera(primera: dict) -> tuple[dict, list]:
        g_p = copy.deepcopy(guion_ok)
        g_p["escenas"][0] = primera
        g_p["escenas"][1] = copy.deepcopy(guion_ok["escenas"][2])  # una escena 1 con texto que sí anima
        return g_p, linea_de_tiempo([e["tipo"] for e in g_p["escenas"]], [3.0, 4.0, 5.0, 6.0, 4.0, 2.0])

    js0 = h.split("<script>", 1)[1]
    check(not animado(js0, "#s0a") and not animado(js0, "#s0b"),
          "portada tachado: la etiqueta y el nombre no tienen entrada")
    check(animado(js0, "#s0r"), "portada tachado: la raya sí se anima")
    check("palabras1" in js0, "la escena 2 (cita) conserva su palabra a palabra")
    check(animado(js0, "#s2b") and animado(js0, "#s2y"), "las escenas siguientes conservan sus entradas")
    primeras = {
        "nombre_ano": {"tipo": "nombre_ano", "voz": "Viktor Frankl, 1946.",
                       "pantalla": {"etiqueta": "La citó", "nombre": "Viktor Frankl", "ano": "1946",
                                    "nota": "al salir"}},
        "texto": {"tipo": "texto", "voz": "Una frase sola.", "pantalla": {"texto": "Una frase sola."}},
        "cita": {"tipo": "cita", "voz": "Una cita corta.", "pantalla": {"texto": "Una cita corta."}},
        "contraste": {"tipo": "contraste", "voz": "Claro y oscuro.",
                      "pantalla": {"claro": "claro", "oscuro": "oscuro"}},
        "pregunta": {"tipo": "pregunta", "voz": "¿Y tú?", "pantalla": {"texto": "¿Y tú?"}},
    }
    for tipo, escena in primeras.items():
        g_p, t_p = guion_con_primera(escena)
        js_p = np_.html(g_p, t_p, 28.52, None).split("<script>", 1)[1]
        if tipo == "contraste":  # no hay portada posible: se genera como antes (ambas líneas entran)
            check(animado(js_p, "#s0a") and animado(js_p, "#s0b"), "contraste en primera posición: sin cambios")
            continue
        texto0 = [l for l in js_p.splitlines() if '"#s0' in l and ("sube(" in l or "fromTo(" in l)]
        marcas = [l for l in texto0 if '"#s0f"' in l]
        check(len(texto0) == len(marcas), f"portada {tipo}: solo las marcas (filete) se animan en la escena 1 ({texto0})")
        check(not any(animado(js_p, f"#s0{x}") for x in "abye"), f"portada {tipo}: texto sin entrada")
        html_p = np_.html(g_p, t_p, 28.52, None)
        sec0 = html_p.split('<section id="e0"', 1)[1].split('<section id="e1"', 1)[0]
        check("noche-tinta" not in sec0, f"portada {tipo}: ningún texto del color del fondo")
        check("#s0c .p" not in js_p and "palabras0" not in js_p, f"portada {tipo}: sin palabra a palabra")
        check(animado(js_p, "#s1b"), f"portada {tipo}: la escena 2 conserva su entrada")
    g_p, t_p = guion_con_primera(primeras["nombre_ano"])
    check(animado(np_.html(g_p, t_p, 28.52, None).split("<script>", 1)[1], "#s0f"),
          "portada nombre_ano: el filete sí se anima")
    # La escena 1 de una cita no cambia: sigue con comilla y palabras.
    g_c = copy.deepcopy(guion_ok)
    js_c = np_.html(g_c, tiempos_ok, 28.52, None).split("<script>", 1)[1]
    check("palabras1" in js_c and "#s1q" in js_c, "una cita en segunda posición conserva comilla y palabras")

    with tempfile.TemporaryDirectory() as d:
        voz = pathlib.Path(d) / "v.wav"
        voz.write_bytes(b"RIFF")
        dest = pathlib.Path(d) / "proy"
        for _ in range(2):  # segunda vez: sobrescribe
            r = np_.escribir(dest, guion_ok, tiempos_ok, total, None, voz)
        check(r == dest and (dest / "index.html").exists(), "escribir devuelve el destino y escribe index.html")
        check(json.loads((dest / "meta.json").read_text(encoding="utf-8")) ==
              {"id": guion_ok["pieza"], "name": guion_ok["pieza"]}, "meta.json")
        check("paths" in json.loads((dest / "hyperframes.json").read_text(encoding="utf-8")),
              "hyperframes.json")
        faltan = [n for n in ("gsap.min.js", "voz.wav", "Lora-Variable.ttf", "Lora-Italic-Variable.ttf",
                              "Poppins-Medium.ttf", "Poppins-Light.ttf") if not (dest / "assets" / n).exists()]
        check(not faltan, f"assets copiados {faltan}")


def seccion_chequeos() -> None:
    print("\n5. Chequeos de composición, audio y transcripción")
    import shutil
    import subprocess
    from labkit import narrado_chequeos as nc

    voz = ["Quien tiene un porqué para vivir, soporta casi cualquier cómo.", "La escribió en 1888."]
    check(nc.comparar(voz, "quien tiene un por qué para vivir soporta casi cualquier como la escribio en "
                           "mil ochocientos ochenta y ocho") is None,
          "tolera división de palabras, tildes, comas y cifras")
    check("casi" in (nc.comparar(voz, "quien tiene un porque para vivir soporta cualquier como la escribio "
                                      "en 1888") or ""), "detecta la palabra que falta")
    check(nc.comparar(voz, voz[0] + " " + voz[1] + " gracias por ver") is not None,
          "detecta palabras de más")
    check("gracias" in (nc.comparar(voz, voz[0] + " " + voz[1] + " gracias por ver") or ""),
          "dice cuáles sobran")
    check(nc.comparar(voz, "quien tiene un porque") is not None, "detecta que la voz se corta")
    belicosa = ["Son la gente más belicosa que hay."]
    check(nc.comparar(belicosa, "son la gente mas velicosa que hay") is None, "b y v suenan igual")
    m = nc.comparar(belicosa, "son la gente mas bellicosa que hay") or ""
    check("dijo «…gente mas bellicosa que hay…»" in m, "otra letra sigue fallando, y el mensaje señala la palabra")
    labrada = ["Las orejas horadadas de un cacique de noche."]
    check(nc.comparar(labrada, "las orejas oradadas de un casique de noche") is None,
          "la h muda y la c de «cacique» suenan igual que sin h y con s")
    check(nc.comparar(["Esta vez nadie lo salvó."], "Esta vez nadie los salvó") is None,
          "la s final ante otra s no se oye: «los salvó» es «lo salvó»")
    check(nc.comparar(["Esta vez nadie lo vio."], "Esta vez nadie los vio") is not None,
          "una s que sí se oye sigue contando")
    check("cartas cartas" in (nc.comparar(["nos dejaron sus cartas.", "¿Quién?"], "nos dejaron sus cartas cartas quién") or ""),
          "una palabra repetida sigue contando")
    tazas = ["Quisieron quitarles las tazas."]
    letras = ["Una ese con una raya.", "Muchos creen que es una u sobre una ese.", "Una pe y una ese."]
    check(nc.comparar(letras, 'Una "S" con una raya. Muchos creen que es una "U" sobre una "S". Una P y una S.') is None,
          "una letra suelta en mayúscula es su nombre: «S» es «ese»")
    check(nc.comparar(letras[:2], 'Una "s" con una raya. Muchos creen que es una "u" sobre una "s".') is None,
          "y también si el reconocedor la escribe en minúscula")
    check(nc.comparar(letras, "Una Scon una raya. Muchos creen que es una Usobre una S. Una Py una S.") is None,
          "y si pega la letra a la palabra siguiente («una Scon una raya»)")
    check(nc.comparar(["Una ese con una raya."], "Una F con una raya") is not None, "otra letra sigue sin coincidir")
    check(nc.comparar(["Una ese con una raya."], "Una con una raya") is not None, "falta la letra y se nota")
    check(nc.comparar(tazas, "Quisieron quitarles las tasas") is None, "con seseo, la z de «tazas» suena como s")
    check(nc.comparar(tazas, "Quisieron quitarles las tapas") is not None, "«tapas» por «tazas» sigue fallando")
    check(nc.comparar(labrada, "las orejas oradadas de un casique de noce") is not None, "la h de «ch» sí cuenta")
    check(nc.comparar(labrada, "las orejas horadadas de un casisue de noche") is not None, "la c ante u no es una s")
    m = nc.comparar(labrada, "las orejas oradadas de un cacique de coche") or ""
    check("«…cacique de noche…»" in m, "con una h muda antes, el mensaje sigue señalando la palabra correcta")

    nombre = ["La escribió Friedrich Nietzsche en 1888."]
    dicho = "la escribio friedrich niche en mil ochocientos ochenta y ocho"
    check(nc.comparar(nombre, dicho) is not None, "sin nombres, «niche» por «Nietzsche» falla")
    check(nc.comparar(nombre, dicho, ["Nietzsche"]) is None, "con nombres, «niche» por «Nietzsche» pasa")
    pueblo = ["Hasta que Segeda, un pueblo, amplió su muralla."]
    check(nc.comparar(pueblo, "Hasta que se jeda un pueblo amplió su muralla.", ["Segeda"]) is None,
          "un nombre oído en dos palabras que juntas suenan igual («se jeda») pasa")
    check(nc.comparar(pueblo, "Hasta que se queda un pueblo amplió su muralla.", ["Segeda"]) is not None,
          "un nombre partido que no suena igual («se queda») falla")
    check(nc.comparar(pueblo, "Hasta que se un pueblo amplió su muralla.", ["Segeda"]) is not None,
          "medio nombre («se») falla")
    miles = ["Llegó con casi treinta mil hombres. Murieron seis mil romanos."]
    check(nc.comparar(miles, "Llegó con casi 30.000 hombres. Murieron 6.000 romanos.") is None,
          "los miles con punto se leen («30.000» es «treinta mil»)")
    check(nc.comparar(miles, "Llegó con casi 30.000 hombres. Murieron 7.000 romanos.") is not None,
          "otra cifra de miles falla («7.000» por «seis mil»)")
    check(nc.comparar(["Fueron veintiún mil quinientos."], "Fueron 21.500.") is None, "miles con resto y apócope («21.500»)")
    check(nc.comparar(["Fueron mil doscientos."], "Fueron 1.200.") is None, "«1.200» es «mil doscientos», sin «uno»")
    check(nc.comparar(nombre, dicho, nombres=None) is not None, "nombres=None es el comportamiento estricto")
    check(nc.comparar(nombre, "la escribio friedrich nietzsche ocho", ["Nietzsche"]) is not None,
          "con nombres, una palabra ordinaria que falta sigue fallando")
    check("escribio" in (nc.comparar(nombre, "la friedrich niche en mil ochocientos ochenta y ocho",
                                     ["Nietzsche"]) or ""), "con nombres, el contexto nombra la palabra caída")
    check(nc.comparar(nombre, dicho + " hoy", ["Nietzsche"]) is not None, "con nombres, sobrar sigue fallando")
    check(nc.comparar(nombre, "la escribio friedrich en mil ochocientos ochenta y ocho", ["Nietzsche"]) is not None,
          "el nombre no puede faltar del todo")
    check(nc.comparar(["Frankl la citó."], "Franco la citó.", ["Frankl"]) is None, "un nombre al inicio")

    # Hallazgo 6b: la tolerancia vale solo donde el guion escribe el nombre con mayúscula
    nombres_tarde = {"Viktor": ["Víktor"], "Frankl": ["Frankl"], "no": ["sí"]}
    check(nc.comparar(["Esta frase no es de Viktor Frankl."], "esta frase si es de victor frankl", nombres_tarde)
          is not None, "hallazgo 6: «no» dicho «sí» falla aunque «no» venga como nombre")
    check(nc.comparar(["La Paz trae paz."], "la pas trae guerra", {"Paz": []}) is not None,
          "hallazgo 6: «paz» en minúscula no hereda la tolerancia del nombre «Paz»")
    check(nc.comparar(["La Paz trae paz."], "la pas trae paz", {"Paz": []}) is None,
          "la tolerancia sigue valiendo en la posición del nombre")
    # Hallazgo 6c: lo que se oye en lugar del nombre debe parecerse al nombre o a su dicho
    nombres_n = {"Friedrich": ["Frídrij"], "Nietzsche": ["Niche"]}
    check(nc.comparar(nombre, "la escribio carl jung en mil ochocientos ochenta y ocho", nombres_n) is not None,
          "hallazgo 6: «Friedrich Nietzsche» oído como «Carl Jung» falla")
    check(nc.comparar(nombre, "la escribio fridrij niche en mil ochocientos ochenta y ocho", nombres_n) is None,
          "el dicho aprobado se acepta en la posición del nombre")
    check(nc.comparar(nombre, "la escribio friedrich jung en mil ochocientos ochenta y ocho", ["Nietzsche"])
          is not None, "con una lista de nombres, una palabra que no se parece falla")
    check(nc.comparar(["Lo dijo en 1888."], "lo dijo en 12000") is not None, "una cifra fuera de rango en la transcripción es divergencia, no excepción")

    fixtures = ROOT / "tests" / "fixtures" / "narrados"
    informe = json.loads((fixtures / "hyperframes-check-espiga.json").read_text(encoding="utf-8"))
    p = nc.problemas_de_check(informe)
    check(len(p) == 6 and all("outside_safe_zone" in x for x in p), f"el check de la espiga da 6 avisos de zona segura ({len(p)})")
    check(sum("right edge" in x for x in p) == 4 and sum("bottom edge" in x for x in p) == 2,
          "cuatro por el borde derecho y dos por el inferior")
    check(not any("timeline_track_too_dense" in x or "nested_structure" in x for x in p),
          "se ignoran la densidad y la subcomposición")
    mixto = {"lint": {"findings": [{"code": "x", "severity": "error", "message": "roto"}]},
             "layout": {"findings": [{"code": "text_below_floor", "severity": "warning", "message": "chico"},
                                     {"code": "otra", "severity": "warning", "message": "ruido"}]}}
    base = lambda: copy.deepcopy(informe)  # noqa: E731
    mixto = base()
    mixto["lint"]["findings"] = [{"code": "x", "severity": "error", "message": "roto"}]
    mixto["lint"]["errorCount"] = 1
    mixto["layout"]["findings"] = [{"code": "text_below_floor", "severity": "warning", "message": "chico"},
                                   {"code": "otra", "severity": "warning", "message": "ruido"}]
    check(len(nc.problemas_de_check(mixto, 1)) == 2, "un error y un text_below_floor cuentan; otro aviso no")

    def falla(inf, codigo=0, etiqueta=""):
        try:
            nc.problemas_de_check(inf, codigo)
            check(False, etiqueta)
        except nc.ChequeoFallido as e:
            check(True, etiqueta + f" ({e.motivo[:50]})")
    falla({}, 0, "informe vacío lanza ChequeoFallido")
    falla([], 0, "informe que no es objeto lanza ChequeoFallido")
    falla({"layout": {}}, 1, "solo layout vacío con código 1 lanza ChequeoFallido")
    falla({"layout": None}, 0, "layout nulo lanza ChequeoFallido")
    x = base(); x["browserSkipped"] = True
    falla(x, 0, "browserSkipped lanza ChequeoFallido")
    x = base(); x["layout"]["truncated"] = True
    falla(x, 0, "layout truncado lanza ChequeoFallido")
    x = base(); x["layout"]["samples"] = []
    falla(x, 0, "layout sin muestras lanza ChequeoFallido")
    x = base(); x["contrast"]["enabled"] = False
    falla(x, 0, "contrast desactivado lanza ChequeoFallido")
    x = base(); x["craft"]["enabled"] = False
    falla(x, 0, "craft desactivado lanza ChequeoFallido")
    x = base(); del x["audio"]
    falla(x, 0, "sección ausente lanza ChequeoFallido")
    x = base(); x["runtime"]["errorCount"] = 2
    falla(x, 1, "errorCount mayor que los errores leídos lanza ChequeoFallido")
    x = base(); x["layout"]["findings"] = None
    falla(x, 0, "findings mal formado lanza ChequeoFallido, no AttributeError")
    x = base(); x["layout"]["findings"] = ["texto"]
    falla(x, 0, "findings con elementos que no son objetos lanza ChequeoFallido")
    falla(base(), 2, "código de salida 2 con informe sin errores lanza ChequeoFallido")
    check(len(nc.problemas_de_check(base(), 0)) == 6, "con código 0 el informe real sigue dando 6")
    x = base(); x["motion"]["enabled"] = False
    check(len(nc.problemas_de_check(x)) == 6, "motion desactivado es como en la corrida real: no falla")

    crudo = json.loads((fixtures / "hyperframes-transcripcion-espiga.json").read_text(encoding="utf-8"))
    t = nc.palabras_de_transcripcion(crudo)
    check(set(t) == {"texto", "palabras"} and set(t["palabras"][0]) == {"palabra", "inicio"}
          and t["palabras"][1]["inicio"] == 0.6, "transcribir devuelve solo texto y palabras con inicio")
    espiga = ["Esta frase no es de Viktor Frankl.",
              "Quien tiene un porqué para vivir, soporta casi cualquier cómo.",
              "La escribió Friedrich Nietzsche en 1888, como una intuición.",
              "Frankl la citó con su nombre en 1946, al salir de los campos de concentración.",
              "Una frase pensada en un escritorio, y comprobada en el infierno.",
              "¿Cuál es hoy tu porqué?"]
    check(nc.comparar(espiga, t["texto"], ["Viktor"]) is None,
          "la transcripción real de la espiga compara igual al guion (con «Viktor» como nombre)")
    check(nc.comparar(espiga, t["texto"]) is not None, "sin nombres, «Victor» por «Viktor» falla")

    if shutil.which("ffmpeg") and shutil.which("ffprobe"):
        with tempfile.TemporaryDirectory() as d:
            def tono(nombre: str, dur: int, hueco: str | None = None) -> pathlib.Path:
                f = pathlib.Path(d) / nombre
                af = "volume=0.5" + (f",volume=enable='between(t,{hueco})':volume=0" if hueco else "")
                subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                                f"sine=frequency=440:duration={dur}:sample_rate=48000", "-af", af, str(f)],
                               check=True)
                return f
            con_hueco = tono("hueco.wav", 30, "10,12")
            s = nc.silencios(con_hueco)
            check(len(s) == 1 and abs(s[0][0] - 10) < 0.1 and abs(s[0][1] - 12) < 0.1, f"silencios halla el hueco {s}")
            m = nc.medidas(con_hueco)
            check(abs(m["duracion"] - 30) < 0.1 and m["lufs"] < 0 and m["pico"] < 0, f"medidas {m}")
            check(any("silencio" in x for x in nc.audio_ok(con_hueco, 28)), "audio_ok reporta el silencio")
            check(not any("silencio" in x for x in nc.audio_ok(con_hueco, 9)),
                  "un silencio posterior al fin de la narración no cuenta")
            check(any("duración" in x for x in nc.audio_ok(tono("corto.wav", 20), 18)),
                  "audio_ok reporta la duración de 20 s")
            check(not any("duración" in x for x in nc.audio_ok(con_hueco, 28)), "30 s no es problema de duración")
            a_caballo = tono("caballo.wav", 30, "10,15")
            check(any("silencio" in x for x in nc.audio_ok(a_caballo, 12)),
                  "un hueco que cruza fin_narracion se reporta")
            cola = tono("cola.wav", 30, "27.7,30")
            check(not any("silencio" in x for x in nc.audio_ok(cola, 27.7)),
                  "la cola natural que empieza en fin_narracion no se reporta")
            sin_fin = tono("sinfin.wav", 30, "20,30")
            sf = nc.silencios(sin_fin)
            check(len(sf) == 1 and abs(sf[0][1] - 30) < 0.1, f"un silencio sin silence_end llega al final {sf}")
            check(any("silencio" in x for x in nc.audio_ok(sin_fin, 28)),
                  "un silencio sin fin que empieza a media narración se reporta")
            mudo = pathlib.Path(d) / "mudo.wav"
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                            "anullsrc=r=48000:cl=mono", "-t", "30", str(mudo)], check=True)
            try:
                nc.audio_ok(mudo, 28)
                check(False, "audio mudo (medida no finita) lanza ChequeoFallido")
            except nc.ChequeoFallido:
                check(True, "audio mudo (medida no finita) lanza ChequeoFallido")
            try:
                nc.medidas(pathlib.Path(d) / "no-existe.wav")
                check(False, "medir un archivo ausente lanza ChequeoFallido")
            except nc.ChequeoFallido as e:
                check(e.herramienta == "ffprobe", "medir un archivo ausente lanza ChequeoFallido")
    else:
        print("  (omitido: falta ffmpeg o ffprobe)")


def seccion_candidatas() -> None:
    print("candidatas, runs y registro")
    import datetime as dt
    import labkit.narrado as nr

    def pieza(pid, cita, verificada=True, cuerpo=("Texto.",), reemision=None):
        d = {"id": pid, "core": {"subject": "s", "hook": "h", "body": list(cuerpo),
                                 "quote": {"text": cita, "attribution_verified": verificada}}}
        if reemision:
            d["reemision_de"] = reemision
        return d

    a = pieza("2026-01-01-a", "Quien tiene un porqué, vive.")
    a2 = pieza("2026-03-01-a-bis", "quien tiene un PORQUÉ vive", reemision="2026-01-01-a")
    b = pieza("2026-02-01-b", "Otra frase distinta")
    c = pieza("2026-02-02-c", "Frase sin verificar", verificada=False)
    d = pieza("2026-02-03-d", "Fuera de lista")
    e = pieza("2026-02-04-e", "Ya hecha antes")
    todas = [a2, a, b, c, d, e]
    cand = ["2026-01-01-a", "2026-03-01-a-bis", "2026-02-01-b", "2026-02-02-c", "2026-02-04-e"]
    ids = [p["id"] for p in nr.elegibles(todas, cand, [])]
    check("2026-01-01-a" in ids and "2026-03-01-a-bis" not in ids, "reedición cuenta una vez y gana el id anterior")
    check("2026-02-02-c" not in ids, "sin atribución verificada se descarta")
    check("2026-02-03-d" not in ids, "fuera de candidatas se descarta")
    reg = [{"pieza": "otra", "cita": nr.clave_cita("Ya hecha antes"), "run": "x", "construido_en": "2026-01-01T00:00:00Z"}]
    check("2026-02-04-e" not in [p["id"] for p in nr.elegibles(todas, cand, reg)], "cita ya registrada se descarta")
    incierta = [{"pieza": "2026-02-04-e", "cita": nr.clave_cita("Ya hecha antes"), "estado": "incierto",
                 "verificado_en": "2026-11-22T15:03:00+00:00", "problemas": ["el recuento no cambió"]}]
    check("2026-02-04-e" not in [p["id"] for p in nr.elegibles(todas, cand, incierta)],
          "una línea «incierto» del registro también descarta la cita")
    check(ids == sorted(ids), "elegibles sale ordenado por id")
    check(nr.clave_cita("¡Él, así!") == "elasi", "clave: minúsculas, sin tildes ni signos")

    with tempfile.TemporaryDirectory() as t:
        raiz = pathlib.Path(t)
        (raiz / "content" / "published").mkdir(parents=True)
        (raiz / "experiments" / "media-lab" / "narrados").mkdir(parents=True)
        for p in (a, b):
            (raiz / "content" / "published" / f"{p['id']}.json").write_text(json.dumps(p))
        (raiz / "experiments" / "media-lab" / "narrados" / "candidatas.json").write_text(
            json.dumps(["2026-01-01-a", "2026-02-01-b"]))
        ahora = dt.datetime(2026, 11, 20, 9, 5, tzinfo=dt.timezone.utc)
        r = nr.elegir(ahora=ahora, raiz=raiz)
        check(r["pieza"] == "2026-01-01-a" and r["run"] == "NARRADO-20261120-0905", "elegir da pieza y run")
        check(pathlib.Path(r["carpeta"]).is_dir() and r["es_falsa_atribucion"] is True, "elegir crea la carpeta")
        check(not (raiz / "experiments/media-lab/narrados/registro.jsonl").exists(), "elegir no escribe el registro")
        check(nr.es_falsa_atribucion("2026-02-01-b", raiz) and not nr.es_falsa_atribucion("zzz", raiz),
              "es_falsa_atribucion mira candidatas")
        nr.registrar({"pieza": "2026-01-01-a", "cita": nr.clave_cita(a["core"]["quote"]["text"]),
                      "run": r["run"], "construido_en": "2026-11-20T09:05:00Z"}, raiz)
        nr.registrar({"pieza": "2026-02-01-b", "cita": "x", "run": "y", "construido_en": "z"}, raiz)
        lineas = (raiz / "experiments/media-lab/narrados/registro.jsonl").read_text().splitlines()
        check(len(lineas) == 2 and json.loads(lineas[0])["pieza"] == "2026-01-01-a", "registrar añade sin reescribir")
        r2 = nr.elegir(ahora=ahora, raiz=raiz)
        check(r2["pieza"] == "2026-02-01-b", "tras registrar, elegir pasa a la siguiente cita")
        clave_a = nr.clave_cita(a["core"]["quote"]["text"])
        nr.registrar({"pieza": "2026-01-01-a", "cita": clave_a, "estado": "compartido"}, raiz)
        nr.registrar({"pieza": "otra", "cita": "otra", "estado": "verificado"}, raiz)
        nr.registrar({"pieza": "2026-01-01-a", "cita": clave_a, "estado": "incierto"}, raiz)
        ultima = nr.ya_compartida("2026-01-01-a", raiz)
        check(ultima is not None and ultima.get("estado") == "incierto",
              f"ya_compartida devuelve la línea más reciente de la cita ({ultima})")
        nr.registrar({"pieza": "2026-02-01-b", "cita": nr.clave_cita(b["core"]["quote"]["text"]),
                      "run": "y", "construido_en": "z"}, raiz)
        try:
            nr.elegir(ahora=ahora, raiz=raiz)
            check(False, "sin candidatas lanza SinCandidatas")
        except nr.SinCandidatas:
            check(True, "sin candidatas lanza SinCandidatas")


def seccion_construir() -> None:
    print("\n7. construir: orquestación con herramientas falsas")
    from pathlib import Path
    import labkit.narrado as nr
    from labkit import narrado_chequeos as nc
    from labkit import narrado_guion as ng

    guion = _guion_ok()
    guion["pieza"] = "2026-08-23-tarde"
    pieza = json.loads((ROOT / "content" / "published" / "2026-08-23-tarde.json").read_text(encoding="utf-8"))
    aprobada = {n: {"dicho": n, "aprobado_por": "ensayo", "fecha": "2026-11-20"}
                for n in ("Frankl", "Friedrich", "Nietzsche", "Viktor")}
    voces = [e["voz"] for e in guion["escenas"]]
    cita = guion["escenas"][1]["pantalla"]["texto"]

    def raiz_falsa(d: Path) -> Path:
        (d / "content" / "published").mkdir(parents=True)
        (d / "content" / "published" / "2026-08-23-tarde.json").write_text(json.dumps(pieza), encoding="utf-8")
        carpeta = d / "experiments" / "media-lab" / "narrados"
        (carpeta / "2026-08-23-tarde").mkdir(parents=True)
        (carpeta / "candidatas.json").write_text('["2026-08-23-tarde"]', encoding="utf-8")
        (carpeta / "2026-08-23-tarde" / "guion.json").write_text(json.dumps(guion), encoding="utf-8")
        return d

    class Falsas:
        def __init__(self, transcripcion_mp4=None, problemas_audio=(), base=4.0, palabras_cita=None):
            self.sintetizadas, self.orden = [], []
            self.base = base  # 6 frases de 4,1–4,6 s: unos 32 s, dentro de 25–60
            self.palabras_cita = palabras_cita if palabras_cita is not None else cita.split()
            self.mp4 = transcripcion_mp4 if transcripcion_mp4 is not None else " ".join(voces)
            self.problemas_audio = list(problemas_audio)

        def herramientas(self):
            def sintetizar(frase, salida, motor="kokoro"):
                self.sintetizadas.append(frase)
                Path(salida).parent.mkdir(parents=True, exist_ok=True)
                Path(salida).write_bytes(b"wav")
                return self.base + 0.1 * len(self.sintetizadas)

            def mezclar(wavs, inicios, total, salida):
                self.orden.append("mezclar")
                Path(salida).write_bytes(b"mezcla")

            def transcribir(audio):
                self.orden.append("transcribir")
                if str(audio).endswith(".mp4"):
                    return {"texto": self.mp4, "palabras": []}
                palabras = [{"palabra": w, "inicio": 0.2 * k} for k, w in enumerate(self.palabras_cita)]
                return {"texto": " ".join(self.palabras_cita), "palabras": palabras}

            def render(proyecto):
                self.orden.append("render")
                (Path(proyecto) / "renders").mkdir(exist_ok=True)
                mp4 = Path(proyecto) / "renders" / "a.mp4"
                mp4.write_bytes(b"mp4")
                return mp4

            def fotogramas(proyecto, segundos):
                self.orden.append("fotogramas")
                self.segundos = segundos
                hoja = Path(proyecto) / "contact-sheet.jpg"
                hoja.write_bytes(b"jpg")
                return hoja

            return nr.Herramientas(sintetizar=sintetizar, mezclar=mezclar, transcribir=transcribir,
                                   chequeo=lambda proyecto: [], render=render, fotogramas=fotogramas,
                                   audio_ok=lambda mp4, fin: list(self.problemas_audio),
                                   recortar_audio=lambda mp4, hasta, destino, desde=0: mp4)

    # 1. nombres sin aprobar: se para antes de sintetizar
    with tempfile.TemporaryDirectory() as d:
        raiz = raiz_falsa(Path(d))
        f = Falsas()
        sin_aprobar = {n: {"dicho": n, "aprobado_por": "", "fecha": ""} for n in aprobada}
        inf = nr.construir("2026-08-23-tarde", raiz=raiz, tabla=sin_aprobar, herramientas=f.herramientas())
        check(f.sintetizadas == [], "nombres sin aprobar: no se sintetiza nada")
        check(inf["ok"] is False and inf["fase"] == "nombres", "nombres sin aprobar: fase «nombres»")
        check(any("Nietzsche" in p for p in inf["problemas"]) and any("aprobado_por" in p for p in inf["problemas"]),
              "nombres sin aprobar: se nombran y se dice dónde aprobar")
        check((raiz / "experiments/media-lab/narrados/2026-08-23-tarde/build/informe.json").exists(),
              "nombres sin aprobar: deja informe.json")

    # 2. un archivo viejo en build/ desaparece; una corrida limpia deja ok
    with tempfile.TemporaryDirectory() as d:
        raiz = raiz_falsa(Path(d))
        build = raiz / "experiments/media-lab/narrados/2026-08-23-tarde/build"
        build.mkdir()
        (build / "viejo.txt").write_text("x", encoding="utf-8")
        f = Falsas()
        inf = nr.construir("2026-08-23-tarde", raiz=raiz, tabla=aprobada, herramientas=f.herramientas())
        check(not (build / "viejo.txt").exists(), "build/ se vacía antes de construir")
        check(inf["ok"] is True and inf["fase"] == "completo" and inf["problemas"] == [], "corrida limpia: ok")
        check(len(f.sintetizadas) == 6, "una síntesis por frase")
        check("Niche" not in " ".join(f.sintetizadas) and "mil ochocientos ochenta y ocho" in " ".join(f.sintetizadas),
              "la voz lleva las cifras en palabras")
        check(f.orden == ["mezclar", "transcribir", "render", "transcribir", "fotogramas"],
              f"orden de los pasos ({f.orden})")
        check(len(f.segundos) == 6 and f.segundos == sorted(f.segundos), "un fotograma por escena, en orden")
        en_disco = json.loads((build / "informe.json").read_text(encoding="utf-8"))
        check(en_disco == inf, "informe.json es lo que devuelve construir")
        check(Path(inf["mp4"]) == (build / "2026-08-23-tarde.mp4").resolve() and Path(inf["mp4"]).exists(), "el mp4 queda en build/")
        check(Path(inf["hoja"]) == (build / "hoja.jpg").resolve() and Path(inf["hoja"]).exists(), "la hoja queda en build/")
        check(inf["veredicto"] is None and inf["duracion"] > 0, "veredicto vacío y duración")
        # 5. repetir da el mismo informe salvo la hora
        f2 = Falsas()
        inf2 = nr.construir("2026-08-23-tarde", raiz=raiz, tabla=aprobada, herramientas=f2.herramientas())
        quitar = lambda x: {k: v for k, v in x.items() if k != "construido_en"}
        check(quitar(inf) == quitar(inf2), "dos corridas dan el mismo informe salvo construido_en")

    # 2b. un build compartido desde el móvil no se vuelve a construir encima: build/ queda intacto
    for paso, rehace in (("compartido", False), ("verificado", False), ("incierto", False), ("descartado", True)):
        with tempfile.TemporaryDirectory() as d:
            raiz = raiz_falsa(Path(d))
            build = raiz / "experiments/media-lab/narrados/2026-08-23-tarde/build"
            build.mkdir()
            (build / "informe.json").write_text('{"viejo": true}', encoding="utf-8")
            (build / "movil.json").write_text(json.dumps({"paso": paso}), encoding="utf-8")
            (build / "2026-08-23-tarde.mp4").write_bytes(b"mp4 publicado")
            antes = sorted((p.name, p.read_bytes()) for p in build.iterdir())
            f = Falsas()
            inf = nr.construir("2026-08-23-tarde", raiz=raiz, tabla=aprobada, herramientas=f.herramientas())
            if rehace:
                check(inf["ok"] is True and not (build / "movil.json").exists(),
                      "movil.json «descartado»: se reconstruye como siempre")
            else:
                check(inf["ok"] is False and inf["fase"] == "movil" and any(paso in p for p in inf["problemas"])
                      and f.sintetizadas == [] and sorted((p.name, p.read_bytes()) for p in build.iterdir()) == antes,
                      f"movil.json «{paso}»: ok false, fase «movil» y build/ intacto ({inf['fase']})")
    with tempfile.TemporaryDirectory() as d:
        raiz = raiz_falsa(Path(d))
        build = raiz / "experiments/media-lab/narrados/2026-08-23-tarde/build"
        build.mkdir()
        (build / "movil.json").write_text("{roto", encoding="utf-8")
        inf = nr.construir("2026-08-23-tarde", raiz=raiz, tabla=aprobada, herramientas=Falsas().herramientas())
        check(inf["fase"] == "movil" and (build / "movil.json").exists(), "movil.json ilegible: tampoco se vacía")

    # 3. a la transcripción le falta una palabra
    with tempfile.TemporaryDirectory() as d:
        raiz = raiz_falsa(Path(d))
        f = Falsas(transcripcion_mp4=" ".join(voces).replace("soporta ", ""))
        inf = nr.construir("2026-08-23-tarde", raiz=raiz, tabla=aprobada, herramientas=f.herramientas())
        check(inf["ok"] is False and inf["fase"] == "ida_y_vuelta", "palabra perdida: falla la ida y vuelta")
        check(any("soporta" in p for p in inf["problemas"]), "palabra perdida: el problema la nombra")

    # 4. un chequeo de audio que falla para el proceso antes de transcribir el mp4
    with tempfile.TemporaryDirectory() as d:
        raiz = raiz_falsa(Path(d))
        f = Falsas(problemas_audio=["sonoridad -13 LUFS"])
        inf = nr.construir("2026-08-23-tarde", raiz=raiz, tabla=aprobada, herramientas=f.herramientas())
        check(inf["ok"] is False and inf["fase"] == "audio" and inf["problemas"] == ["sonoridad -13 LUFS"],
              "audio: falla y lo cuenta")
        check(f.orden.count("transcribir") == 1, "audio: no se transcribe el mp4")

    # 5. herramienta que lanza ChequeoFallido
    with tempfile.TemporaryDirectory() as d:
        raiz = raiz_falsa(Path(d))
        f = Falsas()
        h = f.herramientas()

        def rota(proyecto):
            raise nc.ChequeoFallido("hyperframes check", "no corrió")
        h = nr.Herramientas(**{**h.__dict__, "chequeo": rota})
        inf = nr.construir("2026-08-23-tarde", raiz=raiz, tabla=aprobada, herramientas=h)
        check(inf["ok"] is False and inf["fase"] == "chequeo" and "no corrió" in inf["problemas"][0],
              "herramienta rota: queda en el informe")

    # 7. imprevistos: quedan en el informe y se relanzan; nada de una corrida anterior sobrevive
    with tempfile.TemporaryDirectory() as d:
        raiz = raiz_falsa(Path(d))
        h = Falsas().herramientas()

        def explota(proyecto):
            raise RuntimeError("se cayó")
        h = nr.Herramientas(**{**h.__dict__, "render": explota})
        try:
            nr.construir("2026-08-23-tarde", raiz=raiz, tabla=aprobada, herramientas=h)
            check(False, "excepción imprevista: se relanza")
        except RuntimeError:
            check(True, "excepción imprevista: se relanza")
        en_disco = json.loads((raiz / "experiments/media-lab/narrados/2026-08-23-tarde/build/informe.json")
                              .read_text(encoding="utf-8"))
        check(en_disco["ok"] is False and "RuntimeError" in en_disco["problemas"][0],
              "excepción imprevista: informe ok false con el tipo")

    with tempfile.TemporaryDirectory() as d:
        raiz = raiz_falsa(Path(d))
        carpeta = raiz / "experiments/media-lab/narrados"
        nr.construir("2026-08-23-tarde", raiz=raiz, tabla=aprobada, herramientas=Falsas().herramientas())
        (carpeta / "pronunciacion.json").write_text("{roto", encoding="utf-8")
        try:
            nr.construir("2026-08-23-tarde", raiz=raiz, herramientas=Falsas().herramientas())
            check(False, "pronunciacion.json corrupto: se relanza")
        except ValueError:
            check(True, "pronunciacion.json corrupto: se relanza")
        build = carpeta / "2026-08-23-tarde" / "build"
        info = json.loads((build / "informe.json").read_text(encoding="utf-8"))
        check(info["ok"] is False and not (build / "2026-08-23-tarde.mp4").exists() and not (build / "hoja.jpg").exists(),
              "pronunciacion.json corrupto: ni informe ok ni mp4 viejos")

    with tempfile.TemporaryDirectory() as d:
        raiz = raiz_falsa(Path(d))
        build = raiz / "experiments/media-lab/narrados/2026-08-23-tarde/build"
        build.mkdir()
        (build / "2026-08-23-tarde.mp4").write_bytes(b"viejo")
        sin_aprobar = {n: {"dicho": n, "aprobado_por": "", "fecha": ""} for n in aprobada}
        nr.construir("2026-08-23-tarde", raiz=raiz, tabla=sin_aprobar, herramientas=Falsas().herramientas())
        check(not (build / "2026-08-23-tarde.mp4").exists() and (build / "informe.json").exists(),
              "parada en la compuerta de nombres: el mp4 viejo desaparece")

    # Hallazgo 4: construir no vacía nada que no sea suyo
    def se_niega(etiqueta, pieza_id="2026-08-23-tarde", **kw):
        f = Falsas()
        try:
            nr.construir(pieza_id, tabla=aprobada, herramientas=f.herramientas(), **kw)
            check(False, etiqueta)
        except ValueError as e:
            check(f.sintetizadas == [], f"{etiqueta} ({str(e)[:60]})")

    with tempfile.TemporaryDirectory() as d:
        raiz = raiz_falsa(Path(d))
        carpeta = raiz / "experiments/media-lab/narrados/2026-08-23-tarde"
        real = ROOT / "experiments/media-lab/narrados/2026-08-23-tarde"
        se_niega("hallazgo 4: salida = la carpeta real del guion (fuera de temp) se niega", raiz=raiz, salida=real)
        check((real / "guion.json").exists(), "hallazgo 4: el guion real sigue en su sitio")
        se_niega("hallazgo 4: salida «build» en la carpeta de otra pieza se niega",
                 raiz=raiz, salida=ROOT / "experiments/media-lab/narrados/otra-pieza/build")
        check(not (ROOT / "experiments/media-lab/narrados/otra-pieza").exists(), "hallazgo 4: no se creó nada")
        se_niega("hallazgo 4: salida fuera de temp y de la pieza se niega", raiz=raiz,
                 salida=ROOT / "experiments/media-lab/results/no-existe-narrado")
        se_niega("hallazgo 4: salida = la carpeta temporal del sistema se niega", raiz=raiz,
                 salida=Path(tempfile.gettempdir()))
        se_niega("hallazgo 4: una carpeta con guion.json nunca se vacía", raiz=raiz, salida=carpeta)
        check((carpeta / "guion.json").exists(), "hallazgo 4: el guion de la carpeta temporal sigue")
        repo = Path(d) / "repo"
        (repo / ".git").mkdir(parents=True)
        se_niega("hallazgo 4: una carpeta con .git nunca se vacía", raiz=raiz, salida=repo)
        check((repo / ".git").is_dir(), "hallazgo 4: .git sigue")
        for malo in ("../2026-08-23-tarde", "a/b", "..", "", "x..y"):
            se_niega(f"hallazgo 4: pieza_id {malo!r} se niega", pieza_id=malo, raiz=raiz)
        propia = Path(d) / "salida-propia"
        inf = nr.construir("2026-08-23-tarde", raiz=raiz, tabla=aprobada, herramientas=Falsas().herramientas(),
                           salida=propia)
        check(inf["ok"] is True and (propia / "informe.json").exists(), "una salida dentro de temp se acepta")

    # Hallazgo 4: si vaciar falla, no queda un informe ok viejo
    with tempfile.TemporaryDirectory() as d:
        raiz = raiz_falsa(Path(d))
        build = raiz / "experiments/media-lab/narrados/2026-08-23-tarde/build"
        build.mkdir()
        (build / "informe.json").write_text('{"ok": true}', encoding="utf-8")
        original = nr.shutil.rmtree

        def rmtree_roto(*a, **k):
            raise OSError("disco ocupado")
        nr.shutil.rmtree = rmtree_roto
        try:
            nr.construir("2026-08-23-tarde", raiz=raiz, tabla=aprobada, herramientas=Falsas().herramientas())
            check(False, "hallazgo 4: vaciar fallido se relanza")
        except OSError:
            check(True, "hallazgo 4: vaciar fallido se relanza")
        finally:
            nr.shutil.rmtree = original
        quedo = json.loads((build / "informe.json").read_text(encoding="utf-8"))
        check(quedo["ok"] is False and "disco ocupado" in quedo["problemas"][0],
              "hallazgo 4: tras un vaciado fallido el informe dice ok false")

    # Hallazgo 6a: una tabla con entradas malas para antes de sintetizar
    with tempfile.TemporaryDirectory() as d:
        raiz = raiz_falsa(Path(d))
        f = Falsas()
        mala = {**aprobada, "no": {"dicho": "sí", "aprobado_por": "hec", "fecha": "2026-11-20"}}
        inf = nr.construir("2026-08-23-tarde", raiz=raiz, tabla=mala, herramientas=f.herramientas())
        check(inf["ok"] is False and inf["fase"] == "pronunciacion" and any("«no»" in p for p in inf["problemas"])
              and f.sintetizadas == [], "hallazgo 6: entrada en minúscula: fase «pronunciacion», nada sintetizado")

    # Hallazgo 6c en la ida y vuelta: otro nombre en lugar del escrito
    with tempfile.TemporaryDirectory() as d:
        raiz = raiz_falsa(Path(d))
        f = Falsas(transcripcion_mp4=" ".join(voces).replace("Friedrich Nietzsche", "Carl Jung"))
        inf = nr.construir("2026-08-23-tarde", raiz=raiz, tabla=aprobada, herramientas=f.herramientas())
        check(inf["ok"] is False and inf["fase"] == "ida_y_vuelta", "hallazgo 6: «Carl Jung» por «Friedrich Nietzsche» falla")

    # Menores: duración antes del render y tiempos de la cita
    with tempfile.TemporaryDirectory() as d:
        raiz = raiz_falsa(Path(d))
        f = Falsas(base=2.0)
        inf = nr.construir("2026-08-23-tarde", raiz=raiz, tabla=aprobada, herramientas=f.herramientas())
        check(inf["ok"] is False and inf["fase"] == "tiempos" and "render" not in f.orden
              and any("25" in p for p in inf["problemas"]), f"un reel de menos de 25 s se para antes del render ({inf['problemas']})")
        f = Falsas(base=11.0)
        inf = nr.construir("2026-08-23-tarde", raiz=raiz, tabla=aprobada, herramientas=f.herramientas())
        check(inf["ok"] is False and inf["fase"] == "tiempos", "un reel de más de 60 s se para antes del render")
        inf = nr.construir("2026-08-23-tarde", raiz=raiz, tabla=aprobada, herramientas=Falsas().herramientas())
        check(inf["ok"] is True and inf["cita_tiempos"] == "transcritos", "cita_tiempos: transcritos")
        inf = nr.construir("2026-08-23-tarde", raiz=raiz, tabla=aprobada,
                           herramientas=Falsas(palabras_cita=cita.split()[:4]).herramientas())
        check(inf["ok"] is True and inf["cita_tiempos"] == "repartidos", "cita_tiempos: repartidos")
    import inspect
    from labkit import narrado_voz as nv
    check("hyperframes@" not in inspect.getsource(nv) and nv.VERSION is nc.VERSION,
          "narrado_voz usa la única VERSION de hyperframes")

    # 6. revisar
    with tempfile.TemporaryDirectory() as d:
        raiz = raiz_falsa(Path(d))
        try:
            nr.revisar("2026-08-23-tarde", "PASS", raiz=raiz)
            check(False, "revisar sin informe se niega")
        except ValueError:
            check(True, "revisar sin informe se niega")
        inf = nr.construir("2026-08-23-tarde", raiz=raiz, tabla=aprobada, herramientas=Falsas().herramientas())
        import hashlib
        guion_json = raiz / "experiments/media-lab/narrados/2026-08-23-tarde/guion.json"
        check(inf["sha256_mp4"] == hashlib.sha256(Path(inf["mp4"]).read_bytes()).hexdigest()
              and inf["sha256_guion"] == hashlib.sha256(guion_json.read_bytes()).hexdigest(),
              "hallazgo 7: el informe lleva el sha256 del mp4 y del guion")
        ruta_inf = raiz / "experiments/media-lab/narrados/2026-08-23-tarde/build/informe.json"

        def revisar_se_niega(etiqueta):
            antes = ruta_inf.read_text(encoding="utf-8")
            try:
                nr.revisar("2026-08-23-tarde", "PASS", raiz=raiz)
                check(False, etiqueta)
            except ValueError as e:
                check(ruta_inf.read_text(encoding="utf-8") == antes, f"{etiqueta} ({str(e)[:50]})")

        original_guion = guion_json.read_bytes()
        guion_json.write_bytes(original_guion + b"\n")
        revisar_se_niega("hallazgo 7: revisar con el guion cambiado se niega y no anota nada")
        guion_json.write_bytes(original_guion)
        mp4 = Path(inf["mp4"])
        mp4.write_bytes(b"otro mp4")
        revisar_se_niega("hallazgo 7: revisar con el mp4 cambiado se niega")
        mp4.unlink()
        revisar_se_niega("hallazgo 7: revisar sin el mp4 se niega")
        inf = nr.construir("2026-08-23-tarde", raiz=raiz, tabla=aprobada, herramientas=Falsas().herramientas())
        out = nr.revisar("2026-08-23-tarde", "PASS", raiz=raiz)
        check(out["veredicto"] == "PASS" and out["ok"] is True, "PASS deja el informe usable")
        out = nr.revisar("2026-08-23-tarde", "FAIL", raiz=raiz)
        check(out["veredicto"] == "FAIL" and out["ok"] is False, "FAIL marca la construcción como inservible")
        try:
            nr.revisar("2026-08-23-tarde", "PASS", raiz=raiz)
            check(False, "revisar sobre un informe no ok se niega")
        except ValueError:
            check(True, "revisar sobre un informe no ok se niega")


def seccion_texto() -> None:
    print("\n8. Escena de texto llano")
    from labkit import narrado_guion as ng
    from labkit import narrado_proyecto as np_
    from labkit.narrado_voz import duracion_total, linea_de_tiempo

    pieza = json.loads((ROOT / "content" / "published" / "2026-08-23-tarde.json").read_text(encoding="utf-8"))
    guion = ng.cargar(GUION_PAPEL)
    tipos = [e["tipo"] for e in guion["escenas"]]
    check(tipos.count("texto") == 1 and len(tipos) == 7, "el guion de ejemplo parte la frase larga con una escena de texto")
    check(ng.validar(guion, pieza, True) == [], "y sigue siendo válido contra la pieza")
    falso = json.loads(json.dumps(guion))
    falso["escenas"][4]["pantalla"]["texto"] = "al salir de Auschwitz en 1944"
    pr = ng.validar(falso, pieza, True)
    check(any("Auschwitz" in p for p in pr) and any("1944" in p for p in pr), "el texto llano también se coteja con la pieza")
    sin = json.loads(json.dumps(guion))
    del sin["escenas"][4]["pantalla"]["texto"]
    check(ng.validar(sin, pieza, True) != [], "una escena de texto sin `texto` es un problema")
    tiempos = linea_de_tiempo(tipos, [2.2, 3.9, 4.8, 3.2, 2.9, 4.1, 1.2])
    h = np_.html(guion, tiempos, duracion_total(tiempos), None)
    check(h.count("<section") == 7 and 'class="texto"' in h and "al salir de los campos de concentración" in h,
          "el generador pinta la escena de texto")
    guion_js = h.split("<script>")[-1]
    check("scale" not in guion_js.lower() and h.count("#noche") == h.replace('class="texto"', "").count("#noche"),
          "sin escalados ni un segundo cambio de fondo")


def _guion_collage() -> dict:
    g = json.loads((GUION_PAPEL)
                   .read_text(encoding="utf-8"))
    g["diseno"] = "collage"
    e = g["escenas"]
    e[0]["pantalla"].update(rotulos=["Esta", "frase", "NO", "es de", "Viktor", "Frankl"], destacar=["NO"])
    e[1]["pantalla"]["destacar"] = ["porqué"]
    e[2]["figura"] = "nietzsche-escritorio"
    e[3].update(figura="hombre-maleta", decorado=["sol", "alambrada"], tono="sobrio")
    e[4]["pantalla"]["rotulos"] = ["Al salir", "de los campos", "de concentración"]
    e[5]["pantalla"]["rotulos"] = ["Una frase", "pensada en un escritorio", "y comprobada", "en el infierno"]
    return g


def seccion_collage() -> None:
    print("\n9. Guion collage y figuras")
    from labkit import narrado_figuras as nf
    from labkit import narrado_guion as ng
    from PIL import Image, ImageDraw

    pieza = json.loads((ROOT / "content" / "published" / "2026-08-23-tarde.json").read_text(encoding="utf-8"))
    papel = ng.cargar(GUION_PAPEL)
    ok = _guion_collage()

    check(ng.validar(ok, pieza, True, True) == [], f"guion collage válido ({ng.validar(ok, pieza, True, True)})")
    check(ng.validar(ok, pieza, True, False) != [], "tachado en collage exige estar en etiqueta_arrancada")
    lista = ROOT / "experiments" / "media-lab" / "narrados" / "etiqueta_arrancada.json"
    check(lista.exists() and json.loads(lista.read_text(encoding="utf-8")) == ["2026-08-23-tarde"],
          "la lista de etiqueta arrancada empieza solo con 2026-08-23-tarde")

    def uno(que: str, trozo: str, cambio, base=None) -> None:
        g = copy.deepcopy(base or ok)
        cambio(g["escenas"])
        pr = ng.validar(g, pieza, True, True)
        check(len(pr) == 1 and trozo in pr[0], f"{que}: un solo problema con «{trozo}» ({pr})")

    uno("rótulos que no dicen la voz", "rotulos", lambda e: e[0]["pantalla"]["rotulos"].remove("frase"))
    uno("destacar fuera de rótulos", "destacar", lambda e: e[0]["pantalla"].update(destacar=["nunca"]))
    uno("destacar en cita fuera del texto", "destacar", lambda e: e[1]["pantalla"].update(destacar=["nunca"]))
    uno("destacar que no es lista", "destacar", lambda e: e[0]["pantalla"].update(destacar="NO"))
    uno("rótulos que no son lista", "rotulos", lambda e: e[0]["pantalla"].update(rotulos="Esta frase"))
    uno("figura en papel", "solo en collage", lambda e: e[2].update(figura="nietzsche-escritorio"), papel)
    for campo, valor in (("figura_claro", "x"), ("figura_oscuro", "x"), ("decorado", ["sol"]), ("tono", "sobrio")):
        uno(f"{campo} en papel", "solo en collage", lambda e: e[5].update({campo: valor}), papel)
    for campo, valor in (("rotulos", ["Una frase"]), ("destacar", ["frase"])):
        uno(f"pantalla.{campo} en papel", "solo en collage",
            lambda e: e[5]["pantalla"].update({campo: valor}), papel)
    uno("figura en cita", "figura", lambda e: e[1].update(figura="nietzsche-escritorio"))
    uno("figura en contraste", "figura", lambda e: e[5].update(figura="nietzsche-escritorio"))
    uno("figura_claro fuera de contraste", "figura_claro", lambda e: e[2].update(figura_claro="hombre-maleta"))
    uno("figura que no es un id", "figura", lambda e: e[2].update(figura=""))
    uno("tono desconocido", "tono", lambda e: e[3].update(tono="alegre"))
    uno("decorado desconocido", "volcan", lambda e: e[2].update(decorado=["volcan"]))
    uno("alambrada en tono normal", "alambrada", lambda e: e[2].update(decorado=["alambrada"]))
    uno("rótulo con un nombre inventado", "no aparece en la pieza",
        lambda e: e[0]["pantalla"]["rotulos"].__setitem__(5, "Goethe"))
    uno("nombre inventado en versales", "GOETHE",
        lambda e: e[0]["pantalla"]["rotulos"].__setitem__(5, "GOETHE"))
    uno("tachado al autor de la cita", "autor de la cita",
        lambda e: e[0]["pantalla"].update(nombre="Friedrich Nietzsche"))
    uno("rótulos en la portada de texto", "portada", lambda e: e.__setitem__(0, {
        "tipo": "texto", "voz": e[0]["voz"],
        "pantalla": {"texto": "Esta frase", "rotulos": e[0]["pantalla"]["rotulos"]}}))
    uno("año que no es texto", "pantalla.ano", lambda e: e[2]["pantalla"].update(ano=1888))

    uno("un apellido del autor en medio del nombre", "autor de la cita",
        lambda e: e[0]["pantalla"].update(nombre="Friedrich Nietzsche Viktor"))
    check(ng._nombra_al_autor("Marco Aurelio Antonino", "Marco Aurelio"),
          "cualquier palabra del nombre que esté en el autor lo delata")
    check(not ng._nombra_al_autor("Viktor Frankl", "Friedrich Nietzsche (1844-1900)"),
          "Viktor Frankl no es el autor")
    check(not ng._nombra_al_autor("Juan de la Cruz", "Teresa de Jesús"), "las palabras funcionales no delatan")
    uno("rótulos que parten las palabras", "rotulos",
        lambda e: e[0]["pantalla"].update(rotulos=["Esta fra", "se", "NO", "es de", "Viktor", "Frankl"]))
    uno("rótulo con una coma que la voz no tiene", "no dice la voz", lambda e: e[0]["pantalla"].update(
        rotulos=["Esta", "frase", "NO,", "es de", "Viktor", "Frankl"], destacar=["NO,"]))
    uno("rótulo con un signo suelto de más", "rotulos",
        lambda e: e[0]["pantalla"]["rotulos"].insert(3, "—"))
    uno("rótulo sin la tilde de la voz", "rotulos",
        lambda e: e[4]["pantalla"].update(rotulos=["Al salir", "de los campos", "de concentracion"]))
    con_signo = copy.deepcopy(ok)
    con_signo["escenas"][4]["pantalla"]["rotulos"] = ["AL salir", "de los campos", "de concentración."]
    check(ng.validar(con_signo, pieza, True, True) == [], "el signo que la voz sí tiene se admite, y otra caja")

    sin_ano = copy.deepcopy(ok)
    del sin_ano["escenas"][2]["pantalla"]["ano"]
    sin_ano_papel = copy.deepcopy(papel)
    del sin_ano_papel["escenas"][2]["pantalla"]["ano"]
    check(ng.validar(sin_ano, pieza, True, True) == [], "nombre_ano sin ano vale en collage")
    check(ng.validar(sin_ano_papel, pieza, True) != [], "y sigue siendo obligatorio en papel")
    contraste_alambrada = copy.deepcopy(ok)
    contraste_alambrada["escenas"][5]["decorado"] = ["alambrada"]
    check(ng.validar(contraste_alambrada, pieza, True, True) == [], "alambrada en contraste sin tono sobrio")
    check(ng.tono(ok["escenas"], 4) == "sobrio", "texto hereda el tono de la escena anterior")
    check(ng.tono(ok["escenas"], 3) == "sobrio" and ng.tono(ok["escenas"], 5) == "normal",
          "cada escena tiene su tono; por defecto, normal")
    propio = copy.deepcopy(ok["escenas"])
    propio[4]["decorado"] = ["sol"]
    check(ng.tono(propio, 4) == "normal", "un texto con decorado propio no hereda")

    # Figuras
    with tempfile.TemporaryDirectory() as d:
        carpeta = pathlib.Path(d)
        (carpeta / "a.webp").write_bytes(b"figura")
        entrada = {"archivo": "a.webp", "muestra": "x", "tipo": "retrato", "encuadre": "medio", "persona": "X",
                   "murio": 1900, "origen": "x", "prompt": "x", "sha256": hashlib.sha256(b"figura").hexdigest(),
                   "aprobada_por": "usuario", "fecha": "2026-12-23"}
        guion = {"escenas": [{"figura": "fig-a"}, {"figura_claro": "fig-a", "figura_oscuro": "fig-a"}]}

        def con(**cambios):
            (carpeta / "figuras.json").write_text(json.dumps({"fig-a": {**entrada, **cambios}}), encoding="utf-8")
            return nf.problemas(guion, carpeta)

        check(nf.usadas(ok) == ["nietzsche-escritorio", "hombre-maleta"], "usadas, en orden")
        check(nf.usadas(guion) == ["fig-a"], "usadas, sin repetir")
        check(con() == [], "figura válida")
        check(con(murio=1925) == [], "retrato de quien murió hace 101 años")
        check(con(tipo="silueta", murio=None) == [], "una silueta no pide año de muerte")
        for que, cambios in (("sin aprobar", {"aprobada_por": ""}), ("sha256 distinto", {"sha256": "0" * 64}),
                             ("archivo que falta", {"archivo": "no.webp"}),
                             ("retrato muerto hace 100 años", {"murio": 1926}),
                             ("retrato sin año de muerte", {"murio": None})):
            pr = con(**cambios)
            check(len(pr) == 1 and "fig-a" in pr[0], f"{que}: un problema con el id ({pr})")
        for que, cambios in (("tipo mal escrito", {"tipo": "Retrato", "murio": 2000}),
                             ("sin tipo", {"tipo": None, "murio": 2000})):
            pr = con(**cambios)
            check(len(pr) == 1 and "fig-a" in pr[0] and "tipo" in pr[0], f"{que}: un problema con el id ({pr})")
        con()
        pr = nf.problemas({"escenas": [{"figura": "otra"}]}, carpeta)
        check(len(pr) == 1 and "otra" in pr[0], f"id ausente: un problema con el id ({pr})")
        check(nf.problemas(papel, carpeta / "no-hay") == [], "sin figuras no hay nada que exigir")

        # Recorte: verde con un círculo rojo, dentro una franja turquesa y otra oscura, y una mota suelta
        verde = Image.new("RGB", (400, 600), (46, 231, 114))
        dib = ImageDraw.Draw(verde)
        dib.ellipse((100, 150, 299, 449), fill=(200, 30, 30))
        dib.rectangle((150, 250, 249, 269), fill=(150, 215, 200))
        dib.rectangle((150, 300, 249, 319), fill=(40, 100, 96))
        dib.rectangle((360, 40, 367, 47), fill=(200, 30, 30))
        fuente = carpeta / "verde.png"
        verde.save(fuente)
        r = nf.recortar(fuente)
        w, h = r.size
        check(r.mode == "RGBA" and all(r.getpixel(p)[3] == 0 for p in
                                       ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1))), "esquinas transparentes")
        check(r.getpixel((w // 2, h // 2))[3] == 255, "centro opaco")
        check(w <= 205 and h <= 305, f"la mota queda fuera y se recorta al contenido ({r.size})")
        claro = r.getpixel((100, 110))
        check(max(claro[:3]) - min(claro[:3]) <= 8, f"el tinte turquesa claro se neutraliza ({claro})")
        check(r.getpixel((100, 160))[:3] == (40, 100, 96), f"lo oscuro no cambia ({r.getpixel((100, 160))})")
        grande = Image.new("RGB", (1400, 2000), (46, 231, 114))
        ImageDraw.Draw(grande).rectangle((300, 100, 1099, 1899), fill=(90, 60, 50))
        grande.save(carpeta / "grande.png")
        inicio = time.monotonic()
        alto = nf.recortar(carpeta / "grande.png").height
        check(alto == 1600 and time.monotonic() - inicio < 10, f"reduce a 1600 px de alto en menos de 10 s ({alto})")
        try:
            Image.new("RGB", (80, 80), (90, 90, 90)).save(carpeta / "gris.png")
            nf.recortar(carpeta / "gris.png")
            check(False, "sin fondo verde: ValueError")
        except ValueError:
            check(True, "sin fondo verde: ValueError")

        nueva = carpeta / "nueva"
        datos = {"muestra": "un círculo", "tipo": "objeto", "encuadre": "entero", "persona": "", "murio": None,
                 "origen": "prueba", "prompt": "", "aprobada_por": "usuario", "aprobado_por": "usuario"}
        e = nf.anadir(nueva, "circulo", fuente, datos)
        check(e["aprobada_por"] == "" and nf.cargar(nueva) == {"circulo": e} and "aprobado_por" not in e,
              "anadir deja aprobada_por vacío aunque datos lo traiga")
        check(set(e) == set(entrada) and e["sha256"] == hashlib.sha256((nueva / e["archivo"]).read_bytes()).hexdigest(),
              "entrada completa, con el sha256 del archivo")
        for malo in ("circulo", "../fuera"):
            try:
                nf.anadir(nueva, malo, fuente, datos)
                check(False, f"anadir rechaza el id {malo}")
            except ValueError:
                check(True, f"anadir rechaza el id {malo}")

        rota = carpeta / "rota"
        nf.anadir(rota, "primera", fuente, datos)
        antes = (rota / "figuras.json").read_bytes()
        reemplazar = os.replace

        def falla(*_):
            raise OSError("disco lleno")

        os.replace = falla
        try:
            nf.anadir(rota, "segunda", fuente, datos)
            check(False, "si no se puede escribir el manifiesto, anadir falla")
        except OSError:
            check(True, "si no se puede escribir el manifiesto, anadir falla")
        finally:
            os.replace = reemplazar
        check((rota / "figuras.json").read_bytes() == antes, "el manifiesto queda como estaba")
        check(sorted(p.name for p in rota.iterdir()) == ["figuras.json", "primera.webp"],
              f"sin imagen huérfana ni temporal ({sorted(p.name for p in rota.iterdir())})")
        check(nf.anadir(rota, "segunda", fuente, datos)["archivo"] == "segunda.webp", "y el id se puede reintentar")

        import lab
        original = lab.LAB
        lab.LAB = carpeta / "lab"
        try:
            args = ["narrado", "figura", "--id", "circulo", "--imagen", str(fuente), "--muestra", "un círculo",
                    "--tipo", "objeto", "--encuadre", "entero"]
            salidas = []
            for _ in range(2):
                a = lab.construir().parse_args(args)
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    try:
                        codigo = a.func(a)
                    except ValueError:
                        codigo = 2  # `main` convierte ValueError en salida 2
                salidas.append((codigo, buf.getvalue()))
        finally:
            lab.LAB = original
        check(salidas[0][0] == 0 and json.loads(salidas[0][1])["figura"]["aprobada_por"] == "",
              "lab.py narrado figura emite la entrada sin aprobar")
        check(salidas[1][0] == 2, "lab.py narrado figura: salida 2 si el id ya existe")


def _oido(frase: str, paso: float = 0.4) -> list[dict]:
    """Transcripción de juguete: una palabra cada `paso` segundos."""
    return [{"palabra": w, "inicio": round(i * paso, 2)} for i, w in enumerate(frase.split())]


def seccion_ritmos() -> None:
    print("\n10. Ritmos del collage")
    from labkit import narrado_ritmos as nri
    from labkit import narrado_voz as nv

    P = lambda *ps: [{"palabra": w, "inicio": t} for w, t in ps]
    ts, ok = nri.instantes(["Quien", "tiene", "un", "porqué"],
                           P(("quien", 0), ("tiene", .34), ("un", .69), ("por", .81), ("qué", 1.01)), 3.6, 5.0)
    check(ok and ts == [3.6, 3.94, 4.29, 4.41], f"«por qué» partido casa con «porqué» ({ts})")
    ts, ok = nri.instantes(["Viktor", "Frankl"], P(("Víctor", 0), ("Franklin", .4)), 1, 2)
    check(ok and ts == [1.0, 1.4], f"nombre mal transcrito, mismo sitio ({ts})")
    ts, ok = nri.instantes(["hola", "mundo"], P(("nada", 0), ("que", .5)), 0, 1)
    check(not ok and ts[0] == 0 and 0 < ts[1] < 1, f"sin parecido: repartidos por longitud ({ts})")
    check(ts == sorted(ts), "nunca retroceden")
    ts, ok = nri.instantes(["en", "Kant", "pensó"], P(("en", 0), ("cant", .5), ("pensó", 1.0)), 0, 2)
    check(ok and ts == [0.0, 0.5, 1.0], f"primera letra mal oída: el inicio de su palabra ({ts})")
    ts, ok = nri.instantes(["pensó", "Hegel"], P(("pensó", 0), ("Egel", 2.0)), 0, 3)
    check(ok and ts == [0.0, 2.0], f"«Hegel» oído «Egel» no entra antes de oírse ({ts})")
    ts, ok = nri.instantes(["de", "Hume", "ya"], P(("de", 0), ("eya", 2.0)), 0, 3)
    check(ok and ts == [0.0, 0.5, 2.0], f"una letra suelta casada en la palabra siguiente no arrastra ({ts})")
    ts, ok = nri.instantes(["de", "Hegel"], P(("dee", 0), ("gel", 2.0)), 0, 3)
    check(ok and ts == [0.0, 2.0], f"una letra suelta en la palabra anterior no gana a la que casa «Hegel» ({ts})")
    ts, ok = nri.instantes(["de", "Hegel"], P(("de", 0), ("eg", 2.0), ("el", 2.5)), 0, 3)
    check(ok and ts == [0.0, 1.0], f"la mayoría no se suma entre palabras oídas: se reparte ({ts})")
    hegel = {"tipo": "texto", "voz": "pensó Hegel", "pantalla": {"texto": "pensó Hegel"}}
    r = nri.de_escena(hegel, P(("pensó", 0), ("Egel", 2.0)), {"inicio": 0.0, "fin": 3.0})
    check(r["palabras"] == [0.0, 2.0] and r["transcritos"], f"y lo mismo por escena ({r})")
    for que, trozo, oido in (("cifras en el texto, letras en la voz", "1888", "mil ochocientos ochenta y ocho"),
                             ("letras en el texto, cifras en la voz", "mil ochocientos ochenta y ocho", "1888,")):
        ts, ok = nri.instantes(["en", trozo], P(("en", 0), *((w, .5 + i * .2) for i, w in enumerate(oido.split()))),
                               0, 3)
        check(ok and ts == [0.0, 0.5], f"año, {que} ({ts})")
    ts, ok = nri.instantes(["hay", "cosas"], P(("hay", 0), ("100%", .3), ("cosas", .6)), 0, 1)
    check(ok and ts == [0.0, 0.6], f"una cifra que no es año no rompe nada ({ts})")

    t = nv.linea_de_tiempo(["tachado", "cita"], [2.0, 3.0], {"tachado": 1.3})
    check(round(t[1]["inicio"] - t[0]["fin"], 3) == 1.3, "pausa de 1,3 s tras tachado")
    antes = [{"inicio": 0.6, "fin": 2.6, "escena_desde": 0.0, "escena_hasta": 3.1},
             {"inicio": 3.3, "fin": 6.3, "escena_desde": 3.1, "escena_hasta": 8.6}]
    check(nv.linea_de_tiempo(["tachado", "cita"], [2.0, 3.0]) == antes, "sin huecos, igual que hoy")
    corta = nv.linea_de_tiempo(["tachado", "cita"], [2.0, 3.0], {"tachado": 0.1})
    check(corta == antes, "el hueco es un mínimo: no acorta la pausa de siempre")

    # Copia de lo que `de_escena` lee del guion collage: estos instantes no dependen del guion vivo
    escena = lambda tipo, voz, **pantalla: {"tipo": tipo, "voz": voz, "pantalla": pantalla}
    cita = "Quien tiene un porqué para vivir soporta casi cualquier cómo."
    g = [escena("tachado", "Esta frase no es de Viktor Frankl.", etiqueta="No es de", nombre="Viktor Frankl",
                rotulos=["Esta", "frase", "NO", "es de", "Viktor", "Frankl"]),
         escena("cita", cita, texto=cita),
         escena("nombre_ano", "La escribió Friedrich Nietzsche en 1888, como una intuición.",
                etiqueta="La escribió", nombre="Friedrich Nietzsche", ano="1888"),
         escena("nombre_ano", "Frankl la citó en 1946, como de Nietzsche.",
                etiqueta="La citó", nombre="Viktor Frankl", ano="1946"),
         escena("texto", "Al salir de los campos de concentración.",
                texto="al salir de los campos de concentración",
                rotulos=["Al salir", "de los campos", "de concentración"]),
         escena("contraste", "Una frase pensada en un escritorio y comprobada en el infierno.",
                claro="pensada en un escritorio", oscuro="comprobada en el infierno",
                rotulos=["Una frase", "pensada en un escritorio", "y comprobada", "en el infierno"]),
         escena("pregunta", "¿Cuál es hoy tu porqué?", texto="¿Cuál es hoy tu porqué?")]
    tiempo = {"inicio": 10.0, "fin": 16.0, "escena_desde": 9.8, "escena_hasta": 16.3}

    def de(escena, oido=None):
        return nri.de_escena(escena, _oido(escena["voz"] if oido is None else oido), tiempo)

    r = de(g[0])
    check(r["rotulos"] == [10.0, 10.4, 10.8, 11.2, 12.0, 12.4] and r["palabras"] == [] and r["transcritos"],
          f"tachado: un instante por rótulo ({r})")
    check(r["campos"] == {"etiqueta": 10.8, "nombre": 12.0}, f"tachado: sus campos, donde se dicen ({r['campos']})")

    r = de(g[1])
    check(r["rotulos"] == [] and r["campos"] == {} and r["transcritos"]
          and r["palabras"] == [round(10 + i * .4, 3) for i in range(len(g[1]["pantalla"]["texto"].split()))],
          f"cita: un instante por palabra ({r})")

    r = de(g[2], "La escribió Friedrich Niche en mil ochocientos ochenta y ocho, como una intuición.")
    check(r["transcritos"] and r["campos"] == {"etiqueta": 10.0, "nombre": 10.8, "ano": 12.0},
          f"«1888» entra con su palabra, al final de la frase ({r})")

    r = de(g[5])
    check(r["campos"] == {"claro": 10.8, "oscuro": 12.8} and r["rotulos"] == [10.0, 10.8, 12.4, 13.2],
          f"`oscuro` entra con su primera palabra ({r})")

    r = de(g[4])
    check(r["rotulos"] == [10.0, 10.8, 12.0] and r["palabras"] == [], f"texto con rótulos: sin palabras ({r})")
    sin_rotulos = {"tipo": "texto", "voz": g[4]["voz"], "pantalla": {"texto": "al salir de los campos"}}
    r = de(sin_rotulos)
    check(r["palabras"] == [10.0, 10.4, 10.8, 11.2, 11.6] and r["transcritos"],
          f"texto sin rótulos: un instante por palabra ({r})")

    r = de(g[6])
    check(r == {"rotulos": [], "palabras": [], "campos": {}, "transcritos": True}, f"pregunta: nada ({r})")

    nota = copy.deepcopy(g[3])
    nota["pantalla"]["nota"] = "al salir del campo"
    r = de(nota)
    c = r["campos"]
    check(not r["transcritos"] and set(c) == {"etiqueta", "nombre", "ano", "nota"}
          and 10 < c["nota"] < 16 and c["nota"] >= c["ano"],
          f"una nota que no se dice se reparte y lo avisa ({r})")
    real = {"tipo": "nombre_ano", "voz": "Frankl la citó en 1946, como de Nietzsche.",
            "pantalla": {"etiqueta": "La citó", "nombre": "Viktor Frankl", "ano": "1946"}}
    r = de(real)
    check(real["voz"].startswith("Frankl la citó") and real["pantalla"]["nombre"] == "Viktor Frankl"
          and r["transcritos"] and r["campos"] == {"etiqueta": 10.4, "nombre": 10.0, "ano": 11.6},
          f"campo dicho a medias: entra con su primera palabra dicha que no es funcional ({r})")
    funcional = copy.deepcopy(real)
    funcional["pantalla"]["nota"] = "de noche"      # de la voz solo dice «de»
    r = de(funcional)
    check(not r["transcritos"] and r["campos"]["nota"] == 15.192,
          f"una palabra funcional dicha no sitúa el campo: se reparte y lo avisa ({r})")
    muda = copy.deepcopy(real)
    muda["pantalla"]["nota"] = "Buchenwald"
    r = de(muda)
    check(not r["transcritos"] and r["campos"]["nombre"] == 10.0 and 12.4 < r["campos"]["nota"] < 16,
          f"un campo sin ninguna palabra dicha se reparte y lo avisa ({r})")
    a_medias = {"tipo": "texto", "voz": real["voz"], "pantalla": {"texto": "Viktor Frankl"}}
    r = de(a_medias)
    check(not r["transcritos"], f"la regla es solo de los campos, no de las palabras ({r})")

    r = de(g[1], "nada que ver")
    ts = r["palabras"]
    check(not r["transcritos"] and ts[0] == 10.0 and ts == sorted(ts) and ts[-1] < 16,
          f"sin transcripción útil, todo repartido ({r})")


def seccion_papeles() -> None:
    print("\n11. Papeles")
    from labkit import narrado_papel as npa
    from labkit import narrado_proyecto as np_
    from PIL import ImageFont

    cursiva = "lora-cursiva"
    # La maquetación de Pillow depende de cómo se compiló (con o sin raqm): se fija la básica
    original, motores = ImageFont.truetype, []

    def espia(*args, **kwargs):
        motores.append(kwargs.get("layout_engine"))
        return original(*args, **kwargs)

    npa._fuente.cache_clear()
    ImageFont.truetype = espia
    try:
        for fuente in ("lora", cursiva, "poppins"):
            npa.ancho("a", 100, fuente)
    finally:
        ImageFont.truetype = original
        npa._fuente.cache_clear()
    check(motores == [ImageFont.Layout.BASIC] * 3, f"las tres fuentes fijan la maquetación básica ({motores})")
    check(npa.ajustar("Nietzsche", 600, 70, 40, "nombre", 3) == 70, "un nombre corto va al tamaño máximo")
    for nombre in ("Johann Wolfgang von Goethe", "Domingo Faustino Sarmiento"):
        for fuente in ("lora", cursiva):
            px = npa.ajustar(nombre, 600, 70, 40, "nombre", 3, fuente)
            check(40 <= px < 70 and npa.ancho(nombre, px, fuente) <= 600 < npa.ancho(nombre, px + 1, fuente),
                  f"«{nombre}» en {fuente}: el mayor tamaño que cabe ({px})")

    # Cada fuente se mide con su peso y su eje: si se midiera la Regular, el texto se saldría del papel
    texto = "La escribió Friedrich Nietzsche"
    regular = ImageFont.truetype(str(np_.FUENTES / "Lora-Variable.ttf"), 100).getlength(texto)
    check(npa.ancho(texto, 100) > regular * 1.03, "lora se mide en negrita (700), no en la Regular")
    anchos = [npa.ancho(texto, 100, f) for f in ("lora", cursiva, "poppins")]
    check(len({round(a) for a in anchos}) == 3 and npa.ancho(texto, 100) == anchos[0],
          f"tres fuentes distintas y `lora` por defecto ({anchos})")

    def falla(que: str, llamada, campo: str, escena: int, n: int) -> None:
        try:
            r = llamada()
            check(False, f"{que}: NoCabe ({r})")
        except np_.NoCabe as e:
            check((e.campo, e.escena, e.n_caracteres) == (campo, escena, n) and 0 < e.maximo < n
                  and f"escena {escena}" in str(e), f"{que}: NoCabe ({e})")

    falla("nombre que no cabe en una línea", lambda: npa.ajustar("W" * 40, 600, 70, 40, "nombre", 4),
          "nombre", 4, 40)

    def respeta(que: str, texto: str, ancho_max: int, alto_max: int, px_max: int, px_min: int) -> None:
        px, lineas = npa.parrafo(texto, ancho_max, alto_max, px_max, px_min, 1.17, "cita", 2)
        check(px_min <= px <= px_max and " ".join(lineas).split() == texto.split(),
              f"{que}: sin partir ni perder palabras ({px}, {lineas})")
        check(all(npa.ancho(li, px) <= ancho_max for li in lineas) and len(lineas) * px * 1.17 <= alto_max,
              f"{que}: respeta {ancho_max}×{alto_max}")

    pregunta = json.loads((ROOT / "content" / "published" / "2026-10-17-extra82.json")
                          .read_text(encoding="utf-8"))["core"]["question"]
    respeta("pregunta de extra82", pregunta, 620, 230, 62, 44)
    cita = ("Quien tiene un porqué para vivir soporta casi cualquier cómo, porque la espera de algo que "
            "todavía está por hacerse sostiene al que ya no encuentra en el presente razón alguna para "
            "seguir en pie un día.")[:200]
    check(len(cita) == 200, "la cita de prueba mide 200 caracteres")
    respeta("cita de 200 caracteres", cita, 600, 440, 70, 44)
    check(npa.parrafo("Sé tú", 600, 440, 70, 44, 1.17, "cita", 2) == (70, ["Sé tú"]),
          "un texto corto va al máximo en una línea")
    largo = ("palabra " * 50).strip() + "s"
    falla("texto de 400 caracteres", lambda: npa.parrafo(largo, 600, 440, 70, 44, 1.17, "cita", 2),
          "cita", 2, 400)
    falla("una palabra más ancha que la caja",
          lambda: npa.parrafo("Un " + "M" * 30, 600, 440, 70, 44, 1.17, "pregunta", 7), "pregunta", 7, 33)

    rotulos = ["Esta", "frase", "NO", "es de", "Viktor", "Frankl"]

    def anchura(fila: list[int], textos: list[str], hueco: int = 14, margen: int = 36) -> float:
        return sum(npa.ancho(textos[i], 78) + 2 * margen for i in fila) + hueco * (len(fila) - 1)

    fs = npa.filas(rotulos, 78)
    check([i for f in fs for i in f] == list(range(6)) and all(fs), f"filas: en orden y sin perder ninguno ({fs})")
    check(all(anchura(f, rotulos) <= 610 for f in fs), "filas: ninguna pasa de 610 con sus papeles")
    check(all(anchura(a + b[:1], rotulos) > 610 for a, b in zip(fs, fs[1:])),
          "filas: cada una se llena antes de abrir otra")
    justo = anchura([0, 1], rotulos)
    check(npa.filas(rotulos[:2], 78, int(justo) + 1) == [[0, 1]]
          and npa.filas(rotulos[:2], 78, int(justo) - 1) == [[0], [1]],
          "filas: el hueco y los márgenes cuentan")
    check(npa.filas(["de", "extraordinariamente", "sí"], 78) == [[0], [1], [2]],
          "un rótulo más ancho que 610 va solo en su fila")
    check(npa.filas([], 78) == [], "sin rótulos, sin filas")


def _collage(escenas: list[dict], figuras: dict | None = None, oidos: list | None = None,
             duraciones: list[float] | None = None) -> str:
    """El HTML collage de unas escenas, con tiempos y transcripciones de juguete."""
    from labkit import narrado_collage as nco
    from labkit import narrado_ritmos as nri
    from labkit import narrado_voz as nv
    tiempos = nv.linea_de_tiempo([e["tipo"] for e in escenas], duraciones or [4.0] * len(escenas),
                                 {"tachado": 1.3})
    ritmos = [nri.de_escena(e, _oido(e["voz"], 0.3) if oidos is None else oidos[i], t)
              for i, (e, t) in enumerate(zip(escenas, tiempos))]
    ficha = lambda encuadre, archivo: {"archivo": archivo, "encuadre": encuadre}
    todas = {"nietzsche-escritorio": ficha("medio", "nietzsche-escritorio.webp"),
             "hombre-maleta": ficha("entero", "hombre-maleta.webp"), **(figuras or {})}
    return nco.html({"pieza": "p", "diseno": "collage", "escenas": escenas}, tiempos,
                    nv.duracion_total(tiempos), ritmos, todas)


def seccion_pagina_collage() -> None:
    print("\n12. Página collage")
    import re
    from labkit import narrado_collage as nco
    from labkit import narrado_proyecto as np_
    from labkit import narrado_ritmos as nri
    from labkit.narrado_voz import linea_de_tiempo

    # Los otros diseños no cambian ni un byte
    fijos = {"papel": "9fd961ed57885979c20ee7136b81761db70179af5cf88948a37e3839afbcd7d5",
             "tinta": "13ea30b7dabc4cadbb49da85d8248b858ca6cee4cb979cd648e9a372dec48c9f",
             "siena": "50c669ee3707a88a1eddaf381105d44bd754e3550f23ecabf69ae7384bc3660b"}
    g = _guion_ok()
    tiempos_ok = linea_de_tiempo([e["tipo"] for e in g["escenas"]], [3.0, 4.0, 5.0, 6.0, 4.0, 2.0])
    for diseno, sha in fijos.items():
        g["diseno"] = diseno
        sale = hashlib.sha256(np_.html(g, tiempos_ok, 28.52, None).encode("utf-8")).hexdigest()
        check(sale == sha, f"{diseno}: el HTML es el de siempre, byte a byte")

    esc = lambda tipo, voz, pantalla, **campos: {"tipo": tipo, "voz": voz, "pantalla": pantalla, **campos}
    frankl = _guion_collage()["escenas"]
    tachado, cita, nietzsche, _, al_salir, contraste, pregunta = frankl
    suelto = esc("texto", "Se repite mucho.", {"texto": "Se repite mucho."})

    # ── `alza`: la figura sube y nada más cambia ──
    alzada = nietzsche["figura"]
    base = {"archivo": "nietzsche-escritorio.webp", "encuadre": "medio"}
    alto = lambda pagina: float(re.search(r'nietzsche-escritorio\.webp" style="[^"]*height:([\d.]+)px', pagina).group(1))
    sin, con = _collage(frankl), _collage(frankl, {alzada: {**base, "alza": 45}})
    check(alto(sin) - alto(con) == 45, "alza: la figura se apoya 45 px más arriba")

    # ── bloques ──
    def resumen(escenas):
        return [(b["molde"], b["escenas"]) for b in nco.bloques(escenas)]

    bs = nco.bloques(frankl)
    check(resumen(frankl) == [("hoja", [0, 1]), ("retrato", [2]), ("retrato", [3, 4]), ("contraste", [5]),
                              ("cierre", [6])], f"Frankl: cinco bloques ({resumen(frankl)})")
    check([b["tono"] for b in bs] == ["normal", "normal", "sobrio", "normal", "normal"]
          and bs[2]["figura"] == "hombre-maleta" and bs[2]["decorado"] == ["sol", "alambrada"]
          and bs[0]["figura"] is None and bs[0]["decorado"] == [], "tono, figura y decorado de cada bloque")
    check(resumen([tachado, suelto, cita, pregunta]) == [("hoja", [0, 1, 2]), ("cierre", [3])],
          "tachado, texto, cita: una sola hoja")
    check(resumen([tachado, nietzsche, cita, pregunta]) ==
          [("hoja", [0]), ("retrato", [1]), ("hoja", [2]), ("cierre", [3])], "un nombre en medio: la cita abre hoja")
    con_figura = {**suelto, "figura": "nietzsche-escritorio"}
    check(resumen([con_figura, cita, pregunta]) == [("texto", [0]), ("hoja", [1]), ("cierre", [2])],
          "texto que abre el reel, con figura")
    check(resumen([cita, con_figura, pregunta]) == [("hoja", [0]), ("texto", [1]), ("cierre", [2])],
          "texto con figura abre bloque")
    check(resumen([cita, {**suelto, "tono": "sobrio"}, pregunta]) == [("hoja", [0]), ("texto", [1]), ("cierre", [2])],
          "texto con otro tono abre bloque")
    check(resumen([cita, cita, pregunta])[:2] == [("hoja", [0]), ("hoja", [1])], "solo la cita tras tachado se une")

    # ── página ──
    h = _collage(frankl)
    check(h == _collage(copy.deepcopy(frankl)), "misma entrada, mismo resultado")
    check(not any(x in h for x in ("http", "Date.now", "Math.random")), "sin red y determinista")
    check("sintética" not in h and h.count("Sabiduría de Bolsillo") == 1, "una sola firma y sin «Voz sintética»")
    check(h.count("<section") == 5 and 'window.__timelines["main"]' in h
          and 'data-composition-id="main"' in h and 'src="assets/voz.wav"' in h, "cinco secciones, línea y voz")
    unida = _collage([tachado, suelto, cita, pregunta])
    check(unida.count("<section") == 2 and unida.split("<section")[1].count("hoja.webp") == 1,
          "tachado, texto, cita: una sola hoja en el HTML")

    def secciones(pagina: str) -> list[str]:
        return pagina.split("<section")[1:]

    def animaciones(pagina: str) -> list[str]:
        return pagina.split("// bloque ")[1:]

    def visible(seccion: str, texto: str) -> bool:
        """El texto está, y en alguna copia ni su elemento ni los que lo envuelven nacen invisibles."""
        import html.parser
        hallado = []

        class P(html.parser.HTMLParser):
            pila: list = []

            def handle_starttag(self, tag, attrs):
                if tag not in ("img", "br"):
                    self.pila = self.pila + ["opacity:0" in (dict(attrs).get("style") or "")]

            def handle_endtag(self, tag):
                self.pila = self.pila[:-1]

            def handle_data(self, data):
                if texto in data:
                    hallado.append(not any(self.pila))
        P().feed("<section" + seccion)
        return any(hallado)

    s0 = secciones(h)[0]
    check(all(visible(s0, w) for w in ("Quien", "porqué", "cómo")) and visible(s0, "Viktor Frankl"),
          "portada de la hoja: cita y nombre en el primer fotograma")
    check(not visible(s0, "frase") and not visible(s0, "¿DE QUIÉN?"), "los rótulos y el sello esperan a la voz")
    check("¿DE QUIÉN?" in h and "¿DE QUIÉN?" not in _collage([cita, nietzsche, pregunta]),
          "«¿DE QUIÉN?» solo con tachado")

    # ── sobrio ──
    def golpes(js: str) -> list[str]:
        malos = [x for x in ("back.out", "sello", "pon(", " a(", "\na(") if x in js]
        for linea in js.splitlines():
            if "#cam" not in linea and any(float(n) > 1 for n in re.findall(r"scale:([\d.]+)", linea)):
                malos.append(linea.strip())
        return malos

    sobrias = [{**copy.deepcopy(e), "tono": "sobrio"} for e in
               (tachado, cita, nietzsche, contraste, con_figura, pregunta)]
    for bloque, js in zip(nco.bloques(sobrias), animaciones(_collage(sobrias))):
        check(not golpes(js), f"{bloque['molde']} sobrio: sin rebotes, golpes ni saltos {golpes(js)}")
    check(not golpes(animaciones(h)[2]), f"Frankl sobrio: {golpes(animaciones(h)[2])}")
    check("sello" not in secciones(_collage(sobrias))[0], "tachado sobrio: sin sello")
    oscura = animaciones(h)[3].split("// mitad oscura")[1]
    check(not golpes(oscura), f"la mitad oscura de un contraste normal es sobria ({golpes(oscura)})")
    check(golpes(animaciones(h)[0]) != [], "y el control ve los golpes de un bloque normal")

    # ── nombre_ano ──
    papeles = lambda pagina: [re.sub(r"<[^>]+>", "", p) for p in re.findall(r'<div class="pal[^>]*>(.*?)</div>', pagina)]
    con_rotulos = copy.deepcopy(nietzsche)
    con_rotulos["pantalla"]["rotulos"] = ["La escribió", "Friedrich", "Nietzsche", "en 1888,", "como una", "intuición"]
    pagina = secciones(_collage([cita, con_rotulos, pregunta]))[1]
    check(papeles(pagina) == ["La escribió", "como una", "intuición"] and pagina.count('class="dig') == 4
          and pagina.count("Nietzsche") == 1, f"ningún rótulo repite nombre ni año ({papeles(pagina)})")
    sin_ano = copy.deepcopy(nietzsche)
    del sin_ano["pantalla"]["ano"]
    check('class="dig' not in _collage([cita, sin_ano, pregunta]), "sin `ano` no hay cifras")
    abre = copy.deepcopy(nietzsche)
    abre["pantalla"]["nota"] = "como una intuición"
    for rotulos in (None, con_rotulos["pantalla"]["rotulos"]):
        if rotulos:
            abre["pantalla"]["rotulos"] = rotulos
            del abre["pantalla"]["nota"]
        s = secciones(_collage([abre, cita, pregunta]))[0]
        ve = [t for t in ("La escribió", "Friedrich Nietzsche", "1", "8", "como una") if visible(s, t)]
        check(ve[:4] == ["La escribió", "Friedrich Nietzsche", "1", "8"] and (rotulos or "como una" in ve),
              f"nombre_ano que abre el reel {'con' if rotulos else 'sin'} rótulos: todo en el primer fotograma ({ve})")
    primero = copy.deepcopy(nietzsche)
    primero["voz"] = "En 1888 la escribió Friedrich Nietzsche."
    js = animaciones(_collage([cita, primero, pregunta]))[1]
    check("quita(" not in js, "el año dicho antes que la etiqueta no se borra")

    portada = copy.deepcopy(nietzsche)
    portada["pantalla"]["nota"] = "como una intuición"
    js = animaciones(_collage([portada, suelto, cita, pregunta]))[0]
    check('quita("#b0sueltas"' in js, "un texto que sigue a esa portada quita antes sus papeles: no se pisan")

    # ── el rótulo que sale se retira cuando la hoja siguiente ya lo tapa, a mitad de su subida ──
    seguido = copy.deepcopy(suelto)
    seguido["pantalla"]["rotulos"] = seguido["pantalla"].get("rotulos") or [seguido["pantalla"]["texto"]]
    partes = animaciones(_collage([seguido, cita, pregunta]))
    sube = re.search(r'"#b1", \{y:\d+\}, \{y:0\}, ([\d.]+), "[^"]+", ([\d.]+)', partes[1])
    fuera = [float(t) for t in re.findall(r'quita\("#b0e0f\d+", ([\d.]+)\)', partes[0])]
    mitad = float(sube[2]) + float(sube[1]) / 2 if sube else -1
    check(bool(fuera) and abs(fuera[-1] - mitad) < .002,
          f"el último rótulo se quita a mitad de la subida siguiente ({fuera}, {mitad})")

    # ── repaso: negación, etiquetas del retrato y alturas medidas ──
    def sitio(pagina: str, id_: str) -> tuple[float, float]:
        """Arriba y abajo del papel `id_`."""
        m = re.search(rf'id="{id_}" style="left:[-\d.]+px;top:([\d.]+)px;width:[\d.]+px;height:([\d.]+)px', pagina)
        return float(m.group(1)), float(m.group(1)) + float(m.group(2))

    def ultimo(pagina: str, prefijo: str) -> str:
        return f"{prefijo}{len(re.findall(rf'id=.{prefijo}[0-9]+.', pagina)) - 1}"

    callado = copy.deepcopy(tachado)
    del callado["pantalla"]["rotulos"], callado["pantalla"]["destacar"]
    callado["pantalla"]["etiqueta"] = "No es de"
    for suyo in ("normal", "sobrio"):
        uno = {**callado, "tono": suyo}
        pagina = _collage([uno, cita, pregunta])
        check(visible(secciones(pagina)[0], "No es de"), f"tachado {suyo} sin rótulos que abre: «No es de» desde el inicio")
        pagina = _collage([nietzsche, uno, cita, pregunta])
        entra = re.search(r'(?:pon|fun)\("#b1etiquetal0", ([\d.]+)', pagina)
        sale = re.search(r'quita\("#b1etiquetaf", ([\d.]+)', pagina)
        fin = linea_de_tiempo([e["tipo"] for e in (nietzsche, uno, cita, pregunta)], [4.0] * 4, {"tachado": 1.3})[1]["fin"]
        check(entra is not None and sale is not None and float(entra.group(1)) < fin < float(sale.group(1)),
              f"tachado {suyo} sin rótulos en medio: la etiqueta entra con la voz y sale tras la frase")
    check("etiquetal0" not in secciones(h)[0], "con rótulos, la negación va en ellos y no se repite")

    check("— Friedrich" not in h and h.count("— Viktor Frankl") == 2 and "Friedrich Nietzsche" in secciones(h)[1]
          and "— Viktor" not in secciones(h)[2] and ">—<" in secciones(h)[4],
          "la raya solo en la etiqueta de la hoja (entera y rota) y en el hueco del cierre")

    larga = copy.deepcopy(nietzsche)
    larga["pantalla"].update(etiqueta="La escribió en un cuaderno pequeño de su casa", nota="como una intuición de juventud")
    pagina = _collage([larga, cita, pregunta])
    check(sitio(pagina, ultimo(pagina, "b0etiquetal"))[1] <= sitio(pagina, "b0d0")[0], "portada: la etiqueta larga acaba antes del año")
    check(sitio(pagina, "b0d0")[1] <= sitio(pagina, "b0notal0")[0], "portada: el año acaba antes de la nota")
    abajo = sitio(pagina, ultimo(pagina, "b0notal"))[1]
    check(768 + (abajo - 768) * 1.05 <= 1248, f"portada: la nota de dos líneas, en la zona segura con la cámara ({abajo})")
    del larga["pantalla"]["ano"]
    pagina = _collage([larga, cita, pregunta])
    check(sitio(pagina, ultimo(pagina, "b0etiquetal"))[1] <= sitio(pagina, "b0notal0")[0], "portada sin año: etiqueta y nota no se pisan")
    primero["pantalla"]["etiqueta"] = "La escribió en un cuaderno pequeño de su casa"
    pagina = _collage([cita, primero, pregunta])
    check(sitio(pagina, ultimo(pagina, "b1etiquetal"))[1] <= sitio(pagina, "b1d0")[0], "año dicho antes: la etiqueta larga acaba encima")

    for campo, base in (("figura", nietzsche), ("figura_claro", contraste), ("figura_oscuro", contraste)):
        try:
            _collage([cita, {**base, campo: "nadie"}, pregunta])
            check(False, f"{campo} que no está: ValueError")
        except ValueError as e:
            check("nadie" in str(e) and "escena 2" in str(e), f"{campo} que no está: ValueError con figura y escena ({e})")

    # ── el tirón de la etiqueta ──
    from labkit import narrado_papel as npa
    for nombre in ("Viktor Frankl", "Domingo Faustino Sarmiento"):
        pagina = _collage([{**callado, "pantalla": {**callado["pantalla"], "nombre": nombre}}, cita, pregunta])
        tira = float(re.search(r'"#b0tiron", \{x:0, y:0, rotation:0\}, \{x:([\d.]+)', pagina).group(1))
        px = int(re.search(rf'class="nom" style="[^"]*font-size:(\d+)px[^"]*">— {nombre}', pagina).group(1))
        borde = 84 + 62 + npa.ancho(f"— {nombre}", px, "lora-cursiva") + tira
        check(tira > 30 and 450 + (borde - 450) * 1.05 <= 780,
              f"«{nombre}»: mientras la mano tira, el nombre sigue en la zona segura ({tira}, {borde:.0f})")

    js = animaciones(h)[0]
    funde = re.search(r'a\("#b0tn", \{opacity:1\}, \{opacity:0\}, ([\d.]+), "none", ([\d.]+)\)', js)
    lanza = re.search(r'\{x:1250.*?"power2.in", ([\d.]+)\)', js)
    check(funde is not None and float(funde.group(1)) + float(funde.group(2)) <= float(lanza.group(1)) + 0.1667,
          "el nombre arrancado ya no se ve en la segunda pose del lanzamiento, antes de salir de la zona segura")
    check(not re.search(r'"#b0td"[^;]*opacity:0', js) and js.count('quita("#b0tiron"') == 1
          and float(re.search(r'quita\("#b0tiron", ([\d.]+)', js).group(1)) >= float(lanza.group(1)) + 0.5,
          "el papel arrancado no se funde: sale entero con la mano")
    check('id="b0tn"' in h and "b0tn" not in _collage([{**callado, "tono": "sobrio"}, cita, pregunta]),
          "tachado sobrio: ni mano ni papel arrancado")

    # ── texto que abre ──
    s = secciones(_collage([con_figura, cita, pregunta]))[0]
    check(all(visible(s, w) for w in ("Se", "repite", "mucho.")) and "nietzsche-escritorio.webp" in s
          and s.count('class="m"') == 3, "texto que abre: completo desde el primer fotograma, con figura y rotulador")

    # ── contraste ──
    s = secciones(h)[3]
    claro, oscuro = s.split('id="b3o"')
    check("pensada en" in claro and "comprobada" not in claro and "comprobada" in oscuro and "infierno" in oscuro,
          "contraste: lo que empieza en `oscuro` va a la derecha")
    enga = copy.deepcopy(contraste)
    enga["pantalla"].update(oscuro="en el infierno")
    s = secciones(_collage([cita, enga, pregunta]))[1]
    check("comprobada" in s.split('id="b1o"')[0] and "infierno" in s.split('id="b1o"')[1],
          "una primera palabra repetida («en») no parte la frase antes de tiempo")
    sin = copy.deepcopy(contraste)
    del sin["pantalla"]["rotulos"]
    s = secciones(_collage([cita, sin, pregunta]))[1]
    check("escritorio" in s.split('id="b1o"')[0] and "infierno" in s.split('id="b1o"')[1], "contraste sin rótulos")

    # ── cierre ──
    s = secciones(h)[4]
    check(papeles(s)[-1] == "Sabiduría de Bolsillo" and " ".join(papeles(s)[:-1]) == pregunta["pantalla"]["texto"]
          and "amarillo" in s.split("porqué?")[0].rsplit("<div", 1)[1], f"cierre: la pregunta por líneas ({papeles(s)})")

    # ── escapado, figuras y medidas ──
    raro = esc("texto", "a < b & c", {"texto": "a <b> & c"})
    pagina = _collage([raro, cita, pregunta])
    check("&lt;b&gt;" in pagina and "&amp;" in pagina and "<b>" not in pagina, "los textos salen escapados")
    for ancho, alto in ((2000, 400), (400, 2000)):
        for encuadre in ("medio", "entero"):
            pagina = _collage([{**nietzsche, "figura": "f"}, cita, pregunta],
                              {"f": {"archivo": f"f{ancho}.webp", "encuadre": encuadre}})
            img = re.search(rf'<img[^>]*assets/figuras/f{ancho}\.webp[^>]*>', pagina).group()
            w = int(re.search(r"width:(\d+)px", img).group(1))
            check("object-fit:contain" in img and w <= 860, f"figura {ancho}×{alto} {encuadre}: entera en su caja")
    largo = copy.deepcopy(nietzsche)
    largo["pantalla"]["nombre"] = "Domingo Faustino Sarmiento"
    check("Domingo Faustino Sarmiento" in _collage([cita, largo, pregunta]), "un nombre largo cabe en su etiqueta")
    for campo, escena in (("nombre", {**largo, "pantalla": {**largo["pantalla"], "nombre": "W" * 40}}),
                          ("rotulos", {**con_rotulos, "pantalla": {**con_rotulos["pantalla"], "rotulos": ["m" * 60]}})):
        try:
            _collage([cita, escena, pregunta])
            check(False, f"{campo} que no cabe: NoCabe")
        except np_.NoCabe as e:
            check(e.campo == campo and e.escena == 2, f"{campo} que no cabe: NoCabe con su escena ({e})")

    # ── paso entre bloques ──
    tiempos = linea_de_tiempo([e["tipo"] for e in frankl], [4.0] * 7, {"tachado": 1.3})
    rangos = [(float(a), float(a) + float(d)) for a, d in
              re.findall(r'<section[^>]*data-start="([\d.]+)" data-duration="([\d.]+)"', h)]
    primeras = [b["escenas"][0] for b in bs]
    check(rangos[0][0] == 0 and all(a < tiempos[i]["inicio"] for (a, _), i in zip(rangos, primeras)),
          "cada bloque empieza a subir antes de su frase")
    llegadas = [fin for _, fin in rangos[:-1]]
    check(all(fin <= tiempos[i]["inicio"] + 0.001 for fin, i in zip(llegadas, primeras[1:]))
          and all(abs((fin - a) - (0.8 if b["tono"] == "sobrio" else 0.5)) < 0.002
                  for fin, (a, _), b in zip(llegadas, rangos[1:], bs[1:])),
          f"y el anterior dura hasta quedar tapado, antes de que empiece la frase nueva ({rangos})")

    # ── escribir ──
    lab = ROOT / "experiments" / "media-lab"
    guion = _guion_collage()
    ritmos = [nri.de_escena(e, _oido(e["voz"], 0.3), t) for e, t in zip(frankl, tiempos)]
    with tempfile.TemporaryDirectory() as d:
        voz = pathlib.Path(d) / "v.wav"
        voz.write_bytes(b"RIFF")
        dest = nco.escribir(pathlib.Path(d) / "proy", guion, tiempos, 40.0, ritmos, voz, lab / "narrados" / "figuras")
        pagina = (dest / "index.html").read_text(encoding="utf-8")
        citados = set(re.findall(r"assets/[\w./-]+", pagina))
        hay = {str(p.relative_to(dest)) for p in (dest / "assets").rglob("*") if p.is_file()}
        check(citados == hay and "assets/figuras/hombre-maleta.webp" in hay and "assets/gsap.min.js" in hay,
              f"escribir copia justo lo que cita la página ({citados ^ hay})")
        dice = [esc("texto", "ver assets/foo", {"texto": "ver assets/foo"}), cita, pregunta]
        t_dice = linea_de_tiempo([e["tipo"] for e in dice], [4.0] * 3)
        try:
            nco.escribir(pathlib.Path(d) / "dice", {**guion, "escenas": dice}, t_dice, 20.0,
                         [nri.de_escena(e, _oido(e["voz"], 0.3), t) for e, t in zip(dice, t_dice)], voz,
                         lab / "narrados" / "figuras")
            check(True, "un texto en pantalla con «assets/…» no es un archivo")
        except FileNotFoundError as e:
            check(False, f"un texto en pantalla con «assets/…» no es un archivo ({e})")
        check((dest / "assets" / "voz.wav").read_bytes() == b"RIFF" and (dest / "meta.json").exists()
              and (dest / "hyperframes.json").exists(), "voz y fichas del proyecto")


def seccion_efectos() -> None:
    print("\n13. Efectos")
    import math
    import re
    import shutil
    import subprocess
    import wave
    from array import array
    from labkit import narrado_chequeos as nc
    from labkit import narrado_collage as nco
    from labkit import narrado_efectos as nef
    from labkit import narrado_ritmos as nri
    from labkit import narrado_voz as nv

    # Sacar los instantes a funciones no puede cambiar la página
    sale = hashlib.sha256(_collage(_guion_collage()["escenas"]).encode("utf-8")).hexdigest()
    check(sale == "d9e6cd9924ab3b7ba553375ab607a762b0b050d37f1ad40f153373b94829ad22",
          "collage: el HTML es el de antes de los efectos, byte a byte")

    esc = lambda tipo, voz, pantalla, **campos: {"tipo": tipo, "voz": voz, "pantalla": pantalla, **campos}

    def reel(escenas: list[dict], duraciones: list[float] | None = None):
        tiempos = nv.linea_de_tiempo([e["tipo"] for e in escenas], duraciones or [4.0] * len(escenas),
                                     {"tachado": 1.3})
        ritmos = [nri.de_escena(e, _oido(e["voz"], 0.3), t) for e, t in zip(escenas, tiempos)]
        return {"escenas": escenas}, tiempos, ritmos, nv.duracion_total(tiempos)

    dura = {}
    for nombre in ("roce", "rasgado", "golpe", "toque", "linea", "viento"):
        with wave.open(str(nef.SONIDOS / f"{nombre}.wav")) as w:
            dura[nombre] = w.getnframes() / w.getframerate()

    def reglas(que: str, reel_: tuple) -> None:
        g, tiempos, ritmos, total = reel_
        evs = nef.eventos(g, tiempos, ritmos)
        dentro = lambda s, t: any(t < x["fin"] - 1e-6 and t + dura[s] > x["inicio"] + 1e-6 for x in tiempos)
        # el viento va sobre la voz aunque empiece en un hueco: se le pide siempre el nivel de encima
        malos = [(s, t, db) for s, t, db in evs
                 if db > (-18 if s == "viento" or dentro(s, t) else -6)]
        check(not malos, f"{que}: -18 dB o menos sobre la voz y -6 o menos en los huecos {malos}")
        tarde = [(s, t) for s, t, _ in evs if t < 0 or (s != "viento" and t + dura[s] >= total)]
        with tempfile.TemporaryDirectory() as d:        # el viento sale recortado: se mide su pista
            for p, t, _ in nef.pistas(g, tiempos, ritmos, pathlib.Path(d)):
                if p.stem.startswith("viento"):
                    with wave.open(str(p)) as w:
                        acaba = t + w.getnframes() / w.getframerate()
                    if t >= total or acaba > total + 1e-3:
                        tarde.append(("viento", t, acaba))
        check(not tarde, f"{que}: ningún evento acaba después del total {tarde}")

    frankl = _guion_collage()["escenas"]
    g, tiempos, ritmos, total = reel(frankl)
    evs = nef.eventos(g, tiempos, ritmos)
    reglas("Frankl", (g, tiempos, ritmos, total))
    check(evs == sorted(evs, key=lambda x: x[1]), "los eventos salen en orden")
    de = lambda s, lista=evs: [t for n, t, _ in lista if n == s]
    fin = tiempos[0]["fin"]
    check(de("rasgado") == [round(fin + nco.ARRANQUE, 3)] and de("rasgado")[0] + dura["rasgado"] <= tiempos[1]["inicio"],
          f"el rasgado cae en la pausa tras el tachado ({de('rasgado')})")
    check(de("golpe") == [round(fin + nco.SELLO + nco.CAE_SELLO, 3)],
          f"el golpe suena cuando el sello toca el papel ({de('golpe')})")
    check([db for s, _, db in evs if s == "golpe"] == [-7] and de("golpe")[0] + dura["golpe"] <= tiempos[1]["inicio"],
          f"el golpe cabe en la pausa y suena como de hueco ({dura['golpe']:.3f} s)")

    def muestras(sonido: str) -> array:
        with wave.open(str(nef.SONIDOS / f"{sonido}.wav")) as w:
            return array("h", w.readframes(w.getnframes()))

    golpe = muestras("golpe")
    check(abs(dura["golpe"] - .18) < .005 and golpe[0] == golpe[-1] == 0 and max(map(abs, golpe)) < 32767,
          "el golpe dura 0,18 s, empieza y acaba en cero y no satura")
    viento = muestras("viento")
    pico = max(sum(x * x for x in viento[k:k + 2400]) / 2400 for k in range(0, len(viento) - 2399, 2400))
    sobre_voz = 10 * math.log10(pico) - 20 * math.log10(32768) + 20 + nef.VIENTO_DB
    check(sobre_voz <= -18, f"ni en su ráfaga más fuerte el viento pasa de -18 dB ({sobre_voz:.1f})")
    bs = nco.bloques(frankl)
    subidas = nco._subidas(bs, tiempos)
    check(len(de("roce")) == len(bs), f"un roce por hoja que sube y otro por la mitad oscura ({de('roce')})")
    check(all(any(desde <= t < llega for t in de("roce")) for desde, llega in subidas[1:]),
          "cada roce cae mientras sube su hoja")
    sobrios = [(subidas[k][0], subidas[k + 1][0] if k + 1 < len(bs) else total)
               for k, b in enumerate(bs) if b["tono"] == "sobrio"]
    a, z = sobrios[0]
    check(not [s for s, t, _ in evs if s in ("golpe", "rasgado", "toque") and a <= t < z],
          "el bloque sobrio no tiene golpe, rasgado ni toque")
    check(de("viento") and all(a <= t < z for t in de("viento")), f"el viento solo suena en el bloque sobrio ({de('viento')})")
    check(len(de("toque")) == 2, f"un toque al nombre y otro al año, solo en el retrato normal ({de('toque')})")
    check(de("linea") == [tiempos[-1]["fin"]], "la línea del cierre suena al dibujarse")

    g_s, t_s, r_s, total_s = reel([{**e, "tono": "sobrio"} for e in frankl])
    evs_s = nef.eventos(g_s, t_s, r_s)
    reglas("todo sobrio", (g_s, t_s, r_s, total_s))
    check(not {s for s, _, _ in evs_s} & {"golpe", "rasgado", "toque"}, "todo sobrio: sin golpe, rasgado ni toque")
    check(len(de("viento", evs_s)) > 1 and max(b - a for a, b in zip(de("viento", evs_s), de("viento", evs_s)[1:]))
          < dura["viento"] - 1, "un tramo sobrio más largo que el viento lo repite sin huecos")

    with tempfile.TemporaryDirectory() as d:
        d = pathlib.Path(d)
        pistas = nef.pistas(g, tiempos, ritmos, d)
        check([(p.stem.split("-")[0], t, db) for p, t, db in pistas] == evs, "pistas lleva los mismos eventos")
        largos = []
        for p, t, _ in pistas:
            with wave.open(str(p)) as w:
                largos.append((p.stem.split("-")[0], t, t + w.getnframes() / w.getframerate()))
        check(all(fin_ <= total + 1e-3 for _, _, fin_ in largos), "ninguna pista pasa del total")
        check(all(fin_ <= z + 1e-3 for s, _, fin_ in largos if s == "viento"),
              "el viento se corta donde acaba el bloque sobrio")

        # Sin efectos, la orden de ffmpeg es la de siempre
        ordenes = []

        def falso(cmd, *_, **__):
            ordenes.append(cmd[1:])
            if "-y" in cmd:
                pathlib.Path(cmd[-1]).write_bytes(b"x")
            medidas = '{"input_i":-20,"input_tp":-9,"input_lra":1,"input_thresh":-30,"target_offset":0}'
            return subprocess.CompletedProcess(cmd, 0, "", medidas)

        orig = nv._correr, nv._requiere
        nv._correr, nv._requiere = falso, lambda *a, **k: "ffmpeg"
        try:
            nv.mezclar([pathlib.Path("a.wav"), pathlib.Path("b.wav")], [0.6, 3.0], 6.0, d / "s.wav")
        finally:
            nv._correr, nv._requiere = orig
        base = ("[0:a]adelay=600:all=1[a0];[1:a]adelay=3000:all=1[a1];[a0][a1]amix=inputs=2:normalize=0,"
                "apad=whole_dur=6.0,atrim=0:6.0,pan=stereo|c0=c0|c1=c0")
        ins = ["-i", "a.wav", "-i", "b.wav"]
        check(ordenes == [
            ["-hide_banner", "-nostats", *ins, "-filter_complex",
             f"{base},loudnorm=I=-16:TP=-2.5:print_format=json", "-f", "null", "-"],
            ["-y", "-loglevel", "error", *ins, "-filter_complex",
             f"{base},loudnorm=I=-16:TP=-2.5:measured_I=-20.0:measured_TP=-9.0:measured_LRA=1.0:"
             "measured_thresh=-30.0:offset=0.0:linear=true", "-ar", "48000", str(d / "s.wav")],
        ], "sin efectos, mezclar da la orden de ffmpeg de hoy")

        if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
            print("  (omitido: falta ffmpeg)")
            return

        def tono(ruta: pathlib.Path, segundos: float) -> pathlib.Path:
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                            f"sine=frequency=220:duration={segundos}:sample_rate=48000", str(ruta)], check=True)
            return ruta

        def rms(ruta: pathlib.Path, desde: float, hasta: float) -> float:
            r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(ruta), "-af",
                                f"atrim={desde}:{hasta},volumedetect", "-f", "null", "-"],
                               capture_output=True, text=True, check=True)
            return float(re.search(r"mean_volume: (-?[\d.]+) dB", r.stderr).group(1))

        flojos = {s: rms(nef.SONIDOS / f"{s}.wav", 0, dura[s]) for s in dura}
        check(all(abs(v + 20) < .5 for v in flojos.values()), f"los sonidos están a -20 dBFS RMS {flojos}")

        voz = tono(d / "voz.wav", 3)
        mezcla = d / "m.wav"
        nv.mezclar([voz], [0.6], 6.0, mezcla, [(nef.SONIDOS / "roce.wav", 4.5, -18),
                                               (nef.SONIDOS / "viento.wav", 5.9, -18)])
        baja = rms(mezcla, .6, 3.6) - rms(mezcla, 4.5, 4.5 + dura["roce"])
        check(17.5 <= baja <= 18.7, f"un efecto a -18 queda 18 dB por debajo de la voz ({baja:.1f} dB)")
        check(abs(nv._duracion(mezcla) - 6.0) < .05, "un efecto que asoma más allá del total se corta")

        for que, tono_ in (("con arrancada y sello", "normal"), ("sobrio", "sobrio")):
            escenas = [{**frankl[0], "tono": tono_}, {**frankl[1], "tono": tono_}, {**frankl[6], "tono": tono_}]
            g3, t3, r3, total3 = reel(escenas, [2.0, 3.0, 1.5])
            wavs = [tono(d / f"f{k}.wav", x) for k, x in enumerate([2.0, 3.0, 1.5])]
            inicios = [x["inicio"] for x in t3]
            largos_de = lambda ruta: [(a, b) for a, b in nc.silencios(ruta) if b - a > 1.2 and a < t3[1]["inicio"]]
            nv.mezclar(wavs, inicios, total3, mezcla)
            solos = largos_de(mezcla)
            nv.mezclar(wavs, inicios, total3, mezcla, nef.pistas(g3, t3, r3, d))
            check(bool(solos) and not largos_de(mezcla),
                  f"{que}: la pausa de 1,3 s ya no es silencio de más de 1,2 s ({solos} → {largos_de(mezcla)})")
            medido = nc.medidas(mezcla)
            check(-16.5 <= medido["lufs"] <= -15.5 and medido["pico"] <= -1.5,
                  f"{que}: con efectos sigue en -16 LUFS ({medido['lufs']:.1f}, pico {medido['pico']:.1f})")


def seccion_construir_collage() -> None:
    print("\n14. construir en collage")
    import shutil
    import subprocess
    from pathlib import Path
    import labkit.narrado as nr
    from labkit import narrado_chequeos as nc
    from labkit import narrado_voz as nv
    from PIL import Image

    PID = "2026-08-23-tarde"
    lab = ROOT / "experiments" / "media-lab" / "narrados"
    guion = _guion_collage()
    escenas = guion["escenas"]
    tipos = [e["tipo"] for e in escenas]
    pieza = json.loads((ROOT / "content" / "published" / f"{PID}.json").read_text(encoding="utf-8"))
    aprobada = {n: {"dicho": n, "aprobado_por": "ensayo", "fecha": "2026-11-20"}
                for n in ("Frankl", "Friedrich", "Nietzsche", "Viktor")}

    def raiz_falsa(d: Path, g: dict = guion, lista: tuple = (PID,), sin_aprobar: str = "") -> Path:
        (d / "content" / "published").mkdir(parents=True)
        (d / "content" / "published" / f"{PID}.json").write_text(json.dumps(pieza), encoding="utf-8")
        carpeta = d / "experiments" / "media-lab" / "narrados"
        (carpeta / PID).mkdir(parents=True)
        (carpeta / "candidatas.json").write_text(json.dumps([PID]), encoding="utf-8")
        (carpeta / "etiqueta_arrancada.json").write_text(json.dumps(list(lista)), encoding="utf-8")
        (carpeta / PID / "guion.json").write_text(json.dumps(g), encoding="utf-8")
        shutil.copytree(lab / "figuras", carpeta / "figuras")
        if sin_aprobar:     # solo se le quita la aprobación a una copia
            manifiesto = json.loads((carpeta / "figuras" / "figuras.json").read_text(encoding="utf-8"))
            manifiesto[sin_aprobar]["aprobada_por"] = ""
            (carpeta / "figuras" / "figuras.json").write_text(json.dumps(manifiesto), encoding="utf-8")
        return d

    class Falsas:
        def __init__(self, g: dict = guion, mal_oidas: tuple = ()):
            self.escenas, self.mal_oidas = g["escenas"], mal_oidas
            self.oidos: dict = {}
            self.sintetizadas, self.orden, self.duraciones = [], [], []
            self.segundos = self.inicios = self.efectos = self.recorte = self.medido = None

        def herramientas(self, **cambios):
            def sintetizar(frase, salida, motor="kokoro"):
                self.sintetizadas.append(frase)
                Path(salida).parent.mkdir(parents=True, exist_ok=True)
                Path(salida).write_bytes(b"wav")
                self.duraciones.append(round(3.5 + 0.1 * len(self.sintetizadas), 1))
                return self.duraciones[-1]

            def mezclar(wavs, inicios, total, salida, efectos=()):
                self.orden.append("mezclar")
                self.inicios, self.efectos = inicios, list(efectos)
                self.efectos_en_disco = all(Path(p).is_file() for p, _, _ in efectos)
                Path(salida).write_bytes(b"mezcla")

            def transcribir(audio):
                audio = Path(audio)
                if audio.parent.name != "voces":
                    self.orden.append("transcribir")
                    return {"texto": self.oidos.get(audio.name, " ".join(e["voz"] for e in self.escenas)), "palabras": []}
                k = int(audio.stem) - 1
                self.orden.append(f"frase {k + 1}")
                texto = "zzz" if k in self.mal_oidas else self.escenas[k]["voz"]
                return {"texto": texto, "palabras": _oido(texto, 0.3)}

            def render(proyecto):
                self.orden.append("render")
                (Path(proyecto) / "renders").mkdir(exist_ok=True)
                mp4 = Path(proyecto) / "renders" / "a.mp4"
                mp4.write_bytes(b"render sin comprimir")
                return mp4

            def comprimir(mp4, destino, total):
                self.orden.append("comprimir")
                self.comprimido_de, self.total = Path(mp4).read_bytes(), total
                Path(destino).write_bytes(b"comprimido")
                return Path(destino)

            def audio_ok(mp4, fin):
                self.orden.append("audio")
                self.medido = (Path(mp4).name, Path(mp4).read_bytes())
                return []

            def recortar_audio(mp4, hasta, destino, desde=0):
                self.orden.append("recortar")
                self.recorte = (Path(mp4).read_bytes(), hasta)
                self.desde = desde
                Path(destino).write_bytes(b"recorte")
                return Path(destino)

            def fotogramas(proyecto, segundos):
                self.orden.append("fotogramas")
                self.segundos = segundos
                hoja = Path(proyecto) / "contact-sheet.jpg"
                hoja.write_bytes(b"jpg")
                return hoja

            return nr.Herramientas(**{**dict(sintetizar=sintetizar, mezclar=mezclar, transcribir=transcribir,
                                             chequeo=lambda proyecto: [], render=render, comprimir=comprimir,
                                             audio_ok=audio_ok, recortar_audio=recortar_audio,
                                             fotogramas=fotogramas), **cambios})

    def correr(f: Falsas, g: dict = guion, tabla: dict = aprobada, herramientas=None, **kw):
        with tempfile.TemporaryDirectory() as d:
            raiz = raiz_falsa(Path(d), g, **kw)
            inf = nr.construir(PID, raiz=raiz, tabla=tabla, herramientas=herramientas or f.herramientas())
            build = raiz / "experiments/media-lab/narrados" / PID / "build"
            pagina = build / "proyecto" / "index.html"
            extra = {"pagina": pagina.read_text(encoding="utf-8") if pagina.exists() else "",
                     "figuras": sorted(p.name for p in (build / "proyecto" / "assets" / "figuras").glob("*")),
                     "mp4": Path(inf["mp4"]).read_bytes() if inf["mp4"] else b""}
            return inf, extra

    # la puerta de las figuras
    f = Falsas()
    inf, _ = correr(f, sin_aprobar="hombre-maleta")
    check(inf["ok"] is False and inf["fase"] == "figuras" and f.sintetizadas == [] and f.orden == [],
          f"figura sin aprobar: fase «figuras» y nada sintetizado ({inf['fase']})")
    check(any("hombre-maleta" in p for p in inf["problemas"]), f"figura sin aprobar: se nombra ({inf['problemas']})")
    sin_nombres = {n: {"dicho": n, "aprobado_por": "", "fecha": ""} for n in aprobada}
    inf, _ = correr(Falsas(), sin_aprobar="hombre-maleta", tabla=sin_nombres)
    check(inf["fase"] == "figuras", "las figuras se miran antes que los nombres")
    mala_tabla = {**aprobada, "no": {"dicho": "sí", "aprobado_por": "hec", "fecha": "2026-11-20"}}
    inf, _ = correr(Falsas(), sin_aprobar="hombre-maleta", tabla=mala_tabla)
    check(inf["fase"] == "figuras", "las figuras se miran antes que la pronunciación")
    inf, _ = correr(Falsas(), sin_aprobar="hombre-maleta", lista=())
    check(inf["fase"] == "guion" and any("etiqueta_arrancada.json" in p for p in inf["problemas"]),
          "tachado de una pieza fuera de etiqueta_arrancada.json: se para en el guion, antes que las figuras")
    with tempfile.TemporaryDirectory() as d:
        raiz = raiz_falsa(Path(d))
        (raiz / "experiments/media-lab/narrados/figuras/figuras.json").write_text("{roto", encoding="utf-8")
        f = Falsas()
        inf = nr.construir(PID, raiz=raiz, tabla=aprobada, herramientas=f.herramientas())
        check(inf["ok"] is False and inf["fase"] == "figuras" and f.sintetizadas == [],
              "manifiesto de figuras ilegible: fase «figuras»")

    # corrida limpia
    f = Falsas()
    inf, extra = correr(f)
    check(inf["ok"] is True and inf["fase"] == "completo" and inf["problemas"] == [],
          f"collage limpio: ok ({inf['fase']} {inf['problemas']})")
    frases = [f"frase {i}" for i in range(1, 8)]
    check(f.orden == frases + ["mezclar", "render", "comprimir", "audio", "recortar", "transcribir", "fotogramas"],
          f"collage: orden de los pasos, una transcripción por frase antes de mezclar ({f.orden})")
    tiempos = nv.linea_de_tiempo(tipos, f.duraciones, {"tachado": 1.3})
    check(f.inicios == [t["inicio"] for t in tiempos] and round(tiempos[1]["inicio"] - tiempos[0]["fin"], 3) == 1.3,
          "collage: 1,3 s de pausa tras el tachado")
    check(f.total == inf["duracion"] == nv.duracion_total(tiempos), "comprimir recibe la duración del reel")
    check(bool(f.efectos) and f.efectos_en_disco, "collage: la mezcla lleva los efectos, con sus wavs")
    check(any(p.stem.startswith("viento-") for p, _, _ in f.efectos), "collage: el viento de 12 s va cortado")
    check("¿DE QUIÉN?" in extra["pagina"] and extra["figuras"] == ["hombre-maleta.webp", "nietzsche-escritorio.webp"],
          "collage: el proyecto es la página de papel con sus figuras")
    check(f.comprimido_de == b"render sin comprimir" and extra["mp4"] == b"comprimido",
          "collage: el mp4 del build es el comprimido")
    check(inf["sha256_mp4"] == hashlib.sha256(b"comprimido").hexdigest(), "sha256_mp4 es el del archivo comprimido")
    check(f.medido == (f"{PID}.mp4", b"comprimido"), "el audio se mide en el comprimido")
    check(f.recorte == (b"comprimido", round(tiempos[-1]["fin"] + 0.3, 3)),
          f"collage: la ida y vuelta se recorta del comprimido a fin + 0,3 ({f.recorte[1]})")
    s = f.segundos
    check(len(s) == 14 and all(a < b for a, b in zip(s, s[1:])), f"collage: dos capturas por escena, crecientes ({s})")
    check(all(t["inicio"] < s[2 * i] < t["fin"] for i, t in enumerate(tiempos)),
          "collage: la primera captura de cada escena es a media frase")
    check(s[3] == round(tiempos[1]["fin"], 2) and s[-1] == round(tiempos[-1]["escena_hasta"] - 0.5, 2),
          "collage: la segunda es la escena completa")
    check(tiempos[0]["fin"] + 0.93 + 0.17 <= s[1] < tiempos[1]["inicio"], "collage: la del tachado ya tiene el sello")
    check(inf["cita_tiempos"] == "transcritos" and not any("repart" in a for a in inf["avisos"]),
          f"collage: todo alineado, sin avisos de reparto ({inf['avisos']})")

    # un tachado sobrio pide la misma pausa
    sobrio = copy.deepcopy(guion)
    sobrio["escenas"][0]["tono"] = "sobrio"
    f = Falsas(sobrio)
    inf, _ = correr(f, sobrio)
    t = nv.linea_de_tiempo(tipos, f.duraciones, {"tachado": 1.3})
    check(inf["ok"] is True and f.inicios == [x["inicio"] for x in t], f"tachado sobrio: 1,3 s ({inf['problemas']})")

    # escenas que no se pudieron alinear
    inf, _ = correr(Falsas(mal_oidas=(2, 5)))
    avisos = [a for a in inf["avisos"] if "repart" in a]
    check(inf["ok"] is True and inf["cita_tiempos"] == "repartidos", "una escena sin alinear: «repartidos»")
    check(len(avisos) == 2 and "escena 3 (nombre_ano)" in avisos[0] and "escena 6 (contraste)" in avisos[1],
          f"y avisos dice cuáles ({avisos})")

    # fallos de los pasos nuevos
    def rota(herramienta):
        def lanza(*a):
            raise nc.ChequeoFallido(herramienta, "no cupo")
        return lanza

    f = Falsas()
    inf, _ = correr(f, herramientas=f.herramientas(comprimir=rota("ffmpeg (comprimir)")))
    check(inf["ok"] is False and inf["fase"] == "comprimir" and "audio" not in f.orden and inf["mp4"] is None
          and inf["sha256_mp4"] is None, f"comprimir falla: fase «comprimir», sin mp4 en el informe ({inf['fase']})")
    f = Falsas()
    # Whisper se come a veces la última frase, corta y tras una pausa: se vuelve a oír solo ese tramo
    voces = [e["voz"] for e in guion["escenas"]]

    def tiempos_de(voces):      # las duraciones que da `Falsas.sintetizar`
        return nv.linea_de_tiempo([e["tipo"] for e in guion["escenas"]],
                                  [round(3.5 + 0.1 * (k + 1), 1) for k in range(len(voces))], nr.HUECOS_COLLAGE)

    def por_tramos(dichas):     # lo que se oye en cada recorte, según qué frases caen dentro
        ts = tiempos_de(dichas)
        return {f"tramo-{n}.wav": " ".join(v for v, t in zip(dichas, ts) if desde <= t["inicio"] < hasta)
                for n, (desde, hasta) in enumerate(nr._tramos(ts, 99.0), 1)}

    f2 = Falsas()
    f2.oidos = {"ida.wav": " ".join(voces[:-1]), "cola.wav": voces[-1]}
    inf, _ = correr(f2)
    check(inf["ok"] is True and 0 < f2.desde < f2.recorte[1], f"la última frase, oída aparte, vale ({inf['problemas']})")
    f2 = Falsas()
    f2.oidos = {"ida.wav": " ".join(voces[:-1]), "cola.wav": "otra cosa"}
    inf, _ = correr(f2)
    check(inf["fase"] == "ida_y_vuelta", "si tampoco se oye aparte, falla")
    f2 = Falsas()
    f2.oidos = {"ida.wav": " ".join(voces[1:-1]), "cola.wav": voces[-1]}
    inf, _ = correr(f2)
    check(inf["fase"] == "ida_y_vuelta", "la cola no perdona una frase perdida antes")
    # En un audio largo Whisper repite a veces una palabra: se oye por tramos, y todos juntos dicen el guion entero
    repe = " ".join(voces[:-1]) + " " + voces[-2].split()[-1] + " " + voces[-1]
    tramos = nr._tramos(tiempos_de(voces), 99.0)
    check(tramos[0][0] == 0 and tramos[-1][1] == 99.0 and len(tramos) > 1
          and all(x[1] == y[0] for x, y in zip(tramos, tramos[1:])), f"los tramos cubren todo el audio, sin huecos ({tramos})")
    f2 = Falsas()
    f2.oidos = {"ida.wav": repe, "cola.wav": voces[-1], **por_tramos(voces)}
    inf, _ = correr(f2)
    check(inf["ok"] is True, f"una palabra repetida solo en el audio largo no frena ({inf['problemas']})")
    f2 = Falsas()
    f2.oidos = {"ida.wav": repe, "cola.wav": voces[-1], **por_tramos(voces[:-2] + [voces[-2] + " " + voces[-2].split()[-1], voces[-1]])}
    inf, _ = correr(f2)
    check(inf["fase"] == "ida_y_vuelta", "si la palabra se repite también por tramos, falla")
    f2 = Falsas()
    f2.oidos = {"ida.wav": repe, "cola.wav": voces[-1], **por_tramos([""] + voces[1:])}
    inf, _ = correr(f2)
    check(inf["fase"] == "ida_y_vuelta", "si por tramos falta una frase, falla")
    inf, _ = correr(f, herramientas=f.herramientas(recortar_audio=rota("ffmpeg (recortar)")))
    check(inf["ok"] is False and inf["fase"] == "ida_y_vuelta" and "transcribir" not in f.orden,
          f"recortar falla: fase «ida_y_vuelta», nada transcrito del mp4 ({inf['fase']})")
    f = Falsas()
    inf, _ = correr(f, herramientas=f.herramientas(audio_ok=lambda mp4, fin: ["pico alto"]))
    check(inf["fase"] == "audio" and "recortar" not in f.orden, "collage: el audio sigue parando antes de la ida y vuelta")

    # papel: ni comprime, ni añade efectos, ni cambia sus capturas
    papel = copy.deepcopy(_guion_ok())
    papel["pieza"] = PID
    f = Falsas(papel)
    inf, extra = correr(f, papel)
    t = nv.linea_de_tiempo([e["tipo"] for e in papel["escenas"]], f.duraciones)
    check(inf["ok"] is True and "comprimir" not in f.orden and extra["mp4"] == b"render sin comprimir",
          f"papel: no se comprime ({inf['fase']} {inf['problemas']})")
    check(f.efectos == [] and f.inicios == [x["inicio"] for x in t], "papel: sin efectos ni pausas nuevas")
    medios = [round(min(x["fin"] + 0.2, x["escena_hasta"] - 0.4), 2) for x in t[:-1]]
    check(f.segundos == medios + [round(t[-1]["escena_hasta"] - 0.5, 2)], "papel: las capturas de siempre")
    check(f.recorte == (b"render sin comprimir", round(t[-1]["fin"] + 0.3, 3)),
          "papel: la ida y vuelta también va recortada")

    # la hoja de contactos paginada (más de nueve capturas) sale entera
    with tempfile.TemporaryDirectory() as d:
        proyecto = Path(d)
        for n, color in ((1, "red"), (2, "blue")):
            Image.new("RGB", (60, 40 * (3 - n)), color).save(proyecto / f"contact-sheet-{n}.jpg")
        originales = nc._correr, nc._requiere
        salida = "".join(f"   {proyecto}/contact-sheet-{n}.jpg (grid view for AI review)\n" for n in (1, 2))
        nc._correr = lambda *a, **k: subprocess.CompletedProcess([], 0, salida, "")
        nc._requiere = lambda *a: "npx"
        try:
            hoja = nc.fotogramas(proyecto, [float(k) for k in range(14)])
            with Image.open(hoja) as im:
                medida, arriba, abajo = im.size, im.getpixel((5, 5)), im.getpixel((5, 110))
        finally:
            nc._correr, nc._requiere = originales
        check(medida == (60, 120) and arriba[0] > 200 and abajo[2] > 200,
              f"fotogramas junta las páginas de la hoja en orden ({medida})")

    # comprimir y recortar_audio de verdad
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        print("  (omitido: falta ffmpeg)")
        return
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        origen = d / "a.mp4"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                        "testsrc2=size=540x960:rate=30:duration=2", "-f", "lavfi", "-i",
                        "sine=frequency=220:sample_rate=48000:duration=2", "-c:v", "libx264", "-qp", "0",
                        "-pix_fmt", "yuv444p", "-c:a", "aac", "-shortest", str(origen)], check=True)

        def sonda(ruta, *campos):
            r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", ":".join(campos), "-of", "json",
                                str(ruta)], capture_output=True, text=True, check=True)
            return json.loads(r.stdout)

        def audio_md5(ruta):
            return subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(ruta), "-map", "0:a", "-c", "copy",
                                   "-f", "md5", "-"], capture_output=True, text=True, check=True).stdout

        chico = nc.comprimir(origen, d / "b.mp4", 2.0, max_mb=1.0)
        datos = sonda(chico, "format=duration", "stream=codec_name,pix_fmt")
        video = datos["streams"][0]
        check(chico == d / "b.mp4" and abs(float(datos["format"]["duration"]) - 2.0) <= 0.1,
              f"comprimir: misma duración ({datos['format']['duration']})")
        check(chico.stat().st_size <= 1_000_000 < origen.stat().st_size,
              f"comprimir: cabe en el límite ({origen.stat().st_size} → {chico.stat().st_size})")
        check(video["codec_name"] == "h264" and video["pix_fmt"] == "yuv420p", f"comprimir: H.264 yuv420p ({video})")
        check(audio_md5(chico) == audio_md5(origen), "comprimir: el audio se copia tal cual")
        crudo = chico.read_bytes()
        check(0 < crudo.find(b"moov") < crudo.find(b"mdat"), "comprimir: +faststart")
        gordo = d / "gordo.mp4"     # el audio solo ya pesa unos 80 kB, y se copia tal cual
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(origen), "-f", "lavfi", "-i",
                        "anoisesrc=sample_rate=48000:duration=2", "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                        "-c:a", "aac", "-ac", "2", "-b:a", "320k", str(gordo)], check=True)
        try:
            nc.comprimir(gordo, d / "c.mp4", 2.0, max_mb=0.06)
            check(False, "comprimir: si aun así se pasa, ChequeoFallido")
        except nc.ChequeoFallido as e:
            check(e.herramienta == "ffmpeg (comprimir)" and not (d / "c.mp4").exists(),
                  f"comprimir: si aun así se pasa, ChequeoFallido y sin archivo ({e})")
        corto = nc.recortar_audio(origen, 1.3, d / "r.wav")
        datos = sonda(corto, "format=duration", "stream=codec_type")
        check(corto == d / "r.wav" and abs(float(datos["format"]["duration"]) - 1.3) <= 0.1
              and [s["codec_type"] for s in datos["streams"]] == ["audio"],
              f"recortar_audio: solo el audio, hasta donde se pide ({datos['format']['duration']})")
        cola = nc.recortar_audio(origen, 1.3, d / "r3.wav", desde=0.5)
        dura = float(sonda(cola, "format=duration")["format"]["duration"])
        check(abs(dura - 0.8) <= 0.1, f"recortar_audio: desde donde se pide ({dura})")
        try:
            nc.recortar_audio(origen, 2.6, d / "r2.wav")
            check(False, "recortar_audio: un audio que no llega al corte es un error")
        except nc.ChequeoFallido as e:
            check(e.herramienta == "ffmpeg (recortar)", f"recortar_audio: un audio que no llega al corte es un error ({e})")


def seccion_muestras_check() -> None:
    print("\nInstantes del chequeo de maquetación")
    import subprocess
    from pathlib import Path
    from labkit import narrado_chequeos as nc
    html = ('<div data-duration="57.25"><section id="s0" class="clip" data-start="0" data-duration="3.211" x>'
            '<section id="s1" class="clip" data-start="2.711" data-duration="54.539" x></div>')
    m = nc.muestras_check(html)
    check(len(m) == 9, "siguen siendo nueve instantes")
    check(not any(2.711 <= t <= 3.211 for t in m), "ninguno cae mientras una hoja sube sobre otra")
    check(3.211 < m[0] < 3.4, "el que caía en la subida pasa justo al final de ella")
    check(m[1:] == [round(57.25 * (2 * i + 1) / 18, 3) for i in range(1, 9)], "los demás no se mueven")
    cita = ('<div data-duration="59.78"><section id="s11" class="clip" data-start="47.533" data-duration="2.235" x>'
            '<section id="s12" class="clip" data-start="49.268" data-duration="5.111" x></div>')
    check(nc.muestras_check(cita)[7] >= 49.888, "ni mientras el papel de la hoja nueva cae ampliado (acaba en 49,888 s)")
    check(nc.muestras_check('<div data-duration="10"></div>') == [round(10 * (2 * i + 1) / 18, 3) for i in range(9)],
          "sin hojas que suban, los instantes de siempre")
    vistos = []
    originales = nc._correr, nc._requiere
    nc._requiere = lambda n: n
    nc._correr = lambda orden, *a, **k: vistos.append(orden) or subprocess.CompletedProcess([], 0, "{}", "")
    try:
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "index.html").write_text(html, encoding="utf-8")
            try:
                nc.chequeo_hyperframes(Path(d))
            except nc.ChequeoFallido:
                pass  # el informe vacío no interesa aquí
    finally:
        nc._correr, nc._requiere = originales
    check("--at" in vistos[0] and vistos[0][vistos[0].index("--at") + 1] == ",".join(f"{t:g}" for t in m),
          "el chequeo recibe esos instantes")


SECCIONES = [
    seccion_guion,
    seccion_pronuncia,
    seccion_voz,
    seccion_proyecto,
    seccion_chequeos,
    seccion_candidatas,
    seccion_construir,
    seccion_texto,
    seccion_collage,
    seccion_ritmos,
    seccion_papeles,
    seccion_pagina_collage,
    seccion_efectos,
    seccion_construir_collage,
    seccion_muestras_check,
]


def main() -> int:
    for seccion in SECCIONES:
        seccion()
    print()
    if FALLOS:
        print(f"FALLARON {len(FALLOS)}:")
        for f in FALLOS:
            print(f"  - {f}")
        return 1
    print("Los reels narrados cumplen sus contratos.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
