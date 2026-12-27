import { useCallback, useEffect, useReducer, useRef } from "react";
import { isAbort, streamChat, toApiError } from "../lib/api";
import type { RetrievalMode } from "../types/api";
import { chatReducer, initialChatState } from "./chat";

// crypto.randomUUID needs a secure context, which plain http on a LAN address is not.
let nextId = 0;
const newId = (prefix: string): string => `${prefix}-${++nextId}`;

/** `onConnectivity` reports whether the API could be reached, so the app can show an offline notice. */
export function useChat(onConnectivity: (reachable: boolean) => void) {
  const [state, dispatch] = useReducer(chatReducer, undefined, () => initialChatState(newId("conversation")));
  const controllers = useRef(new Map<string, AbortController>());

  useEffect(() => {
    const active = controllers.current;
    return () => active.forEach((controller) => controller.abort());
  }, []);

  const ask = useCallback(
    async (conversationId: string, question: string, mode: RetrievalMode, tags: string[]) => {
      const turnId = newId("turn");
      const controller = new AbortController();
      controllers.current.set(turnId, controller);
      dispatch({ type: "ask", conversationId, turnId, question, mode, tags });
      try {
        await streamChat({ question, mode, filters: { tags, doc_ids: [] } }, controller.signal, (event) => {
          dispatch({ type: "event", turnId, event });
        });
        dispatch({ type: "stream_closed", turnId });
        onConnectivity(true);
      } catch (error) {
        if (isAbort(error)) {
          dispatch({ type: "stopped", turnId });
          return;
        }
        const failure = toApiError(error);
        dispatch({ type: "failed", turnId, message: failure.message });
        onConnectivity(failure.kind !== "offline");
      } finally {
        controllers.current.delete(turnId);
      }
    },
    [onConnectivity],
  );

  const stop = useCallback((turnId: string) => controllers.current.get(turnId)?.abort(), []);
  const newConversation = useCallback(() => dispatch({ type: "new_conversation", id: newId("conversation") }), []);
  const selectConversation = useCallback((id: string) => dispatch({ type: "select_conversation", id }), []);

  return { state, ask, stop, newConversation, selectConversation };
}
