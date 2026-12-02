"""The exploded drawing as a PDF, and the size of a DXF read back.

The PDF is written here, by hand, from the lines FreeCAD has projected: A4 landscape, isometric
view, position numbers, parts list and title block. No browser and no further program is needed.
"""

import math
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

_MM = 72 / 25.4
_PAGE = (297.0, 210.0)
_FRAME = 10.0
# Where the view goes: left, bottom, width and height in mm.
_VIEW = (20.0, 42.0, 190.0, 150.0)
_TABLE_WIDTH = 110.0
_COLUMNS = (18.0, 49.0, 43.0)
_ROW, _HEAD, _TITLE = 7.0, 5.0, 9.0
# Rows of the parts list beside the view, and on a page that holds only the list.
_ROWS_FIRST, _ROWS_MORE = 12, 22
# How far a position number stands from its part, and how large it is, in mm on paper.
_LEADER, _BALLOON, _DOT, _NUMBER = 14.0, 3.4, 0.5, 4.0
# The standard scales, the largest first: enlarging 10:1 down to reducing 1:100.
_SCALES = (10, 5, 2, 1, 0.5, 0.2, 0.1, 0.05, 0.02, 0.01)
_TEXT, _SMALL, _LARGE = 3.0, 2.47, 4.23
# The width of a digit of Helvetica, as a part of the font size.
_DIGIT = 0.556
# What stands in the parts list for a part without a material.
_NO_MATERIAL = "\N{EN DASH}"


def _scale_label(scale: float) -> str:
    return f"{scale:g}:1" if scale >= 1 else f"1:{1 / scale:g}"


def _text(x: float, y: float, size: float, text: str, bold: bool = False) -> str:
    safe = text.encode("cp1252", "replace").decode("latin-1")
    for special in ("\\", "(", ")"):
        safe = safe.replace(special, "\\" + special)
    return f"BT /F{2 if bold else 1} {size:.2f} Tf {x:.2f} {y:.2f} Td ({safe}) Tj ET\n"


def _circle(x: float, y: float, r: float, paint: str) -> str:
    k = 0.5523 * r
    return (
        f"{x + r:.3f} {y:.3f} m "
        f"{x + r:.3f} {y + k:.3f} {x + k:.3f} {y + r:.3f} {x:.3f} {y + r:.3f} c "
        f"{x - k:.3f} {y + r:.3f} {x - r:.3f} {y + k:.3f} {x - r:.3f} {y:.3f} c "
        f"{x - r:.3f} {y - k:.3f} {x - k:.3f} {y - r:.3f} {x:.3f} {y - r:.3f} c "
        f"{x + k:.3f} {y - r:.3f} {x + r:.3f} {y - k:.3f} {x + r:.3f} {y:.3f} c {paint}\n"
    )


def _frame() -> str:
    width, height = _PAGE[0] - 2 * _FRAME, _PAGE[1] - 2 * _FRAME
    return f"0.5 w {_FRAME} {_FRAME} {width} {height} re S\n"


def _table(rows: Sequence[Mapping[str, Any]], footer: tuple[str, str] | None) -> str:
    """The parts list, standing on the lower right corner of the frame, the footer below it."""
    left, bottom = _PAGE[0] - _FRAME - _TABLE_WIDTH, _FRAME
    heights = [_HEAD] + [_ROW] * len(rows) + ([_TITLE, _ROW] if footer else [])
    drawn = "0.25 w\n"
    y = bottom + sum(heights)
    cells: list[tuple[float, float, list[tuple[str, int, bool]]]] = []
    cells.append((_HEAD, _SMALL, [("Pos.", 0, False), ("Teil", 1, False), ("Material", 2, False)]))
    for row in rows:
        texts = [(str(row["number"]), 0, False), (str(row["name"]), 1, False)]
        cells.append((_ROW, _TEXT, [*texts, (str(row["material"] or _NO_MATERIAL), 2, False)]))
    if footer:
        cells.append((_TITLE, _LARGE, [("Explosionszeichnung", -1, True)]))
        cells.append((_ROW, _TEXT, [(footer[0], -2, False), (footer[1], 2, False)]))
    for height, size, texts in cells:
        y -= height
        drawn += f"{left} {y:.2f} {_TABLE_WIDTH} {height} re S\n"
        for text, column, bold in texts:
            x = left + sum(_COLUMNS[: max(column, 0)])
            drawn += _text(x + 2, y + (height - size * 0.7) / 2, size, text, bold)
        # The lines between the columns. The title has none, the last row one.
        for index in (1, 2):
            if texts[0][1] == -1 or (texts[0][1] == -2 and index == 1):
                continue
            x = left + sum(_COLUMNS[:index])
            drawn += f"{x:.2f} {y:.2f} m {x:.2f} {y + height:.2f} l S\n"
    return drawn


def _view(explosion: Mapping[str, Any]) -> tuple[str, float]:
    """The lines and position numbers, as large as a standard scale lets them fit."""
    lines: list[list[list[float]]] = explosion["lines"]
    balloons: list[dict[str, float]] = explosion["balloons"]
    xs = [p[0] for line in lines for p in line] + [b["x"] for b in balloons]
    ys = [p[1] for line in lines for p in line] + [b["y"] for b in balloons]
    width, height = max(xs) - min(xs), max(ys) - min(ys)
    room_x, room_y = _VIEW[2] - _LEADER - 2 * _BALLOON, _VIEW[3]
    scale = next((s for s in _SCALES if width * s <= room_x and height * s <= room_y), _SCALES[-1])
    left = _VIEW[0] + (room_x - width * scale) / 2 - min(xs) * scale
    bottom = _VIEW[1] + (room_y - height * scale) / 2 - min(ys) * scale
    drawn = "0.35 w 1 J 1 j\n"
    for line in lines:
        points = [f"{left + x * scale:.3f} {bottom + y * scale:.3f}" for x, y in line]
        drawn += f"{points[0]} m " + " ".join(f"{point} l" for point in points[1:]) + " S\n"
    for balloon in balloons:
        x, y = left + balloon["x"] * scale, bottom + balloon["y"] * scale
        number = str(int(balloon["number"]))
        centre = x + _LEADER
        drawn += f"0.12 w {x:.3f} {y:.3f} m {centre - _BALLOON:.3f} {y:.3f} l S\n"
        drawn += _circle(x, y, _DOT, "f")
        # Filled white, so no line of the view runs through the number.
        drawn += "0.15 w 1 g " + _circle(centre, y, _BALLOON, "B") + "0 g\n"
        half = len(number) * _DIGIT * _NUMBER / 2
        drawn += _text(centre - half, y - _NUMBER * 0.36, _NUMBER, number)
    return drawn, scale


def explosion_pdf(explosion: Mapping[str, Any], identifier: str, date: str) -> bytes:
    """The exploded drawing: A4 landscape. A parts list that does not fit runs on."""
    rows = sorted(explosion["rows"], key=lambda row: (row["number"], row["name"]))
    view, scale = _view(explosion)
    footer = (identifier, f"Maßstab {_scale_label(scale)} · {date}")
    pages = [_frame() + view + _table(rows[:_ROWS_FIRST], footer)]
    rest = rows[_ROWS_FIRST:]
    while rest:
        pages.append(_frame() + _table(rest[:_ROWS_MORE], None))
        rest = rest[_ROWS_MORE:]
    return _pdf(pages)


def _pdf(pages: Iterable[str]) -> bytes:
    """A PDF with one content stream per page, drawn in millimetres."""
    contents = [f"{_MM:.5f} 0 0 {_MM:.5f} 0 0 cm\n{page}".encode("latin-1") for page in pages]
    count = len(contents)
    kids = " ".join(f"{5 + 2 * index} 0 R" for index in range(count))
    width, height = _PAGE[0] * _MM, _PAGE[1] * _MM
    font = "<< /Type /Font /Subtype /Type1 /BaseFont /%s /Encoding /WinAnsiEncoding >>"
    objects: list[bytes] = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{kids}] /Count {count} >>".encode(),
        (font % "Helvetica").encode(),
        (font % "Helvetica-Bold").encode(),
    ]
    for index, content in enumerate(contents):
        page = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {width:.2f} {height:.2f}] "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {6 + 2 * index} 0 R >>"
        )
        objects.append(page.encode())
        stream = b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream"
        objects.append(stream)
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    start = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objects) + 1,
        start,
    )
    return bytes(out)


# --- a DXF read back ---------------------------------------------------------------------


def _arc_points(
    x: float, y: float, r: float, start: float, end: float
) -> list[tuple[float, float]]:
    """The points that decide how far an arc reaches: its ends and where it turns."""
    if end < start:
        end += 360
    angles = [start, end] + [a for a in range(0, 721, 90) if start < a < end]
    return [(x + r * math.cos(math.radians(a)), y + r * math.sin(math.radians(a))) for a in angles]


def _entity_points(kind: str, values: Mapping[int, list[float]]) -> list[tuple[float, float]]:
    xs, ys = values.get(10, []), values.get(20, [])
    if kind == "CIRCLE" and xs and ys:
        return _arc_points(xs[0], ys[0], values[40][0], 0, 360)
    if kind == "ARC" and xs and ys:
        return _arc_points(xs[0], ys[0], values[40][0], values[50][0], values[51][0])
    if kind == "ELLIPSE" and xs and ys:
        # Centre, the end of the long axis from there, and the short axis as a share of it.
        long_x, long_y = values[11][0], values[21][0]
        ratio = values[40][0]
        reach_x = math.hypot(long_x, long_y * ratio)
        reach_y = math.hypot(long_y, long_x * ratio)
        return [(xs[0] - reach_x, ys[0] - reach_y), (xs[0] + reach_x, ys[0] + reach_y)]
    return list(zip(xs + values.get(11, []), ys + values.get(21, []), strict=False))


def dxf_size(text: str) -> tuple[float, float] | None:
    """Width and height of everything a DXF draws; `None` if it draws nothing."""
    lines = [line.strip() for line in text.splitlines()]
    pairs = list(zip(lines[0::2], lines[1::2], strict=False))
    points: list[tuple[float, float]] = []
    kind = ""
    values: dict[int, list[float]] = {}
    for code, value in [*pairs, ("0", "EOF")]:
        if code == "0":
            if kind not in ("", "SECTION", "ENDSEC", "EOF", "SEQEND"):
                points += _entity_points(kind, values)
            kind, values = value, {}
        elif code.isdigit() and int(code) in (10, 11, 20, 21, 40, 50, 51):
            values.setdefault(int(code), []).append(float(value))
    if not points:
        return None
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return max(xs) - min(xs), max(ys) - min(ys)
