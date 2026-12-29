import json
from pathlib import Path

def test_frist():
    datei = Path("faelle/C-restart-W0.json")
    m = json.loads(datei.read_bytes())["messung"]
    (an, t0), (aus, t1) = m["licht_s"]
    assert (an, aus) == ("on", "off")
    assert 0 <= t0 <= 1
    abstand = m["impulsabstand_s"]
    assert abs(abstand - 5) <= 0.5
    assert abs(t1 - abstand - 10) <= 1
