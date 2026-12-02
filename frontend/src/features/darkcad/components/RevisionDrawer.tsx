import { useRef, useState, type ReactNode } from "react";
import { Icon } from "@/shared/ui/graphite/Icon";
import { addInput, createRevision, loadHistory, loadRevision, lockRevision, openInFreecad } from "../api/darkcadAdapter";
import { dateText, extensionOf, historyLine, sizeText, type FileArea, type FileRow, type RevisionDetail, type RevisionRef } from "../model";
import { useDarkcadStore } from "../store/darkcadStore";
import { RuleList } from "./RuleList";
import { Drawer, Window, useLoaded, useUi } from "./ui";

// How many entries of the history one query asks for. The list grows by this number on request.
const HISTORY_PAGE = 50;
const OUTPUTS_BADGE = { NONE: "", CURRENT: "", OUTDATED: "veraltet", CHANGED: "verändert" } as const;
// Why CAD Lock is not offered yet, by the state of the report.
const LOCK_HINT = {
  NONE: "Erst prüfen lassen: Für diesen Stand liegt kein Prüfbericht vor.",
  OUTDATED: "Der Prüfbericht ist veraltet. Erst neu prüfen lassen.",
  VALID: "",
} as const;

const Section = ({ title, extra, children }: { title: string; extra?: ReactNode; children: ReactNode }) => (
  <div className="dc-sec">
    <div className="topline"><h2>{title}</h2>{extra}</div>
    {children}
  </div>
);

function Files({ files, onShow }: { files: FileRow[]; onShow: (name: string) => void }) {
  if (files.length === 0) return <div className="dc-none">leer</div>;
  return (
    <>
      {files.map((file) => {
        const solid = ["step", "stp", "fcstd"].includes(extensionOf(file.name));
        return (
          <button className="dc-file" key={file.name} title="Vorschau öffnen" onClick={() => onShow(file.name)}>
            <Icon name={solid ? "cube" : "file"} small />
            <span className="name">{file.name}</span>
            <small>{sizeText(file.size)}</small>
          </button>
        );
      })}
    </>
  );
}

function History({ revision, version }: { revision: RevisionRef; version: string }) {
  const [limit, setLimit] = useState(HISTORY_PAGE);
  const page = useLoaded(() => loadHistory(revision, limit), [revision.project, revision.revision, version, limit]);
  if (page === null || page.entries.length === 0) return <div className="dc-none">Noch keine Historie.</div>;
  return (
    <>
      {page.entries.length < page.total && (
        <button className="btn sm quiet" onClick={() => setLimit(limit + HISTORY_PAGE)}>Ältere Einträge ({page.total - page.entries.length})</button>
      )}
      {page.entries.map((entry, index) => (
        <div className="tile" key={index}>
          <div className="grow">
            <span className="caps">{entry.who} · {dateText(entry.time)}</span>
            <p className="dc-history">{historyLine(entry)}</p>
          </div>
        </div>
      ))}
    </>
  );
}

/** Before CAD Lock: what the report found not fulfilled or not checkable. The user decides. */
function LockConfirm({ detail, onConfirm, onClose }: { detail: RevisionDetail; onConfirm: () => void; onClose: () => void }) {
  return (
    <Window caps="CAD Lock" title="Der Prüfbericht hat offene Punkte" small onClose={onClose}>
      <div className="dc-win-pad">
        <ul className="dc-points">
          {detail.openPoints.map((point) => (
            <li key={`${point.rules}-${point.number}`}>
              <strong>{point.rules} {point.number}: {point.result}</strong>
              <p>{point.rule}</p>
              <p>{point.reason}{point.measured && ` (${point.measured})`}</p>
            </li>
          ))}
        </ul>
      </div>
      <div className="dc-win-foot">
        <button className="btn quiet" onClick={onClose}>Abbrechen</button>
        <button className="btn primary" autoFocus onClick={onConfirm}><Icon name="lock" small />Trotzdem sperren</button>
      </div>
    </Window>
  );
}

interface FootProps {
  detail: RevisionDetail;
  locking: boolean;
  onOpenInFreecad: () => void;
  onNewRevision: () => void;
  onLock: () => void;
  onUnlock: () => void;
}

/** What the user can do with the revision: a locked one is unlocked, an open one worked on and locked. */
function Foot({ detail, locking, onOpenInFreecad, onNewRevision, onLock, onUnlock }: FootProps) {
  const { fresh } = useUi();
  const lockHint = LOCK_HINT[detail.report];
  const newRevision = (
    <button className="btn quiet" disabled={!fresh} onClick={onNewRevision}><Icon name="plus" small />Neue Revision</button>
  );
  if (detail.locked) {
    return (
      <>
        {newRevision}
        <button className="btn primary" disabled={!fresh} onClick={onUnlock}><Icon name="unlock" small />Entsperren</button>
      </>
    );
  }
  return (
    <>
      <button className="btn quiet" disabled={!fresh} onClick={onOpenInFreecad}><Icon name="play" small />In FreeCAD öffnen</button>
      {newRevision}
      <button className="btn primary" disabled={!fresh || locking || Boolean(lockHint)} title={lockHint || undefined} onClick={onLock}>
        <Icon name="lock" small />{locking ? "Erzeuge …" : "CAD Lock"}
      </button>
    </>
  );
}

interface RevisionDrawerProps {
  revision: RevisionRef;
  onClose: () => void;
  /** Opens another revision of the project in this drawer. */
  onOpen: (ref: RevisionRef) => void;
  onShow: (detail: RevisionDetail, area: FileArea, name: string) => void;
  onUnlock: (detail: RevisionDetail) => void;
}

/** One revision: its files, its project rules, its history, and what the user can do with it. */
export function RevisionDrawer({ revision, onClose, onOpen, onShow, onUnlock }: RevisionDrawerProps) {
  const { run, say, fresh } = useUi();
  const version = useDarkcadStore((s) => s.projectsVersion);
  // The report counts for the rules of all projects as well: a change there outdates it.
  const rulesVersion = useDarkcadStore((s) => s.rulesVersion);
  const [asked, setAsked] = useState(0);
  const [locking, setLocking] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const picker = useRef<HTMLInputElement>(null);
  const detail = useLoaded(() => loadRevision(revision), [revision.project, revision.revision, version, rulesVersion, asked]);
  if (detail === null) {
    return <Drawer caps="Projekt" title="…" onClose={onClose}><div className="dc-none">Lade …</div></Drawer>;
  }
  const ref = detail.ref;
  const again = () => setAsked(asked + 1);

  const lock = async () => {
    setConfirming(false);
    setLocking(true);
    await run(() => lockRevision(ref, detail.version), "CAD Lock: Outputs erzeugt, Revision gesperrt");
    setLocking(false);
    again();
  };
  const addFiles = async (files: FileList | null) => {
    for (const file of Array.from(files ?? [])) await run(() => addInput(ref, file), "");
    again();
  };
  const newRevision = async () => {
    try {
      const result = await createRevision(ref);
      say(result.accepted ? `Angelegt: ${result.result}/` : result.text);
      // The core names what is new: Projects/<Rubrik>/<Nr>_<Name>/Rev<N>.0.
      const number = Number(/Rev(\d+)\.0$/.exec(result.result)?.[1] ?? 0);
      if (result.accepted) onOpen({ project: ref.project, revision: number });
    } catch {
      say("Der Befehl hat den Kern nicht erreicht.");
    }
  };

  const badge = OUTPUTS_BADGE[detail.outputsState];
  const foot = (
    <Foot
      detail={detail}
      locking={locking}
      onOpenInFreecad={() => void run(() => openInFreecad(ref)).then(again)}
      onNewRevision={() => void newRevision()}
      onLock={() => (detail.openPoints.length > 0 ? setConfirming(true) : void lock())}
      onUnlock={() => onUnlock(detail)}
    />
  );

  return (
    <Drawer
      caps={detail.rubrik}
      title={detail.identifier}
      extra={detail.locked && <span className="badge"><Icon name="lock" small />CAD Lock</span>}
      foot={foot}
      onClose={onClose}
    >
      <Section
        title="Inputs"
        extra={!detail.locked && (
          <button className="btn sm quiet" disabled={!fresh} onClick={() => picker.current?.click()}><Icon name="plus" small />Datei</button>
        )}
      >
        <Files files={detail.inputs} onShow={(name) => onShow(detail, "inputs", name)} />
        <input
          type="file"
          multiple
          hidden
          ref={picker}
          onChange={(event) => {
            void addFiles(event.target.files);
            event.target.value = "";
          }}
        />
      </Section>
      <Section title="FreeCAD">
        <Files files={detail.model ? [detail.model] : []} onShow={(name) => onShow(detail, "freecad", name)} />
      </Section>
      <Section title="Outputs" extra={badge && <span className="badge warn">{badge}</span>}>
        <Files files={detail.outputs} onShow={(name) => onShow(detail, "outputs", name)} />
      </Section>
      <Section title="Projektregeln">
        <RuleList scope={{ project: ref }} list={detail.rules} canEdit={!detail.locked} onChanged={again} />
      </Section>
      <Section title="Historie">
        <History revision={ref} version={`${version}/${asked}`} />
      </Section>
      {confirming && <LockConfirm detail={detail} onConfirm={() => void lock()} onClose={() => setConfirming(false)} />}
    </Drawer>
  );
}
