import { useState } from "react";
import { TopicId } from "@/core/realtime";
import { useTopic } from "@/core/realtime/hooks";
import { AppLayout } from "@/shared/layout/AppLayout";
import { Icon, type IconName } from "@/shared/ui/graphite/Icon";
import { AI_WINDOW_PATH } from "../ai/AiWindow";
import { connectFreecad } from "../api/darkcadAdapter";
import type { RevisionDetail, RevisionRef } from "../model";
import { useDarkcadStore } from "../store/darkcadStore";
import { CoreStateHint } from "./CoreStateHint";
import { NewProjectDrawer } from "./NewProjectDrawer";
import { PreviewWindow, type ShownFile } from "../preview/PreviewWindow";
import { ProjectsPage } from "./ProjectsPage";
import { RevisionDrawer } from "./RevisionDrawer";
import { RulesPage } from "./RulesPage";
import { SettingsPage } from "./SettingsPage";
import { UiProvider, useUi } from "./ui";
import { UnlockWindow } from "./UnlockWindow";
import "./darkcad.css";

type Area = "projects" | "rules" | "settings";
const AREAS: { area: Area; label: string; icon: IconName }[] = [
  { area: "projects", label: "Projekte", icon: "folder" },
  { area: "rules", label: "Regeln", icon: "list" },
  { area: "settings", label: "Settings", icon: "gear" },
];
// What lies over the page: the drawer of a new project or of a revision.
type Opened = { new: number } | { revision: RevisionRef } | null;

/** "✦ AI": opens the AI window, or brings it forward. It is one window, whoever opens it. */
function AiButton() {
  return (
    <button type="button" className="round dc-ai-open" title="DarkCAD AI" aria-label="DarkCAD AI" onClick={() => window.open(AI_WINDOW_PATH, "darkcad-ai", "width=1300,height=900")}>
      ✦ AI
    </button>
  );
}

/** "MCP verbinden": starts FreeCAD if needed and checks the connection, once per click. */
function ConnectButton({ connecting, onConnect }: { connecting: boolean; onConnect: () => void }) {
  const { fresh } = useUi();
  const connected = useDarkcadStore((s) => s.connection.freecadConnected);
  if (connected) return <span className="badge good">FreeCAD verbunden</span>;
  if (connecting) return <span className="badge">FreeCAD startet …</span>;
  return <button className="btn primary" disabled={!fresh} onClick={onConnect}><Icon name="plug" small />MCP verbinden</button>;
}

/** The drawer that is open, and over it the preview of a file or the window to unlock. */
function Overlays({ opened, setOpened }: { opened: Opened; setOpened: (opened: Opened) => void }) {
  const [shown, setShown] = useState<ShownFile | null>(null);
  const [unlocking, setUnlocking] = useState<RevisionDetail | null>(null);
  const close = () => setOpened(null);
  const open = (revision: RevisionRef) => setOpened({ revision });
  const show = (detail: RevisionDetail, area: ShownFile["area"], name: string) =>
    setShown({ revision: detail.ref, folder: detail.folder, area, name });
  return (
    <>
      {opened !== null && "new" in opened && <NewProjectDrawer nextNumber={opened.new} onClose={close} onCreated={open} />}
      {opened !== null && "revision" in opened && (
        <RevisionDrawer revision={opened.revision} onClose={close} onOpen={open} onShow={show} onUnlock={setUnlocking} />
      )}
      {shown && <PreviewWindow file={shown} onClose={() => setShown(null)} />}
      {unlocking && <UnlockWindow detail={unlocking} onClose={() => setUnlocking(null)} />}
    </>
  );
}

function Pages() {
  const { run } = useUi();
  const [area, setArea] = useState<Area>("projects");
  const [opened, setOpened] = useState<Opened>(null);
  const [connecting, setConnecting] = useState(false);
  // Held for the whole life of the app: every page shows what these topics report.
  useTopic(TopicId.DARKCAD_PROJECTS);
  useTopic(TopicId.DARKCAD_RULES);
  useTopic(TopicId.DARKCAD_CONNECTION);
  useTopic(TopicId.DARKCAD_CLIENTS);

  const connect = async () => {
    setConnecting(true);
    await run(() => connectFreecad(null));
    setConnecting(false);
  };
  const nav = AREAS.map(({ area: one, label, icon }) => (
    <button
      key={one}
      className={area === one ? "selected" : ""}
      aria-current={area === one ? "page" : undefined}
      onClick={() => {
        setOpened(null);
        setArea(one);
      }}
    >
      <Icon name={icon} />{label}
    </button>
  ));

  return (
    <>
      <AppLayout
        brand="DarkCAD"
        nav={nav}
        area={AREAS.find((one) => one.area === area)?.label}
        topRight={
          <>
            <ConnectButton connecting={connecting} onConnect={() => void connect()} />
            <AiButton />
          </>
        }
      >
        <CoreStateHint />
        {area === "projects" && <ProjectsPage onNew={(next) => setOpened({ new: next })} onOpen={(revision) => setOpened({ revision })} />}
        {area === "rules" && <RulesPage />}
        {area === "settings" && <SettingsPage connecting={connecting} />}
      </AppLayout>
      <Overlays opened={opened} setOpened={setOpened} />
    </>
  );
}

/** The interface of DarkCAD: the pages Projekte, Regeln and Settings after the design template. */
export function DarkcadApp() {
  return (
    <UiProvider>
      <Pages />
    </UiProvider>
  );
}
