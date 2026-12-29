"""Aufruf aus PowerShell via wsl.exe. Die Messung läuft in einer privaten Linux-Kopie."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

QUELLE = Path(__file__).resolve().parent
LABOR = Path.home() / "LM-Flurlicht-Windows-WSL2"
MANIFEST = "PAKET.sha256"
KENNUNG = r"[0-9]{8}-[0-9]{6}-[0-9]{6}Z"

def fordere(ok, meldung):
    if not ok:
        raise SystemExit(meldung)

def sha(daten):
    return hashlib.sha256(daten).hexdigest()

def dateien(root, manifest):
    for line in manifest.decode("utf-8").splitlines():
        digest, name = line.split("  ", 1)
        p = root / name
        fordere(not Path(name).is_absolute() and ".." not in Path(name).parts and
                p.resolve() == p and p.is_file(), "Paketdatei fehlt oder Pfad ungültig: " + name)
        data = p.read_bytes()
        fordere(sha(data) == digest, "Paketdatei verändert: " + name)
        yield name, data

def bereitstellen(quelle, ziel, neu):
    fordere(quelle != ziel and not ziel.is_symlink(), "Bitte im entpackten Windows-Ordner starten.")
    manifest = (quelle/MANIFEST).read_bytes()
    if not ziel.exists():
        fordere(neu, "Zuerst den Befehl vorbereiten ausführen.")
        with tempfile.TemporaryDirectory(dir=ziel.parent, prefix=".lm-wsl-") as temp:
            start = Path(temp)/"projekt"
            start.mkdir(mode=0o700)
            for name, data in dateien(quelle, manifest):
                pfad = start/name
                pfad.parent.mkdir(parents=True, exist_ok=True)
                pfad.write_bytes(data)
            (start/MANIFEST).write_bytes(manifest)
            fordere(not ziel.exists(), "Das Laborverzeichnis existiert bereits.")
            start.rename(ziel)
    fordere(ziel.is_dir() and (ziel/MANIFEST).is_file() and not (ziel/MANIFEST).is_symlink()
            and (ziel/MANIFEST).read_bytes() == manifest,
            f"Vorhandenes Verzeichnis gehört nicht zu dieser Paketfassung: {ziel}. Nichts überschrieben.")
    for _ in dateien(ziel, manifest):
        pass

def rueckgabe(quelle, ziel, lauf, digest=None):
    fordere(re.fullmatch(KENNUNG, lauf), "Ungültige Laufkennung.")
    name = f"Rueckgabe-LM-Flurlicht-{lauf}.zip"
    src = ziel/"ergebnisse"/name
    fordere(src.is_file() and src.resolve()==src, f"Kein reguläres Rückgabearchiv für {lauf}.")
    data = src.read_bytes()
    checksum = sha(data)
    fordere(digest is None or digest == checksum, "SHA-256 stimmt nicht mit dem Labor überein.")
    with zipfile.ZipFile(src) as z:
        namen = z.namelist()
        fordere(len(namen)==len(set(namen)) and z.testzip() is None, "Archivfehler.")
        basis = {"Stand.json","BERICHT.md","Faelle.csv","Ereignisse.csv","Zeitachsen.svg",
                 "VERSUCHSPLAN.md","PAKET.sha256","BELEGE.sha256","compose.yaml","requirements.txt"}
        basis.update("konfiguration/"+p.relative_to(ziel/"homeassistant").as_posix()
                     for p in (ziel/"homeassistant").rglob("*.yaml"))
        fordere(basis.issubset(namen) and all(re.fullmatch(
            r"faelle/[ABC]-(single|restart|parallel|queued)-[A-Z0-9]+\.json", k)
            for k in set(namen)-basis), "Unerwartete oder fehlende Datei im Archiv.")
        belege = {}
        for line in z.read("BELEGE.sha256").decode().splitlines():
            h, k = line.split("  ",1)
            belege[k]=h
        fordere(set(belege)==set(namen)-{"BELEGE.sha256"} and
                all(sha(z.read(k))==v for k,v in belege.items()), "Prüfsummen der Belege stimmen nicht.")
        fordere(z.read(MANIFEST)==(ziel/MANIFEST).read_bytes(),"Falsche Paketfassung im Archiv.")
        stand = json.loads(z.read("Stand.json"))
        bericht = z.read("BERICHT.md").decode()
        fordere(f"Lauf **{lauf}**" in bericht, "Abweichende Laufkennung im Bericht.")
    dest = quelle/name
    if dest.exists() or dest.is_symlink():
        fordere(not dest.is_symlink() and dest.is_file() and sha(dest.read_bytes())==checksum,
                "Anderslautende Rückgabe bereits vorhanden. Nichts überschrieben.")
    else:
        with dest.open("xb") as fp:
            fp.write(data)
    fordere(sha(dest.read_bytes())==checksum, "Prüfung der Windows-Kopie fehlgeschlagen.")
    print("Geprüftes ZIP im Windows-Startordner:", name)
    if shutil.which("wslpath"):
        path = subprocess.run(["wslpath","-w",str(dest)],capture_output=True,text=True)
        if path.returncode==0:
            print("Windows-Pfad:",path.stdout.strip())
    print("SHA-256 der Windows-Kopie:",checksum)
    print(json.dumps(stand,indent=2,ensure_ascii=False))
    print(bericht)

def messung(quelle, ziel):
    lauf = digest = None
    with subprocess.Popen([sys.executable,"-u","labor.py","test"],cwd=ziel,stdout=subprocess.PIPE,
                          text=True,encoding="utf-8",errors="replace",
                          env=dict(os.environ,PYTHONIOENCODING="utf-8")) as proc:
        for zeile in proc.stdout:
            print(zeile,end="",flush=True)
            m = re.match(r"Lauf ("+KENNUNG+r") · ",zeile)
            if m:
                lauf = m.group(1)
            h = re.fullmatch(r"SHA-256: ([0-9a-f]{64})",zeile.strip())
            if h:
                digest = h.group(1)
        code = proc.wait()
    if lauf and digest:
        rueckgabe(quelle,ziel,lauf,digest)
    else:
        print("Kein bestätigtes neues Rückgabearchiv. Es wurde kein früherer Lauf kopiert.",file=sys.stderr)
        if lauf:
            print("Laufkennung:",lauf,file=sys.stderr)
        return code or 1
    return code

def main():
    parser = argparse.ArgumentParser(description="Windows-Start über WSL 2")
    parser.add_argument("befehl",choices=["vorbereiten","pruefen","start","token","test","bilder","stop","rueckgabe"])
    parser.add_argument("lauf",nargs="?")
    args = parser.parse_args()
    fordere(sys.platform=="linux" and sys.version_info>=(3,11),
            "Über wsl.exe mit Python ab 3.11 in der Ubuntu-Distribution starten.")
    fordere((args.befehl=="rueckgabe") == bool(args.lauf),
            "Nur rueckgabe erfordert eine zusätzliche Laufkennung.")
    os.umask(0o077)
    bereitstellen(QUELLE,LABOR,args.befehl=="vorbereiten")
    if args.befehl=="rueckgabe":
        rueckgabe(QUELLE,LABOR,args.lauf)
        return 0
    if args.befehl=="test":
        return messung(QUELLE,LABOR)
    # Den interaktiven Token-Dialog ohne Umleitung direkt an das Terminal geben.
    return subprocess.run([sys.executable,"labor.py",args.befehl],cwd=LABOR).returncode

if __name__=="__main__":
    try:
        sys.exit(main())
    except (OSError,ValueError,KeyError,zipfile.BadZipFile) as exc:
        sys.exit(f"Fehler beim Laboraufruf: {exc}")
