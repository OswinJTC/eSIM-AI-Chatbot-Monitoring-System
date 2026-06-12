# Kairo — AI Support Analytics Platform

Production-style observability for AI support agents that use **RAG + tool
calling**. Trace every request, measure retrieval confidence, surface
knowledge gaps, and watch tool reliability over time.

The repo ships with a working eSIM support chatbot as the **demo workload
source** — Kairo sits on top of the events that chatbot emits and turns
them into the analytics surface that is the actual product.

> **Status:** end-to-end demo. Every page renders from real ClickHouse
> queries against events flowing from Kafka → stream-processor → ClickHouse.

---

## What Kairo shows

| Page              | Question it answers                                                       |
| ----------------- | ------------------------------------------------------------------------- |
| **Overview**      | How is the agent doing right now? Queries, latency, fallback, errors      |
| **Traces**        | What happened on this exact request? Routing → retrieval → tools → answer |
| **Retrieval**     | Is RAG finding good chunks? Which docs are actually driving answers?       |
| **Tool Calls**    | Which tools are reliable? Which are slow? Which are broken?               |
| **Knowledge Gaps**| What can the agent NOT answer well? (no-hits, low-score, fallback, tool fail) |
| **Operations**    | Fallback rate, tool error rate, single-turn resolution rate, traffic patterns |
| **Vector Store**  | Browse every chunk in the knowledge base index                            |

The **Demo Chatbot** (eSIM support agent) sits at `/demo` — driving it is how
you generate workload to populate the analytics.

---

## Architecture

Kairo reuses the existing event-driven chat pipeline. Knowledge base ingestion
uses a production-like document flow: original files are stored in MinIO,
document metadata/status lives in Postgres, and searchable chunks live in
Qdrant. Local development runs the app/event pipeline in Docker while the
model/vector layer uses Groq for chat, Voyage AI for embeddings, and Qdrant
Cloud for vectors.

```
                ┌───────────────────────────────────────────────┐
                │                  Frontend                      │
                │   React + TS (Vite) — Kairo dashboards         │
                │   :5173                                        │
                └────────────────────┬───────────────────────────┘
                                     │ HTTPS / JSON
                                     ▼
                       ┌───────────────────────────────┐
                       │       API Gateway              │
                       │   FastAPI :8000                │
                       │   /kairo/* (analytics, open)   │
                       │   /chat, /admin/documents      │
                       └───────┬────────┬───────────────┘
                               │        │
                 ingest HTTP   │        │   Kafka producer (chat_trace)
                               │        │
            ┌──────────────────▼┐     ┌─▼─────────────────────┐
            │  AI Orchestrator  │     │       Kafka           │
            │   :8001           │     │  topic: chat_trace    │
            │  /kairo/*  (CH q.)│     └────────┬──────────────┘
            │  /orchestrate     │              │
            │  - skill router   │              ▼
            │  - RAG retriever  │     ┌──────────────────────┐
            │  - LLM client     │     │  Stream Processor    │
            │  - Tool client    │     │  (Python, event-time │
            └─┬───────────┬─────┘     │   1-min windows)     │
              │           │           └────────┬─────────────┘
              │ Qdrant    │ HTTP               │
              │ Cloud     │                    ▼
              │                        ┌──────────────────┐
              │                        │   ClickHouse     │
              │                        │   :8123          │
              │                        │  ai_chat_events  │
              │                        │  ai_metrics_1m   │
              │                        │  ai_strategy_mix │
              │                        └──────────────────┘
              │
              │           ┌──────────────┐
              │           │  MinIO       │
              │           │  originals   │
              │           └──────┬───────┘
              │                  │ metadata/status
              │                  ▼
              │  ┌─────────────┐
              ▼  │  Postgres   │
        Groq API │ documents,  │
                 │ users, chat │
                 └─────────────┘
                          ▲
                          │ SQL
                  ┌───────┴──────┐
                  │ Tool Service │
                  │  :8002       │
                  └──────────────┘
```

### Knowledge base ingestion

Admins manage RAG documents from the Admin UI. There is no repo-local document
seed folder in the runtime path; uploaded files go through the same
production-like ingestion flow:

```
Admin upload
  -> API Gateway stores the original file in MinIO
  -> API Gateway writes document metadata/status to Postgres
  -> AI Orchestrator extracts, chunks, embeds, and upserts vectors to Qdrant
  -> Chat RAG searches Qdrant at runtime
```

This flow stores originals locally in MinIO and metadata locally in Postgres,
but embeddings are generated by Voyage AI and vectors are stored in Qdrant
Cloud.

### Event model

Every chat turn produces a sequence of events on the `chat_trace` topic:

```
query_received  →  (rag_retrieval_done | tool_call_start → tool_call_end)+  →  response_generated
```

Each event carries `event_id`, `event_type`, `request_id`, `user_id`,
`conversation_id`, `payload`, `created_at`. The Python stream-processor
appends every event to `ai_chat_events_raw` and writes 1-min event-time
aggregates to `ai_metrics_1m` + `ai_strategy_mix_1m`.

Kairo's analytics endpoints (`/kairo/overview`, `/kairo/retrieval/stats`,
`/kairo/tools/stats`, `/kairo/gaps`, `/kairo/operations`, …) query these
tables on demand — no extra event types, no schema migrations.

---

## Kairo API surface

All read-only, all unauthenticated (the analytics is the product surface;
auth is for the chatbot and admin doc upload).

| Endpoint                                     | Returns                                                  |
| -------------------------------------------- | -------------------------------------------------------- |
| `GET /kairo/overview?window_minutes=60`      | KPIs + qps/latency series + strategy mix                 |
| `GET /kairo/traces?strategy=&status=&search=`| Filtered trace list with derived status flags            |
| `GET /kairo/traces/{request_id}`             | Full event timeline for a single request                 |
| `GET /kairo/retrieval/stats`                 | RAG totals, score histogram, top docs, score over time   |
| `GET /kairo/retrieval/low-confidence`        | RAG queries below score threshold                        |
| `GET /kairo/tools/stats`                     | Per-tool calls / success rate / p50 / p95                |
| `GET /kairo/tools/failures`                  | Recent failed tool calls with error messages             |
| `GET /kairo/tools/latency-series`            | Tool call latency over time                              |
| `GET /kairo/gaps`                            | No-hits, low-score, fallback, tool-failed, top patterns  |
| `GET /kairo/operations`                      | Fallback rate, single-turn resolution, busy hours        |
| `GET /kairo/vectors?doc_id=`                 | Browse Qdrant chunks                                     |

---

## Quick start

### Local app, cloud model/vector

```bash
# 1. Configure
cp .env.example .env

# 2. Fill in these values in .env
# LLM_API_KEY=...
# VOYAGE_API_KEY=...
# QDRANT_URL=...
# QDRANT_API_KEY=...

# 3. Boot the stack
docker compose up -d --build --remove-orphans

# 4. Upload RAG documents from Admin, then test the Demo Chatbot

# 5. Open Kairo
open http://localhost:5173
```

Drive live workload through the chatbot at `http://localhost:5173/demo`.
Sign in with `demo@esim.test / demo1234` (admin: `admin@esim.test /
admin1234`).

Get the free-tier credentials here:

| Service | What to create | Where |
| ------- | -------------- | ----- |
| Groq | API key for `LLM_API_KEY`; base URL is `https://api.groq.com/openai/v1` | https://console.groq.com/keys |
| Voyage AI | API key for `VOYAGE_API_KEY` | https://dash.voyageai.com/api-keys |
| Qdrant Cloud | Free cluster, full cluster URL, and API key | https://cloud.qdrant.io/ |

Keep `EMBEDDING_DIM` equal to the actual embedding vector size. The provided
cloud example uses `voyage-3.5-lite` with `EMBEDDING_OUTPUT_DIMENSION=1024`,
so `EMBEDDING_DIM=1024`. If you change the embedding dimension after a Qdrant
collection already exists, create a new collection name or delete/recreate the
old collection.

---

## Try these flows

| Step                                                                                 | What you'll see                                                              |
| ------------------------------------------------------------------------------------ | ---------------------------------------------------------------------------- |
| Ask the demo chatbot "Can I use eSIM in Japan?"                                      | New trace shows up on **Overview → Recent activity** (strategy = `rag`)     |
| Ask "show my eSIM status"                                                            | A `tool_call_start` / `tool_call_end` pair appears on the **Traces** page    |
| Ask "what's the GDP of Belgium?"                                                     | Shows up under **Knowledge Gaps → RAG no-hits** or **low score**             |
| Drive real messages through the demo chatbot                                         | **Operations** page populates fallback / error rates and busiest-hours heatmap |
| Filter **Traces** by `status=error` after some `create_support_ticket` failures      | Failed traces only — click through to see the exact error in the timeline    |
| Open **Tool Calls** after a load run                                                  | Per-tool p50/p95 and success-rate progress bars; recent failures listed     |

---

## Repo layout

```
.
├── docker-compose.yml
├── README.md
├── frontend/                          # React + TS (Vite)
│   └── src/
│       ├── components/
│       │   ├── charts.tsx             # dependency-free SVG charts
│       │   └── kairo.tsx              # KPI / Section / Pill / window selector
│       └── pages/
│           ├── kairo/                 # all Kairo dashboards
│           │   ├── OverviewPage.tsx
│           │   ├── TracesPage.tsx
│           │   ├── RetrievalPage.tsx
│           │   ├── ToolsPage.tsx
│           │   ├── GapsPage.tsx
│           │   ├── OperationsPage.tsx
│           │   └── VectorsPage.tsx
│           ├── ChatPage.tsx           # demo chatbot (workload source)
│           └── AdminPage.tsx          # KB upload + legacy metrics
└── backend/
    ├── microservices/
    │   ├── api-gateway/               # FastAPI — auth, /chat, /admin docs, /kairo/* proxy
    │   ├── ai-orchestrator/           # FastAPI — skills + RAG + Kairo queries
    │   ├── tool-service/              # FastAPI — tool registry + handlers
    │   └── stream-processor/          # Python — Kafka → ClickHouse (1-min windows)
    └── infrastructure/clickhouse/init.sql # ai_chat_events_raw + 1-min aggregates
```

---

## How Kairo is "the product"

The chatbot is reusable demo workload. The actual product is the analytics
on top of it:

- **Trace timeline + filters** let an engineer answer "why was this answer
  weird?" in seconds without reading service logs.
- **Retrieval analytics** show whether the knowledge base is actually
  driving answers, which docs to expand, and which queries score so low
  they're effectively unanswered.
- **Tool-call reliability** catches integration regressions before users
  do — per-tool p95 + error stream.
- **Knowledge gaps** turn the long tail of bad responses into a ranked
  backlog of "things we should add to the KB or build a tool for."
- **Operations** gives a support-ops view: fallback rate, error rate,
  single-turn-resolution as a proxy for quality, and a busy-hours heatmap
  for capacity decisions.

Same chat pipeline, same Kafka topic, same ClickHouse schema — just
serious analytics on top.

---

## Local development

Each backend microservice uses `uv` (`pyproject.toml`) for Python dependency
management and auto-reloads on file change (compose mounts `app/` as a volume).
Chat skills live inside `backend/microservices/ai-orchestrator/app/skills`.
Tool contracts and handlers live inside `backend/microservices/tool-service/app`.

```bash
docker compose logs -f ai-orchestrator     # routing + RAG + Kairo query times
docker compose logs -f api-gateway         # request log + Kafka emit
docker compose logs -f stream-processor    # window flushes + ClickHouse writes
```

ClickHouse SQL console:

```bash
docker compose exec clickhouse clickhouse-client -d ai_observability
```

---

## License

MIT (template). Replace before publishing.
