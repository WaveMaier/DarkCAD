# Baut DarkCAD.html im Hauptordner: vorlage.html + Graphite-Stylesheet (tokens.css, v8.css) + Beispieldateien (Base64).
#   python3 -I design/bauen.py
import base64
import json
from pathlib import Path

HIER = Path(__file__).resolve().parent
DATEIEN = ["Platine.step", "Abschirmhaube.step", "Explosionszeichnung.pdf", "Deckplatte_Vorgabe.step",
           "Abschirmhaube.FCStd", "Deckplatte.FCStd"] + [
    f"Abschirmhaube_{s}.dxf" for s in ["Vorne", "Hinten", "Links", "Rechts", "Oben", "Unten"]]


def css(name):
    text = (HIER / "stylesheet" / name).read_text(encoding="utf-8")
    return "\n".join(l for l in text.splitlines() if not l.lstrip().startswith("@import"))


s = (HIER / "vorlage.html").read_text(encoding="utf-8")
for mark in ("/*__STYLESHEET__*/", "/*__BEISPIELE__*/"):
    assert s.count(mark) == 1, mark
s = s.replace("/*__STYLESHEET__*/", "/* tokens.css */\n" + css("tokens.css") + "\n/* v8.css */\n" + css("v8.css"))
daten = {n: base64.b64encode((HIER / "beispiele" / n).read_bytes()).decode("ascii") for n in DATEIEN}
s = s.replace("/*__BEISPIELE__*/", "// Beispieldateien (von FreeCAD erzeugt), Base64\nconst BEISPIEL = " + json.dumps(daten) + ";")
(HIER.parent / "DarkCAD.html").write_text(s, encoding="utf-8")
print(f"DarkCAD.html: {len(s.encode('utf-8')) // 1024} KB, {len(daten)} Beispieldateien")
