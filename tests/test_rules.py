import pytest
from core.rules import equivalent, classify, validate_rules, measurement
from core.errors import ServiceError

@pytest.mark.parametrize("a,b,dimension", [
    ("1 litro", "1000 cc", "volume"), ("0,9 l", "900 ml", "volume"),
    ('1/2"', "12.7 mm", "length"), ('1 1/2"', "38.1 mm", "length"),
    ("1 kg", "1000 g", "weight"), ("1 kw", "1000 w", "power"),
    ("1 cm", "10 mm", "length"), ("220 V", "220 v", "voltage"),
])
def test_exact_equivalences(a, b, dimension):
    assert equivalent(a, b, {"type": "measure", "dimension": dimension})

@pytest.mark.parametrize("a,b", [("900 cc", "1 litro"), ('1/2"', '3/4"'), ("1 g", "1 ml"), ("220 v", "110 v")])
def test_different_measurements(a, b):
    assert not equivalent(a, b, {"type": "measure"})

def test_aliases():
    assert equivalent("plateado", "plata", {"type": "text", "equivalences": {"plateado": "plata"}})

def test_wrong_brand_and_generic():
    q = {"name": "llave", "brand": "Marca Ejemplo"}
    assert classify(q, {"title": "llave", "brand": "Otra marca"}, {})["classification"] == "excluded"
    assert classify(q, {"title": "llave genérica"}, {})["classification"] == "review"
    assert classify({"name": "llave", "brand": "genérico"}, {"title": "llave"}, {})["classification"] == "review"

def test_volume_conflict_excluded():
    q = {"name": "champú", "attributes": {"volume": "1 litro"}}
    rules = {"attributes": {"volume": {"type": "measure", "dimension": "volume"}}}
    assert classify(q, {"title": "Champú 900 cc"}, rules)["classification"] == "excluded"
    assert classify(q, {"title": "Champú 1000 ml"}, rules)["classification"] == "preferred"
    assert classify(q, {"title": "Champú"}, rules)["classification"] == "review"

def test_required_attribute():
    with pytest.raises(ServiceError):
        classify({"name": "x"}, {"title": "x"}, {"attributes": {"tone": {"required": True}}})

def test_manufacturer_code_requires_evidence():
    query = {"name": "tornillo", "manufacturer_code": "DEMO-001"}
    assert classify(query, {"title": "Tornillo"}, {})["classification"] == "review"
    assert classify(query, {"title": "Tornillo", "manufacturer_code": "DEMO-002"}, {})["classification"] == "excluded"
    assert classify(query, {"title": "Tornillo DEMO-001"}, {})["classification"] == "preferred"

@pytest.mark.parametrize("rules", [{"threshold": 4}, {"attributes": []}, {"attributes": {"x": {"type": "exec"}}},
    {"attributes": {"x": {"weight": -1}}}, {"attributes": {"x": {"equivalences": []}}}, {"code": "x"}])
def test_invalid_rule_structures(rules):
    with pytest.raises(ServiceError):
        validate_rules(rules)
