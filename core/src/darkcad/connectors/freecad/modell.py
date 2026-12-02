# mypy: ignore-errors
"""Runs inside FreeCAD without a window (freecadcmd), never inside DarkCAD itself.

DarkCAD starts `freecadcmd` with this file and names a job file in the environment variable
DARKCAD_JOB. The job says which model to load and what to do with it; the answer is written as
JSON to the place the job names. The model file is only read: nothing here saves it.

Jobs (key "task"):
  create     an empty model at "model"
  evaluate   the parts of the model: name, material, volume, size, valid closed solid
  outputs    STEP, six DXF and the exploded view (as lines) into the folder "folder"
  preview    the whole model as STEP at "step", for the preview of the interface
  check      reads a STEP file back and returns its parts
  walls      wall thickness of every part
  holes      the holes of every part
  distance   the smallest distance between two parts
  collisions every pair of parts that run into each other

This file keeps to the Python of FreeCAD 1.0 and imports nothing of DarkCAD.
"""

import json
import os

import FreeCAD as App
import Part

JOB = json.load(open(os.environ["DARKCAD_JOB"], encoding="utf-8"))

# The properties of a part that carry its material and the file it was read in from.
MATERIAL = JOB["material_property"]
INPUT = JOB["input_property"]
CONTAINERS = ("App::Part", "App::DocumentObjectGroup", "App::LinkGroup", "App::Origin")
VOLUME_TOLERANCE = 1e-6
V = App.Vector
X, Z = V(1, 0, 0), V(0, 0, 1)
# The six sides: how the model is turned so that the side looks up, then it is seen from above.
SIDES = [
    ("Vorne", [(X, -90)]),
    ("Hinten", [(Z, 180), (X, -90)]),
    ("Links", [(Z, 90), (X, -90)]),
    ("Rechts", [(Z, -90), (X, -90)]),
    ("Oben", []),
    ("Unten", [(X, 180)]),
]
# The isometric view of the exploded drawing: seen from the front right, from above.
ISOMETRIC = [(Z, -45), (X, -54.7356)]


# --- the parts of a model ---------------------------------------------------------------


def _in_body(obj):
    parent = obj.getParentGeoFeatureGroup()
    return parent is not None and parent.TypeId == "PartDesign::Body"


def _visible(obj):
    """An object counts as visible only if it and every container around it are shown."""
    seen = obj
    while seen is not None:
        if not seen.Visibility:
            return False
        seen = seen.getParentGeoFeatureGroup() or seen.getParentGroup()
    return True


def _shape(obj):
    """The shape of an object where it really lies, with the placement of its containers."""
    shape = obj.Shape.copy()
    shape.Placement = obj.getGlobalPlacement()
    return shape


def _text(obj, name):
    return str(getattr(obj, name, "") or "")


def _material(obj):
    own = _text(obj, MATERIAL)
    if own:
        return own
    kept = getattr(obj, "ShapeMaterial", None)
    name = getattr(kept, "Name", "") if kept is not None else ""
    return "" if name in ("", "Default") else name


def parts(doc):
    """Every visible solid body: (object, shape). A container is no part, what is in it is.

    A body of PartDesign is one part, whatever it consists of. Its features are not counted.
    """
    found = []
    for obj in doc.Objects:
        if obj.TypeId in CONTAINERS or not hasattr(obj, "Shape") or _in_body(obj):
            continue
        if not _visible(obj) or obj.Shape.isNull():
            continue
        shape = _shape(obj)
        if shape.Solids:
            found.append((obj, shape))
    return found


def _box(shape):
    box = shape.BoundBox
    return {
        "min": [box.XMin, box.YMin, box.ZMin],
        "max": [box.XMax, box.YMax, box.ZMax],
        "size": [box.XLength, box.YLength, box.ZLength],
    }


def _described(obj, shape):
    solids = shape.Solids
    described = {
        "name": obj.Label,
        "object": obj.Name,
        "material": _material(obj),
        "input": _text(obj, INPUT),
        "solids": len(solids),
        "valid": bool(shape.isValid()) and all(solid.isValid() for solid in solids),
        "closed": all(shell.isClosed() for solid in solids for shell in solid.Shells),
        "volume": sum(solid.Volume for solid in solids),
    }
    described.update(_box(shape))
    return described


def evaluate(doc):
    found = parts(doc)
    answer = {"parts": [_described(obj, shape) for obj, shape in found]}
    if found:
        answer["total"] = _box(Part.makeCompound([shape for _, shape in found]))
    return answer


# --- outputs ----------------------------------------------------------------------------


def _turned(shape, steps):
    turned = shape.copy()
    for axis, degrees in steps:
        turned.rotate(V(0, 0, 0), axis, degrees)
    return turned


def _dxf(entities):
    """A plain DXF with nothing but the entities, without the subclass markers (group 100)."""
    lines = entities.strip().split("\n")
    pairs = [
        (code.strip(), value.strip())
        for code, value in zip(lines[0::2], lines[1::2])
        if code.strip() != "100"
    ]
    body = "".join("%s\n%s\n" % pair for pair in pairs)
    return "0\nSECTION\n2\nENTITIES\n%s0\nENDSEC\n0\nEOF\n" % body


def _polylines(shape):
    """The visible edges of a shape seen from above, as lines of points."""
    import TechDraw

    groups = TechDraw.projectEx(shape, Z)
    lines = []
    # Visible: sharp edges, sewn edges and the outline. Smooth and iso lines are left out.
    for group in (groups[0], groups[2], groups[3]):
        for edge in group.Edges:
            if edge.Length < 1e-7:
                continue
            if isinstance(edge.Curve, (Part.Line, Part.LineSegment)):
                points = [edge.Vertexes[0].Point, edge.Vertexes[-1].Point]
            else:
                points = edge.discretize(Deflection=0.02)
            lines.append([[round(p.x, 4), round(p.y, 4)] for p in points])
    return lines


def _levels(found):
    """The parts in levels by the height of their middle, the highest level first."""
    by_height = {}
    for obj, shape in found:
        box = shape.BoundBox
        by_height.setdefault(round((box.ZMin + box.ZMax) / 2, 2), []).append((obj, shape))
    return [by_height[height] for height in sorted(by_height, reverse=True)]


def _exploded(found):
    """Every part pulled apart along Z, with its position number: 1 is the highest level."""
    levels = _levels(found)
    total = Part.makeCompound([shape for _, shape in found]).BoundBox
    gap = max(0.25 * max(total.XLength, total.YLength), 2.0)
    moved = []
    for number, level in enumerate(levels, 1):
        # The lowest level stays where it is; every level above it is lifted one gap more.
        lift = (len(levels) - number) * gap
        for obj, shape in level:
            moved.append((number, obj, shape.translated(V(0, 0, lift))))
    return moved


def _explosion(found):
    moved = _exploded(found)
    rotation = App.Rotation(X, ISOMETRIC[1][1]).multiply(App.Rotation(Z, ISOMETRIC[0][1]))
    view = _turned(Part.makeCompound([shape for _, _, shape in moved]), ISOMETRIC)
    rows, balloons = [], []
    for number, obj, shape in moved:
        box = shape.BoundBox
        at = rotation.multVec(V(box.XMax, (box.YMin + box.YMax) / 2, (box.ZMin + box.ZMax) / 2))
        balloons.append({"number": number, "x": round(at.x, 4), "y": round(at.y, 4)})
        source = _text(obj, INPUT)
        rows.append(
            {
                "number": number,
                "name": obj.Label,
                "material": ("aus Inputs/" + source) if source else _material(obj),
            }
        )
    return {"lines": _polylines(view), "balloons": balloons, "rows": rows}


def _own(found):
    """The parts made in this model: the ones that were not read in from Inputs/."""
    return [(obj, shape) for obj, shape in found if not _text(obj, INPUT)]


def _export_step(found, path):
    """Every part where it really lies, in a document of its own, written as STEP."""
    import Import

    export = App.newDocument("DarkCAD_Ausgabe")
    for number, (obj, shape) in enumerate(found):
        feature = export.addObject("Part::Feature", "Teil%d" % number)
        feature.Shape = shape
        feature.Label = obj.Label
    export.recompute()
    Import.export(export.Objects, path)
    App.closeDocument(export.Name)


def preview(doc):
    """The whole model as STEP, for the preview of the interface: every visible part."""
    found = parts(doc)
    if not found:
        return {"error": "Im Modell ist kein sichtbarer Körper."}
    _export_step(found, JOB["step"])
    return {"parts": len(found)}


def outputs(doc):
    import TechDraw

    folder, identifier = JOB["folder"], JOB["identifier"]
    found = parts(doc)
    own = _own(found)
    if not own:
        return {"error": "Das Modell hat kein eigenes sichtbares Teil. Es gibt nichts auszugeben."}
    for obj, shape in found:
        part = _described(obj, shape)
        if not (part["valid"] and part["closed"] and part["volume"] > VOLUME_TOLERANCE):
            return {
                "error": "Das Teil „%s“ ist kein gültiger, geschlossener Körper mit Volumen. "
                "Bitte im Modell berichtigen, speichern und neu prüfen lassen." % obj.Label
            }
    _export_step(own, os.path.join(folder, identifier + ".step"))
    # DXF: the own parts from six sides, visible edges, 1:1 in mm.
    together = Part.makeCompound([shape for _, shape in own])
    views = {}
    for side, steps in SIDES:
        turned = _turned(together, steps)
        name = "%s_%s.dxf" % (identifier, side)
        with open(os.path.join(folder, name), "w", encoding="utf-8") as target:
            target.write(_dxf(TechDraw.projectToDXF(turned, Z)))
        views[side] = [turned.BoundBox.XLength, turned.BoundBox.YLength]
    answer = evaluate(doc)
    answer["own"] = [_described(obj, shape) for obj, shape in own]
    answer["own_total"] = _box(together)
    answer["views"] = views
    answer["explosion"] = _explosion(found)
    return answer


def check():
    """Reads a STEP file back: what a reader of the output really gets."""
    import Import

    doc = App.newDocument("DarkCAD_Pruefung")
    Import.insert(JOB["step"], doc.Name)
    doc.recompute()
    found = [(obj, _shape(obj)) for obj in doc.Objects if hasattr(obj, "Shape")]
    solids = [(obj, shape) for obj, shape in found if shape.Solids and obj.TypeId != "App::Part"]
    answer = {"parts": [_described(obj, shape) for obj, shape in solids]}
    if solids:
        answer["total"] = _box(Part.makeCompound([shape for _, shape in solids]))
    return answer


# --- measuring --------------------------------------------------------------------------


def _samples(face, per_side=5):
    """Points on a face with the direction that points out of the material."""
    u0, u1, v0, v1 = face.ParameterRange
    for i in range(per_side):
        for j in range(per_side):
            u = u0 + (u1 - u0) * (i + 0.5) / per_side
            v = v0 + (v1 - v0) * (j + 0.5) / per_side
            point = face.valueAt(u, v)
            if face.isInside(point, 1e-6, True):
                yield point, face.normalAt(u, v)


def _thickness(solid, point, normal, reach):
    """How much material lies behind a point of the surface, straight into the part."""
    inside = point - normal * 1e-4
    ray = Part.makeLine(inside, inside - normal * reach)
    hits = [vertex.Point.distanceToPoint(point) for vertex in ray.section(solid).Vertexes]
    hits = [hit for hit in hits if hit > 1e-3]
    return min(hits) if hits else None


def walls(doc):
    answer = []
    for obj, shape in parts(doc):
        reach = shape.BoundBox.DiagonalLength + 1.0
        found = []
        # How much surface has which thickness behind it: the most frequent one is the
        # thickness of the largest share of the surface, not of the most faces.
        counted = {}
        for solid in shape.Solids:
            for face in solid.Faces:
                measured = [
                    (_thickness(solid, point, normal, reach), point)
                    for point, normal in _samples(face)
                ]
                measured = [one for one in measured if one[0] is not None]
                for thickness, _ in measured:
                    share = face.Area / len(measured)
                    counted[round(thickness, 2)] = counted.get(round(thickness, 2), 0) + share
                found.extend(measured)
        if not found:
            answer.append({"name": obj.Label, "thinnest": None})
            continue
        thinnest, where = min(found, key=lambda one: one[0])
        answer.append(
            {
                "name": obj.Label,
                "thinnest": round(thinnest, 4),
                "thinnest_at": [round(where.x, 3), round(where.y, 3), round(where.z, 3)],
                "most_frequent": max(counted, key=counted.get),
                "samples": len(found),
            }
        )
    return {"parts": answer}


def _hole_faces(solid):
    """The cylindrical faces of a solid whose material lies outside: the walls of holes."""
    for face in solid.Faces:
        surface = face.Surface
        if not isinstance(surface, Part.Cylinder):
            continue
        u0, u1, v0, v1 = face.ParameterRange
        u, v = (u0 + u1) / 2, (v0 + v1) / 2
        point, normal = face.valueAt(u, v), face.normalAt(u, v)
        to_axis = surface.Center - point
        to_axis = to_axis - surface.Axis * to_axis.dot(surface.Axis)
        if normal.dot(to_axis) > 0:
            yield face, surface


def holes(doc):
    answer = []
    for obj, shape in parts(doc):
        found = {}
        for solid in shape.Solids:
            for face, surface in _hole_faces(solid):
                axis = surface.Axis
                # One hole may consist of several faces: they share axis, place and radius.
                foot = surface.Center - axis * surface.Center.dot(axis)
                key = (
                    round(abs(axis.x), 4),
                    round(abs(axis.y), 4),
                    round(abs(axis.z), 4),
                    round(foot.x, 3),
                    round(foot.y, 3),
                    round(foot.z, 3),
                    round(surface.Radius, 4),
                )
                along = [vertex.Point.dot(axis) for vertex in face.Vertexes]
                hole = found.setdefault(
                    key,
                    {
                        "solid": solid,
                        "axis": axis,
                        "foot": foot,
                        "radius": surface.Radius,
                        "along": [],
                    },
                )
                hole["along"].extend(along)
        listed = []
        for hole in found.values():
            low, high = min(hole["along"]), max(hole["along"])
            axis, foot = hole["axis"], hole["foot"]
            ends = [foot + axis * (low - 0.01), foot + axis * (high + 0.01)]
            open_ends = [not hole["solid"].isInside(end, 1e-6, True) for end in ends]
            middle = foot + axis * ((low + high) / 2)
            listed.append(
                {
                    "diameter": round(2 * hole["radius"], 4),
                    "axis": [round(axis.x, 4), round(axis.y, 4), round(axis.z, 4)],
                    "at": [round(middle.x, 3), round(middle.y, 3), round(middle.z, 3)],
                    "depth": round(high - low, 4),
                    "through": all(open_ends),
                }
            )
        answer.append(
            {"name": obj.Label, "holes": sorted(listed, key=lambda h: (h["at"], h["diameter"]))}
        )
    return {"parts": answer}


def _part_named(found, name):
    """A part by its name, or one of its faces: „Deckel“ or „Deckel.Face3“."""
    wanted, _, face = name.partition(".Face")
    for obj, shape in found:
        if wanted in (obj.Label, obj.Name):
            if not face:
                return shape
            if face.isdigit() and 0 < int(face) <= len(shape.Faces):
                return shape.Faces[int(face) - 1]
    return None


def distance(doc):
    found = parts(doc)
    first, second = _part_named(found, JOB["first"]), _part_named(found, JOB["second"])
    if first is None or second is None:
        known = [obj.Label for obj, _ in found]
        return {
            "error": "Dieses Teil oder diese Fläche gibt es nicht. Es gibt die Teile: "
            + ", ".join(known)
            + ". Eine Fläche heißt <Teil>.Face<Nummer>."
        }
    smallest, points, _ = first.distToShape(second)
    start, end = points[0]
    return {
        "distance": round(smallest, 4),
        "from": [round(start.x, 3), round(start.y, 3), round(start.z, 3)],
        "to": [round(end.x, 3), round(end.y, 3), round(end.z, 3)],
    }


def collisions(doc):
    found = parts(doc)
    answer = []
    for index, (obj, shape) in enumerate(found):
        for other, other_shape in found[index + 1 :]:
            if not shape.BoundBox.intersect(other_shape.BoundBox):
                continue
            shared = shape.common(other_shape)
            if shared.Volume > VOLUME_TOLERANCE:
                answer.append(
                    {"first": obj.Label, "second": other.Label, "volume": round(shared.Volume, 6)}
                )
    return {"collisions": answer}


# --- the job ----------------------------------------------------------------------------


def create():
    doc = App.newDocument(JOB["document"])
    doc.Label = JOB["identifier"]
    doc.saveAs(JOB["model"])
    return {"created": JOB["model"]}


def main():
    task = JOB["task"]
    if task == "create":
        return create()
    if task == "check":
        return check()
    doc = App.openDocument(JOB["model"])
    doc.recompute()
    tasks = {
        "evaluate": evaluate,
        "outputs": outputs,
        "preview": preview,
        "walls": walls,
        "holes": holes,
        "distance": distance,
        "collisions": collisions,
    }
    return tasks[task](doc)


try:
    RESULT = main()
except Exception as error:
    RESULT = {"error": "%s: %s" % (type(error).__name__, error)}
with open(JOB["answer"], "w", encoding="utf-8") as answer_file:
    json.dump(RESULT, answer_file)
