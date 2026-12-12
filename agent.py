#!/usr/bin/env python3
"""Agente semanal de juegos arcade (solo librería estándar de Python).

Comandos:
  generate  crea un juego nuevo (si toca), actualiza la galería y games.json
  notify    comprueba que el juego está online y envía el correo de confirmación
  fail      envía un correo avisando de que la ejecución ha fallado
  index     regenera solo la galería (útil para pruebas locales)
"""
import hashlib, json, os, re, smtplib, ssl, subprocess, sys, tempfile, time, unicodedata
import urllib.error, urllib.request
from datetime import datetime
from email.message import EmailMessage
from html import escape
from pathlib import Path
from random import Random
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
PUBLIC = ROOT / "public"
DB = ROOT / "games.json"
LAST = ROOT / ".last_game.json"
TZ = ZoneInfo("Europe/Madrid")
SITE_URL = (os.environ.get("SITE_URL") or "https://jovial-squirrel-ceb299.netlify.app").rstrip("/")
TO_EMAIL = os.environ.get("TO_EMAIL") or "jose_luis_asensio@yahoo.es"
MODELS = [m.strip() for m in (os.environ.get("GEMINI_MODELS") or "gemini-3.5-flash,gemini-3.5-flash-lite").split(",") if m.strip()]
MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]

# Mecánicas clásicas: el agente usa una distinta cada semana y no repite ninguna.
IDEAS = [
    "serpiente que crece al comer, con obstáculos (tipo Snake)",
    "rompe-ladrillos con pala y bola (tipo Breakout)",
    "pong contra la máquina con dificultad creciente",
    "defensa contra oleadas de naves alienígenas que bajan (tipo Space Invaders)",
    "nave que gira y dispara a asteroides que se parten (tipo Asteroids)",
    "pájaro que salta entre tuberías con un toque (tipo Flappy)",
    "rana que cruza carreteras y ríos (tipo Frogger)",
    "bloques que caen y se encajan en filas (tipo Tetris, con otro nombre y piezas)",
    "laberinto con puntos y fantasmas perseguidores (tipo Pac-Man, personajes propios)",
    "juego de memoria con parejas de cartas contra reloj",
    "golpea topos que asoman de agujeros (tipo Whack-a-mole)",
    "secuencia de colores y sonidos que hay que repetir (tipo Simon)",
    "saltar de plataforma en plataforma hacia arriba sin parar (tipo Doodle Jump)",
    "defensa de ciudades disparando contra misiles que caen (tipo Missile Command)",
    "buscaminas con cuadrícula pequeña",
    "combinar fichas numéricas deslizándolas (tipo 2048)",
    "corredor infinito que salta obstáculos (tipo dinosaurio de Chrome)",
    "atrapar frutas que caen con una cesta esquivando bombas",
    "alunizaje controlando empuje y gravedad (tipo Lunar Lander)",
    "tanques en un campo con muros destruibles, un jugador contra la máquina",
    "naves enemigas que bajan en formación y se lanzan en picado (tipo Galaga)",
    "ciempiés que desciende entre setas que se disparan (tipo Centipede)",
    "pinball sencillo con dos paletas, bumpers y puntuación",
    "motos de luz que dejan estela y hay que no chocar (tipo Tron) contra la máquina",
    "lanzar burbujas de colores para formar grupos de tres (tipo Bubble Shooter)",
    "empujar cajas hasta los objetivos en niveles cortos (tipo Sokoban)",
    "apilar bloques que se mueven de lado a lado, con precisión (tipo Stack)",
    "helicóptero que sube al mantener pulsado y baja al soltar por una cueva",
    "reflejos: pulsar la tecla correcta cuando aparece el símbolo, cada vez más rápido",
    "pesca arcade: mover un anzuelo para atrapar peces de distinto valor evitando medusas",
    "puzle de tuberías: girar piezas para conectar el agua antes de que se acabe el tiempo",
    "matar zombis en una arena vista desde arriba moviéndose y disparando",
]

BACK = ('<a data-back href="../../" style="position:fixed;top:max(6px,env(safe-area-inset-top));left:8px;z-index:99;'
        'font:bold 11px monospace;color:#ffe14d;background:#000b;padding:5px 9px;border:1px solid #ffe14d;'
        'border-radius:8px;text-decoration:none;opacity:.75">← JUEGOS</a>')


# ---------- utilidades ----------
def now():
    return datetime.now(TZ)


def load_db():
    return json.loads(DB.read_text("utf-8"))


def save_db(db):
    DB.write_text(json.dumps(db, ensure_ascii=False, indent=2) + "\n", "utf-8")


def ascii_fold(s):
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def slugify(s):
    return re.sub(r"[^a-z0-9]+", "-", ascii_fold(s).lower()).strip("-")[:48] or "juego"


def norm(s):
    return re.sub(r"[^a-z0-9]", "", ascii_fold(s).lower())


def out(**kv):
    path = os.environ.get("GITHUB_OUTPUT")
    lines = "".join(f"{k}={v}\n" for k, v in kv.items())
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(lines)
    print(lines.strip())


def add_back(h):
    if "data-back" in h:
        return h
    return re.sub(r"(<body[^>]*>)", lambda m: m.group(1) + BACK, h, count=1, flags=re.I)


# ---------- generación con Gemini (capa gratuita) ----------
def build_prompt(idea, titles, feedback):
    return f"""Eres un programador experto en juegos arcade retro. Crea UN juego arcade sencillo, divertido y rejugable.

Mecánica base: {idea}

Requisitos obligatorios:
- UN ÚNICO archivo HTML con CSS y JavaScript incluidos. Sin librerías, fuentes, imágenes ni recursos externos: todo dibujado con canvas.
- Nombre, personajes y arte ORIGINALES (nada de marcas ni personajes registrados como Mario, Pac-Man o Tetris).
- Textos del juego en español.
- Pantalla de inicio, puntuación, récord guardado en localStorage (siempre dentro de try/catch), Game Over y reinicio con Enter/Espacio o tocando la pantalla.
- Controles de teclado Y táctiles (botones en pantalla o toque directo) para que funcione en móvil.
- Canvas responsive que se escala a la ventana manteniendo la proporción; incluye <meta name="viewport" content="width=device-width, initial-scale=1">.
- Sonidos simples con Web Audio API (el audio debe iniciarse tras la primera interacción del usuario).
- Estética retro, fondo oscuro, colores vivos, fuente monoespaciada.
- Bucle con requestAnimationFrame y paso de tiempo fijo; dificultad progresiva.
- Código limpio, sin errores de sintaxis, de menos de 25 KB.
- Prohibido usar fetch, XMLHttpRequest, eval, window.open o cargar nada de internet.

Juegos que YA existen (no repitas ni su título ni su mecánica): {', '.join(titles)}
{feedback}
FORMATO DE RESPUESTA (obligatorio, sin texto adicional ni bloques de código markdown):
===META===
{{"title":"Título corto y original","emoji":"🎮","description":"Una frase en español de máximo 110 caracteres que explique cómo se juega"}}
===HTML===
<!DOCTYPE html>
(el archivo HTML completo)
"""


def call_gemini(prompt, model, key):
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    body = {"contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 1.0, "maxOutputTokens": 32000}}
    req = urllib.request.Request(url, json.dumps(body).encode(),
                                 {"Content-Type": "application/json", "x-goog-api-key": key})
    with urllib.request.urlopen(req, timeout=300) as r:
        data = json.load(r)
    parts = data["candidates"][0]["content"]["parts"]
    return "".join(p.get("text", "") for p in parts)


def call_llm(prompt, key):
    last = None
    for model in MODELS:
        for attempt in range(2):
            try:
                print(f"Pidiendo juego a {model} (intento {attempt + 1})")
                return call_gemini(prompt, model, key)
            except urllib.error.HTTPError as e:
                last = f"{model}: HTTP {e.code} {e.read()[:200]!r}"
                print(last)
                if e.code in (429, 500, 502, 503, 504):
                    time.sleep(30)
                else:
                    break  # modelo no disponible: probar el siguiente
            except Exception as e:  # red, JSON, etc.
                last = f"{model}: {e}"
                print(last)
                time.sleep(10)
    raise RuntimeError(f"Ningún modelo respondió. Último error: {last}")


def parse(text):
    m = re.search(r"===META===\s*(\{.*?\})\s*===HTML===\s*(.*)", text, re.S)
    if not m:
        raise ValueError("Formato inválido: faltan los marcadores ===META=== / ===HTML===")
    meta = json.loads(m.group(1))
    h = re.sub(r"^```(?:html)?\s*|\s*```\s*$", "", m.group(2).strip())
    for k in ("title", "description"):
        if not str(meta.get(k, "")).strip():
            raise ValueError(f"Falta el campo {k} en META")
    return meta, h


def validate(h):
    low = h.lower()
    if not (low.lstrip().startswith("<!doctype") and "</html>" in low):
        return "El HTML no está completo (<!DOCTYPE ... </html>)."
    if "<canvas" not in low or "requestanimationframe" not in low:
        return "Debe usar <canvas> y requestAnimationFrame."
    if len(h) > 150_000:
        return "El archivo es demasiado grande."
    if re.search(r"(src|href)\s*=\s*[\"']\s*(https?:)?//", h, re.I) or "@import" in low:
        return "Usa recursos externos; debe ser autocontenido."
    for bad in ("fetch(", "xmlhttprequest", "eval(", "window.open", "document.cookie", "new function("):
        if bad in low:
            return f"Contiene código no permitido: {bad}"
    scripts = re.findall(r"<script[^>]*>(.*?)</script>", h, re.S | re.I)
    if scripts:
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
            f.write("\n;\n".join(scripts))
        try:
            r = subprocess.run(["node", "--check", f.name], capture_output=True, text=True, timeout=30)
            if r.returncode != 0:
                return "Error de sintaxis en el JavaScript: " + r.stderr.strip()[:300]
        except FileNotFoundError:
            pass  # node no disponible: se omite la comprobación
        finally:
            os.unlink(f.name)
    return None


# ---------- galería ----------
INDEX = """<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>Sala Recreativa · un juego nuevo cada viernes</title>
<meta name="description" content="Colección de juegos arcade retro que crece cada viernes. Juega gratis desde el móvil o el ordenador.">
<style>
:root{--bg:#07071a;--fg:#f4f4ff;--y:#ffe14d}
*{box-sizing:border-box}
body{margin:0;min-height:100vh;background:radial-gradient(1200px 600px at 50% -10%,#24246a,var(--bg));color:var(--fg);font-family:"Courier New",monospace;padding:env(safe-area-inset-top,0px) 0 env(safe-area-inset-bottom,0px)}
body::after{content:"";position:fixed;inset:0;pointer-events:none;background:repeating-linear-gradient(#0000 0 2px,#0003 2px 3px)}
header{text-align:center;padding:40px 16px 12px}
h1{margin:0;font-size:clamp(28px,7vw,56px);letter-spacing:.08em;color:var(--y);text-shadow:0 0 18px #ffe14d88,4px 4px 0 #e8202a}
.sub{margin:12px 0 0;color:#a9b0ff}
.count{display:inline-block;margin-top:14px;padding:6px 14px;border:2px solid var(--y);border-radius:999px;color:var(--y);font-weight:bold}
main{max-width:1100px;margin:0 auto;padding:24px 16px 40px;display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:18px}
.card{position:relative;display:flex;flex-direction:column;gap:8px;padding:20px;border-radius:16px;text-decoration:none;color:var(--fg);background:linear-gradient(145deg,hsl(var(--h) 65% 28%),hsl(calc(var(--h) + 40) 60% 13%));border:2px solid hsl(var(--h) 80% 60% / .6);transition:transform .15s,box-shadow .15s}
.card:hover,.card:focus-visible{transform:translateY(-6px) scale(1.02);box-shadow:0 12px 30px hsl(var(--h) 90% 50% / .45);outline:none}
.ico{font-size:56px;line-height:1}
.card h2{margin:4px 0 0;font-size:20px}
.card p{margin:0;flex:1;color:#d5d8ff;font-size:14px;line-height:1.45}
.meta{display:flex;justify-content:space-between;align-items:center;margin-top:6px;font-size:12px;color:#b9bdf0}
.meta b{color:var(--y);font-size:14px}
.new{position:absolute;top:12px;right:12px;background:#e8202a;color:#fff;font-size:11px;font-weight:bold;padding:3px 8px;border-radius:6px;animation:p 1.2s infinite alternate}
@keyframes p{to{transform:scale(1.12)}}
footer{text-align:center;padding:0 16px 40px;color:#8a91d4;font-size:13px}
@media (prefers-reduced-motion:reduce){.new{animation:none}.card{transition:none}}
</style></head>
<body>
<header><h1>SALA RECREATIVA</h1>
<p class="sub">Un juego arcade nuevo cada viernes</p>
<span class="count">__COUNT__ JUEGOS</span></header>
<main>
__CARDS__
</main>
<footer>Se actualiza sola cada viernes a las 16:00 · vuelve pronto para ver el siguiente</footer>
</body></html>
"""


def card(g, newest):
    h = int(hashlib.md5(g["slug"].encode()).hexdigest()[:4], 16) % 360
    y, m, d = g["date"].split("-")
    badge = '<span class="new">NUEVO</span>' if newest else ""
    return (f'<a class="card" style="--h:{h}" href="games/{escape(g["slug"])}/">{badge}'
            f'<div class="ico">{escape(g.get("emoji") or "🎮")}</div><h2>{escape(g["title"])}</h2>'
            f'<p>{escape(g["description"])}</p><div class="meta"><span>{int(d)} {MESES[int(m) - 1]} {y}</span>'
            f'<b>JUGAR ▶</b></div></a>')


def build_index(db):
    games = list(reversed(db["games"]))  # el más reciente primero
    recent = bool(games) and (now().date() - datetime.fromisoformat(games[0]["date"]).date()).days <= 10
    cards = "\n".join(card(g, i == 0 and recent) for i, g in enumerate(games))
    PUBLIC.mkdir(exist_ok=True)
    (PUBLIC / "index.html").write_text(
        INDEX.replace("__COUNT__", str(len(games))).replace("__CARDS__", cards), "utf-8")
    for g in games:  # asegura el enlace de vuelta en todos los juegos
        p = PUBLIC / "games" / g["slug"] / "index.html"
        if p.exists():
            p.write_text(add_back(p.read_text("utf-8")), "utf-8")


# ---------- comandos ----------
def should_run(db):
    if os.environ.get("FORCE") == "1":
        return True
    n = now()
    if n.weekday() != 4 or n.hour < 16:  # solo viernes, a partir de las 16:00 de Madrid
        return False
    return not any(g["date"] == n.date().isoformat() for g in db["games"])


def generate():
    db = load_db()
    if not should_run(db):
        print("Hoy no toca publicar (o ya se publicó hoy).")
        out(new_game="false")
        return
    key = os.environ["GEMINI_API_KEY"]
    used = [g["idea"] for g in db["games"]]
    unused = [i for i in IDEAS if i not in used]
    idea = (Random(now().toordinal()).choice(unused) if unused
            else "variación original de un arcade clásico, distinta a todas las anteriores")
    titles = [g["title"] for g in db["games"]]
    taken = {norm(t) for t in titles} | {g["slug"] for g in db["games"]}
    feedback = ""
    for attempt in range(1, 4):
        print(f"--- Intento {attempt}/3 · idea: {idea}")
        try:
            meta, h = parse(call_llm(build_prompt(idea, titles, feedback), key))
            slug = slugify(meta["title"])
            err = validate(h)
            if not err and (norm(meta["title"]) in taken or slug in taken):
                err = f"El título «{meta['title']}» ya existe; usa uno distinto."
        except (ValueError, KeyError) as e:
            err = str(e)
        if err:
            print("Rechazado:", err)
            feedback = f"ATENCIÓN: el intento anterior fue rechazado por esto: {err}\n"
            continue
        d = PUBLIC / "games" / slug
        d.mkdir(parents=True, exist_ok=True)
        (d / "index.html").write_text(add_back(h), "utf-8")
        game = {"slug": slug, "title": meta["title"].strip(), "emoji": (meta.get("emoji") or "🎮").strip(),
                "description": meta["description"].strip(), "idea": idea, "date": now().date().isoformat()}
        db["games"].append(game)
        save_db(db)
        build_index(db)
        LAST.write_text(json.dumps(game, ensure_ascii=False), "utf-8")
        out(new_game="true", slug=slug, title=game["title"].replace("\n", " "))
        return
    raise RuntimeError("No se pudo generar un juego válido en 3 intentos.")


def send_mail(subject, text, html_body):
    user, pw = os.environ["YAHOO_USER"], os.environ["YAHOO_APP_PASSWORD"]
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = user, TO_EMAIL, subject
    msg.set_content(text)
    msg.add_alternative(html_body, subtype="html")
    with smtplib.SMTP_SSL("smtp.mail.yahoo.com", 465, context=ssl.create_default_context(), timeout=60) as s:
        s.login(user, pw)
        s.send_message(msg)
    print("Correo enviado a", TO_EMAIL)


def notify():
    g = json.loads(LAST.read_text("utf-8"))
    url = f"{SITE_URL}/games/{g['slug']}/"
    ok = False
    for _ in range(6):  # el despliegue puede tardar unos segundos en propagarse
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "agente-juegos"}), timeout=30) as r:
                ok = r.status == 200 and b"<canvas" in r.read()
        except Exception as e:
            print("Comprobando...", e)
        if ok:
            break
        time.sleep(10)
    if ok:
        subj = f"✅ Nuevo juego publicado: {g['title']}"
        text = (f"Se ha publicado «{g['title']}» y está online.\n\n{g['description']}\n\n"
                f"Juégalo: {url}\nGalería completa: {SITE_URL}/\n")
        body = (f"<h2>✅ Juego publicado: {escape(g['title'])} {escape(g['emoji'])}</h2><p>{escape(g['description'])}</p>"
                f"<p><a href='{url}'>Jugar ahora</a> · <a href='{SITE_URL}/'>Ver la galería completa</a></p>")
    else:
        subj = f"⚠️ «{g['title']}» desplegado pero no verificado"
        text = f"Desplegué «{g['title']}» pero no pude comprobar que {url} responda. Revísalo cuando puedas.\n"
        body = f"<p>{escape(text)}</p>"
    send_mail(subj, text, body)


def fail():
    run = "{}/{}/actions/runs/{}".format(os.environ.get("GITHUB_SERVER_URL", "https://github.com"),
                                         os.environ.get("GITHUB_REPOSITORY", ""), os.environ.get("GITHUB_RUN_ID", ""))
    text = f"El agente de juegos ha fallado esta semana. Detalles de la ejecución: {run}\nSe reintentará en la próxima ejecución programada.\n"
    send_mail("⚠️ El agente de juegos ha fallado", text, f"<p>{escape(text)}</p>")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "generate":
        generate()
    elif cmd == "notify":
        notify()
    elif cmd == "fail":
        fail()
    elif cmd == "index":
        build_index(load_db())
    else:
        sys.exit(__doc__)
