import type { ReactNode } from "react";

/** The hint box of the stylesheet (.notice in v8.css), announced as a status. */
export function Notice({ children }: { children: ReactNode }) {
  return <div className="notice" role="status">{children}</div>;
}
