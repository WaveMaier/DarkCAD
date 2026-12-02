import { AI_WINDOW_PATH, AiWindow } from "@/features/darkcad/ai/AiWindow";
import { DarkcadApp } from "@/features/darkcad/components/DarkcadApp";

/** The app shows one feature: DarkCAD. Its AI window is a page of its own, in a window of its own. */
export default function App() {
  return window.location.pathname === AI_WINDOW_PATH ? <AiWindow /> : <DarkcadApp />;
}
