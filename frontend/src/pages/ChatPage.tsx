import { useEffect, useState } from "react";
import { isAuthError, sendChatStream } from "../api/client";

type Message = {
  role: "user" | "assistant";
  content: string;
  strategy?: string;
  tool?: string;
  latency_ms?: number;
  streaming?: boolean;
};

const SAMPLE_PROMPTS = [
  "Can I use eSIM in Japan?",
  "Show my eSIM status",
  "How do I activate on iPhone?",
  "What's your refund policy?",
];

const CHAT_TTL_MS = 5 * 60 * 1000;

type StoredChat = {
  conversationId?: string;
  expiresAt: number;
  messages: Message[];
};

export function ChatPage({ onRequireLogin }: { onRequireLogin: () => void }) {
  const initialChat = loadStoredChat();
  const [messages, setMessages] = useState<Message[]>(initialChat.messages);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [conversationId, setConversationId] = useState<string | undefined>(
    initialChat.conversationId,
  );
  const [expiresAt, setExpiresAt] = useState<number>(initialChat.expiresAt);
  const [now, setNow] = useState(Date.now());

  useEffect(() => {
    if (messages.length === 0 && !conversationId) return;
    if (expiresAt <= Date.now()) {
      clearChatSession();
      return;
    }
    saveStoredChat({ conversationId, expiresAt, messages });
    const timeout = window.setTimeout(clearChatSession, expiresAt - Date.now());
    return () => window.clearTimeout(timeout);
  }, [messages, conversationId, expiresAt]);

  useEffect(() => {
    if (!conversationId) return;
    const id = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(id);
  }, [conversationId]);

  function extendChatSession() {
    setExpiresAt(Date.now() + CHAT_TTL_MS);
  }

  function applyServerExpiry(expiresAtValue?: string | null) {
    const parsed = expiresAtValue ? new Date(expiresAtValue).getTime() : NaN;
    setExpiresAt(Number.isNaN(parsed) ? Date.now() + CHAT_TTL_MS : parsed);
  }

  function clearChatSession() {
    clearStoredChat();
    setMessages([]);
    setConversationId(undefined);
    setExpiresAt(0);
    setBusy(false);
  }

  // helper: replace the last assistant message immutably
  function patchLast(patch: Partial<Message>) {
    setMessages((m) => {
      if (m.length === 0) return m;
      const next = [...m];
      next[next.length - 1] = { ...next[next.length - 1], ...patch };
      return next;
    });
  }

  async function send(override?: string) {
    const msg = (override ?? input).trim();
    if (!msg) return;
    if (!localStorage.getItem("token")) {
      onRequireLogin();
      return;
    }
    setInput("");
    extendChatSession();
    setMessages((m) => [
      ...m,
      { role: "user", content: msg },
      { role: "assistant", content: "", streaming: true },
    ]);
    setBusy(true);

    try {
      await sendChatStream(msg, conversationId, (ev) => {
        switch (ev.type) {
          case "ready":
            setConversationId(ev.conversation_id);
            applyServerExpiry(ev.expires_at);
            break;
          case "strategy":
            patchLast({ strategy: ev.value });
            break;
          case "tool_call":
            patchLast({ tool: ev.value.tool });
            break;
          case "token":
            setMessages((m) => {
              const next = [...m];
              const last = next[next.length - 1];
              next[next.length - 1] = { ...last, content: last.content + ev.value };
              return next;
            });
            break;
          case "done":
            patchLast({ streaming: false, latency_ms: ev.latency_ms });
            applyServerExpiry(ev.expires_at);
            break;
        }
      });
    } catch (e) {
      if (isAuthError(e)) {
        patchLast({ content: "Your session expired. Please sign in again.", streaming: false });
        onRequireLogin();
        return;
      }
      patchLast({ content: `Error: ${e}`, streaming: false });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="chat">
      <header className="chat-top">
        <div>
          <h1>eSIM Support</h1>
          <p>Demo workload for Kairo analytics: activation, plans, orders, refunds.</p>
        </div>
        <div className="chat-actions">
          {conversationId && (
            <button
              type="button"
              className="btn small"
              disabled={busy}
              onClick={clearChatSession}
            >
              Exit chat
            </button>
          )}
          {conversationId && (
            <div className="chat-timer" title="Conversation expires automatically">
              {formatRemaining(expiresAt - now)}
            </div>
          )}
          <div className="chat-status">{busy ? "Agent responding" : "Ready"}</div>
        </div>
      </header>

      <div className="messages">
        {messages.length === 0 && (
          <div className="chat-empty">
            <h2 className="chat-empty-title">Start a support turn</h2>
            <div className="prompt-grid">
              {SAMPLE_PROMPTS.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  className="prompt-chip"
                  disabled={busy}
                  onClick={() => send(prompt)}
                >
                  {prompt}
                </button>
              ))}
            </div>
          </div>
        )}
        {messages.map((m, i) => (
          <div key={i} className={`msg ${m.role}`}>
            {m.content || (m.streaming ? "..." : "")}
            {m.role === "assistant" && (m.strategy || m.tool || m.latency_ms != null) && (
              <div className="meta">
                {m.strategy && <span className="strategy-pill">strategy: {m.strategy}</span>}
                {m.tool && <span className="strategy-pill">tool: {m.tool}</span>}
                {m.latency_ms != null && (
                  <span className="strategy-pill">{m.latency_ms} ms</span>
                )}
              </div>
            )}
          </div>
        ))}
      </div>
      <form
        className="composer"
        onSubmit={(e) => {
          e.preventDefault();
          send();
        }}
      >
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Type a message"
          disabled={busy}
        />
        <button className="btn primary" disabled={busy}>Send</button>
      </form>
    </div>
  );
}

function storageKey(): string | null {
  const token = localStorage.getItem("token");
  if (!token) return null;
  try {
    const payload = JSON.parse(atob(token.split(".")[1] || ""));
    return payload?.sub ? `demo-chat:${payload.sub}` : `demo-chat:${token}`;
  } catch {
    return `demo-chat:${token}`;
  }
}

function loadStoredChat(): StoredChat {
  const empty = { expiresAt: 0, messages: [] };
  const key = storageKey();
  if (!key) return empty;
  try {
    const parsed = JSON.parse(localStorage.getItem(key) || "") as StoredChat;
    if (!parsed || parsed.expiresAt <= Date.now()) {
      localStorage.removeItem(key);
      return empty;
    }
    return {
      conversationId: parsed.conversationId,
      expiresAt: parsed.expiresAt,
      messages: Array.isArray(parsed.messages)
        ? parsed.messages.map((m) => ({ ...m, streaming: false }))
        : [],
    };
  } catch {
    localStorage.removeItem(key);
    return empty;
  }
}

function saveStoredChat(chat: StoredChat) {
  const key = storageKey();
  if (!key) return;
  localStorage.setItem(key, JSON.stringify(chat));
}

function clearStoredChat() {
  const key = storageKey();
  if (key) localStorage.removeItem(key);
}

function formatRemaining(ms: number): string {
  const seconds = Math.max(0, Math.ceil(ms / 1000));
  const min = Math.floor(seconds / 60);
  const sec = String(seconds % 60).padStart(2, "0");
  return `${min}:${sec}`;
}
