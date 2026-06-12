from __future__ import annotations

import math
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from shadowtwin_worker.config import get_settings


TOKEN_RE = re.compile(r"[A-Za-z0-9+#.-]+")


@dataclass(frozen=True)
class RetrievedChunk:
    document_id: str
    chunk_id: str
    text: str
    score: float


class RagStore:
    def __init__(self, db_path: Path | None = None) -> None:
        settings = get_settings()
        self.db_path = db_path or settings.data_dir / "embeddings" / "rag.sqlite"
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def index_document(self, document_id: str, text: str) -> int:
        chunks = chunk_text(text)
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("delete from chunks where document_id = ?", (document_id,))
            conn.executemany(
                "insert into chunks(document_id, chunk_id, text, token_key) values (?, ?, ?, ?)",
                [
                    (
                        document_id,
                        f"{document_id}:{idx}",
                        chunk,
                        " ".join(sorted(set(tokens(chunk)))),
                    )
                    for idx, chunk in enumerate(chunks)
                ],
            )
        return len(chunks)

    def delete_document(self, document_id: str) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("delete from chunks where document_id = ?", (document_id,))

    def retrieve(self, query: str, top_k: int = 5) -> list[RetrievedChunk]:
        query_tokens = set(tokens(query))
        if not query_tokens:
            return []
        with sqlite3.connect(self.db_path) as conn:
            rows = conn.execute("select document_id, chunk_id, text, token_key from chunks").fetchall()

        scored: list[RetrievedChunk] = []
        for document_id, chunk_id, text, token_key in rows:
            chunk_tokens = set(token_key.split())
            overlap = len(query_tokens & chunk_tokens)
            if overlap == 0:
                continue
            score = overlap / math.sqrt(max(len(query_tokens), 1) * max(len(chunk_tokens), 1))
            scored.append(RetrievedChunk(document_id=document_id, chunk_id=chunk_id, text=text, score=score))

        return sorted(scored, key=lambda item: item.score, reverse=True)[:top_k]

    def _init_db(self) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                create table if not exists chunks (
                    document_id text not null,
                    chunk_id text primary key,
                    text text not null,
                    token_key text not null
                )
                """
            )


def chunk_text(text: str, max_chars: int = 900, overlap: int = 120) -> list[str]:
    clean = "\n".join(line.strip() for line in text.splitlines() if line.strip())
    if not clean:
        return []
    chunks: list[str] = []
    start = 0
    while start < len(clean):
        end = min(start + max_chars, len(clean))
        chunks.append(clean[start:end].strip())
        if end == len(clean):
            break
        start = max(end - overlap, start + 1)
    return chunks


def tokens(text: str) -> list[str]:
    output: list[str] = []
    for token in TOKEN_RE.findall(text):
        normalized = token.lower().strip(".-")
        if not normalized:
            continue
        output.append(normalized)
        if len(normalized) > 3 and normalized.endswith("s"):
            output.append(normalized[:-1])
    return output
