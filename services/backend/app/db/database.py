from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

import aiosqlite


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class Database:
    def __init__(self, database_path: str) -> None:
        self._database_path = database_path
        self._conn: aiosqlite.Connection | None = None

    async def init(self) -> None:
        if self._database_path != ":memory:":
            Path(self._database_path).parent.mkdir(parents=True, exist_ok=True)

        self._conn = await aiosqlite.connect(self._database_path)
        self._conn.row_factory = aiosqlite.Row
        await self._conn.execute("PRAGMA foreign_keys = ON;")

        await self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )
        await self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS messages (
                id TEXT PRIMARY KEY,
                conversation_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                provider TEXT,
                model TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
            );
            """
        )
        await self._conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_messages_conversation_id
            ON messages (conversation_id, created_at);
            """
        )
        await self._conn.commit()

    async def close(self) -> None:
        if self._conn is not None:
            await self._conn.close()
            self._conn = None

    def _require_conn(self) -> aiosqlite.Connection:
        if self._conn is None:
            raise RuntimeError("Database has not been initialized.")
        return self._conn

    async def ensure_conversation(self, conversation_id: str | None) -> str:
        conn = self._require_conn()
        now = _utc_now_iso()
        conv_id = conversation_id.strip() if conversation_id else ""

        if conv_id:
            cursor = await conn.execute(
                "SELECT id FROM conversations WHERE id = ?;",
                (conv_id,),
            )
            row = await cursor.fetchone()
            if row is not None:
                await conn.execute(
                    "UPDATE conversations SET updated_at = ? WHERE id = ?;",
                    (now, conv_id),
                )
                await conn.commit()
                return conv_id
        else:
            conv_id = str(uuid4())

        await conn.execute(
            "INSERT INTO conversations (id, created_at, updated_at) VALUES (?, ?, ?);",
            (conv_id, now, now),
        )
        await conn.commit()
        return conv_id

    async def add_message(
        self,
        conversation_id: str,
        role: str,
        content: str,
        provider: str | None = None,
        model: str | None = None,
    ) -> str:
        conn = self._require_conn()
        message_id = str(uuid4())
        now = _utc_now_iso()

        await conn.execute(
            """
            INSERT INTO messages (id, conversation_id, role, content, provider, model, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?);
            """,
            (message_id, conversation_id, role, content, provider, model, now),
        )
        await conn.execute(
            "UPDATE conversations SET updated_at = ? WHERE id = ?;",
            (now, conversation_id),
        )
        await conn.commit()
        return message_id

    async def get_conversation_messages(self, conversation_id: str) -> list[dict[str, Any]]:
        conn = self._require_conn()
        cursor = await conn.execute(
            """
            SELECT id, conversation_id, role, content, provider, model, created_at
            FROM messages
            WHERE conversation_id = ?
            ORDER BY created_at ASC;
            """,
            (conversation_id,),
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]
