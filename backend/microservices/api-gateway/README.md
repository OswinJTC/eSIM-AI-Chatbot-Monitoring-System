# API Gateway Boundary

This service is the external API boundary and frontend BFF. Domain ownership is
kept outside this service.

## Responsibilities kept here

- JWT issuance and validation
- role checks for external routes
- chat rate limiting
- CORS and public HTTP/SSE API shape
- SSE adapter for `ai-orchestrator`
- proxying analytics APIs from `ai-orchestrator`
- proxying business/domain APIs from `domain-service`
- request/response shaping for the frontend

## Responsibilities intentionally moved out

Business workflows and data ownership live in other services:

- `domain-service`: users, marketplace, support/order/eSIM workflows,
  knowledge-base documents, admin-data CRUD
- `tool-service`: account/eSIM/order/support tools used by the AI orchestrator
- `ai-orchestrator`: intent routing, RAG, LLM calls, tool planning
- `stream-processor`: Kafka to ClickHouse observability pipeline

The gateway no longer owns MinIO document storage, marketplace purchase logic,
user profile persistence, password verification, support/order/eSIM tool
workflows, or generic admin CRUD.
