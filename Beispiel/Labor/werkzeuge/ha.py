"""Nur lokales Labor. Keine URL aus einer Umgebungsvariable, keine HTTP-Umleitungen."""
import json
import time
from datetime import datetime, timezone
from http.client import HTTPConnection
from websockets.sync.client import connect
from .plan import AUTOS, HELFER, LICHT, BEWEGUNG, LUX, NAME, VERSION

HOST, PORT = "127.0.0.1", 18123

def utc():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")

class LaborFehler(RuntimeError):
    pass

def pruefe(ok, meldung):
    if not ok:
        raise LaborFehler(meldung)

class Labor:
    def __init__(self, token):
        self._token = token
        self.ws = None
        self.nr = 0
        self.events = []
        self.commands = []
        self.geprueft = False

    def request(self, route, daten=None):
        c = HTTPConnection(HOST, PORT, timeout=30)
        try:
            c.request("GET" if daten is None else "POST", "/api/" + route,
                      None if daten is None else json.dumps(daten),
                      {"Authorization": "Bearer " + self._token, "Content-Type": "application/json"})
            r = c.getresponse()
            pruefe(r.status == 200, f"HTTP {r.status} bei {route}")
            return json.loads(r.read())
        finally:
            c.close()

    def status(self, name):
        return self.request("states/" + name)

    def verify(self):
        cfg = self.request("config")
        pruefe(cfg.get("location_name") == NAME, "Falscher Instanzname. Abbruch vor dem ersten Schreibzugriff.")
        pruefe(cfg.get("version") == VERSION, "Home-Assistant-Version passt nicht zum Versuch.")
        pruefe(cfg.get("state") in (None, "RUNNING"), "Home Assistant ist noch nicht bereit.")
        entities = {e["entity_id"]:e for e in self.request("states")}
        for eid in (*HELFER, *AUTOS.values()):
            pruefe(eid in entities and entities[eid]["state"] not in ("unknown","unavailable"),
                   "Laborentität fehlt oder ist nicht verfügbar: " + eid)
        pruefe({k for k in entities if k.startswith("automation.")} == set(AUTOS.values()),
               "Unerwartete Automationen in der Instanz.")
        for mode, eid in AUTOS.items():
            a = entities[eid]["attributes"]
            pruefe(a.get("mode") == mode and a.get("id") == eid.split(".")[1],
                   "Modus oder ID passt nicht: " + eid)
        self.geprueft = True

    def service(self, entity, action, **opts):
        pruefe(self.geprueft and entity in (*HELFER,*AUTOS.values()), "Ziel nicht freigegeben.")
        route = entity.split(".")[0] + "/" + action
        self.commands.append(dict(zeit=utc(), ziel=entity, aktion=route, daten=opts))
        return self.request("services/" + route, {"entity_id":entity, **opts})

    def stop(self):
        for eid in AUTOS.values():
            self.service(eid, "turn_off", stop_actions=True)
        for eid in (BEWEGUNG, LICHT):
            self.service(eid, "turn_off")

    def snapshot(self):
        return {name:self.status(name)["state"] for name in (*HELFER,*AUTOS.values())}

    def prepare(self, fall):
        self.stop()
        self.service(LUX, "set_value", value=fall.lux)
        self.service(AUTOS[fall.modus], "turn_on")
        s = self.snapshot()
        pruefe(s[BEWEGUNG] == s[LICHT] == "off" and float(s[LUX]) == fall.lux,
               "Helfer nicht im Ausgangszustand.")
        for m, eid in AUTOS.items():
            pruefe(s[eid] == ("on" if m == fall.modus else "off") and
                   self.status(eid)["attributes"].get("current", 0) == 0,
                   "Automation nicht im Ausgangszustand: " + eid)
        self.commands.clear()
        return s

    def listen(self):
        self.ws = connect(f"ws://{HOST}:{PORT}/api/websocket", proxy=None, max_size=8*1024*1024,
                          open_timeout=10, close_timeout=3, max_queue=512)
        pruefe(self.recv()["type"] == "auth_required", "WebSocket ohne Authentisierung.")
        self.ws.send(json.dumps({"type":"auth", "access_token":self._token}))
        pruefe(self.recv()["type"] == "auth_ok", "WebSocket-Anmeldung abgelehnt.")
        self.call({"type":"subscribe_events","event_type":"state_changed"})

    def recv(self):
        return json.loads(self.ws.recv(timeout=10))

    def call(self, cmd):
        self.nr += 1
        self.ws.send(json.dumps({**cmd,"id":self.nr}))
        until = time.monotonic() + 15
        while time.monotonic() < until:
            item = self.recv()
            if item.get("type") == "event":
                event = item["event"]
                data = event.get("data", {})
                eid = data.get("entity_id")
                if eid in HELFER:
                    old = (data.get("old_state") or {}).get("state")
                    new = (data.get("new_state") or {}).get("state")
                    if old != new:
                        self.events.append(dict(zeit=event["time_fired"], ziel=eid, von=old, nach=new))
                continue
            if item.get("id") != self.nr:
                continue
            if item.get("type") == "pong":
                return None
            pruefe(item.get("success"), "WebSocket-Befehl fehlgeschlagen: " + cmd["type"])
            return item.get("result")
        raise LaborFehler("Zeitlimit für WebSocket überschritten.")

    def close(self):
        if self.ws:
            self.ws.close()
            self.ws = None
