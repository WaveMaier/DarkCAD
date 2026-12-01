import type { ReactNode } from "react";
import "./notice.css";

export function Notice({ children }: { children: ReactNode }) {
  return <p className="g-note" role="status">{children}</p>;
}
