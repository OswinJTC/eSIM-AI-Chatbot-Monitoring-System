"""Document ingestion: pdf/text/md -> chunks -> embeddings -> Qdrant.

Chunk strategy: simple paragraph-aware ~600-token windows with ~80-token overlap.
For prototype quality this is fine; swap in a real splitter later if needed.
"""

import hashlib
import io
import logging
import uuid
from datetime import datetime, timezone
from typing import Iterable

import tiktoken
from pypdf import PdfReader

from ..repositories import qdrant_repository
from ..clients.embedding import embed

log = logging.getLogger(__name__)

CHUNK_TOKENS = 600
OVERLAP_TOKENS = 80

_enc = tiktoken.get_encoding("cl100k_base")


def _read_pdf(raw: bytes) -> str:
    reader = PdfReader(io.BytesIO(raw))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def _read_text(raw: bytes) -> str:
    return raw.decode("utf-8", errors="ignore")


def _normalise(text: str) -> str:
    return "\n".join(line.strip() for line in text.splitlines() if line.strip())


def _split(text: str) -> Iterable[str]:
    tokens = _enc.encode(text)
    step = CHUNK_TOKENS - OVERLAP_TOKENS
    for start in range(0, len(tokens), step):
        chunk_tokens = tokens[start : start + CHUNK_TOKENS]
        if not chunk_tokens:
            break
        yield _enc.decode(chunk_tokens)
        if start + CHUNK_TOKENS >= len(tokens):
            break


def _doc_id_for(filename: str, content: bytes) -> str:
    h = hashlib.sha256(content).hexdigest()[:10]
    return f"{filename}:{h}"


async def ingest_file(filename: str, content: bytes, content_type: str | None) -> dict:
    await qdrant_repository.ensure_collection()

    if (content_type or "").endswith("pdf") or filename.lower().endswith(".pdf"):
        text = _read_pdf(content)
        source_type = "pdf"
    else:
        text = _read_text(content)
        source_type = "text"

    text = _normalise(text)
    if not text:
        return {"status": "skipped", "reason": "empty after extraction"}

    doc_id = _doc_id_for(filename, content)
    title = filename
    chunks = list(_split(text))
    if not chunks:
        return {"status": "skipped", "reason": "no chunks"}

    vectors = await embed(chunks, input_type="document")
    now = datetime.now(timezone.utc).isoformat()
    await qdrant_repository.delete_document(doc_id)

    points = []
    for i, (chunk_text, vec) in enumerate(zip(chunks, vectors)):
        points.append(
            {
                "id": str(uuid.uuid4()),
                "vector": vec,
                "payload": {
                    "doc_id": doc_id,
                    "title": title,
                    "content": chunk_text,
                    "category": "faq",
                    "source_type": source_type,
                    "updated_at": now,
                    "version": 1,
                    "chunk_index": i,
                },
            }
        )

    await qdrant_repository.upsert_chunks(points)
    log.info("ingested doc_id=%s chunks=%d", doc_id, len(points))
    return {"status": "ok", "doc_id": doc_id, "chunks": len(points), "title": title}
