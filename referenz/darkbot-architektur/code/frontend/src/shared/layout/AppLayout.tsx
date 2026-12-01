import { Outlet } from "react-router-dom";
import "./layout.css";

// The old app navigation bar is gone from every page (operator 20.11.2026): the overview "/" opens the
// programs through its cards; Project 0, Sniper and DarkNode each lead back to DarkBot with their path line.
export function AppLayout() {
  return (
    <div className="app-shell">
      <main className="app-main"><Outlet /></main>
    </div>
  );
}
