from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


class ConversationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def previous_assistant_by_trace(self, traces: list[dict]) -> dict[str, str]:
        refs = [
            {
                "request_id": row.get("request_id"),
                "conversation_id": row.get("conversation_id"),
                "start_ts": row.get("start_ts"),
            }
            for row in traces
            if row.get("request_id") and row.get("conversation_id") and row.get("start_ts")
        ]
        if not refs:
            return {}

        values_sql = ", ".join(
            f"(:request_id_{i}, :conversation_id_{i}, :start_ts_{i})"
            for i in range(len(refs))
        )
        params: dict[str, str] = {}
        for i, ref in enumerate(refs):
            params[f"request_id_{i}"] = str(ref["request_id"])
            params[f"conversation_id_{i}"] = str(ref["conversation_id"])
            params[f"start_ts_{i}"] = str(ref["start_ts"])

        rows = (
            await self._session.execute(
                text(
                    f"""
                    SELECT DISTINCT ON (v.request_id)
                      v.request_id,
                      m.content
                    FROM (VALUES {values_sql})
                      AS v(request_id, conversation_id, start_ts)
                    JOIN messages m
                      ON m.conversation_id::text = v.conversation_id
                     AND m.role = 'assistant'
                     AND m.created_at < v.start_ts::timestamptz
                    ORDER BY v.request_id, m.created_at DESC
                    """
                ),
                params,
            )
        ).all()
        return {row.request_id: row.content for row in rows}

