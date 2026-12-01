import type { ReactNode } from "react";
import "../ui/graphite/v8.css";

/** The app frame of the design template: sidebar with the brand, top bar with the path, content. */
export function AppLayout({ brand, children }: { brand: string; children: ReactNode }) {
  return (
    <div className="layout">
      <aside className="sidebar">
        <div className="brand">
          <div className="brandmark">{brand.charAt(0)}</div>
          <div><strong>{brand}</strong></div>
        </div>
      </aside>
      <div className="main">
        <header className="top">
          <div className="path"><span>{brand}</span></div>
        </header>
        <main className="wrap">{children}</main>
      </div>
    </div>
  );
}
