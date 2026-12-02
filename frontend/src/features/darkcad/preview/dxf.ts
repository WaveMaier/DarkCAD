// A DXF drawing (2D) as paths of an SVG: LINE, CIRCLE, ARC, LWPOLYLINE and POLYLINE, as in the
// template. What it does not know is counted, never guessed.

type Point = [number, number];

interface Entity {
  type: string;
  points: Point[];
  end?: Point;
  radius?: number;
  from?: number;
  to?: number;
  flag?: number;
}

export interface Drawing {
  paths: string[];
  /** The view box that holds everything, with a margin. Y points down, as in SVG. */
  viewBox: string;
  /** Entities of a kind the preview does not know. */
  unknown: number;
}

// How a group code of an entity is taken up.
const TAKE: Record<number, (entity: Entity, value: number) => void> = {
  10: (e, v) => void e.points.push([v, 0]),
  20: (e, v) => {
    const last = e.points.at(-1);
    if (last) last[1] = v;
  },
  11: (e, v) => void (e.end = [v, 0]),
  21: (e, v) => {
    if (e.end) e.end[1] = v;
  },
  40: (e, v) => void (e.radius = v),
  50: (e, v) => void (e.from = v),
  51: (e, v) => void (e.to = v),
  70: (e, v) => void (e.flag = v),
};

/** Reads the pairs of group code and value of a DXF and keeps the entities of the section ENTITIES. */
class EntityReader {
  readonly entities: Entity[] = [];
  private current: Entity | null = null;
  private inEntities = false;
  private sectionStarts = false;

  take(code: number, value: string): void {
    if (code === 0) this.begin(value);
    else if (this.sectionStarts && code === 2) this.nameSection(value);
    else if (this.current) TAKE[code]?.(this.current, parseFloat(value));
  }

  /** Group code 0 begins something new: a section, its end, or the next entity. */
  private begin(kind: string): void {
    this.end();
    this.sectionStarts = kind === "SECTION";
    if (kind === "ENDSEC") this.inEntities = false;
    this.current = this.inEntities ? { type: kind, points: [] } : null;
  }

  private nameSection(name: string): void {
    this.inEntities = name === "ENTITIES";
    this.sectionStarts = false;
  }

  end(): void {
    if (this.current) this.entities.push(this.current);
    this.current = null;
  }
}

/** The entities of the section ENTITIES, in the order of the file. */
function readEntities(text: string): Entity[] {
  const lines = text.split(/\r?\n/);
  const reader = new EntityReader();
  for (let i = 0; i + 1 < lines.length; i += 2) {
    reader.take(parseInt(lines[i] ?? "", 10), (lines[i + 1] ?? "").trim());
  }
  reader.end();
  return reader.entities;
}

/** A POLYLINE with its VERTEX entities becomes one polyline. */
function joined(entities: Entity[]): Entity[] {
  const list: Entity[] = [];
  for (const entity of entities) {
    if (entity.type === "POLYLINE") list.push({ type: "LWPOLYLINE", points: [], flag: entity.flag });
    else if (entity.type === "VERTEX") {
      const last = list.at(-1);
      if (last?.type === "LWPOLYLINE") last.points.push(...entity.points);
    } else if (entity.type !== "SEQEND") list.push(entity);
  }
  return list;
}

const at = (p: Point) => `${p[0]} ${p[1]}`;
const radians = (degrees: number) => (degrees * Math.PI) / 180;

interface Drawn {
  path: string;
  /** Points that span everything the path reaches. */
  reach: Point[];
}

const around = (centre: Point, r: number): Point[] => [[centre[0] - r, centre[1] - r], [centre[0] + r, centre[1] + r]];

// How an entity is drawn; undefined where its data is not complete.
const DRAW: Record<string, (entity: Entity) => Drawn | undefined> = {
  LINE: ({ points: [start], end }) => (start && end ? { path: `M${at(start)}L${at(end)}`, reach: [start, end] } : undefined),
  CIRCLE: ({ points: [c], radius: r }) =>
    c && r ? { path: `M${c[0] - r} ${c[1]}a${r} ${r} 0 1 0 ${2 * r} 0a${r} ${r} 0 1 0 ${-2 * r} 0`, reach: around(c, r) } : undefined,
  ARC: ({ points: [c], radius: r, from = 0, to = 0 }) => {
    if (!c || !r) return undefined;
    const sweep = (((to - from) % 360) + 360) % 360;
    const point = (angle: number) => `${c[0] + r * Math.cos(radians(angle))} ${c[1] + r * Math.sin(radians(angle))}`;
    return { path: `M${point(from)}A${r} ${r} 0 ${sweep > 180 ? 1 : 0} 1 ${point(to)}`, reach: around(c, r) };
  },
  LWPOLYLINE: ({ points, flag = 0 }) =>
    points.length > 1 ? { path: `M${points.map(at).join("L")}${flag & 1 ? "Z" : ""}`, reach: points } : undefined,
};

/** The drawing of a DXF text; null if it holds no line the preview knows. */
export function drawingOf(text: string): Drawing | null {
  const drawn: Drawn[] = [];
  let unknown = 0;
  for (const entity of joined(readEntities(text))) {
    const one = DRAW[entity.type]?.(entity);
    if (one) drawn.push(one);
    else unknown += 1;
  }
  if (drawn.length === 0) return null;
  const reach = drawn.flatMap((one) => one.reach);
  const xs = reach.map((p) => p[0]);
  const ys = reach.map((p) => p[1]);
  const [left, right, bottom, top] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
  const width = right - left || 1;
  const height = top - bottom || 1;
  const margin = Math.max(width, height) * 0.08;
  // DXF counts y upwards, SVG downwards: the drawing is mirrored, so the box starts at -top.
  const viewBox = `${left - margin} ${-top - margin} ${width + 2 * margin} ${height + 2 * margin}`;
  return { paths: drawn.map((one) => one.path), viewBox, unknown };
}
