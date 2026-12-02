"""The measuring tools of the checker (plan, section 5.7).

They run without a window on the saved model file and change nothing. The checker has no
access to the running CAD program. CAD Lock uses the same evaluation for its own check.
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass

from darkcad.connectors.base import Connector
from darkcad.domain.project import Revision
from darkcad.domain.rejection import Code, Rejection
from darkcad.services import commands
from darkcad.store import files, layout


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    # The job of the connector that measures, and the arguments of the tool it needs.
    job: str
    arguments: Mapping[str, str]


_PART = "Name eines Teils, oder eine seiner Flächen als <Teil>.Face<Nummer>"
TOOLS = (
    Tool(
        "darkcad_messen_teile",
        "Je Teil: Name, Material, ob Vorgabeteil, ob gültiger geschlossener Körper, Volumen "
        "und Ausdehnung in X, Y und Z. Dazu die Gesamtmaße. Maße in mm.",
        "evaluate",
        {},
    ),
    Tool(
        "darkcad_messen_wandstaerke",
        "Je Teil: kleinste und häufigste Wandstärke in mm, mit dem Ort der dünnsten Stelle.",
        "walls",
        {},
    ),
    Tool(
        "darkcad_messen_bohrungen",
        "Je Teil: jede Bohrung mit Durchmesser, Achse, Lage, Tiefe und ob sie durchgeht.",
        "holes",
        {},
    ),
    Tool(
        "darkcad_messen_abstand",
        "Kleinster Abstand in mm zwischen zwei Teilen oder zwei Flächen.",
        "distance",
        {"erstes": "first", "zweites": "second"},
    ),
    Tool(
        "darkcad_messen_kollision",
        "Jedes Paar von Teilen, das sich durchdringt, mit dem Volumen der Durchdringung.",
        "collisions",
        {},
    ),
)
PART_ARGUMENT: dict[str, object] = {"type": "string", "description": _PART}

# How the answer of the connector reads for the checker.
_WORDS = {
    "parts": "teile",
    "total": "gesamt",
    "name": "name",
    "object": "objekt",
    "material": "material",
    "input": "vorgabeteil_aus",
    "solids": "volumenkoerper",
    "valid": "gueltig",
    "closed": "geschlossen",
    "volume": "volumen_mm3",
    "min": "von",
    "max": "bis",
    "size": "ausdehnung_xyz_mm",
    "thinnest": "duennste_wand_mm",
    "thinnest_at": "ort_der_duennsten_stelle",
    "most_frequent": "haeufigste_wand_mm",
    "samples": "messpunkte",
    "holes": "bohrungen",
    "diameter": "durchmesser_mm",
    "axis": "achse",
    "at": "lage",
    "depth": "tiefe_mm",
    "through": "durchgehend",
    "distance": "abstand_mm",
    "from": "von",
    "to": "bis",
    "collisions": "kollisionen",
    "first": "erstes",
    "second": "zweites",
}


def measure(
    connector: Connector, revision: Revision, tool: Tool, arguments: Mapping[str, object]
) -> str:
    """Measures the saved model of a revision and returns the answer for the checker."""
    model = layout.model_file(commands.root(), revision)
    if not model.is_file():
        raise Rejection(
            Code.NO_MODEL,
            f"{revision.identifier} hat noch kein gespeichertes Modell. Gemessen wird der "
            "gespeicherte Stand.",
        )
    details = {}
    for name, passed_as in tool.arguments.items():
        value = arguments.get(name)
        if not isinstance(value, str) or not value.strip():
            raise Rejection(Code.WRONG_ARGUMENT, f"{name} fehlt: {_PART}.")
        details[passed_as] = value.strip()
    measured = connector.measure(model, tool.job, details)
    # The checksum says which saved state was measured: the report counts for exactly one.
    answer = {"modell_sha256": files.checksum(model), "gemessen": _in_german(measured)}
    return json.dumps(answer, ensure_ascii=False, indent=2)


def _in_german(value: object) -> object:
    if isinstance(value, dict):
        return {_WORDS.get(key, key): _in_german(inner) for key, inner in value.items()}
    if isinstance(value, list):
        return [_in_german(inner) for inner in value]
    return value
