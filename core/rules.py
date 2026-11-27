import re
import unicodedata
from fractions import Fraction
from decimal import Decimal, InvalidOperation
from .errors import ServiceError

def normalize(value):
    text = unicodedata.normalize("NFKD", str(value).casefold())
    return " ".join("".join(c for c in text if not unicodedata.combining(c)).split())

UNITS = {
    "ml": ("volume", "1"), "cc": ("volume", "1"), "l": ("volume", "1000"),
    "lt": ("volume", "1000"), "lts": ("volume", "1000"), "litro": ("volume", "1000"), "litros": ("volume", "1000"),
    "g": ("weight", "1"), "gr": ("weight", "1"), "kg": ("weight", "1000"),
    "mm": ("length", "1"), "cm": ("length", "10"), "m": ("length", "1000"),
    "in": ("length", "25.4"), '"': ("length", "25.4"), "pulgada": ("length", "25.4"), "pulgadas": ("length", "25.4"),
    "w": ("power", "1"), "kw": ("power", "1000"), "v": ("voltage", "1"),
}
MEASURE = re.compile(r'(?<![\w/])([0-9]+(?:[.,][0-9]+)?(?:\s+[0-9]+/[0-9]+)?|[0-9]+/[0-9]+)\s*(ml|cc|litros?|lts?|l|kg|gr|g|mm|cm|m|pulgadas?|in|"|kw|w|v)(?![a-z])')

def measurement(value, expected=None):
    text = normalize(value)
    # A fraction alternative must win over its numerator.
    text = re.sub(r'(\d+)\s*/\s*(\d+)', r'\1/\2', text)
    found = MEASURE.fullmatch(text)
    if not found:
        return None
    amount, unit = found.groups()
    try:
        number = sum((Fraction(x.replace(",", ".")) for x in amount.split()), Fraction())
        dimension, multiplier = UNITS[unit]
        if expected and dimension != expected:
            return None
        return dimension, Decimal(number.numerator) / Decimal(number.denominator) * Decimal(multiplier)
    except (ValueError, ZeroDivisionError, InvalidOperation):
        return None

def equivalent(a, b, spec):
    aliases = {normalize(k): normalize(v) for k, v in spec.get("equivalences", {}).items()}
    a, b = normalize(a), normalize(b)
    a, b = aliases.get(a, a), aliases.get(b, b)
    if spec.get("type") == "measure":
        ma, mb = measurement(a, spec.get("dimension")), measurement(b, spec.get("dimension"))
        return ma is not None and ma == mb
    return a == b

def validate_rules(rules):
    if not isinstance(rules, dict) or set(rules) - {"attributes", "exclusions", "threshold"}:
        raise ServiceError("invalid_rules", "Estructura de reglas inválida")
    attrs = rules.get("attributes", {})
    if not isinstance(attrs, dict) or len(attrs) > 40:
        raise ServiceError("invalid_rules", "Atributos inválidos")
    if not isinstance(rules.get("threshold", 0.8), (int, float)) or not 0 <= rules.get("threshold", 0.8) <= 1:
        raise ServiceError("invalid_rules", "Umbral inválido")
    if not isinstance(rules.get("exclusions", []), list) or any(not isinstance(x, str) or len(x) > 100 for x in rules.get("exclusions", [])):
        raise ServiceError("invalid_rules", "Exclusiones inválidas")
    for key, spec in attrs.items():
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,39}", key) or not isinstance(spec, dict):
            raise ServiceError("invalid_rules", "Atributo inválido")
        if set(spec) - {"type", "dimension", "required", "weight", "equivalences"}:
            raise ServiceError("invalid_rules", "Regla desconocida")
        if spec.get("type", "text") not in {"text", "measure"} or not isinstance(spec.get("required", False), bool):
            raise ServiceError("invalid_rules", "Tipo de regla inválido")
        if spec.get("dimension") not in {None, "volume", "weight", "length", "power", "voltage"}:
            raise ServiceError("invalid_rules", "Dimensión inválida")
        if not isinstance(spec.get("weight", 1), (int, float)) or not 0 < spec.get("weight", 1) <= 100:
            raise ServiceError("invalid_rules", "Ponderación inválida")
        aliases = spec.get("equivalences", {})
        if not isinstance(aliases, dict) or len(aliases) > 100 or any(not isinstance(v, str) for v in aliases.values()):
            raise ServiceError("invalid_rules", "Equivalencias inválidas")
    return rules

def volume_text(text):
    # Common compact packaging notation: x1L, x1000ml. Do not split model IDs.
    return re.sub(r"(?<!\w)x(?=\d+(?:[.,]\d+)?\s*(?:ml|cc|litros?|lts?|l)(?![a-z]))",
                  "x ", normalize(text))


def volume_values(text):
    return {value[1] for match in MEASURE.finditer(volume_text(text))
            if (value := measurement(match.group(0), "volume")) is not None}


def comparison_tokens(text):
    def canonical(match):
        value = measurement(match.group(0), "volume")
        if value is None:
            return match.group(0)
        # Decimal fixed-point form unifies e.g. 1 litro, 1 Lt and 1000 ml.
        return " volumen_" + format(value[1].normalize(), "f") + " "
    return set(re.findall(r"\w+", MEASURE.sub(canonical, volume_text(text))))


def classify(query, candidate, rules):
    title = normalize(candidate["title"])
    tokens = comparison_tokens(query["name"])
    matched = len(tokens & comparison_tokens(title)) / max(len(tokens), 1)
    reasons, conflict, missing = [], False, matched < 0.7
    if matched < 0.7:
        reasons.append("Nombre insuficiente")
    # Infer only an unambiguous requested volume from free text. A title
    # containing both the requested and a different volume is contradictory.
    requested_volumes = volume_values(query["name"])
    explicit = measurement(query.get("attributes", {}).get("volume", ""), "volume")
    if explicit is not None:
        requested_volumes = {explicit[1]}
    if len(requested_volumes) == 1:
        actual_volumes = volume_values(title)
        actual = measurement(candidate.get("attributes", {}).get("volume", ""), "volume")
        if actual is not None:
            actual_volumes.add(actual[1])
        if actual_volumes - requested_volumes:
            conflict = True
            reasons.append("Volumen contradictorio")
        elif not actual_volumes:
            missing = True
            reasons.append("Volumen sin evidencia")
    for word in rules.get("exclusions", []):
        if normalize(word) in title:
            conflict = True
            reasons.append("Exclusión: " + word)
    brand = query.get("brand", "")
    known_brand = candidate.get("brand", "")
    if brand:
        if known_brand and normalize(known_brand) != normalize(brand):
            conflict = True
            reasons.append("Marca contradictoria")
        elif not known_brand and not re.search(r"(?<!\w)" + re.escape(normalize(brand)) + r"(?!\w)", title):
            missing = True
            reasons.append("Marca sin evidencia")
    # Explicit generic identity may only match explicit generic evidence.
    if normalize(brand) in {"generico", "sin marca"} and normalize(known_brand) not in {"generico", "sin marca"}:
        missing = True
        reasons.append("Identidad genérica sin confirmar")
    for field in ["manufacturer_code", "barcode"]:
        expected = query.get(field)
        actual = candidate.get(field)
        if expected:
            if actual and normalize(actual) != normalize(expected):
                conflict = True
                reasons.append("Código contradictorio: " + field)
            elif not actual and not re.search(r"(?<!\w)" + re.escape(normalize(expected)) + r"(?!\w)", title):
                missing = True
                reasons.append("Código sin evidencia: " + field)
    total, earned = 1.0, matched
    for key, spec in rules.get("attributes", {}).items():
        expected = query.get("attributes", {}).get(key)
        if expected is None:
            if spec.get("required"):
                raise ServiceError("required_attribute", "Falta atributo obligatorio: " + key)
            continue
        weight = spec.get("weight", 1)
        total += weight
        actual = candidate.get("attributes", {}).get(key)
        if actual is None and spec.get("type") == "measure":
            measures = [m.group(0) for m in MEASURE.finditer(title)]
            measures = [v for v in measures if measurement(v, spec.get("dimension"))]
            if measures:
                if any(equivalent(expected, v, spec) for v in measures):
                    actual = expected
                else:
                    actual = measures[0]
        if actual is None:
            missing = True
            reasons.append("Sin evidencia: " + key)
        elif equivalent(expected, actual, spec):
            earned += weight
        else:
            conflict = True
            reasons.append("Contradicción: " + key)
    score = round(earned / total, 4)
    classification = "excluded" if conflict else ("preferred" if not missing and score >= rules.get("threshold", .8) else "review")
    return {"score": score, "classification": classification, "reasons": reasons or ["Coincidencia textual; imagen pendiente de revisión"]}

DEFAULT_PROFILES = {
    "universal": ("Universal", "Productos de cualquier rubro", {"model": {"type": "text"}, "material": {"type": "text"}}),
    "ferreteria": ("Ferretería", "Medidas, roscas, potencia y presentación", {
        "size": {"type": "measure", "dimension": "length", "weight": 3}, "thread": {"type": "text", "weight": 3},
        "power": {"type": "measure", "dimension": "power"}, "voltage": {"type": "measure", "dimension": "voltage"},
        "volume": {"type": "measure", "dimension": "volume", "weight": 3}, "material": {"type": "text"}, "presentation": {"type": "text"}}),
    "belleza": ("Belleza", "Línea, tono, volumen, peso y fragancia", {
        "volume": {"type": "measure", "dimension": "volume", "weight": 3}, "weight": {"type": "measure", "dimension": "weight"},
        **{k: {"type": "text", "weight": 2} for k in ["line", "tone", "color", "fragrance", "presentation", "variant"]}}),
}
