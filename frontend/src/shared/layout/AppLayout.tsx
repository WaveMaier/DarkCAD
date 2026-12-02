import type { ReactNode } from "react";
import { Icon } from "../ui/graphite/Icon";
import "../ui/graphite/v8.css";

interface AppLayoutProps {
  brand: string;
  /** The buttons of the areas, in the sidebar. */
  nav?: ReactNode;
  /** The name of the area that is shown, behind the brand in the path. */
  area?: string;
  /** What stands at the right end of the top bar. */
  topRight?: ReactNode;
  children: ReactNode;
}

/** The app frame of the design template: sidebar with brand and areas, top bar with the path, content. */
export function AppLayout({ brand, nav, area, topRight, children }: AppLayoutProps) {
  return (
    <div className="layout">
      <aside className="sidebar">
        <div className="brand">
          <div className="brandmark">{brand.charAt(0)}</div>
          <div><strong>{brand}</strong></div>
        </div>
        <nav className="nav" aria-label="Bereiche">{nav}</nav>
      </aside>
      <div className="main">
        <header className="top">
          <div className="path">
            <span>{brand}</span>
            {area && <><Icon name="chev" small /><strong>{area}</strong></>}
          </div>
          <div className="top-right">{topRight}</div>
        </header>
        <main className="wrap">{children}</main>
      </div>
    </div>
  );
}
