"""Integrationstests ausschließlich über labor.py starten."""
from pathlib import Path
import os
import json
import pytest
from werkzeuge.ha import Labor
from werkzeuge.versuch import messen

@pytest.fixture(scope="session")
def labor():
    if "LM_LAUF" not in os.environ:
        pytest.exit("Bitte mit python3 labor.py test starten.", returncode=4)
    path = Path(".labor/token")
    ha = Labor(path.read_text(encoding="utf-8").strip())
    ha.verify()
    try:
        yield ha
    finally:
        ha.close()
        ha.stop()

@pytest.fixture
def pruefen(labor):
    def ausfuehren(fall):
        d = messen(labor, fall)
        ziel = Path("ergebnisse") / os.environ["LM_LAUF"] / "faelle" / (fall.id+".json")
        with ziel.open("x", encoding="utf-8") as fp:
            json.dump(d, fp, indent=2, ensure_ascii=False)
        if d["status"] == "TECHNISCH":
            pytest.exit(f"{fall.id} unterbrochen: " + ", ".join(d["fehler"]), returncode=3)
        assert d["status"] == "OK", d["fehler"]
    return ausfuehren
