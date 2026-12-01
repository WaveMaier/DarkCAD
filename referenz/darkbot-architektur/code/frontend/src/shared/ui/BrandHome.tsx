import { Link } from "react-router-dom";
import "./brand-home.css";

// The top left of every program page (operator 24.11.2026): always "DarkBot", a click leads to the dashboard "/".
// Built once, used by Sniper, Project 0 and DarkNode.

export function BrandHome({ testId }: { testId: string }) {
  return <Link to="/" className="brand brand-home" aria-label="DarkBot dashboard" data-testid={testId}><strong>DarkBot</strong></Link>;
}
