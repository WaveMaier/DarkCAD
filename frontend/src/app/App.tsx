import { CoreStateHint } from "@/features/darkcad/components/CoreStateHint";
import { AppLayout } from "@/shared/layout/AppLayout";

/** The app frame with the hint line for the state of the core. */
export default function App() {
  return (
    <AppLayout brand="DarkCAD">
      <CoreStateHint />
    </AppLayout>
  );
}
