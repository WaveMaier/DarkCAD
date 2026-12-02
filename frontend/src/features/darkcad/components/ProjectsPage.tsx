import { useState, type KeyboardEvent } from "react";
import { Icon } from "@/shared/ui/graphite/Icon";
import { loadProjects } from "../api/darkcadAdapter";
import { RUBRIKEN, dateText, type ProjectRow, type RevisionRef } from "../model";
import { useDarkcadStore } from "../store/darkcadStore";
import { useLoaded, useUi } from "./ui";

// How many projects one query asks for. The list grows by this number on request.
const PAGE = 200;

const onEnter = (action: () => void) => (event: KeyboardEvent) => {
  if (event.key === "Enter") action();
};

const LockBadge = () => <span className="badge" title="CAD Lock"><Icon name="lock" small />CAD Lock</span>;

interface ProjectRowsProps {
  project: ProjectRow;
  open: boolean;
  onToggle: () => void;
  onOpen: (ref: RevisionRef) => void;
}

/** One project of the tree: its own row, and below it its revisions while it is open. */
function ProjectRows({ project, open, onToggle, onOpen }: ProjectRowsProps) {
  const changed = Math.max(...project.revisions.map((r) => r.changed));
  return (
    <>
      <tr data-open tabIndex={0} aria-expanded={open} onClick={onToggle} onKeyDown={onEnter(onToggle)}>
        <td className="mono"><span className="dc-chev"><Icon name="chev" small /></span>{project.number}_{project.name}</td>
        <td className="muted">{dateText(changed)}</td>
      </tr>
      {open && project.revisions.map((revision) => {
        const show = () => onOpen({ project: project.number, revision: revision.number });
        return (
          <tr key={revision.number} data-open tabIndex={0} onClick={show} onKeyDown={onEnter(show)}>
            <td className="mono dc-rev">{revision.identifier}{revision.locked && <> <LockBadge /></>}</td>
            <td className="muted">{dateText(revision.changed)}</td>
          </tr>
        );
      })}
    </>
  );
}

interface ProjectsPageProps {
  onNew: (nextNumber: number) => void;
  onOpen: (ref: RevisionRef) => void;
}

/** The overview: per Rubrik a tree of projects and their revisions, as they lie in the storage. */
export function ProjectsPage({ onNew, onOpen }: ProjectsPageProps) {
  const { fresh } = useUi();
  const version = useDarkcadStore((s) => s.projectsVersion);
  const [limit, setLimit] = useState(PAGE);
  const [opened, setOpened] = useState<ReadonlySet<number>>(new Set());
  const list = useLoaded(() => loadProjects(limit), [version, limit]);
  const projects = list?.projects ?? [];
  const groups = RUBRIKEN.map((rubrik) => ({ rubrik, rows: projects.filter((p) => p.rubrik === rubrik) })).filter((g) => g.rows.length > 0);
  const toggle = (number: number) => {
    const next = new Set(opened);
    if (!next.delete(number)) next.add(number);
    setOpened(next);
  };
  // The newest project comes first, and numbers run over all projects.
  const nextNumber = (projects[0]?.number ?? 0) + 1;

  return (
    <>
      <div className="heading">
        <h1>Projekte</h1>
        <div className="actions">
          <button className="btn primary" disabled={!fresh} onClick={() => onNew(nextNumber)}><Icon name="plus" small />Neues Projekt</button>
        </div>
      </div>
      {groups.length === 0 && <div className="card"><div className="empty">Noch keine Projekte.</div></div>}
      {groups.map((group) => (
        <div className="card dc-group" key={group.rubrik}>
          <div className="topline"><h2>{group.rubrik}</h2></div>
          <div className="table-wrap">
            <table className="dc-proj">
              <thead><tr><th>Projekt</th><th>Geändert</th></tr></thead>
              <tbody>
                {group.rows.map((project) => (
                  <ProjectRows
                    key={project.number}
                    project={project}
                    open={opened.has(project.number)}
                    onToggle={() => toggle(project.number)}
                    onOpen={onOpen}
                  />
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ))}
      {list !== null && projects.length < list.total && (
        <div className="dc-more">
          <button className="btn quiet" onClick={() => setLimit(limit + PAGE)}>Weitere Projekte ({list.total - projects.length})</button>
        </div>
      )}
    </>
  );
}
