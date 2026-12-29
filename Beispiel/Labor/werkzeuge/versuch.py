"""Eingaben, Rohbeobachtungen und Bewertung bleiben getrennt."""
import time
from datetime import datetime
from .plan import BEWEGUNG, LICHT, LUX, AUTOS
from .ha import utc, LaborFehler, pruefe
from .traces import capture

TOLERANZ = 1.0

def diff(a, b):
    return round((datetime.fromisoformat(a) - datetime.fromisoformat(b)).total_seconds(), 6)

def warten(bis):
    time.sleep(max(0, bis - time.monotonic()))

def ausloesen(ha, f):
    start = time.monotonic()
    def impuls():
        ha.service(BEWEGUNG, "turn_on")

    if f.test in ("M1", "M2", "M3"):
        opt = {} if f.test == "M1" else {"skip_condition": f.test == "M2"}
        ha.service(AUTOS[f.modus], "trigger", **opt)
        ende = 11.5 if f.test != "M3" else 2
    elif f.test == "N":
        ha.service(LUX, "set_value", value=10)
        ende = 2
    elif f.test == "Z":
        impuls()
        warten(start + 1)
        ha.service(LUX, "set_value", value=10)
        warten(start + 3)
        ha.service(BEWEGUNG, "turn_off")
        warten(start + 3.5)
        impuls()
        ende = 15
    elif f.doppelt:
        impuls()
        warten(start + 0.6)
        ha.service(BEWEGUNG, "turn_off")
        warten(start + 5)
        impuls()
        warten(start + 5.6)
        ha.service(BEWEGUNG, "turn_off")
        ende = 21.5 if f.modus == "queued" else 16.5
    else:
        impuls()
        ende = 11.5 if f.lux < 30 else 2
    warten(start + ende)

def bewerte(f, d):
    es = d["ereignisse"]
    def filtere(eid):
        return [e for e in es if e["ziel"] == eid]
    bewegung, licht, hell = map(filtere, (BEWEGUNG, LICHT, LUX))
    fehler = []
    def check(ok, grund):
        if not ok:
            fehler.append(grund)

    manuell = f.test in ("M1", "M2", "M3")
    schema = [] if manuell or f.test == "N" else ["on"]
    if f.test == "Z":
        schema = ["on","off","on"]
    if f.doppelt:
        schema = ["on","off","on","off"]
    check([e["nach"] for e in bewegung] == schema, "Bewegungsfolge weicht ab")
    if f.test in ("N","Z"):
        check(len(hell) == 1 and float(hell[0]["von"]) == 80 and float(hell[0]["nach"]) == 10,
              "Luxwechsel fehlt oder weicht ab")
    else:
        check(not hell, "unerwarteter Luxwechsel")
    impulse = [e["zeit"] for e in bewegung if e["von"] == "off" and e["nach"] == "on"]
    check(len(impulse) == schema.count("on"), "Anzahl gültiger Impulse weicht ab")
    if f.test == "Z" and len(bewegung) == 3 and hell:
        check(diff(hell[0]["zeit"], bewegung[0]["zeit"]) > 0 and
              diff(bewegung[1]["zeit"], hell[0]["zeit"]) >= 1.5,
              "kein ausreichend langes Fenster bei anliegender Bewegung")
    null = impulse[0] if impulse else d["start"]
    if f.test == "Z" and impulse:
        null = impulse[-1]
    kanten = [(e["nach"], diff(e["zeit"], null)) for e in licht]
    gemessen = {"bezug":null, "licht_s": kanten}
    check(d["ende_zustand"][LICHT] == "off", "Licht am Ende nicht aus")
    check(d["aktiv_am_ende"] == 0, "Aktionen noch aktiv")
    check(d["ende_zustand"][BEWEGUNG] == (schema[-1] if schema else "off"),
          "Bewegungszustand am Ende falsch")
    check(float(d["ende_zustand"][LUX]) == (10 if f.test in ("N","Z") else f.lux),
          "Helligkeit am Ende falsch")
    check(all(d["ende_zustand"][eid] == ("on" if m == f.modus else "off")
              for m, eid in AUTOS.items()), "Modus während der Messung verändert")
    erwartung = [("on", 0), ("off", 10)]
    if f.test in ("N","M3","M4") or (f.test.startswith("G") and f.lux >= 30):
        erwartung = []
    if f.doppelt:
        if len(impulse) == 2:
            abstand = diff(impulse[1], impulse[0])
            gemessen["impulsabstand_s"] = abstand
            check(abs(abstand - 5) <= 0.5, "Impulsabstand außerhalb 5 ± 0,5 s")
        else:
            abstand = 5
        if f.modus == "restart":
            erwartung[-1] = ("off", abstand + 10)
        if f.modus == "queued":
            erwartung += [("on",10), ("off",20)]
    check([k[0] for k in kanten] == [k[0] for k in erwartung], "Lichtfolge weicht ab")
    for (zustand, t), (ziel, sek) in zip(kanten, erwartung):
        check(abs(t - sek) <= TOLERANZ and t >= 0,
              f"{zustand} bei {t:.3f} s statt {sek:.3f} ± {TOLERANZ} s")
    if not erwartung:
        check(diff(d["ende"], d["start"]) >= 1.8, "Negativfenster zu kurz")
    anforderung = None
    if f.doppelt and len(impulse) == 2:
        anforderung = (len(kanten) == 2 and kanten[0][0] == "on" and
                       0 <= kanten[0][1] <= TOLERANZ and kanten[1][0] == "off" and
                       abs(kanten[1][1] - abstand - 10) <= TOLERANZ)
        if not anforderung and f.modus == "restart":
            check(False, "Ausschaltfrist nicht ab letztem gültigen Impuls")
    return dict(messung=gemessen, frist_erfuellt=anforderung, fehler=fehler,
                status="ABWEICHUNG" if fehler else "OK")

def messen(ha, f):
    d = dict(id=f.id, serie=f.serie, modus=f.modus, test=f.test, lux=f.lux,
             hypothese=f.soll, status="TECHNISCH", fehler=[], start=utc(),
             frist_erfuellt=None, messung={}, traces={"status":"unavailable","runs":[],"not_triggered":[]})
    ha.events = []
    ha.commands = []
    try:
        d["anfang"] = ha.prepare(f)
        ha.listen()
        d["start"] = utc()
        ausloesen(ha, f)
        d["ende_zustand"] = ha.snapshot()
        d["aktiv_am_ende"] = ha.status(AUTOS[f.modus])["attributes"].get("current", 0)
        ha.call({"type":"ping"})
        d["ende"] = utc()
        d["ereignisse"] = list(ha.events)
        d["traces"] = capture(ha.call, f.modus, d["start"])
        d.update(bewerte(f, d))
    except Exception as exc:
        # Keine HTTP-Antworten, Tokens oder fremden Fehlertexte zurückgeben.
        d["fehler"].append(str(exc) if isinstance(exc, LaborFehler) else type(exc).__name__)
    finally:
        d["befehle"] = list(ha.commands)
        d.setdefault("ereignisse", list(ha.events))
        d.setdefault("ende", utc())
        ha.close()
    return d
