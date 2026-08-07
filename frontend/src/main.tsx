import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import { AdminKeyProvider } from "./adminKey";
import "./index.css";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <AdminKeyProvider>
      <App />
    </AdminKeyProvider>
  </StrictMode>,
);