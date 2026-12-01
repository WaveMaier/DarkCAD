# Beispieldateien für die DarkCAD-Vorlage, headless mit FreeCAD erzeugt.
#   DC_OUT=<ordner> /Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd erzeugen.py
# Ausgabe: Platine.step, Abschirmhaube.step, Abschirmhaube_<Seite>.dxf (6), explosion.svg, explosion_pos.json,
#          Deckplatte_Vorgabe.step, Abschirmhaube.FCStd, Deckplatte.FCStd
# Die Explosionszeichnung (PDF) baut danach explosion_pdf.cjs aus explosion.svg.
import os
import FreeCAD as App
import Part
import Import
import TechDraw

OUT = os.environ["DC_OUT"]
V = App.Vector
doc = App.newDocument("Beispiele")


def feature(name, shape):
    o = doc.addObject("Part::Feature", name)
    o.Shape = shape
    o.Label = name
    return o


def export(objs, name):
    Import.export(objs, os.path.join(OUT, name))


# --- Eingang: Platine mit ein paar Bauteilen ---
board = Part.makeBox(50, 40, 1.6)
parts = [Part.makeBox(8, 8, 1.2, V(8, 8, 1.6)), Part.makeBox(12, 6, 2.0, V(26, 10, 1.6)),
         Part.makeBox(5, 5, 0.9, V(20, 24, 1.6)), Part.makeBox(10, 3, 3.0, V(34, 30, 1.6))]
export([feature("Leiterplatte", board)] + [feature(f"Bauteil{i + 1}", s) for i, s in enumerate(parts)], "Platine.step")

# --- Abschirmhaube: Rahmen + Deckel, Messing 0,3 mm ---
t = 0.3
x0, y0 = 5, 4          # Lage auf der Platine
L, B, H = 40, 32, 5.0  # Rahmen außen
frame = Part.makeBox(L, B, H, V(x0, y0, 1.6)).cut(Part.makeBox(L - 2 * t, B - 2 * t, H, V(x0 + t, y0 + t, 1.6)))
skirt = 1.5
lid_outer = Part.makeBox(L + 2 * t, B + 2 * t, skirt + t, V(x0 - t, y0 - t, 1.6 + H - skirt))
lid = lid_outer.cut(Part.makeBox(L, B, skirt, V(x0, y0, 1.6 + H - skirt)))
o_frame, o_lid = feature("Rahmen", frame), feature("Deckel", lid)
export([o_frame, o_lid], "Abschirmhaube.step")

# DXF 2D von allen Seiten: Form so drehen, dass die Seite nach +Z schaut, dann von oben projizieren
# (projectToDXF bildet bei Richtung +Z X auf X und Y auf Y ab; andere Richtungen kommen gedreht heraus)
haube = Part.makeCompound([frame, lid])
O = V(0, 0, 0)


def turned(shape, steps):
    s = shape.copy()
    for axis, deg in steps:
        s.rotate(O, axis, deg)
    return s


X, Z = V(1, 0, 0), V(0, 0, 1)
SEITEN = [("Vorne", [(X, -90)]), ("Hinten", [(Z, 180), (X, -90)]), ("Links", [(Z, 90), (X, -90)]),
          ("Rechts", [(Z, -90), (X, -90)]), ("Oben", []), ("Unten", [(X, 180)])]


def dxf(entities):
    # R12-Datei: nur ENTITIES, ohne die AcDb-Unterklassen (Gruppe 100)
    t = entities.strip().split("\n")
    pairs = [(c.strip(), v.strip()) for c, v in zip(t[0::2], t[1::2]) if c.strip() != "100"]
    body = "".join(f"{c}\n{v}\n" for c, v in pairs)
    return f"0\nSECTION\n2\nENTITIES\n{body}0\nENDSEC\n0\nEOF\n"


for seite, steps in SEITEN:
    with open(os.path.join(OUT, f"Abschirmhaube_{seite}.dxf"), "w") as f:
        f.write(dxf(TechDraw.projectToDXF(turned(haube, steps), Z)))

# Explosionsansicht isometrisch (Blick von vorne rechts oben): Deckel nach oben, Platine nach unten
exp = Part.makeCompound([board.translated(V(0, 0, -10))] + [s.translated(V(0, 0, -10)) for s in parts]
                        + [frame, lid.translated(V(0, 0, 12))])
with open(os.path.join(OUT, "explosion.svg"), "w") as f:
    f.write(TechDraw.projectToSVG(turned(exp, [(Z, -45), (X, -54.7356)]), Z))

# Lage der Positionsnummern in der Explosionsansicht (gleiche Drehung wie oben)
import json
rot = App.Rotation(X, -54.7356).multiply(App.Rotation(Z, -45))
pos = []
for nr, teil, shp in [("1", "Deckel", lid.translated(V(0, 0, 12))), ("2", "Rahmen", frame),
                      ("3", "Platine", board.translated(V(0, 0, -10)))]:
    bb = shp.BoundBox
    c = rot.multVec(V(bb.XMax, (bb.YMin + bb.YMax) / 2, (bb.ZMin + bb.ZMax) / 2))
    pos.append({"nr": nr, "teil": teil, "x": c.x, "y": c.y})
with open(os.path.join(OUT, "explosion_pos.json"), "w") as f:
    json.dump(pos, f)

# --- Eingang Coverplate: Deckplatte mit 4 Bohrungen ---
plate = Part.makeBox(60, 40, 2)
for x, y in [(5, 5), (55, 5), (5, 35), (55, 35)]:
    plate = plate.cut(Part.makeCylinder(1.6, 2, V(x, y, 0)))
plate = plate.cut(Part.makeBox(20, 10, 2, V(20, 15, 0)))
export([feature("Deckplatte", plate)], "Deckplatte_Vorgabe.step")

print("DC_OK", sorted(os.listdir(OUT)))

# --- FreeCAD-Modelle der Beispielprojekte (je Projekt ein Modell) ---
def save_fcstd(name, items):
    d = App.newDocument(name)
    for n, shp in items:
        o = d.addObject("Part::Feature", n)
        o.Shape = shp
        o.Label = n
    d.recompute()
    d.saveAs(os.path.join(OUT, name + ".FCStd"))


save_fcstd("Abschirmhaube", [("Rahmen", frame), ("Deckel", lid)])
save_fcstd("Deckplatte", [("Deckplatte", plate)])
print("DC_FCSTD", sorted(f for f in os.listdir(OUT) if f.endswith(".FCStd")))
