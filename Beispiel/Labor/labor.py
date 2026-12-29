#!/usr/bin/env python3
"""Start aus dem entpackten Projektordner. Python >= 3.11, Linux."""
import argparse
import getpass
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import shutil
import stat
import secrets
import tempfile
import subprocess as sp
import sys
import time
from datetime import datetime, timezone
from http.client import HTTPConnection, HTTPException

ROOT = Path(__file__).resolve().parent
LAB = ROOT / ".labor"
CONFIG = LAB / "config"
TOKEN = LAB / "token"
VIRTUAL = ROOT / ".venv"
PY = VIRTUAL / "bin" / "python"
DISTRO = os.environ.get("WSL_DISTRO_NAME","")
PROJECT = "lmflurlichtwsl" + hashlib.sha256((DISTRO+"|"+str(ROOT)).encode()).hexdigest()[:12]
IMAGE = "ghcr.io/home-assistant/home-assistant:2026.12.3"

def check(ok, text):
    if not ok:
        raise SystemExit(text)

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def original():
    for line in (ROOT/"PAKET.sha256").read_text(encoding="utf-8").splitlines():
        digest, name = line.split("  ", 1)
        p = ROOT / name
        check(not p.is_symlink() and p.is_file() and sha(p)==digest,
              "Paketdatei verändert oder fehlt: "+name+". Original frisch entpacken.")

def run(cmd, **kwargs):
    return sp.run(cmd, check=True, **kwargs)

def output(*args):
    return run(args, stdout=sp.PIPE, text=True).stdout.strip()

def env():
    return dict(os.environ, PYTEST_ADDOPTS="", PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
                PYTEST_PLUGINS="", PYTHONDONTWRITEBYTECODE="1")

def pruefung():
    run([str(PY), "-m", "pytest", "-q", "pruefung"], env=env())

def installieren():
    if not VIRTUAL.exists():
        run([sys.executable, "-m", "venv", str(VIRTUAL)])
    check(PY.is_file(), "Lokale .venv unvollständig. python3-venv prüfen.")
    run([str(PY), "-m", "pip", "install", "--disable-pip-version-check", "-r", "requirements.txt"])
    pruefung()

def compose(*args):
    return ["docker","compose","-p",PROJECT,"-f",str(ROOT/"compose.yaml"),*args]

def engine():
    check(shutil.which("docker"), "WSL-Integration der Distribution in Docker Desktop prüfen.")
    check(not Path(shutil.which("docker")).name.lower().endswith(".exe"),
          "Bitte die Linux-CLI der WSL-Integration verwenden.")
    check(not (ROOT/".env").exists(), "Bitte frisches Verzeichnis ohne .env verwenden.")
    check(not os.environ.get("DOCKER_HOST") or os.environ["DOCKER_HOST"].startswith("unix://"),
          "Nur lokaler Docker-Socket erlaubt.")
    endpoint = output("docker","context","inspect","--format","{{.Endpoints.docker.Host}}")
    check(endpoint.startswith("unix://"), "Kein lokaler Docker-Kontext.")
    version = output("docker","version","--format","{{.Server.Version}}")
    check(int(version.split(".")[0]) >= 28,
          "Für diese lokale Portbindung Docker Engine ab 28 verwenden.")
    check(output("docker","info","--format","{{.OSType}}") == "linux",
          "Docker Desktop auf Linux-Container umstellen.")
    compose_version = output("docker","compose","version","--short")
    run(compose("config","--quiet"))
    produkt = output("docker","info","--format","{{.OperatingSystem}}")
    return {"docker":version, "compose":compose_version, "kernel":platform.release(),
            "plattform":"WSL" if DISTRO else "Linux", "docker_desktop":"docker desktop" in produkt.lower()}

def kopie(neu=False):
    quelle = ROOT / "homeassistant"
    check(not CONFIG.is_symlink(), "Konfigurationspfad ist ein Link.")
    if not CONFIG.exists() and neu:
        shutil.copytree(quelle, CONFIG)
    check(CONFIG.is_dir(), "Labor noch nicht mit start eingerichtet.")
    for p in quelle.glob("*.yaml"):
        q = CONFIG / p.name
        check(q.is_file() and not q.is_symlink() and sha(p)==sha(q),
              "Labor-YAML verändert: "+p.name+". Neues Labor separat entpacken.")

def gleicher_mount(cid):
    """Prüft die tatsächliche Dateifreigabe unabhängig von internen VM-Pfaden."""
    check(CONFIG.is_dir() and not CONFIG.is_symlink(), "Lokaler Laborordner fehlt.")
    zeichen = secrets.token_hex(32)
    with tempfile.NamedTemporaryFile(mode="w", dir=CONFIG, prefix=".lm-probe-", encoding="ascii") as f:
        f.write(zeichen)
        f.flush()
        pfad = "/config/" + Path(f.name).name
        # Der Container erhält nur den Dateinamen, niemals den erwarteten Inhalt.
        erhalten = output("docker", "exec", cid, "python3", "-c",
                          "from pathlib import Path; import sys; print(Path(sys.argv[1]).read_text('ascii'))",
                          pfad)
        check(erhalten == zeichen, "Falsches /config-Verzeichnis. Laborzugriff abgebrochen.")

def identitaet():
    cid = output(*compose("ps","-q","flurlicht"))
    check(cid and "\n" not in cid, "Genau ein laufender Laborcontainer erforderlich.")
    info = json.loads(output("docker","inspect",cid))[0]
    ports = info["NetworkSettings"]["Ports"].get("8123/tcp") or []
    cfg = info["Config"]
    labels = cfg.get("Labels") or {}
    mounts = [m for m in info["Mounts"] if m["Destination"]=="/config"]
    check(cfg["Image"] == IMAGE and labels.get("com.docker.compose.project") == PROJECT
          and labels.get("com.docker.compose.service") == "flurlicht"
          and len(mounts) == 1 and mounts[0].get("Type") == "bind" and mounts[0].get("RW") is True
          and ports == [{"HostIp":"127.0.0.1","HostPort":"18123"}],
          "Container, Mount oder Port weicht vom Labor ab.")
    gleicher_mount(cid)
    return info["Image"]

def starten():
    engine()
    kopie(neu=True)
    run(compose("up","-d","--pull","missing","flurlicht"))
    identitaet()
    for _ in range(120):
        c = HTTPConnection("127.0.0.1",18123,timeout=2)
        try:
            c.request("GET","/")
            antwort = c.getresponse()
            if antwort.status == 200 or (antwort.status == 302 and
                                          antwort.getheader("Location") == "/onboarding.html"):
                print("Labor erreichbar unter http://127.0.0.1:18123 · Einrichtung siehe LIESMICH.md")
                return
        except (OSError, HTTPException):
            pass
        finally:
            c.close()
        time.sleep(2)
    raise SystemExit("Aus WSL keine Antwort auf 127.0.0.1:18123. Noch kein Token erforderlich. Hinweise in LIESMICH.md beachten.")

def token_eingeben():
    check(sys.stdin.isatty(),"Token nur persönlich im interaktiven Terminal eintragen.")
    check(not TOKEN.is_symlink(), "Tokenpfad ist ein Link.")
    import warnings
    warnings.simplefilter("error", getpass.GetPassWarning)
    token = getpass.getpass("Zugriffstoken des Testlabors (Eingabe bleibt verdeckt): ").strip()
    check(len(token)>30 and token.isascii() and all(32<ord(s)<127 for s in token),
          "Eingabe unvollständig.")
    tmp = LAB / ("eingabe-"+str(os.getpid()))
    with tmp.open("x", encoding="ascii") as f:
        f.write(token)
    tmp.replace(TOKEN)
    print("Zugriff lokal hinterlegt. Jetzt python3 labor.py test ausführen.")

def verbindung():
    from werkzeuge.ha import Labor
    check(TOKEN.is_file() and not TOKEN.is_symlink() and
          not stat.S_IMODE(TOKEN.stat().st_mode) & 0o077,
          "Kein privates Labortoken. Bitte persönlich python3 labor.py token aufrufen.")
    ha = Labor(TOKEN.read_text(encoding="ascii").strip())
    ha.verify()
    try:
        ha.listen()
        ha.call({"type":"ping"})
    finally:
        ha.close()
    return ha

def lauf():
    from werkzeuge.bericht import auswerten
    from werkzeuge.ha import utc
    from werkzeuge.plan import VERSION
    meta = engine()
    kopie()
    meta["image_id"] = identitaet()
    pruefung()
    verbindung()
    meta.update(beginn=utc(),python=platform.python_version(),architektur=platform.machine(),
                system=platform.system(),home_assistant=VERSION,image=IMAGE,
                module={p:importlib.metadata.version(p) for p in ["pytest","websockets","PyYAML"]},
                paket_sha256=sha(ROOT/"PAKET.sha256"))
    name = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%fZ")
    ordner = ROOT/"ergebnisse"/name
    (ordner/"faelle").mkdir(exist_ok=False, parents=True)
    print("Lauf", name, "· Keine weiteren Eingaben am Dashboard.", flush=True)
    try:
        result = sp.run([str(PY),"-m","pytest","tests","-vv","--tb=short","--no-showlocals"],
                        env=dict(env(),LM_LAUF=name))
        code = result.returncode
    except KeyboardInterrupt:
        code = 130
    meta.update(ende=utc(), pytest_exit=code)
    archiv, stand = auswerten(ordner,meta,ROOT)
    print("Rückgabe:", archiv)
    print("SHA-256:", sha(archiv))
    print("Fälle gemäß Vorgabe:", stand["ok"], "/", stand["vorgesehen"])
    if stand["trace_offen"]:
        print("Spuren in der Oberfläche prüfen:", ", ".join(stand["trace_offen"]))
    if code or stand["ok"] != stand["vorgesehen"]:
        raise SystemExit(code if 0 < code < 126 else 1)
    if stand["trace_offen"]:
        raise SystemExit(5)

def bilder():
    from werkzeuge.plan import BILDER
    from werkzeuge.versuch import messen
    engine()
    kopie()
    identitaet()
    ha = verbindung()
    try:
        for fall in BILDER:
            d = messen(ha,fall)
            print(fall.id, d["status"], d["start"], "UTC", [r["script_execution"] for r in d["traces"]["runs"]])
            check(d["status"]=="OK", "Bilderprobe abgebrochen. Hauptlauf bleibt unverändert.")
        ha.prepare(BILDER[1])
    except BaseException:
        ha.stop()
        raise
    print("Nur Single ist aktiv. Start bei 80 lx, Licht und Bewegung aus.")
    print("http://127.0.0.1:18123/lm-flurlicht/versuch · siehe BILDER.md")

def main():
    check(sys.version_info >= (3,11) and sys.platform=="linux", "Python ab 3.11 unter Linux erforderlich.")
    args = argparse.ArgumentParser(description="Flurlicht · isoliertes Home-Assistant-Labor")
    args.add_argument("befehl",choices=["vorbereiten","pruefen","start","token","test","bilder","stop"])
    cmd = args.parse_args().befehl
    check(not (ROOT.parts[1:2] == ("mnt",) and len(ROOT.parts)>2 and len(ROOT.parts[2])==1),
          "Die Messung benötigt das Linux-Heimatverzeichnis. In PowerShell windows.py vorbereiten verwenden.")
    os.chdir(ROOT)
    os.umask(0o077)
    for p in (LAB,VIRTUAL,ROOT/"ergebnisse"):
        check(not p.is_symlink(), "Keine Links als Laborverzeichnisse verwenden.")
    if cmd != "stop":
        original()
    LAB.mkdir(mode=0o700,exist_ok=True)
    check(LAB.stat().st_uid == os.getuid() and stat.S_IMODE(LAB.stat().st_mode) == 0o700,
          ".labor muss dem aktuellen Benutzer gehören und Modus 700 haben.")
    if cmd == "vorbereiten":
        installieren()
        return
    if cmd in ("test","bilder","pruefen"):
        check(PY.is_file(), "Zuerst python3 labor.py vorbereiten ausführen.")
        if Path(sys.prefix).resolve()!=VIRTUAL.resolve():
            os.execv(PY, [str(PY),str(ROOT/"labor.py"),cmd])
    import fcntl
    with (LAB/"lauf.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("Ein anderer Laborbefehl läuft bereits.") from None
        if cmd=="pruefen":
            pruefung()
        elif cmd=="start":
            starten()
        elif cmd=="token":
            token_eingeben()
        elif cmd=="test":
            lauf()
        elif cmd=="bilder":
            bilder()
        elif cmd=="stop":
            engine()
            identitaet()
            run(compose("stop","flurlicht"))
            print("Labor gestoppt. Daten und Laborzugang bleiben lokal erhalten.")

if __name__=="__main__":
    try:
        main()
    except sp.CalledProcessError as e:
        sys.exit(f"Lokaler Befehl fehlgeschlagen (Exitcode {e.returncode}). Siehe Ausgabe oben.")
    except getpass.GetPassWarning:
        sys.exit("Keine verdeckte Eingabe möglich. Bitte ein interaktives Terminal verwenden.")
    except (OSError, RuntimeError) as e:
        sys.exit(f"{type(e).__name__}: {e}")
