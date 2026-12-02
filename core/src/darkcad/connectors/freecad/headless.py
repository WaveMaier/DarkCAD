"""FreeCAD without a window: runs one job of `modell.py` on a saved model file.

No bridge, no click and no running FreeCAD is needed for this. The model file is only read.
"""

import json
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from darkcad.connectors.base import ConnectorError
from darkcad.connectors.freecad import program
from darkcad.store import files

_SCRIPT = Path(__file__).with_name("modell.py")
_JOB_ENV = "DARKCAD_JOB"
# The properties of a part in the model that carry its material and, for a part that was read
# in from Inputs/, the name of its file.
MATERIAL_PROPERTY = "DarkCAD_Material"
INPUT_PROPERTY = "DarkCAD_Vorgabe"
# Seconds one job may take. Outputs of a large model need their time.
_SECONDS = 600


def run(task: str, **job: object) -> dict[str, Any]:
    """Runs one job and returns its answer. A job that fails says why, in plain text."""
    headless = program.headless()
    if not headless.exists():
        raise ConnectorError(
            f"FreeCAD ist nicht installiert: {headless} fehlt. Der Ort lässt sich in den "
            "Einstellungen von DarkCAD angeben."
        )
    with tempfile.TemporaryDirectory(prefix="darkcad-") as scratch:
        answer = Path(scratch) / "answer.json"
        job_file = Path(scratch) / "job.json"
        described = {
            "task": task,
            "answer": str(answer),
            "material_property": MATERIAL_PROPERTY,
            "input_property": INPUT_PROPERTY,
        } | {key: str(value) for key, value in job.items()}
        files.write(job_file, json.dumps(described).encode())
        try:
            done = subprocess.run(
                [str(headless), str(_SCRIPT)],
                env={**os.environ, _JOB_ENV: str(job_file)},
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=_SECONDS,
                check=False,
            )
        except subprocess.TimeoutExpired as slow:
            raise ConnectorError(
                f"FreeCAD hat nach {_SECONDS} Sekunden nicht geantwortet."
            ) from slow
        if not answer.is_file():
            told = (done.stderr or done.stdout).strip().splitlines()[-3:]
            raise ConnectorError("FreeCAD hat nicht geantwortet: " + " ".join(told))
        result: dict[str, Any] = json.loads(answer.read_text(encoding="utf-8"))
    if "error" in result:
        raise ConnectorError(str(result["error"]))
    return result
