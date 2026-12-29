"""Erzeugt einen prüfbaren Bericht nur aus den Daten einer einzelnen Serie."""
import csv
import hashlib
import io
import json
import statistics
import zipfile
from pathlib import Path
from .plan import MODI, PLAN, VERGLEICH, VERSION
from .versuch import diff

def jsontext(obj):
    return json.dumps(obj, indent=2, ensure_ascii=False) + "\n"

def dez(x):
    return f"{x:.3f}".replace(".", ",")

def csvtext(rows):
    out = io.StringIO(newline="")
    writer = csv.writer(out, delimiter=";")
    writer.writerows(rows)
    return out.getvalue()

def tracecheck(d):
    t = d["traces"]
    if t["status"] != "ok":
        return "offen"
    codes = [x["script_execution"] for x in t["runs"]]
    test = d["test"]
    if test == "N":
        return "kein Lauf" if not codes else "prüfen"
    if test in ("M4", "M3") or (test.startswith("G") and d["lux"] >= 30):
        passend = codes == ["failed_conditions"]
    elif test == "Z":
        passend = codes == ["failed_conditions","finished"]
    elif test.startswith("W"):
        passend = codes == {"single":["finished","failed_single"],
                            "restart":["cancelled","finished"],
                            "queued":["finished","finished"],
                            "parallel":["finished","finished"]}[d["modus"]]
    else:
        passend = codes == ["finished"]
    return "plausibel" if passend else "prüfen"

def diagramm(daten):
    # Keine Interpolation fehlender Werte. Jeder Durchlauf hat eine eigene Zeile.
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="1180" height="832" viewBox="0 0 1180 832">',
             '<rect width="1180" height="832" fill="white"/>',
             '<g font-family="DejaVu Sans, sans-serif" fill="#162f45">',
             '<text x="38" y="52" font-size="29" font-weight="bold">Wie lange leuchtet das Flurlicht?</text>',
             '<text x="38" y="86" font-size="18">Zwei Bewegungsimpulse bei 10 lx · Sekunden seit dem ersten Impuls · Messreihe B</text>']
    x = lambda t: 225 + t * 43
    for s in (0,5,10,15,20):
        parts += [f'<path d="M{x(s)} 140V745" stroke="#cfdae2"/>',
                  f'<text x="{x(s)}" y="128" font-size="17" text-anchor="middle">{s} s</text>']
    for i, mode in enumerate(MODI):
        group = [f for f in VERGLEICH if f.modus == mode]
        for j, f in enumerate(group):
            y = 175 + i*151 + j*41
            parts += [f'<text x="38" y="{y+6}" font-size="18">{mode} · {j+1}</text>']
            d = daten.get(f.id)
            if not d or d["status"] == "TECHNISCH":
                parts += [f'<text x="245" y="{y+6}" font-size="16">keine vollständige Messung</text>']
                continue
            m = d["messung"]
            color = "#006c77" if d["status"] == "OK" else "#ac402f"
            if d["status"] != "OK":
                parts += [f'<text x="175" y="{y+6}" font-size="20" fill="#ac402f">!</text>']
            for t in (0, m.get("impulsabstand_s")):
                if t is not None:
                    parts += [f'<path d="M{x(t)-5} {y-17}h10l-5 7z" fill="#254677"/>']
            an = None
            for z,t in m["licht_s"]:
                if z == "on":
                    an = t
                elif z == "off" and an is not None:
                    parts += [f'<rect x="{x(an):.3f}" y="{y-7}" width="{max(0,(t-an)*43):.3f}" height="14" fill="{color}"/>',
                              f'<path d="M{x(t)} {y-10}v20" stroke="#c35016" stroke-width="3"/>']
                    an = None
    parts += ['<text x="38" y="774" font-size="17">Dreieck = Bewegung  ·  Balken = Licht an  ·  Strich = Ausschalten  ·  ! = Abweichung</text>',
              '<text x="38" y="806" font-size="16">Sehr kurze Unterbrechungen bleiben im Diagramm ggf. unsichtbar. Maßgeblich sind die Ereignisse in der CSV-Datei.</text>',
              '</g></svg>']
    return "\n".join(parts)

def auswerten(ordner, meta, root):
    daten = {}
    files = {}
    for f in PLAN:
        pfad = ordner / "faelle" / (f.id + ".json")
        if pfad.is_file() and not pfad.is_symlink():
            try:
                d = json.loads(pfad.read_text(encoding="utf-8"))
            except (ValueError, OSError):
                continue
            if d.get("id") != f.id:
                continue
            daten[f.id] = d
            files["faelle/"+pfad.name] = jsontext(d)
    ok = sum(d["status"] == "OK" for d in daten.values())
    fehl = [f.id for f in PLAN if f.id not in daten]
    tech = [k for k,d in daten.items() if d["status"]=="TECHNISCH"]
    offen = [k for k,d in daten.items() if tracecheck(d) in ("offen","prüfen")]
    gut = ok == len(PLAN) and meta["pytest_exit"] == 0
    stand = "vollständig" if gut else "Abweichung oder unvollständig"
    bericht = ["# Flurlicht im Test", "",
        f'Lauf **{ordner.name}** · Home Assistant {VERSION} · {meta["beginn"]} (UTC)',
        "",f"**Schaltverhalten** · {ok} von {len(PLAN)} Fällen wie erwartet, pytest-Exitcode {meta['pytest_exit']}. Status {stand}.",
        "", f"**Trace-Abgleich** · {len(offen)} von {len(daten)} erfassten Fällen offen oder zu prüfen.",
        "", "OK beschreibt die vorab festgelegte Erwartung an den Modus. Die Spalte „Frist“ prüft bei Doppelimpulsen separat, ob das Licht durchgehend bis zehn Sekunden nach dem zweiten Impuls leuchtet.",
        "", "## Beobachtung", "",
        "| Fall | Vorgabe | Lichtwechsel in s | Test | Frist | Trace |",
        "|---|---|---|---|---|---|"]
    rows = [["Fall","Modus","Lux","Status","Frist_erfuellt","Trace_Befund","Trace_Status","Hypothese","Lichtwechsel_s"]]
    events = [["Fall","UTC","Sekunden_ab_Bezug","Entitaet","Vorher","Nachher"]]
    for f in PLAN:
        d = daten.get(f.id)
        if not d:
            bericht.append(f"| {f.id} | {f.soll} | – | fehlt | – | – |")
            rows.append([f.id,f.modus,f.lux,"fehlt","","","",f.soll,""])
            continue
        k = d["messung"].get("licht_s",[])
        kanten = ", ".join(z+" "+dez(t) for z,t in k) or ("unbekannt" if f.id in tech else "keine")
        frist = {True:"ja",False:"nein",None:"–"}[d["frist_erfuellt"]]
        codes = ", ".join(r["script_execution"] or "?" for r in d["traces"]["runs"])
        trace = tracecheck(d)
        if codes:
            trace = codes + (" (prüfen)" if trace in ("offen","prüfen") else "")
        bericht.append(f"| {f.id} | {f.soll} | {kanten} | {d['status']} | {frist} | {trace} |")
        rows.append([f.id,f.modus,f.lux,d["status"],frist,tracecheck(d),codes,f.soll,kanten])
        for e in d["ereignisse"]:
            delta = diff(e["zeit"], d["messung"].get("bezug", d["start"]))
            events.append([f.id,e["zeit"],str(delta).replace(".",","),e["ziel"],e["von"],e["nach"]])
    bericht += ["", "Die Zeitangaben beziehen sich auf den ersten Bewegungsimpuls. In Z ist der zweite Impuls der Bezugspunkt, bei manuellen Aufrufen und N der Fallbeginn. Negative Zeiten in Z gehören zum ersten Teilversuch.",
        "", "## Reihenvergleich", "", "Nur Reihe B. Zeit bis zum ersten Ausschalten ab dem ersten Bewegungsimpuls. Abweichungen bleiben in den Einzelwerten sichtbar.",
        "", "| Modus | auswertbar | Minimum (s) | Median (s) | Maximum (s) |", "|---|---:|---:|---:|---:|"]
    for mode in MODI:
        werte = []
        for f in VERGLEICH:
            d = daten.get(f.id)
            if f.modus == mode and d and d["status"] != "TECHNISCH":
                kanten = [t for z,t in d["messung"]["licht_s"] if z=="off"]
                if kanten:
                    werte.append(kanten[0])
        vals = [dez(fn(werte)) for fn in (min,statistics.median,max)] if werte else ["–"]*3
        bericht.append(f"| {mode} | {len(werte)} | " + " | ".join(vals) + " |")
    bericht += ["", "![Zeitverlauf der zwölf Doppelimpulse](Zeitachsen.svg)",
        "", "### Kurze Unterbrechungen bei queued", "",
        "Zeitabstand zwischen dem ersten Ausschalten und dem erneuten Einschalten laut Home Assistant. Die Zeitstempel erfassen die beiden logischen Zustandsänderungen. Daraus lässt sich keine physisch sichtbare Unterbrechung ableiten.",
        "", "| Fall | Unterbrechung (ms) | Letztes Ausschalten (s) |", "|---|---:|---:|"]
    for f in VERGLEICH:
        if f.modus != "queued":
            continue
        d = daten.get(f.id, {})
        k = d.get("messung", {}).get("licht_s", [])
        if [z for z,_ in k] == ["on","off","on","off"]:
            bericht.append(f"| {f.id} | {dez(1000*(k[2][1]-k[1][1]))} | {dez(k[3][1])} |")
        else:
            bericht.append(f"| {f.id} | nicht bestimmbar | – |")
    bericht += ["", "## Einordnung", ""]
    a, c = daten.get("A-single-W0"), daten.get("C-restart-W0")
    if a and c and a["status"] == c["status"] == "OK" and a["frist_erfuellt"] is False and c["frist_erfuellt"] is True:
        bericht.append("Im direkten Vergleich A-W0 und C-W0 erfüllt restart die Vorgabe zur verlängerten Leuchtdauer. Bei single endet das Licht nach der Frist des ersten Impulses. Die Wiederholungen in B sind separat zu prüfen.")
    else:
        bericht.append("Der direkte Vorher-Nachher-Vergleich erlaubt keine automatische Bestätigung der Korrektur. Bitte die Einzelbelege prüfen.")
    bericht += ["", "## Grenzen und offene Punkte", "",
        "Kein physisches Gerät und keine Funkstrecke. Die Helligkeit bleibt unabhängig vom Lampenzustand. Die API-Läufe belegen keine Bedienung der Oberfläche. Den manuellen Klick und die Screenshots nach Anleitung ergänzen.",
        "", "Eine fehlende Lichtflanke gilt nur im beobachteten Zeitfenster. Ohne passenden Trace bleibt die Ursache offen. not_triggered kennzeichnet eine Prüfung ohne Auslösung.",
        "", "Fehlende Fälle: " + (", ".join(fehl) or "keine") + ".",
        "", "Trace-Prüfung offen: " + (", ".join(offen) or "keine") + "."]
    for d in daten.values():
        if d["fehler"]:
            bericht += ["", "- " + d["id"] + " · " + ", ".join(d["fehler"])]
    if not gut:
        bericht += ["", "**Kein abgeschlossener Erfolgslauf.** Auch Start- und Aufräumfehler können einen von null verschiedenen Exitcode verursachen."]
    result = dict(meta, vorgesehen=len(PLAN), vorhanden=len(daten), ok=ok, fehlend=fehl,
                  technisch=tech, trace_offen=offen, schaltverhalten=stand)
    files.update({"BERICHT.md":"\n".join(bericht)+"\n", "Stand.json":jsontext(result),
                  "Faelle.csv":csvtext(rows), "Ereignisse.csv":csvtext(events), "Zeitachsen.svg":diagramm(daten)})
    for name in ("configuration.yaml","automations.yaml","dashboard.yaml",*[f"varianten/{m}.yaml" for m in MODI]):
        files["konfiguration/"+name] = (root/"homeassistant"/name).read_text(encoding="utf-8")
    for name in ("VERSUCHSPLAN.md","PAKET.sha256","compose.yaml","requirements.txt"):
        files[name] = (root/name).read_text(encoding="utf-8")
    # Nur die oben aufgezählten Dateien. Kein rekursives Einpacken, keine Logdateien.
    files["BELEGE.sha256"] = "".join(hashlib.sha256(v.encode()).hexdigest()+"  "+k+"\n" for k,v in sorted(files.items()))
    ziel = ordner.parent / ("Rueckgabe-LM-Flurlicht-" + ordner.name + ".zip")
    with zipfile.ZipFile(ziel, "x", compression=zipfile.ZIP_DEFLATED) as z:
        for name, inhalt in files.items():
            z.writestr(name, inhalt)
            if "/" not in name:
                (ordner/name).write_bytes(inhalt.encode())
    with zipfile.ZipFile(ziel) as z:
        if z.testzip() is not None:
            raise OSError("Lesefehler im Rückgabearchiv")
    return ziel, result
