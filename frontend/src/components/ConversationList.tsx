import type { Conversation } from "../state/chat";

interface ConversationListProps {
  conversations: Conversation[];
  activeId: string;
  onSelect: (id: string) => void;
  onNew: () => void;
}

export function ConversationList({ conversations, activeId, onSelect, onNew }: ConversationListProps) {
  return (
    <nav className="conversations" aria-label="Conversations">
      <button type="button" className="button" onClick={onNew}>
        New conversation
      </button>
      <ul>
        {conversations.map((conversation) => (
          <li key={conversation.id}>
            <button
              type="button"
              className="conversations__item"
              aria-current={conversation.id === activeId ? "true" : undefined}
              onClick={() => onSelect(conversation.id)}
            >
              <span>{conversation.turns[0]?.question ?? "Empty conversation"}</span>
              {conversation.turns.some((turn) => turn.status === "streaming") && <small>Answering</small>}
            </button>
          </li>
        ))}
      </ul>
      <p className="hint">Kept until you close or reload this page.</p>
    </nav>
  );
}
