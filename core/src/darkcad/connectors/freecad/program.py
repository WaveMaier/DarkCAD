"""FreeCAD as a program on this computer: where it is, how it is started, what it has set.

This is the one file of the connector that depends on the operating system (plan, section 4.8).
"""

import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

from darkcad.connectors.base import ConnectorError
from darkcad.state import appdata

# The setting in the app data that names another place of FreeCAD than the usual one.
_SETTING = "freecad"
_PORT_ENV = "FREECAD_SOCKET_PORT"
_PORT = 9876
# Seconds FreeCAD gets to start and to start its bridge.
_START_SECONDS = 90
_HEADLESS_SECONDS = 120
# The two switches of the Robust MCP Bridge that make FreeCAD ask before it acts (decision E2).
REVIEWS = {
    "ReviewPython": "Review supported MCP Python requests in FreeCAD",
    "ReviewFiles": "Review supported MCP file operations in FreeCAD",
}


def location() -> Path:
    """Where FreeCAD is installed: the place from the settings, or the usual one."""
    set_place = appdata.setting(_SETTING)
    if set_place is not None:
        return Path(set_place)
    if sys.platform == "darwin":
        return Path("/Applications/FreeCAD.app")
    if sys.platform == "win32":
        programs = Path(os.environ.get("PROGRAMFILES", "C:/Program Files"))
        found = sorted(programs.glob("FreeCAD*"))
        return found[-1] if found else programs / "FreeCAD"
    return Path("/usr")


def _program(name: str) -> Path:
    place = location()
    if sys.platform == "darwin":
        return place / "Contents" / "Resources" / "bin" / name
    if sys.platform == "win32":
        return place / "bin" / f"{name}.exe"
    return place / "bin" / name


def version() -> tuple[int, ...] | None:
    """The version of the installed FreeCAD, asked without a window; `None` if there is none."""
    headless = _program("freecadcmd" if sys.platform != "win32" else "FreeCADCmd")
    if not headless.exists():
        return None
    asked = subprocess.run(
        [str(headless), "--version"], capture_output=True, text=True, timeout=30, check=False
    )
    found = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", asked.stdout + asked.stderr)
    return tuple(int(part) for part in found.groups(default="0")) if found else None


def has_pairing_key() -> bool:
    """Whether the key exists that couples the bridge server to the bridge in FreeCAD.

    FreeCAD creates it when the bridge is set up. DarkCAD only looks whether it is there: it
    never reads, creates or replaces it.
    """
    return (Path.home() / ".freecad-robust-mcp" / "bridge-credential.json").is_file()


def bridge_answers() -> bool:
    """Whether the bridge in FreeCAD takes connections right now."""
    port = int(os.environ.get(_PORT_ENV, _PORT))
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            return True
    except OSError:
        return False


def start() -> None:
    """Starts FreeCAD if its bridge does not answer, and waits until it does."""
    if bridge_answers():
        return
    gui = _program("FreeCAD" if sys.platform != "linux" else "freecad")
    if not gui.exists():
        raise ConnectorError(
            f"FreeCAD ist nicht installiert: {gui} fehlt. Der Ort lässt sich in den "
            "Einstellungen von DarkCAD angeben."
        )
    command = ["open", "-a", str(location())] if sys.platform == "darwin" else [str(gui)]
    subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
    waited_since = time.monotonic()
    while not bridge_answers():
        if time.monotonic() - waited_since > _START_SECONDS:
            raise ConnectorError(
                "FreeCAD läuft, aber die Bridge antwortet nicht. In FreeCAD die Werkbank "
                "„Robust MCP Bridge“ wählen und die Bridge starten (erstes Symbol). Damit sie "
                "künftig von selbst startet: in ihren Einstellungen den Autostart einschalten."
            )
        time.sleep(0.5)


def create_model(model: Path, identifier: str) -> None:
    """Creates the empty model file of a revision, without a window and without the bridge."""
    headless = _program("freecadcmd" if sys.platform != "win32" else "FreeCADCmd")
    if not headless.exists():
        raise ConnectorError(f"FreeCAD ist nicht installiert: {headless} fehlt.")
    script = (
        "import FreeCAD\n"
        f"document = FreeCAD.newDocument({_document_name(identifier)!r})\n"
        f"document.Label = {identifier!r}\n"
        f"document.saveAs({str(model)!r})\n"
    )
    done = subprocess.run(
        [str(headless), "-c", script],
        capture_output=True,
        text=True,
        timeout=_HEADLESS_SECONDS,
        check=False,
    )
    if done.returncode != 0 or not model.is_file():
        told = (done.stderr or done.stdout).strip().splitlines()[-1:] or ["ohne Meldung"]
        raise ConnectorError(f"FreeCAD konnte das Modell nicht anlegen: {told[0]}")


def _document_name(identifier: str) -> str:
    """A name FreeCAD takes as it is: letters, digits and underscores, no digit in front."""
    return "_" + re.sub(r"[^A-Za-z0-9_]", "_", identifier)


def reviews_on() -> list[str]:
    """The reviews of the bridge that are still switched on, by the text of their switch.

    Read from the settings file of FreeCAD. A switch that does not stand there has its default,
    and the default is on.
    """
    config = _user_config()
    kept = config.read_text(encoding="utf-8", errors="replace") if config is not None else ""
    still_on = []
    for name, label in REVIEWS.items():
        switch = re.search(rf'<FCBool Name="{name}" Value="([01])"', kept)
        if switch is None or switch[1] == "1":
            still_on.append(label)
    return still_on


def _user_config() -> Path | None:
    """The settings file FreeCAD has written last. Newer versions keep one per version."""
    if sys.platform == "darwin":
        folder = Path.home() / "Library" / "Application Support" / "FreeCAD"
    elif sys.platform == "win32":
        folder = Path(os.environ.get("APPDATA", "")) / "FreeCAD"
    else:
        folder = Path.home() / ".config" / "FreeCAD"
    found = sorted(folder.rglob("user.cfg"), key=lambda path: path.stat().st_mtime)
    return found[-1] if found else None
