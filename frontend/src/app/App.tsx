import { CoreStateHint } from "@/features/darkcad/components/CoreStateHint";
import { AppLayout } from "@/shared/layout/AppLayout";

export default function App() {
  return (
    <AppLayout brand="DarkCAD">
      <CoreStateHint />
    </AppLayout>
  );
}
