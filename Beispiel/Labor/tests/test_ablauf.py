"""A und C verwenden dieselben Fälle, B variiert nur den Modus."""
import pytest
from werkzeuge.plan import BASIS, VERGLEICH, REGRESSION

@pytest.mark.parametrize("fall", BASIS, ids=lambda f:f.id)
def test_ausgangsfassung(pruefen, fall):
    pruefen(fall)

@pytest.mark.parametrize("fall", VERGLEICH, ids=lambda f:f.id)
def test_ausfuehrungsmodi(pruefen, fall):
    pruefen(fall)

@pytest.mark.parametrize("fall", REGRESSION, ids=lambda f:f.id)
def test_regression(pruefen, fall):
    pruefen(fall)
