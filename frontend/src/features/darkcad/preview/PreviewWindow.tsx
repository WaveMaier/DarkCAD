import { useEffect, useRef, useState } from "react";
import { fileAddress } from "../api/darkcadAdapter";
import { extensionOf, type FileArea, type RevisionRef } from "../model";
import { Window } from "../components/ui";
import { drawingOf, type Drawing } from "./dxf";

const AREA_FOLDER: Record<FileArea, string> = { inputs: "Inputs", freecad: "FreeCAD", outputs: "Outputs" };
const IMAGES = ["png", "jpg", "jpeg", "gif", "webp"];

export interface ShownFile {
  revision: RevisionRef;
  /** The folder of the revision in the storage, for the line above the file name. */
  folder: string;
  area: FileArea;
  name: string;
}

const Message = ({ children }: { children: string }) => <div className="dc-win-msg">{children}</div>;

async function contentOf(address: string): Promise<Response> {
  const response = await fetch(address, { credentials: "same-origin", cache: "no-store" });
  if (!response.ok) throw new Error((await response.text()) || `HTTP ${response.status}`);
  return response;
}

const reasonOf = (failed: unknown) => `Vorschau nicht möglich: ${failed instanceof Error ? failed.message : String(failed)}`;

/** A STEP file in 3D. The model of FreeCAD comes as STEP too, made by FreeCAD itself. */
function StepPreview({ address }: { address: string }) {
  const host = useRef<HTMLDivElement>(null);
  const [message, setMessage] = useState("Lade Vorschau …");
  useEffect(() => {
    let end: (() => void) | null = null;
    let closed = false;
    const show = async () => {
      // The 3D libraries are loaded when the first model is shown, not with the app.
      const [{ showStep }, response] = await Promise.all([import("./stepView"), contentOf(address)]);
      const content = await response.arrayBuffer();
      if (closed || host.current === null) return;
      end = await showStep(content, host.current);
      if (closed) end();
      else setMessage("");
    };
    show().catch((failed: unknown) => setMessage(reasonOf(failed)));
    return () => {
      closed = true;
      end?.();
    };
  }, [address]);
  return (
    <div className="dc-win-body" ref={host}>
      {message && <Message>{message}</Message>}
    </div>
  );
}

function DxfPreview({ address }: { address: string }) {
  const [drawing, setDrawing] = useState<Drawing | null>(null);
  const [message, setMessage] = useState("Lade Vorschau …");
  useEffect(() => {
    let closed = false;
    contentOf(address)
      .then((response) => response.text())
      .then((text) => {
        if (closed) return;
        const drawn = drawingOf(text);
        setDrawing(drawn);
        setMessage(drawn ? "" : "Keine Linien in der DXF-Datei.");
      })
      .catch((failed: unknown) => setMessage(reasonOf(failed)));
    return () => {
      closed = true;
    };
  }, [address]);
  return (
    <div className="dc-win-body">
      {message && <Message>{message}</Message>}
      {drawing && (
        <svg className="dc-dxf" viewBox={drawing.viewBox} preserveAspectRatio="xMidYMid meet">
          <g transform="scale(1,-1)" fill="none" stroke="currentColor">
            {drawing.paths.map((path, index) => <path key={index} d={path} strokeWidth="1.3" vectorEffect="non-scaling-stroke" />)}
          </g>
        </svg>
      )}
      {drawing !== null && drawing.unknown > 0 && <div className="dc-win-note">{drawing.unknown} Elemente ohne Vorschau</div>}
    </div>
  );
}

function Body({ file, address }: { file: ShownFile; address: string }) {
  const extension = extensionOf(file.name);
  if (file.area === "freecad" || extension === "step" || extension === "stp") return <StepPreview address={address} />;
  if (extension === "dxf") return <DxfPreview address={address} />;
  if (extension === "pdf") return <div className="dc-win-body"><iframe src={address} title={file.name} /></div>;
  if (IMAGES.includes(extension)) return <div className="dc-win-body"><img src={address} alt={file.name} /></div>;
  return <div className="dc-win-body"><Message>{`Für .${extension} gibt es noch keine Vorschau.`}</Message></div>;
}

/** The preview of one file of a revision: STEP in 3D, DXF in 2D, PDF and pictures as they are. */
export function PreviewWindow({ file, onClose }: { file: ShownFile; onClose: () => void }) {
  const address = fileAddress(file.revision, file.area, file.name);
  return (
    <Window caps={`${file.folder}${AREA_FOLDER[file.area]}/`} title={file.name} onClose={onClose}>
      <Body file={file} address={address} />
    </Window>
  );
}
