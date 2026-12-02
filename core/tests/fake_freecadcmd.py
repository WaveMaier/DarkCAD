"""Stands in for `freecadcmd` in the tests: answers the jobs of `modell.py` without FreeCAD.

The model file of a test is plain text. Words in it make the stand-in misbehave on purpose:
"kaputt" is a part that is no closed solid, "falsche-dxf" writes a drawing of the wrong size,
"aendert-sich" changes the model while its outputs are made.
"""

import json
import os
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

PART: dict[str, Any] = {
    "name": "Haube",
    "object": "Haube",
    "material": "Messing",
    "input": "",
    "solids": 1,
    "valid": True,
    "closed": True,
    "volume": 6000.0,
    "min": [0.0, 0.0, 0.0],
    "max": [30.0, 20.0, 10.0],
    "size": [30.0, 20.0, 10.0],
}
TOTAL = {key: PART[key] for key in ("min", "max", "size")}
VIEWS = {
    "Vorne": [30.0, 10.0],
    "Hinten": [30.0, 10.0],
    "Links": [20.0, 10.0],
    "Rechts": [20.0, 10.0],
    "Oben": [30.0, 20.0],
    "Unten": [30.0, 20.0],
}


def outputs(job: dict[str, str]) -> dict[str, Any]:
    model = Path(job["model"])
    kept = model.read_bytes()
    if b"kaputt" in kept:
        return {"error": "Das Teil „Haube“ ist kein gültiger, geschlossener Körper mit Volumen."}
    folder, identifier = Path(job["folder"]), job["identifier"]
    (folder / f"{identifier}.step").write_text("ISO-10303-21;\n", encoding="utf-8")
    for side, (width, height) in VIEWS.items():
        wrong = 5 if b"falsche-dxf" in kept and side == "Oben" else 0
        line = f"0\nLINE\n10\n0\n20\n0\n11\n{width + wrong}\n21\n{height}\n"
        drawn = f"0\nSECTION\n2\nENTITIES\n{line}0\nENDSEC\n0\nEOF\n"
        (folder / f"{identifier}_{side}.dxf").write_text(drawn, encoding="utf-8")
    if b"aendert-sich" in kept:
        model.write_bytes(kept + b" und mehr")
    explosion = {
        "lines": [[[0.0, 0.0], [30.0, 10.0]]],
        "balloons": [{"number": 1, "x": 30.0, "y": 5.0}],
        "rows": [{"number": 1, "name": "Haube", "material": "Messing"}],
    }
    made = {"parts": [PART], "total": TOTAL, "own": [PART], "own_total": TOTAL}
    return made | {"views": VIEWS, "explosion": explosion}


def main() -> None:
    if "--version" in sys.argv:
        print("FreeCAD 1.0.2")
        return
    job = json.loads(Path(os.environ["DARKCAD_JOB"]).read_text(encoding="utf-8"))
    answers: dict[str, Callable[[], dict[str, Any]]] = {
        "outputs": lambda: outputs(job),
        "check": lambda: {"parts": [PART], "total": TOTAL},
        "evaluate": lambda: {"parts": [PART], "total": TOTAL},
        "walls": lambda: {"parts": [{"name": "Haube", "thinnest": 0.3, "most_frequent": 0.3}]},
    }
    answer = answers[job["task"]]()
    Path(job["answer"]).write_text(json.dumps(answer), encoding="utf-8")


main()
