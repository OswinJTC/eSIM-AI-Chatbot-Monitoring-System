"""Names used in Kairo trace payloads."""


class LlmCallName:
    INTENT_ROUTER = "intent-router"
    DB_TOOL_SELECTOR = "db-tool-selector"
    DB_TOOL_SELECTOR_FALLBACK = "db-tool-selector-fallback"
    DB_CLARIFICATION_RESPONSE = "db-clarification-response"
    DB_TOOL_RESULT_RESPONSE = "db-tool-result-response"
    RAG_GROUNDED_RESPONSE = "rag-grounded-response"
    CHAT_FALLBACK_RESPONSE = "chat-fallback-response"
