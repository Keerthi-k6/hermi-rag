import type {
  Answer,
  ChatEvent,
  RetrievalMode,
  RetrievedChunk,
  Route,
  SqlResult,
  TraceStep,
} from "../types/api";

export type TurnStatus = "streaming" | "complete" | "error" | "stopped";

export interface Turn {
  id: string;
  question: string;
  mode: RetrievalMode;
  tags: string[];
  status: TurnStatus;
  route: Route | null;
  routeReason: string;
  chunks: RetrievedChunk[];
  sql: SqlResult | null;
  trace: TraceStep[];
  /** Text streamed so far, replaced by the final answer text when it arrives. */
  text: string;
  answer: Answer | null;
  error: string | null;
}

export interface Conversation {
  id: string;
  turns: Turn[];
}

export interface ChatState {
  conversations: Conversation[];
  activeId: string;
}

export type ChatAction =
  | { type: "new_conversation"; id: string }
  | { type: "select_conversation"; id: string }
  | {
      type: "ask";
      conversationId: string;
      turnId: string;
      question: string;
      mode: RetrievalMode;
      tags: string[];
    }
  | { type: "event"; turnId: string; event: ChatEvent }
  | { type: "stream_closed"; turnId: string }
  | { type: "failed"; turnId: string; message: string }
  | { type: "stopped"; turnId: string };

export const INCOMPLETE_MESSAGE = "The stream ended before the answer was complete.";

export function initialChatState(id: string): ChatState {
  return { conversations: [{ id, turns: [] }], activeId: id };
}

function applyEvent(turn: Turn, event: ChatEvent): Turn {
  switch (event.type) {
    case "route":
      return { ...turn, route: event.route, routeReason: event.reason };
    case "retrieval":
      return { ...turn, chunks: event.chunks };
    case "sql":
      return { ...turn, sql: event.result };
    case "trace":
      return { ...turn, trace: [...turn.trace, event.step] };
    case "token":
      // The final answer is authoritative, so late tokens must not be appended to it.
      return turn.answer ? turn : { ...turn, text: turn.text + event.text };
    case "final": {
      const { answer } = event;
      return {
        ...turn,
        answer,
        text: answer.text,
        route: answer.route ?? turn.route,
        // Keep streamed evidence if the final payload leaves it out.
        chunks: answer.chunks.length > 0 ? answer.chunks : turn.chunks,
        sql: answer.sql ?? turn.sql,
        trace: answer.trace.length > 0 ? answer.trace : turn.trace,
      };
    }
    case "error":
      return { ...turn, status: "error", error: event.message };
    case "done":
      return closeTurn(turn);
  }
}

function closeTurn(turn: Turn): Turn {
  return turn.answer
    ? { ...turn, status: "complete" }
    : { ...turn, status: "error", error: INCOMPLETE_MESSAGE };
}

/** Updates a turn that is still streaming. Anything that arrives after it ended is ignored. */
function updateTurn(state: ChatState, turnId: string, update: (turn: Turn) => Turn): ChatState {
  return {
    ...state,
    conversations: state.conversations.map((conversation) =>
      conversation.turns.some((turn) => turn.id === turnId)
        ? {
            ...conversation,
            turns: conversation.turns.map((turn) =>
              turn.id === turnId && turn.status === "streaming" ? update(turn) : turn,
            ),
          }
        : conversation,
    ),
  };
}

export function chatReducer(state: ChatState, action: ChatAction): ChatState {
  switch (action.type) {
    case "new_conversation": {
      // Reuse an empty conversation instead of piling up blank ones.
      const empty = state.conversations.find((conversation) => conversation.turns.length === 0);
      if (empty) return { ...state, activeId: empty.id };
      return {
        conversations: [{ id: action.id, turns: [] }, ...state.conversations],
        activeId: action.id,
      };
    }
    case "select_conversation":
      return state.conversations.some((conversation) => conversation.id === action.id)
        ? { ...state, activeId: action.id }
        : state;
    case "ask": {
      const turn: Turn = {
        id: action.turnId,
        question: action.question,
        mode: action.mode,
        tags: action.tags,
        status: "streaming",
        route: null,
        routeReason: "",
        chunks: [],
        sql: null,
        trace: [],
        text: "",
        answer: null,
        error: null,
      };
      return {
        ...state,
        conversations: state.conversations.map((conversation) =>
          conversation.id === action.conversationId
            ? { ...conversation, turns: [...conversation.turns, turn] }
            : conversation,
        ),
      };
    }
    case "event":
      return updateTurn(state, action.turnId, (turn) => applyEvent(turn, action.event));
    case "stream_closed":
      return updateTurn(state, action.turnId, closeTurn);
    case "failed":
      return updateTurn(state, action.turnId, (turn) => ({
        ...turn,
        status: "error",
        error: action.message,
      }));
    case "stopped":
      return updateTurn(state, action.turnId, (turn) => ({ ...turn, status: "stopped" }));
  }
}

/** Short description of what a streaming turn is waiting for. */
export function progressLabel(turn: Turn): string {
  if (turn.text) return "Writing the answer";
  if (!turn.route) return "Choosing where to look";
  if (turn.chunks.length > 0 || turn.sql) return "Evidence found, preparing the answer";
  if (turn.route === "docs") return "Searching the documents";
  if (turn.route === "sql") return "Querying the SQL data";
  if (turn.route === "hybrid") return "Searching the documents and SQL data";
  return "Checking the question";
}
