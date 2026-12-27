import { useEffect, useRef, useState } from "react";
import { parseTags } from "../lib/format";
import type { useChat } from "../state/useChat";
import type { Turn } from "../state/chat";
import { Composer, type Draft } from "./Composer";
import { ConversationList } from "./ConversationList";
import { EvidencePanel, type EvidenceTab } from "./EvidencePanel";
import { ExampleQuestions } from "./ExampleQuestions";
import { TurnView } from "./TurnView";
import type { RetrievalMode } from "../types/api";

/** Which part is visible on narrow screens. Wide screens show all three. */
type Pane = "conversations" | "thread" | "evidence";

const PANES: { id: Pane; label: string }[] = [
  { id: "conversations", label: "Conversations" },
  { id: "thread", label: "Answers" },
  { id: "evidence", label: "Evidence" },
];

interface ChatPageProps {
  chat: ReturnType<typeof useChat>;
  modes?: readonly RetrievalMode[] | undefined;
}

export function ChatPage({ chat, modes }: ChatPageProps) {
  const { state } = chat;
  const [draft, setDraft] = useState<Draft>({ question: "", mode: "hybrid", tags: "" });
  const [pane, setPane] = useState<Pane>("thread");
  const [selectedTurnId, setSelectedTurnId] = useState<string | null>(null);
  const [tab, setTab] = useState<EvidenceTab>("sources");
  // A new object on every request, so opening the same source twice focuses it twice.
  const [target, setTarget] = useState<{ elementId: string } | null>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const threadRef = useRef<HTMLDivElement>(null);
  const followOutput = useRef(true);

  const turns = state.conversations.find(({ id }) => id === state.activeId)?.turns ?? [];
  const lastTurn = turns.at(-1);
  const evidenceTurn = turns.find(({ id }) => id === selectedTurnId) ?? lastTurn;
  const streamingTurn = turns.find(({ status }) => status === "streaming");

  useEffect(() => {
    const thread = threadRef.current;
    if (thread && followOutput.current) thread.scrollTop = thread.scrollHeight;
  }, [lastTurn]);

  function ask(question: string, mode = draft.mode, tags = parseTags(draft.tags)) {
    if (!question.trim() || streamingTurn) return;
    followOutput.current = true;
    setSelectedTurnId(null);
    setTarget(null);
    setTab("sources");
    setPane("thread");
    void chat.ask(state.activeId, question.trim(), mode, tags);
    inputRef.current?.focus();
  }

  function showEvidence(turn: Turn, nextTab: EvidenceTab, elementId: string) {
    setSelectedTurnId(turn.id);
    setTab(nextTab);
    setPane("evidence");
    setTarget({ elementId });
  }

  function openConversation(select: () => void) {
    select();
    followOutput.current = true;
    setSelectedTurnId(null);
    setTarget(null);
    setPane("thread");
  }

  return (
    <main className="chat" data-pane={pane}>
      <div className="pane-switch" role="group" aria-label="Visible panel">
        {PANES.map(({ id, label }) => (
          <button key={id} type="button" aria-pressed={pane === id} onClick={() => setPane(id)}>
            {label}
          </button>
        ))}
      </div>

      <ConversationList
        conversations={state.conversations}
        activeId={state.activeId}
        onSelect={(id) => openConversation(() => chat.selectConversation(id))}
        onNew={() => {
          openConversation(chat.newConversation);
          inputRef.current?.focus();
        }}
      />

      <section className="thread" aria-label="Questions and answers">
        <div
          className="thread__scroll"
          ref={threadRef}
          onScroll={({ currentTarget: el }) => {
            followOutput.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80;
          }}
        >
          {turns.length === 0 && <ExampleQuestions onPick={(question) => ask(question)} />}
          {turns.map((turn) => (
            <TurnView
              key={turn.id}
              turn={turn}
              evidenceShown={turn.id === evidenceTurn?.id}
              onShowEvidence={() => showEvidence(turn, tab, "evidence-title")}
              onOpenCitation={(marker) => showEvidence(turn, "sources", `source-${marker}`)}
              onRetry={streamingTurn ? null : () => ask(turn.question, turn.mode, turn.tags)}
            />
          ))}
        </div>
        <Composer
          draft={draft}
          modes={modes}
          streaming={streamingTurn !== undefined}
          inputRef={inputRef}
          onChange={setDraft}
          onAsk={() => {
            ask(draft.question);
            setDraft({ ...draft, question: "" });
          }}
          onStop={() => {
            if (streamingTurn) chat.stop(streamingTurn.id);
            inputRef.current?.focus();
          }}
        />
      </section>

      <EvidencePanel
        turn={evidenceTurn}
        tab={tab}
        target={target}
        onTabChange={setTab}
        onOpen={(nextTab, elementId) => {
          setTab(nextTab);
          setTarget({ elementId });
        }}
      />
    </main>
  );
}
