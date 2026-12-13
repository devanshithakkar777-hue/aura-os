import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import { AuraProvider } from "./lib/store";
import { ExperienceProvider } from "./experience/ExperienceProvider";
import "./index.css";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <AuraProvider>
      <ExperienceProvider>
        <App />
      </ExperienceProvider>
    </AuraProvider>
  </StrictMode>,
);
