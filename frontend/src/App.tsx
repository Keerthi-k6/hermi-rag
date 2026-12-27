import { useSyncExternalStore } from "react";
import { ChatPage } from "./components/ChatPage";
import { EvalsPage } from "./components/EvalsPage";
import { MockLabel } from "./components/MockLabel";
import { Notice } from "./components/Notice";
import { OFFLINE_MESSAGE } from "./lib/api";
import { useChat } from "./state/useChat";
import { useHealth } from "./state/useHealth";

function subscribeToHash(onChange: () => void): () => void {
  window.addEventListener("hashchange", onChange);
  return () => window.removeEventListener("hashchange", onChange);
}

export function App() {
  const hash = useSyncExternalStore(subscribeToHash, () => window.location.hash);
  const page = hash === "#/evals" ? "evals" : "chat";
  const { health, offline, check, reportConnectivity } = useHealth();
  // Held here so that conversations and running answers survive a visit to the evals page.
  const chat = useChat(reportConnectivity);

  return (
    <div className="app">
      <header className="masthead">
        <h1 className="masthead__name">Data RAG Agent</h1>
        <nav className="masthead__nav" aria-label="Main">
          <a href="#/" aria-current={page === "chat" ? "page" : undefined}>
            Chat
          </a>
          <a href="#/evals" aria-current={page === "evals" ? "page" : undefined}>
            Evals
          </a>
        </nav>
        {/* The evals page labels its report itself, since another model may have produced it. */}
        {page === "chat" && health?.is_mock && <MockLabel />}
      </header>
      {offline && (
        <Notice tone="error" title="Backend offline" action={{ label: "Check again", onClick: check }}>
          {OFFLINE_MESSAGE}
        </Notice>
      )}
      {page === "chat" ? <ChatPage chat={chat} modes={health?.modes} /> : <EvalsPage />}
    </div>
  );
}
