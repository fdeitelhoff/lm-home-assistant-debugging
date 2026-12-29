"""Lokale Tests der Übergabe zwischen den beiden Verzeichnissen."""
from pathlib import Path
import zipfile
import pytest
import windows as w
from werkzeuge.bericht import auswerten

ROOT = Path(__file__).resolve().parents[1]
NAME = "20261228-100000-123456Z"

@pytest.fixture
def ordner(tmp_path):
    quelle = tmp_path/"Windows mit Leerzeichen Ä"
    quelle.mkdir()
    (quelle/"demo.md").write_bytes(b"demo")
    (quelle/"privat.txt").write_bytes(b"privat")
    (quelle/w.MANIFEST).write_text(w.sha(b"demo")+"  demo.md\n")
    return quelle,tmp_path/"Ubuntu"

def test_manifest_begrenzt_kopie(ordner):
    q,z=ordner
    w.bereitstellen(q,z,True)
    assert sorted(p.name for p in z.iterdir())==[w.MANIFEST,"demo.md"]
    (z/".labor").mkdir()
    w.bereitstellen(q,z,False)
    assert (z/".labor").is_dir()

@pytest.mark.parametrize("fall",["Quelle","Ziel","fremde Fassung"])
def test_keine_stille_aenderung(ordner,fall):
    q,z=ordner
    if fall=="Quelle":
        (q/"demo.md").write_bytes(b"abweichend")
    else:
        w.bereitstellen(q,z,True)
        (z/(w.MANIFEST if fall=="fremde Fassung" else "demo.md")).write_bytes(b"abweichend")
    with pytest.raises(SystemExit):
        w.bereitstellen(q,z,True)
    if fall=="Quelle":
        assert not z.exists()

def test_laufkennung(ordner):
    with pytest.raises(SystemExit):
        w.rueckgabe(*ordner,"../anderer-Lauf")

def test_rueckgabe_geprueft(ordner):
    q,z=ordner
    w.bereitstellen(ROOT,z,True)
    pfad=z/"ergebnisse"/NAME
    (pfad/"faelle").mkdir(parents=True)
    original,stand=auswerten(pfad,dict(beginn="2026-12-28T10:00:00Z",pytest_exit=3),z)
    assert stand["ok"]==0 and len(stand["fehlend"])==38
    with pytest.raises(SystemExit):
        w.rueckgabe(q,z,NAME,"0"*64)
    assert not list(q.glob("*.zip"))
    w.rueckgabe(q,z,NAME,w.sha(original.read_bytes()))
    assert (q/original.name).read_bytes()==original.read_bytes()
    (q/original.name).write_bytes(b"vorhanden")
    with pytest.raises(SystemExit):
        w.rueckgabe(q,z,NAME)
    assert (q/original.name).read_bytes()==b"vorhanden"
    with zipfile.ZipFile(original,"a") as f:
        f.writestr(".labor/token","synthetisch")
    with pytest.raises(SystemExit, match="Unerwartete"):
        w.rueckgabe(q,z,NAME)

def test_kein_rueckgriff_auf_alte_laeufe(ordner):
    q,z=ordner
    (z/"ergebnisse").mkdir(parents=True)
    (z/"ergebnisse"/("Rueckgabe-LM-Flurlicht-"+NAME+".zip")).write_bytes(b"alt")
    (z/"labor.py").write_text("raise SystemExit(3)")
    assert w.messung(q,z)==3
    assert not list(q.glob("*.zip"))

@pytest.mark.parametrize("code",[0,3,5])
def test_uebergabe_exitcode(ordner,code):
    q,z=ordner
    w.bereitstellen(ROOT,z,True)
    pfad=z/"ergebnisse"/NAME
    (pfad/"faelle").mkdir(parents=True)
    original,_=auswerten(pfad,dict(beginn="2026-12-28T10:00:00Z",pytest_exit=code),z)
    digest=w.sha(original.read_bytes())
    # Nur die Ausgabe des aufgerufenen Prozesses nachbilden.
    (z/"labor.py").write_text(f"print('Lauf {NAME} · Probe')\nprint('SHA-256: {digest}')\nraise SystemExit({code})")
    assert w.messung(q,z)==code
    assert (q/original.name).read_bytes()==original.read_bytes()
