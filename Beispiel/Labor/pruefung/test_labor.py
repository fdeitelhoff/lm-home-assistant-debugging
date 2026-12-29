"""Kein Netzwerk. Synthetische Eingaben dienen nur dem Prüfen der Messlogik."""
from datetime import datetime, timezone, timedelta
from pathlib import Path
import json
import zipfile
import xml.etree.ElementTree as ET
import hashlib
import pytest
import yaml
import labor
from werkzeuge.ha import Labor, LaborFehler
from werkzeuge.plan import (BASIS, PLAN, VERGLEICH, REGRESSION, MODI, AUTOS, BEWEGUNG,
                            LICHT, LUX, NAME, VERSION)
from werkzeuge.versuch import bewerte
from werkzeuge.bericht import auswerten, tracecheck

ROOT = Path(__file__).resolve().parents[1]
HA = ROOT / "homeassistant"

def test_varianten():
    liste = yaml.safe_load((HA/"automations.yaml").read_text())
    assert len(liste)==4 and {a["mode"] for a in liste}==set(MODI)
    for a in liste:
        m = a["mode"]
        assert yaml.safe_load((HA/f"varianten/{m}.yaml").read_text()) == [a]
        assert a["id"] == AUTOS[m].split(".")[1] == a["alias"].lower().replace(" ","_")
        assert a["initial_state"] is False
        assert a["trace"]["stored_traces"] >= 30
        assert a["triggers"] == [{"trigger":"state","from":"off","to":"on","entity_id":BEWEGUNG}]
        assert a["conditions"] == [{"condition":"numeric_state","below":30,"entity_id":LUX}]
        assert a["actions"] == [{"action":"input_boolean.turn_on","target":{"entity_id":LICHT}},
                                {"delay":"00:00:10"},
                                {"action":"input_boolean.turn_off","target":{"entity_id":LICHT}}]

def test_konfiguration():
    class Loader(yaml.SafeLoader):
        pass
    Loader.add_constructor("!include", lambda l,n:l.construct_scalar(n))
    cfg = yaml.load((HA/"configuration.yaml").read_text(),Loader=Loader)
    assert cfg["automation"] == "automations.yaml"
    assert cfg["homeassistant"]["name"] == NAME
    assert set(cfg["input_boolean"]) == {"flurlicht","bewegung"}
    assert cfg["input_number"]["helligkeit"]["step"] == 1
    assert "default_config" not in cfg
    dashboard = yaml.safe_load((HA/"dashboard.yaml").read_text())
    assert dashboard["views"][0]["path"] == "versuch"
    for eid in (*AUTOS.values(), BEWEGUNG, LICHT, LUX):
        assert eid in str(dashboard)

def test_container():
    service = yaml.safe_load((ROOT/"compose.yaml").read_text())["services"]["flurlicht"]
    assert service["image"] == labor.IMAGE and service["image"].endswith(":"+VERSION)
    assert service["ports"] == ["127.0.0.1:18123:8123"]
    assert service.get("network_mode") != "host" and not service.get("privileged")
    assert len(service["volumes"])==1 and service["volumes"][0]["source"]=="./.labor/config"

def test_plan():
    assert len(PLAN) == len({f.id for f in PLAN}) == 38
    assert len(VERGLEICH)==12
    assert [(f.test,f.lux) for f in BASIS] == [(f.test,f.lux) for f in REGRESSION]
    assert all(f.modus=="restart" for f in REGRESSION)
    assert all(f.modus=="single" for f in BASIS)

def test_fremdes_ziel():
    ha = Labor("kein-echtes-token")
    ha.request = lambda route: {"location_name":"Anderer Name"}
    with pytest.raises(LaborFehler):
        ha.verify()
    with pytest.raises(LaborFehler):
        ha.service(LICHT,"turn_on")
    assert not ha.commands

def stamp(t):
    return (datetime(2026,1,1,tzinfo=timezone.utc) + timedelta(seconds=t)).isoformat()

def event(eid,t,state):
    return {"ziel":eid,"zeit":stamp(t),"von":"on" if state=="off" else "off","nach":state}

def daten(f,kanten):
    es = [event(BEWEGUNG,t,z) for t,z in [(0,"on"),(0.6,"off"),(5,"on"),(5.6,"off")]]
    es += [event(LICHT,t,z) for z,t in kanten]
    return {"start":stamp(0),"ende":stamp(22),"ereignisse":sorted(es,key=lambda e:e["zeit"]),
            "ende_zustand":{LICHT:"off",BEWEGUNG:"off",LUX:"10",
                            **{a:"on" if m==f.modus else "off" for m,a in AUTOS.items()}},
            "aktiv_am_ende":0}

@pytest.mark.parametrize("f",VERGLEICH[:4],ids=lambda f:f.modus)
def test_zeitfolge(f):
    seq = [("on",0.001),("off",15.04 if f.modus=="restart" else 10.02)]
    if f.modus=="queued":
        seq += [("on",10.021),("off",20.05)]
    d = daten(f,seq)
    result = bewerte(f,d)
    assert result["status"]=="OK"
    assert result["frist_erfuellt"] == (f.modus=="restart")
    assert bewerte(f,daten(f,[]))["status"]=="ABWEICHUNG"
    d["ereignisse"].pop(0)
    assert bewerte(f,d)["status"]=="ABWEICHUNG"

def test_regression_erkennt_alten_fehler():
    f=REGRESSION[-1]
    result = bewerte(f,daten(f,[("on",0.01),("off",10.1)]))
    assert result["status"]=="ABWEICHUNG" and result["frist_erfuellt"] is False

def test_negativ_keine_kurze_fehlschaltung():
    f=BASIS[3]
    d=daten(f,[])
    d["ende_zustand"].update({BEWEGUNG:"on",LUX:"80"})
    d["ereignisse"]=d["ereignisse"][:1]
    assert bewerte(f,d)["status"]=="OK"
    d["ereignisse"] += [event(LICHT,0.2,"on"),event(LICHT,0.21,"off")]
    assert bewerte(f,d)["status"]=="ABWEICHUNG"

def test_teilarchiv_und_ausschluss(tmp_path):
    out=tmp_path/"probe"
    (out/"faelle").mkdir(parents=True)
    (out/".env").write_text("fiktives-geheimnis")
    (out/"faelle"/"fremd.json").write_text("fiktives-geheimnis")
    (out/"faelle"/(BASIS[0].id+".json")).write_text("{")
    z,stand=auswerten(out,dict(beginn=stamp(0),pytest_exit=3),ROOT)
    assert len(stand["fehlend"])==38 and stand["ok"]==0
    with zipfile.ZipFile(z) as archiv:
        assert archiv.testzip() is None
        assert all(b"fiktives-geheimnis" not in archiv.read(k) for k in archiv.namelist())
        assert not any(n.endswith(".env") or "fremd" in n for n in archiv.namelist())
        ET.fromstring(archiv.read("Zeitachsen.svg"))
        for line in archiv.read("BELEGE.sha256").decode().splitlines():
            digest,name=line.split("  ",1)
            assert hashlib.sha256(archiv.read(name)).hexdigest()==digest

def test_fehlender_trace():
    d={"test":"M4","traces":{"status":"unavailable","runs":[]}}
    assert tracecheck(d)=="offen"
    d["traces"]["status"]="ok"
    assert tracecheck(d)=="prüfen"
    d["traces"]["runs"]=[{"script_execution":"failed_conditions"}]
    assert tracecheck(d)=="plausibel"

@pytest.mark.parametrize("code", [200,302])
def test_bereitschaft_beim_start(monkeypatch,code):
    class Response:
        status=code
        def getheader(self,h):
            return "/onboarding.html"
    class Connection:
        def __init__(self,host,port,timeout):
            assert host=="127.0.0.1" and port==18123
        def request(self,methode,pfad):
            assert (methode,pfad)==("GET","/")
        def getresponse(self):
            return Response()
        def close(self):
            pass
    for func in ("engine","kopie","run","identitaet"):
        monkeypatch.setattr(labor, func, lambda *args,**kwargs:None)
    monkeypatch.setattr(labor,"HTTPConnection",Connection)
    monkeypatch.setattr(labor.time,"sleep",lambda n:pytest.fail("Start nicht erkannt"))
    labor.starten()

def test_lokalitaet_des_containers(monkeypatch, tmp_path):
    monkeypatch.setattr(labor, "CONFIG", tmp_path)
    cfg = {"Image":labor.IMAGE,"Labels":{"com.docker.compose.project":labor.PROJECT,"com.docker.compose.service":"flurlicht"}}
    bind = {"HostIp":"127.0.0.1","HostPort":"18123"}
    info = {"Image":"id","Config":cfg, "Mounts":[{"Destination":"/config","Source":"/vm/uebersetzter-pfad","Type":"bind","RW":True}],
            "NetworkSettings":{"Ports":{"8123/tcp":[bind]}}}
    def docker(*a):
        if a[1]=="exec":
            return (tmp_path / Path(a[-1]).name).read_text()
        return json.dumps([info]) if a[1]=="inspect" else "container"
    monkeypatch.setattr(labor,"output",docker)
    assert labor.identitaet()=="id"
    assert not list(tmp_path.iterdir())
    bind["HostIp"]="0.0.0.0"
    with pytest.raises(SystemExit):
        labor.identitaet()

def test_originaere_kopie(tmp_path,monkeypatch):
    monkeypatch.setattr(labor,"CONFIG",tmp_path/"testconfig")
    labor.kopie(neu=True)
    labor.kopie()
    pfad=labor.CONFIG/"automations.yaml"
    pfad.write_text("Verändert")
    with pytest.raises(SystemExit):
        labor.kopie(neu=True)
    assert pfad.read_text()=="Verändert"

def test_fremder_mount_und_aufraeumen(monkeypatch,tmp_path):
    monkeypatch.setattr(labor, "CONFIG", tmp_path)
    monkeypatch.setattr(labor, "output", lambda *a:"andere Datei")
    with pytest.raises(SystemExit,match="Falsches /config"):
        labor.gleicher_mount("probe")
    assert not list(tmp_path.iterdir())

def test_leseprobe_in_container_python(monkeypatch,tmp_path):
    import subprocess
    import sys
    monkeypatch.setattr(labor, "CONFIG", tmp_path)
    def ausgabe(*a):
        assert a[:5] == ("docker","exec","probe","python3","-c")
        assert Path(a[-1]).parent==Path("/config")
        return subprocess.check_output([sys.executable,"-c",a[-2],str(tmp_path/Path(a[-1]).name)],text=True).strip()
    monkeypatch.setattr(labor, "output", ausgabe)
    labor.gleicher_mount("probe")
    assert not list(tmp_path.iterdir())

def test_windows_mount_abweisen(monkeypatch):
    import sys
    monkeypatch.setattr(labor, "ROOT", Path("/mnt/c/Users/test/LM-Flurlicht-WSL2"))
    monkeypatch.setattr(sys,"argv",["labor.py","test"])
    with pytest.raises(SystemExit,match="Linux-Heimatverzeichnis"):
        labor.main()

def test_windows_container_abweisen(monkeypatch):
    monkeypatch.setattr(labor.shutil, "which", lambda n:"/usr/bin/docker")
    monkeypatch.delenv("DOCKER_HOST",raising=False)
    monkeypatch.setattr(labor, "output", lambda *a:{"info":"windows","version":"28.5.0","context":"unix:///var/run/docker.sock"}[a[1]])
    with pytest.raises(SystemExit,match="Linux-Container"):
        labor.engine()
