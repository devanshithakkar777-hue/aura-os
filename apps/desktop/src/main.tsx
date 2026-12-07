import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import { AuraProvider } from "./lib/store";
import "./index.css";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <AuraProvider>
      <App />
    </AuraProvider>
  </StrictMode>,
);
