import { Suspense, lazy, useMemo } from "react";
import { createBrowserRouter, useLocation, type RouteObject } from "react-router-dom";
import { AppLayout } from "@/shared/layout/AppLayout";
import { FeatureBoundary } from "@/shared/ui/FeatureBoundary";
import { TopicId } from "@/core/realtime";
import { PROJECT_REGISTRY, darknodeRegistration } from "./projectRegistry";
import RouteError from "./RouteError";
import { RouteTopics } from "./RouteTopics";

// Routen werden aus der Registry erzeugt. Jede Projektseite: eigener Lazy-Chunk,
// eigene Error Boundary, eigene Basis-Topics. URLs bleiben /, /project-0, /bsc, /darknode.

function PageFallback() {
  return <div className="p-6 text-sm text-muted-foreground">Loading…</div>;
}

type RegistryEntry = (typeof PROJECT_REGISTRY)[number];

function RouteShell({ reg }: { reg: RegistryEntry }) {
  const { pathname } = useLocation();
  const Page = reg.page;
  return (
    <FeatureBoundary name={reg.label} resetKey={pathname}>
      <Suspense fallback={<PageFallback />}>
        <RouteTopics topics={reg.topics.base}>
          <Page />
        </RouteTopics>
      </Suspense>
    </FeatureBoundary>
  );
}

function toRoute(reg: RegistryEntry): RouteObject {
  const element = <RouteShell reg={reg} />;
  return reg.route === "/" ? { index: true, element } : { path: reg.route.replace(/^\//, ""), element };
}

// The Darkma window (operator 21.11.2026 §13A.4, one agent for every program 23.11.2026 §13A.6): its own
// kind of route, outside the program pages, opened by every page's "✦ AI" with window.open. It holds the AI
// service's topics (today Sniper's base topics) and, opened from DarkNode, DarkNode's base and optimizer topics;
// from DarkNode's Training or Builder it shows DarkNode's Optimization tab (DN-D23).
const DarkmaWindow = lazy(() => import("@/features/bsc/ai/DarkmaWindow"));
const DarkNodeOptimization = lazy(() => import("@/features/darknode/optimizer/OptimizationTab"));
const BSC_TOPICS = PROJECT_REGISTRY.find((r) => r.key === "bsc")?.topics.base ?? [];
const DARKNODE_TOPICS = [...darknodeRegistration.topics.base, TopicId.DARKNODE_OPTIMIZER_STATE];
function DarkmaRoute() {
  const q = new URLSearchParams(useLocation().search);
  const darknode = q.get("program") === "darknode", area = q.get("area") ?? "";
  const topics = useMemo(() => darknode ? [...BSC_TOPICS, ...DARKNODE_TOPICS] : BSC_TOPICS, [darknode]);
  const optimization = darknode && (area === "training" || area === "indicators")
    ? <Suspense fallback={<PageFallback />}><DarkNodeOptimization area={area} subjectId={q.get("module") ?? ""} blockId={q.get("block") ?? ""} name={q.get("name") ?? ""} /></Suspense> : undefined;
  return <RouteTopics topics={topics}><DarkmaWindow optimization={optimization} /></RouteTopics>;
}
const windowRoutes: RouteObject[] = [{
  path: "ai",
  element: <FeatureBoundary name="Darkma" resetKey="ai"><Suspense fallback={<PageFallback />}><DarkmaRoute /></Suspense></FeatureBoundary>,
}];

export const router = createBrowserRouter([
  {
    path: "/",
    element: <AppLayout />,
    errorElement: <RouteError />,
    children: [...PROJECT_REGISTRY.map(toRoute), ...windowRoutes],
  },
]);
