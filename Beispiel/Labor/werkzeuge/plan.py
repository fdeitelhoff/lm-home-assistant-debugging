"""Der Plan ist zugleich die Liste der erwarteten Einzelbelege."""
from dataclasses import dataclass

MODI = ("single", "restart", "queued", "parallel")
BEWEGUNG = "input_boolean.bewegung"
LICHT = "input_boolean.flurlicht"
LUX = "input_number.helligkeit"
AUTOS = {m: f"automation.lm_flurlicht_{m}" for m in MODI}
HELFER = (BEWEGUNG, LICHT, LUX)
NAME = "LM Flurlicht Testlabor"
VERSION = "2026.12.3"
GRENZEN = (0, 10, 29, 30, 31, 80)
WIEDERHOLUNGEN = 3

@dataclass(frozen=True)
class Fall:
    serie: str
    modus: str
    test: str
    lux: int

    @property
    def id(self):
        return f"{self.serie}-{self.modus}-{self.test}"

    @property
    def doppelt(self):
        return self.test.startswith("W")

    @property
    def soll(self):
        if self.doppelt:
            return {"single": "aus nach 10 s", "restart": "aus nach 15 s",
                    "queued": "aus 10 s, an 10 s, aus 20 s",
                    "parallel": "erste Aus-Flanke nach 10 s"}[self.modus]
        if self.test == "Z":
            return "hell und nach Luxwechsel aus, erst mit neuer Bewegung 10 s an"
        if self.test == "N":
            return "nur Luxwechsel, Licht bleibt aus"
        if self.test in ("M1", "M2") or self.lux < 30:
            return "10 s an, dann aus"
        return "bleibt aus"

def block(serie, modus):
    return [Fall(serie, modus, t, 80) for t in ("M1", "M2", "M3", "M4")] + [
        Fall(serie, modus, f"G{n:02}", n) for n in GRENZEN
    ] + [Fall(serie, modus, "N", 80), Fall(serie, modus, "Z", 80),
         Fall(serie, modus, "W0", 10)]

BASIS = block("A", "single")
VERGLEICH = [Fall("B", m, f"W{i}", 10)
             for i in range(1, WIEDERHOLUNGEN + 1) for m in MODI]
REGRESSION = block("C", "restart")
PLAN = BASIS + VERGLEICH + REGRESSION
BILDER = [Fall("F", "single", "N", 80), Fall("F", "single", "M4", 80),
          Fall("F", "single", "G29", 29)]
