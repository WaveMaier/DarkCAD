import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "@/app/App";
import { gateway, topics } from "@/core/realtime";
import { startDarkcadAdapter } from "@/features/darkcad/api/darkcadAdapter";

// The adapter listens before the one connection opens, so no state arrives unheard.
startDarkcadAdapter(topics);
gateway.connect();

createRoot(document.getElementById("root")!).render(
  <StrictMode><App /></StrictMode>,
);
