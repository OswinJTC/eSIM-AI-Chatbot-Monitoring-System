// ============================================================================
// API clients - class-based.
//
//   - HttpClient     : shared fetch wrapper (auth, JSON, error handling)
//   - AuthClient     : /auth + /user/me
//   - ChatClient     : /chat/stream SSE
//   - AdminClient    : admin metrics + KB docs (legacy admin page)
//   - KairoClient    : all /kairo/* analytics endpoints
//
// Module-level singletons (`auth`, `chat`, `admin`, `kairo`) are what page
// components use. Top-level function shims (`login`, `getMe`, etc.) remain so
// existing callers don't have to change imports.
// ============================================================================

const BASE = import.meta.env.VITE_API_BASE_URL ?? "";

export function authHeader(): Record<string, string> {
  const t = localStorage.getItem("token");
  return t ? { Authorization: `Bearer ${t}` } : {};
}

export function clearAuthToken() {
  localStorage.removeItem("token");
}

export function isAuthError(error: unknown): boolean {
  return error instanceof Error && error.message.startsWith("401:");
}

// ---------------------------------------------------------- HttpClient ----

export class HttpClient {
  constructor(private readonly base: string) {}

  async json<T>(path: string, init: RequestInit = {}): Promise<T> {
    const res = await fetch(`${this.base}${path}`, {
      ...init,
      headers: {
        "Content-Type": "application/json",
        ...authHeader(),
        ...(init.headers || {}),
      },
    });
    if (!res.ok) {
      const body = await res.text();
      if (res.status === 401) clearAuthToken();
      throw new Error(`${res.status}: ${body}`);
    }
    return res.json();
  }

  async formPost(path: string, body: FormData): Promise<unknown> {
    const res = await fetch(`${this.base}${path}`, {
      method: "POST",
      headers: { ...authHeader() },
      body,
    });
    if (!res.ok) {
      if (res.status === 401) clearAuthToken();
      throw new Error(await res.text());
    }
    return res.json();
  }

  async del(path: string): Promise<unknown> {
    const res = await fetch(`${this.base}${path}`, {
      method: "DELETE",
      headers: { ...authHeader() },
    });
    if (!res.ok) {
      if (res.status === 401) clearAuthToken();
      throw new Error(await res.text());
    }
    return res.json();
  }

  /** Raw fetch - caller handles the response (used for SSE streams). */
  rawFetch(path: string, init: RequestInit): Promise<Response> {
    return fetch(`${this.base}${path}`, init);
  }
}

export const http = new HttpClient(BASE);

// Legacy function export - some places still call api<T>(...).
export function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  return http.json<T>(path, init);
}

// ---------------------------------------------------------- AuthClient ----

export type Me = {
  id: string;
  email: string;
  name: string;
  role: string;
  avatar_url: string | null;
  avatar_upload_status?: "ready" | "queued" | "processing" | "failed";
  avatar_error_message?: string | null;
  created_at: string;
};
export type LoginResp = { access_token: string; user_id: string; role: string };

export class AuthClient {
  constructor(private readonly http: HttpClient) {}

  login(email: string, password: string) {
    return this.http.json<LoginResp>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
  }

  me() {
    return this.http.json<Me>("/user/me");
  }

  uploadAvatar(file: File) {
    const fd = new FormData();
    fd.append("file", file);
    return this.http.formPost("/user/me/avatar", fd) as Promise<Me>;
  }

  updateProfile(body: { email?: string; name?: string }) {
    return this.http.json<Me>("/user/me", {
      method: "PATCH",
      body: JSON.stringify(body),
    });
  }

  updatePassword(body: { current_password: string; new_password: string }) {
    return this.http.json<{ updated: boolean }>("/user/me/password", {
      method: "PATCH",
      body: JSON.stringify(body),
    });
  }
}

export const auth = new AuthClient(http);

// ---------------------------------------------------------- ChatClient ----

export type ChatResp = {
  conversation_id: string;
  request_id: string;
  strategy: string;
  answer: string;
  citations: Array<{ doc_id: string; title: string; score: number }>;
  tool_calls: Array<{ tool: string; params: object; result: object }>;
  latency_ms: number;
};

export type ChatStreamEvent =
  | { type: "ready"; conversation_id: string; request_id: string; expires_at?: string | null }
  | { type: "router"; skill: string; reason: string }
  | { type: "strategy"; value: string }
  | { type: "retrieval"; value: Array<{ doc_id: string; title: string; score: number }> }
  | { type: "context_budget"; value: Record<string, unknown> }
  | { type: "chat_memory"; value: Record<string, unknown> }
  | { type: "tool_call"; value: { tool: string; params: object; result: object; latency_ms?: number } }
  | { type: "token"; value: string }
  | { type: "usage"; value: { input_tokens?: number; output_tokens?: number; total_tokens?: number } }
  | { type: "done"; latency_ms?: number; expires_at?: string | null; token_usage?: { input_tokens?: number; output_tokens?: number; total_tokens?: number } };

export class ChatClient {
  constructor(private readonly http: HttpClient) {}

  // Streams /chat/stream as SSE. Calls onEvent for each parsed payload.
  // fetch+ReadableStream (not EventSource) because EventSource is GET-only.
  async stream(
    message: string,
    conversationId: string | undefined,
    onEvent: (e: ChatStreamEvent) => void,
  ): Promise<void> {
    const res = await this.http.rawFetch("/chat/stream", {
      method: "POST",
      headers: { "Content-Type": "application/json", ...authHeader() },
      body: JSON.stringify({ message, conversation_id: conversationId }),
    });
    if (!res.ok || !res.body) {
      const body = await res.text();
      if (res.status === 401) clearAuthToken();
      throw new Error(`${res.status}: ${body}`);
    }
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buf = "";
    let sawDone = false;
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      // sse-starlette emits CRLF; normalise so we can split on \n\n.
      buf += decoder.decode(value, { stream: true }).replace(/\r\n/g, "\n");
      let sep: number;
      while ((sep = buf.indexOf("\n\n")) >= 0) {
        const block = buf.slice(0, sep);
        buf = buf.slice(sep + 2);
        for (const line of block.split("\n")) {
          if (!line.startsWith("data:")) continue;
          const payload = line.slice(line.startsWith("data: ") ? 6 : 5).trim();
          if (!payload) continue;
          try {
            const event = JSON.parse(payload) as ChatStreamEvent;
            if (event.type === "done") sawDone = true;
            onEvent(event);
          } catch {
            // malformed chunks shouldn't kill the stream
          }
        }
      }
    }
    if (!sawDone) {
      throw new Error("stream ended before the agent completed a response");
    }
  }
}

export const chat = new ChatClient(http);

// --------------------------------------------------------- AdminClient ----

export type AdminMetrics = {
  qps_per_min: { minute: string; count: number }[];
  latency_p95_ms: { minute: string; p95: number }[];
  tool_success_rate: { minute: string; rate: number }[];
  strategy_mix: Record<string, number>;
};

export type AdminDoc = {
  id: string;
  doc_id: string;
  title: string;
  filename: string;
  content_type: string;
  source_type: string | null;
  status: "uploaded" | "processing" | "ready" | "failed" | "deleted";
  chunk_count: number;
  storage_bucket: string;
  storage_key: string;
  uploaded_by: string | null;
  uploaded_at: string | null;
  updated_at: string;
  error_message: string | null;
};

export class AdminClient {
  constructor(private readonly http: HttpClient) {}

  metrics() {
    return this.http.json<AdminMetrics>("/admin/metrics");
  }

  listDocs() {
    return this.http.json<{ documents: AdminDoc[] }>("/admin/documents");
  }

  uploadDoc(file: File) {
    const fd = new FormData();
    fd.append("file", file);
    return this.http.formPost("/admin/documents", fd);
  }

  deleteDoc(docId: string) {
    return this.http.del(`/admin/documents/${encodeURIComponent(docId)}`);
  }
}

export const admin = new AdminClient(http);

// ---------------------------------------------------- MarketplaceClient ----

export type EsimProduct = {
  id: string;
  country: string;
  plan_name: string;
  data_limit_mb: number;
  duration_days: number;
  price: number;
  currency: string;
  is_active: boolean;
  created_at: string;
  updated_at: string;
};

export type UserOrder = {
  id: string;
  plan_name: string;
  price: number;
  currency: string;
  payment_status: "pending" | "paid" | "failed" | "refunded";
  created_at: string;
};

export type UserEsimProfile = {
  id: string;
  iccid: string;
  country: string;
  plan_name: string;
  data_limit_mb: number;
  data_used_mb: number;
  data_remaining_mb: number;
  activation_status: "pending" | "active" | "expired" | "suspended";
  expired_at: string | null;
};

export class MarketplaceClient {
  constructor(private readonly http: HttpClient) {}

  products() {
    return this.http.json<{ products: EsimProduct[] }>("/marketplace/products");
  }

  account() {
    return this.http.json<{ orders: UserOrder[]; profiles: UserEsimProfile[] }>(
      "/marketplace/account",
    );
  }

  purchase(productId: string) {
    return this.http.json<{ order: UserOrder; profile: UserEsimProfile }>(
      "/marketplace/purchase",
      {
        method: "POST",
        body: JSON.stringify({ product_id: productId }),
      },
    );
  }
}

export const marketplace = new MarketplaceClient(http);

// --------------------------------------------------------- KairoClient ----

export type TraceSummary = {
  request_id: string;
  start_ts: string;
  end_ts: string;
  user_id: string | null;
  user_name: string | null;
  avatar_url: string | null;
  conversation_id: string | null;
  previous_agent_response: string | null;
  query: string | null;
  strategy: string | null;
  latency_ms: number | null;
  event_count: number;
  tool_calls: number;
  tool_errors: number;
  rag_hits: number;
  top_score: number | null;
};

export type TraceEvent = {
  event_id: string;
  event_type: string;
  payload: Record<string, unknown>;
  created_at: string;
  user_id: string | null;
  user_name: string | null;
  avatar_url: string | null;
  conversation_id: string | null;
};

export type VectorChunk = {
  id: string;
  doc_id: string | null;
  title: string | null;
  category: string | null;
  source_type: string | null;
  content: string | null;
  chunk_index: number | null;
};

export type TraceFilters = {
  limit?: number;
  strategy?: string;
  status?: "ok" | "error" | "fallback" | "low_confidence";
  min_latency_ms?: number;
  search?: string;
  window_minutes?: number;
  sort?:
    | "recent"
    | "oldest"
    | "latency_desc"
    | "latency_asc"
    | "confidence_asc"
    | "errors_first"
    | "fallback_first";
};

export type Overview = {
  window_minutes: number;
  totals: {
    queries: number;
    p50_latency_ms: number;
    p95_latency_ms: number;
    tool_success_rate: number;
    fallback_rate: number;
    low_confidence_rate: number;
    error_rate: number;
  };
  qps_series: { minute: string; count: number }[];
  latency_series: { minute: string; p50: number; p95: number }[];
  strategy_mix: Record<string, number>;
  events_per_minute: { minute: string; type: string; count: number }[];
};

export type RetrievalStats = {
  window_minutes: number;
  total_retrievals: number;
  avg_top_score: number;
  avg_top_score_series: { minute: string; avg_top_score: number }[];
  score_histogram: { bucket: number; count: number }[];
  top_docs: { doc_id: string; hits: number; avg_score: number }[];
};

export type LowConfItem = {
  request_id: string;
  query: string | null;
  top_score: number;
  retrieved_docs: string[];
  created_at: string;
};

export type ToolStat = {
  tool: string;
  calls: number;
  successes: number;
  success_rate: number;
  p50_latency_ms: number;
  p95_latency_ms: number;
  last_call: string;
};

export type ToolFailure = {
  request_id: string;
  tool: string;
  error: string;
  latency_ms: number;
  created_at: string;
};

export type GapItem = {
  request_id: string;
  query: string | null;
  created_at: string;
  top_score?: number;
  tool?: string;
  error?: string;
};

export type GapsResponse = {
  window_minutes: number;
  counts: {
    rag_no_hits: number;
    rag_low_score: number;
    fallback: number;
    tool_failed: number;
  };
  rag_no_hits: GapItem[];
  rag_low_score: GapItem[];
  fallback: GapItem[];
  tool_failed: GapItem[];
  top_unanswered_queries: { query: string; count: number }[];
};

export type Operations = {
  window_minutes: number;
  fallback_rate: number;
  fallback_series: { minute: string; rate: number }[];
  error_rate: number;
  error_series: { minute: string; rate: number }[];
  resolution_proxy: {
    single_turn_resolution_rate: number;
    avg_turns_per_conversation: number;
    repeat_query_rate: number;
  };
  busiest_hours: { hour: number; count: number }[];
  top_users: { user_id: string; queries: number }[];
};

export class KairoClient {
  constructor(private readonly http: HttpClient) {}

  overview(windowMinutes = 60) {
    return this.http.json<Overview>(
      `/kairo/overview?window_minutes=${windowMinutes}`,
    );
  }

  traces(filters: TraceFilters = {}) {
    const qs = new URLSearchParams();
    qs.set("limit", String(filters.limit ?? 50));
    if (filters.strategy) qs.set("strategy", filters.strategy);
    if (filters.status) qs.set("status", filters.status);
    if (filters.min_latency_ms != null)
      qs.set("min_latency_ms", String(filters.min_latency_ms));
    if (filters.search) qs.set("search", filters.search);
    if (filters.window_minutes != null)
      qs.set("window_minutes", String(filters.window_minutes));
    if (filters.sort) qs.set("sort", filters.sort);
    return this.http.json<{ traces: TraceSummary[] }>(`/kairo/traces?${qs}`);
  }

  traceDetail(requestId: string) {
    return this.http.json<{ request_id: string; events: TraceEvent[] }>(
      `/kairo/traces/${encodeURIComponent(requestId)}`,
    );
  }

  retrievalStats(windowMinutes = 1440) {
    return this.http.json<RetrievalStats>(
      `/kairo/retrieval/stats?window_minutes=${windowMinutes}`,
    );
  }

  lowConfidence(windowMinutes = 1440, threshold = 0.5, limit = 50) {
    return this.http.json<{ threshold: number; items: LowConfItem[] }>(
      `/kairo/retrieval/low-confidence?window_minutes=${windowMinutes}` +
        `&threshold=${threshold}&limit=${limit}`,
    );
  }

  toolStats(windowMinutes = 1440) {
    return this.http.json<{ window_minutes: number; tools: ToolStat[] }>(
      `/kairo/tools/stats?window_minutes=${windowMinutes}`,
    );
  }

  toolFailures(windowMinutes = 1440, limit = 50) {
    return this.http.json<{ failures: ToolFailure[] }>(
      `/kairo/tools/failures?window_minutes=${windowMinutes}&limit=${limit}`,
    );
  }

  toolLatencySeries(windowMinutes = 1440) {
    return this.http.json<{
      series: { minute: string; calls: number; p95: number }[];
    }>(`/kairo/tools/latency-series?window_minutes=${windowMinutes}`);
  }

  gaps(windowMinutes = 1440, limit = 50) {
    return this.http.json<GapsResponse>(
      `/kairo/gaps?window_minutes=${windowMinutes}&limit=${limit}`,
    );
  }

  operations(windowMinutes = 1440) {
    return this.http.json<Operations>(
      `/kairo/operations?window_minutes=${windowMinutes}`,
    );
  }

  vectors(docId?: string, limit = 100) {
    const qs = new URLSearchParams({ limit: String(limit) });
    if (docId) qs.set("doc_id", docId);
    return this.http.json<{ collection: string; chunks: VectorChunk[] }>(
      `/kairo/vectors?${qs.toString()}`,
    );
  }
}

export const kairo = new KairoClient(http);

// ============================================================================
// Back-compat function shims - existing pages keep their imports unchanged.
// ============================================================================

export const login = (email: string, password: string) => auth.login(email, password);
export const getMe = () => auth.me();
export const uploadAvatar = (file: File) => auth.uploadAvatar(file);
export const updateProfile = (body: { email?: string; name?: string }) =>
  auth.updateProfile(body);
export const updatePassword = (body: { current_password: string; new_password: string }) =>
  auth.updatePassword(body);

export const sendChatStream = (
  m: string, c: string | undefined, on: (e: ChatStreamEvent) => void,
) => chat.stream(m, c, on);

export const adminMetrics = () => admin.metrics();
export const adminListDocs = () => admin.listDocs();
export const adminUploadDoc = (f: File) => admin.uploadDoc(f);
export const adminDeleteDoc = (id: string) => admin.deleteDoc(id);
export const marketplaceProducts = () => marketplace.products();
export const marketplaceAccount = () => marketplace.account();
export const marketplacePurchase = (id: string) => marketplace.purchase(id);

export const kairoOverview = (w = 60) => kairo.overview(w);
export const kairoTraces = (f: TraceFilters = {}) => kairo.traces(f);
export const kairoTraceDetail = (id: string) => kairo.traceDetail(id);
export const kairoRetrievalStats = (w = 1440) => kairo.retrievalStats(w);
export const kairoLowConfidence = (w = 1440, t = 0.5, l = 50) =>
  kairo.lowConfidence(w, t, l);
export const kairoToolStats = (w = 1440) => kairo.toolStats(w);
export const kairoToolFailures = (w = 1440, l = 50) => kairo.toolFailures(w, l);
export const kairoToolLatencySeries = (w = 1440) => kairo.toolLatencySeries(w);
export const kairoGaps = (w = 1440, l = 50) => kairo.gaps(w, l);
export const kairoOperations = (w = 1440) => kairo.operations(w);
export const kairoVectors = (id?: string, l = 100) => kairo.vectors(id, l);
