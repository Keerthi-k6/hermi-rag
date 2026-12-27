import { useEffect, type KeyboardEvent } from "react";
import type { Turn } from "../state/chat";
import { PassageList } from "./PassageList";
import { RunStats } from "./RunStats";
import { SourceList } from "./SourceList";
import { SqlView } from "./SqlView";
import { TraceView } from "./TraceView";

export type EvidenceTab = "sources" | "passages" | "sql" | "trace";

const TABS: { id: EvidenceTab; label: string }[] = [
  { id: "sources", label: "Sources" },
  { id: "passages", label: "Passages" },
  { id: "sql", label: "SQL" },
  { id: "trace", label: "Trace" },
];

interface EvidencePanelProps {
  turn: Turn | undefined;
  tab: EvidenceTab;
  /** Element to scroll to and focus. Pass a new object to focus the same element again. */
  target: { elementId: string } | null;
  onTabChange: (tab: EvidenceTab) => void;
  onOpen: (tab: EvidenceTab, elementId: string) => void;
}

export function EvidencePanel({ turn, tab, target, onTabChange, onOpen }: EvidencePanelProps) {
  useEffect(() => {
    if (!target) return;
    const element = document.getElementById(target.elementId);
    element?.focus({ preventScroll: true });
    element?.scrollIntoView({ block: "nearest" });
  }, [target]);

  function handleTabKeys(event: KeyboardEvent<HTMLDivElement>) {
    const current = TABS.findIndex(({ id }) => id === tab);
    const next = {
      ArrowRight: (current + 1) % TABS.length,
      ArrowLeft: (current - 1 + TABS.length) % TABS.length,
      Home: 0,
      End: TABS.length - 1,
    }[event.key];
    const nextTab = next === undefined ? undefined : TABS[next];
    if (!nextTab) return;
    event.preventDefault();
    onTabChange(nextTab.id);
    document.getElementById(`tab-${nextTab.id}`)?.focus();
  }

  return (
    <aside className="evidence" aria-labelledby="evidence-title">
      <h2 id="evidence-title" tabIndex={-1}>
        Evidence
      </h2>
      {!turn ? (
        <p className="empty">Sources, scores, SQL and the agent trace appear here once you ask a question.</p>
      ) : (
        <>
          <p className="evidence__question">For: {turn.question}</p>
          <div className="tabs" role="tablist" aria-label="Evidence type" onKeyDown={handleTabKeys}>
            {TABS.map(({ id, label }) => (
              <button
                key={id}
                id={`tab-${id}`}
                type="button"
                role="tab"
                aria-selected={tab === id}
                aria-controls="evidence-tabpanel"
                tabIndex={tab === id ? 0 : -1}
                onClick={() => onTabChange(id)}
              >
                {label}
              </button>
            ))}
          </div>
          <div
            id="evidence-tabpanel"
            className="evidence__body"
            role="tabpanel"
            aria-labelledby={`tab-${tab}`}
            tabIndex={0}
          >
            {tab === "sources" && <SourceList turn={turn} onOpen={onOpen} />}
            {tab === "passages" && <PassageList chunks={turn.chunks} streaming={turn.status === "streaming"} />}
            {tab === "sql" && <SqlView result={turn.sql} streaming={turn.status === "streaming"} />}
            {tab === "trace" && <TraceView steps={turn.trace} />}
          </div>
          {turn.answer && <RunStats answer={turn.answer} />}
        </>
      )}
    </aside>
  );
}
