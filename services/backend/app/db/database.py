import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

import aiosqlite

from app.providers.base import AtlasError


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class Database:
    def __init__(self, database_path: str) -> None:
        self._database_path = database_path
        self._conn: aiosqlite.Connection | None = None
        self._version_lock = asyncio.Lock()
        self._feedback_lock = asyncio.Lock()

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
        await self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS applications (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                description TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )
        await self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS contracts (
                id TEXT PRIMARY KEY,
                application_id TEXT NOT NULL,
                contract_name TEXT NOT NULL,
                version INTEGER NOT NULL,
                hard_constraints_json TEXT NOT NULL,
                soft_preferences_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (application_id) REFERENCES applications(id) ON DELETE CASCADE,
                UNIQUE (application_id, contract_name, version)
            );
            """
        )
        await self._conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_contracts_application_id
            ON contracts (application_id, contract_name, version);
            """
        )
        await self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS models (
                id TEXT PRIMARY KEY,
                provider TEXT NOT NULL,
                model_name TEXT NOT NULL,
                provider_model_id TEXT NOT NULL,
                supported_capabilities_json TEXT NOT NULL,
                context_window INTEGER,
                input_price_per_million_tokens REAL NOT NULL,
                output_price_per_million_tokens REAL NOT NULL,
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE (provider, provider_model_id)
            );
            """
        )
        await self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS model_performance (
                id TEXT PRIMARY KEY,
                model_id TEXT NOT NULL,
                task_category TEXT NOT NULL,
                estimated_latency_ms REAL,
                estimated_quality_score REAL,
                availability_rate REAL,
                observation_count INTEGER NOT NULL DEFAULT 0,
                last_updated TEXT NOT NULL,
                FOREIGN KEY (model_id) REFERENCES models(id) ON DELETE CASCADE,
                UNIQUE (model_id, task_category)
            );
            """
        )
        await self._conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_models_provider_active
            ON models (provider, is_active);
            """
        )
        await self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS execution_logs (
                id TEXT PRIMARY KEY,
                contract_id TEXT NOT NULL,
                contract_version INTEGER NOT NULL,
                selected_model_id TEXT,
                provider TEXT,
                provider_model_id TEXT,
                task_category TEXT NOT NULL,
                actual_latency_ms REAL,
                actual_input_tokens INTEGER,
                actual_output_tokens INTEGER,
                estimated_cost REAL,
                actual_cost REAL,
                status TEXT NOT NULL,
                error_code TEXT,
                fallback_attempts INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );
            """
        )
        await self._conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_execution_logs_contract_id
            ON execution_logs (contract_id, created_at);
            """
        )
        await self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS feedback_processed_logs (
                execution_id TEXT PRIMARY KEY,
                model_id TEXT,
                task_category TEXT NOT NULL,
                outcome TEXT NOT NULL,
                skip_reason TEXT,
                processed_at TEXT NOT NULL
            );
            """
        )
        await self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS feedback_runs (
                id TEXT PRIMARY KEY,
                alpha REAL NOT NULL,
                total_logs_examined INTEGER NOT NULL,
                valid_observations_processed INTEGER NOT NULL,
                observations_skipped INTEGER NOT NULL,
                models_updated INTEGER NOT NULL,
                task_categories_updated INTEGER NOT NULL,
                processed_at TEXT NOT NULL
            );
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

    async def create_application(self, name: str, description: str = "") -> dict[str, Any]:
        conn = self._require_conn()
        app_id = f"app_{uuid4().hex[:12]}"
        now = _utc_now_iso()

        await conn.execute(
            """
            INSERT INTO applications (id, name, description, created_at)
            VALUES (?, ?, ?, ?);
            """,
            (app_id, name, description, now),
        )
        await conn.commit()
        return {
            "id": app_id,
            "name": name,
            "description": description,
            "created_at": now,
        }

    async def list_applications(self) -> list[dict[str, Any]]:
        conn = self._require_conn()
        cursor = await conn.execute(
            """
            SELECT id, name, description, created_at
            FROM applications
            ORDER BY created_at DESC;
            """
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]

    async def get_application(self, application_id: str) -> dict[str, Any] | None:
        conn = self._require_conn()
        cursor = await conn.execute(
            """
            SELECT id, name, description, created_at
            FROM applications
            WHERE id = ?;
            """,
            (application_id,),
        )
        row = await cursor.fetchone()
        return dict(row) if row is not None else None

    @staticmethod
    def _deserialize_contract(row: aiosqlite.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "application_id": row["application_id"],
            "contract_name": row["contract_name"],
            "version": row["version"],
            "hard_constraints": json.loads(row["hard_constraints_json"]),
            "soft_preferences": json.loads(row["soft_preferences_json"]),
            "created_at": row["created_at"],
        }

    async def create_contract(
        self,
        application_id: str,
        contract_name: str,
        hard_constraints: dict[str, Any],
        soft_preferences: dict[str, Any],
    ) -> dict[str, Any]:
        conn = self._require_conn()
        async with self._version_lock:
            app_cursor = await conn.execute(
                "SELECT id FROM applications WHERE id = ?;",
                (application_id,),
            )
            if await app_cursor.fetchone() is None:
                raise AtlasError(
                    message=f'Application "{application_id}" not found',
                    status_code=404,
                    code="APPLICATION_NOT_FOUND",
                )

            await conn.execute("BEGIN IMMEDIATE;")
            try:
                version_cursor = await conn.execute(
                    """
                    SELECT COALESCE(MAX(version), 0) AS max_version
                    FROM contracts
                    WHERE application_id = ? AND contract_name = ?;
                    """,
                    (application_id, contract_name),
                )
                version_row = await version_cursor.fetchone()
                next_version = int(version_row["max_version"]) + 1 if version_row else 1

                contract_id = f"ctr_{uuid4().hex[:12]}"
                now = _utc_now_iso()
                hard_json = json.dumps(hard_constraints)
                soft_json = json.dumps(soft_preferences)

                await conn.execute(
                    """
                    INSERT INTO contracts (
                        id,
                        application_id,
                        contract_name,
                        version,
                        hard_constraints_json,
                        soft_preferences_json,
                        created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        contract_id,
                        application_id,
                        contract_name,
                        next_version,
                        hard_json,
                        soft_json,
                        now,
                    ),
                )
                await conn.commit()
            except Exception:
                await conn.rollback()
                raise

        return {
            "id": contract_id,
            "application_id": application_id,
            "contract_name": contract_name,
            "version": next_version,
            "hard_constraints": hard_constraints,
            "soft_preferences": soft_preferences,
            "created_at": now,
        }

    async def get_contract(self, contract_id: str) -> dict[str, Any] | None:
        conn = self._require_conn()
        cursor = await conn.execute(
            """
            SELECT
                id,
                application_id,
                contract_name,
                version,
                hard_constraints_json,
                soft_preferences_json,
                created_at
            FROM contracts
            WHERE id = ?;
            """,
            (contract_id,),
        )
        row = await cursor.fetchone()
        return self._deserialize_contract(row) if row is not None else None

    async def list_application_contracts(self, application_id: str) -> list[dict[str, Any]]:
        conn = self._require_conn()
        app_cursor = await conn.execute(
            "SELECT id FROM applications WHERE id = ?;",
            (application_id,),
        )
        if await app_cursor.fetchone() is None:
            raise AtlasError(
                message=f'Application "{application_id}" not found',
                status_code=404,
                code="APPLICATION_NOT_FOUND",
            )

        cursor = await conn.execute(
            """
            SELECT
                id,
                application_id,
                contract_name,
                version,
                hard_constraints_json,
                soft_preferences_json,
                created_at
            FROM contracts
            WHERE application_id = ?
            ORDER BY contract_name ASC, version ASC;
            """,
            (application_id,),
        )
        rows = await cursor.fetchall()
        return [self._deserialize_contract(row) for row in rows]

    async def create_contract_version(
        self,
        contract_id: str,
        hard_constraints: dict[str, Any],
        soft_preferences: dict[str, Any],
        contract_name: str | None = None,
    ) -> dict[str, Any]:
        existing = await self.get_contract(contract_id)
        if existing is None:
            raise AtlasError(
                message=f'Contract "{contract_id}" not found',
                status_code=404,
                code="CONTRACT_NOT_FOUND",
            )

        target_name = contract_name or existing["contract_name"]
        return await self.create_contract(
            application_id=existing["application_id"],
            contract_name=target_name,
            hard_constraints=hard_constraints,
            soft_preferences=soft_preferences,
        )

    @staticmethod
    def _deserialize_model(row: aiosqlite.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "provider": row["provider"],
            "model_name": row["model_name"],
            "provider_model_id": row["provider_model_id"],
            "supported_capabilities": json.loads(row["supported_capabilities_json"]),
            "context_window": row["context_window"],
            "input_price_per_million_tokens": row["input_price_per_million_tokens"],
            "output_price_per_million_tokens": row["output_price_per_million_tokens"],
            "is_active": bool(row["is_active"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    @staticmethod
    def _deserialize_model_performance(row: aiosqlite.Row) -> dict[str, Any]:
        return {
            "model_id": row["model_id"],
            "task_category": row["task_category"],
            "estimated_latency_ms": row["estimated_latency_ms"],
            "estimated_quality_score": row["estimated_quality_score"],
            "availability_rate": row["availability_rate"],
            "observation_count": row["observation_count"],
            "last_updated": row["last_updated"],
        }

    async def create_model(
        self,
        provider: str,
        model_name: str,
        provider_model_id: str,
        supported_capabilities: list[str],
        context_window: int | None,
        input_price_per_million_tokens: float,
        output_price_per_million_tokens: float,
        is_active: bool = True,
    ) -> dict[str, Any]:
        conn = self._require_conn()
        model_id = f"mdl_{uuid4().hex[:12]}"
        now = _utc_now_iso()
        caps_json = json.dumps(supported_capabilities)

        try:
            await conn.execute(
                """
                INSERT INTO models (
                    id,
                    provider,
                    model_name,
                    provider_model_id,
                    supported_capabilities_json,
                    context_window,
                    input_price_per_million_tokens,
                    output_price_per_million_tokens,
                    is_active,
                    created_at,
                    updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    model_id,
                    provider,
                    model_name,
                    provider_model_id,
                    caps_json,
                    context_window,
                    input_price_per_million_tokens,
                    output_price_per_million_tokens,
                    1 if is_active else 0,
                    now,
                    now,
                ),
            )
            await conn.commit()
        except aiosqlite.IntegrityError as exc:
            await conn.rollback()
            raise AtlasError(
                message=(
                    f'Model "{provider_model_id}" is already registered for provider "{provider}"'
                ),
                status_code=409,
                code="DUPLICATE_MODEL",
            ) from exc

        return {
            "id": model_id,
            "provider": provider,
            "model_name": model_name,
            "provider_model_id": provider_model_id,
            "supported_capabilities": supported_capabilities,
            "context_window": context_window,
            "input_price_per_million_tokens": input_price_per_million_tokens,
            "output_price_per_million_tokens": output_price_per_million_tokens,
            "is_active": is_active,
            "created_at": now,
            "updated_at": now,
        }

    async def list_models(
        self,
        provider: str | None = None,
        is_active: bool | None = None,
    ) -> list[dict[str, Any]]:
        conn = self._require_conn()
        clauses: list[str] = []
        params: list[Any] = []

        if provider is not None:
            clauses.append("provider = ?")
            params.append(provider.strip().lower())
        if is_active is not None:
            clauses.append("is_active = ?")
            params.append(1 if is_active else 0)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        cursor = await conn.execute(
            f"""
            SELECT
                id,
                provider,
                model_name,
                provider_model_id,
                supported_capabilities_json,
                context_window,
                input_price_per_million_tokens,
                output_price_per_million_tokens,
                is_active,
                created_at,
                updated_at
            FROM models
            {where_sql}
            ORDER BY provider ASC, model_name ASC;
            """,
            tuple(params),
        )
        rows = await cursor.fetchall()
        return [self._deserialize_model(row) for row in rows]

    async def get_model(self, model_id: str) -> dict[str, Any] | None:
        conn = self._require_conn()
        cursor = await conn.execute(
            """
            SELECT
                id,
                provider,
                model_name,
                provider_model_id,
                supported_capabilities_json,
                context_window,
                input_price_per_million_tokens,
                output_price_per_million_tokens,
                is_active,
                created_at,
                updated_at
            FROM models
            WHERE id = ?;
            """,
            (model_id,),
        )
        row = await cursor.fetchone()
        return self._deserialize_model(row) if row is not None else None

    async def update_model(
        self,
        model_id: str,
        model_name: str,
        provider_model_id: str,
        supported_capabilities: list[str],
        context_window: int | None,
        input_price_per_million_tokens: float,
        output_price_per_million_tokens: float,
        provider: str | None = None,
    ) -> dict[str, Any]:
        conn = self._require_conn()
        existing = await self.get_model(model_id)
        if existing is None:
            raise AtlasError(
                message=f'Model "{model_id}" not found',
                status_code=404,
                code="MODEL_NOT_FOUND",
            )

        target_provider = provider if provider is not None else existing["provider"]
        now = _utc_now_iso()
        caps_json = json.dumps(supported_capabilities)

        try:
            await conn.execute(
                """
                UPDATE models
                SET provider = ?,
                    model_name = ?,
                    provider_model_id = ?,
                    supported_capabilities_json = ?,
                    context_window = ?,
                    input_price_per_million_tokens = ?,
                    output_price_per_million_tokens = ?,
                    updated_at = ?
                WHERE id = ?;
                """,
                (
                    target_provider,
                    model_name,
                    provider_model_id,
                    caps_json,
                    context_window,
                    input_price_per_million_tokens,
                    output_price_per_million_tokens,
                    now,
                    model_id,
                ),
            )
            await conn.commit()
        except aiosqlite.IntegrityError as exc:
            await conn.rollback()
            raise AtlasError(
                message=(
                    f'Model "{provider_model_id}" is already registered for provider "{target_provider}"'
                ),
                status_code=409,
                code="DUPLICATE_MODEL",
            ) from exc

        updated = await self.get_model(model_id)
        assert updated is not None
        return updated

    async def set_model_status(self, model_id: str, is_active: bool) -> dict[str, Any]:
        conn = self._require_conn()
        existing = await self.get_model(model_id)
        if existing is None:
            raise AtlasError(
                message=f'Model "{model_id}" not found',
                status_code=404,
                code="MODEL_NOT_FOUND",
            )

        now = _utc_now_iso()
        await conn.execute(
            """
            UPDATE models
            SET is_active = ?, updated_at = ?
            WHERE id = ?;
            """,
            (1 if is_active else 0, now, model_id),
        )
        await conn.commit()

        updated = await self.get_model(model_id)
        assert updated is not None
        return updated

    async def upsert_model_performance(
        self,
        model_id: str,
        task_category: str,
        estimated_latency_ms: float | None,
        estimated_quality_score: float | None,
        availability_rate: float | None,
        observation_count: int,
    ) -> dict[str, Any]:
        conn = self._require_conn()
        if await self.get_model(model_id) is None:
            raise AtlasError(
                message=f'Model "{model_id}" not found',
                status_code=404,
                code="MODEL_NOT_FOUND",
            )

        perf_id = f"prf_{uuid4().hex[:12]}"
        now = _utc_now_iso()

        await conn.execute(
            """
            INSERT INTO model_performance (
                id,
                model_id,
                task_category,
                estimated_latency_ms,
                estimated_quality_score,
                availability_rate,
                observation_count,
                last_updated
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(model_id, task_category) DO UPDATE SET
                estimated_latency_ms = excluded.estimated_latency_ms,
                estimated_quality_score = excluded.estimated_quality_score,
                availability_rate = excluded.availability_rate,
                observation_count = excluded.observation_count,
                last_updated = excluded.last_updated;
            """,
            (
                perf_id,
                model_id,
                task_category,
                estimated_latency_ms,
                estimated_quality_score,
                availability_rate,
                observation_count,
                now,
            ),
        )
        await conn.commit()

        result = await self.get_model_performance_by_category(model_id, task_category)
        assert result is not None
        return result

    async def list_model_performance(self, model_id: str) -> list[dict[str, Any]]:
        conn = self._require_conn()
        if await self.get_model(model_id) is None:
            raise AtlasError(
                message=f'Model "{model_id}" not found',
                status_code=404,
                code="MODEL_NOT_FOUND",
            )

        cursor = await conn.execute(
            """
            SELECT
                model_id,
                task_category,
                estimated_latency_ms,
                estimated_quality_score,
                availability_rate,
                observation_count,
                last_updated
            FROM model_performance
            WHERE model_id = ?
            ORDER BY task_category ASC;
            """,
            (model_id,),
        )
        rows = await cursor.fetchall()
        return [self._deserialize_model_performance(row) for row in rows]

    async def get_model_performance_by_category(
        self,
        model_id: str,
        task_category: str,
    ) -> dict[str, Any] | None:
        conn = self._require_conn()
        if await self.get_model(model_id) is None:
            raise AtlasError(
                message=f'Model "{model_id}" not found',
                status_code=404,
                code="MODEL_NOT_FOUND",
            )

        normalized_category = task_category.strip().lower()
        cursor = await conn.execute(
            """
            SELECT
                model_id,
                task_category,
                estimated_latency_ms,
                estimated_quality_score,
                availability_rate,
                observation_count,
                last_updated
            FROM model_performance
            WHERE model_id = ? AND task_category = ?;
            """,
            (model_id, normalized_category),
        )
        row = await cursor.fetchone()
        return self._deserialize_model_performance(row) if row is not None else None

    async def record_execution_log(
        self,
        *,
        contract_id: str,
        contract_version: int,
        selected_model_id: str | None,
        provider: str | None,
        provider_model_id: str | None,
        task_category: str,
        actual_latency_ms: float | None,
        actual_input_tokens: int | None,
        actual_output_tokens: int | None,
        estimated_cost: float | None,
        actual_cost: float | None,
        status: str,
        error_code: str | None,
        fallback_attempts: int,
    ) -> dict[str, Any]:
        conn = self._require_conn()
        execution_id = f"exec_{uuid4().hex[:12]}"
        now = _utc_now_iso()

        await conn.execute(
            """
            INSERT INTO execution_logs (
                id,
                contract_id,
                contract_version,
                selected_model_id,
                provider,
                provider_model_id,
                task_category,
                actual_latency_ms,
                actual_input_tokens,
                actual_output_tokens,
                estimated_cost,
                actual_cost,
                status,
                error_code,
                fallback_attempts,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                execution_id,
                contract_id,
                contract_version,
                selected_model_id,
                provider,
                provider_model_id,
                task_category,
                actual_latency_ms,
                actual_input_tokens,
                actual_output_tokens,
                estimated_cost,
                actual_cost,
                status,
                error_code,
                fallback_attempts,
                now,
            ),
        )
        await conn.commit()

        return {
            "id": execution_id,
            "contract_id": contract_id,
            "contract_version": contract_version,
            "selected_model_id": selected_model_id,
            "provider": provider,
            "provider_model_id": provider_model_id,
            "task_category": task_category,
            "actual_latency_ms": actual_latency_ms,
            "actual_input_tokens": actual_input_tokens,
            "actual_output_tokens": actual_output_tokens,
            "estimated_cost": estimated_cost,
            "actual_cost": actual_cost,
            "status": status,
            "error_code": error_code,
            "fallback_attempts": fallback_attempts,
            "created_at": now,
        }

    async def list_execution_logs(self, contract_id: str | None = None) -> list[dict[str, Any]]:
        conn = self._require_conn()
        if contract_id is not None:
            cursor = await conn.execute(
                """
                SELECT *
                FROM execution_logs
                WHERE contract_id = ?
                ORDER BY created_at DESC;
                """,
                (contract_id,),
            )
        else:
            cursor = await conn.execute(
                """
                SELECT *
                FROM execution_logs
                ORDER BY created_at DESC;
                """
            )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]

    async def list_unprocessed_execution_logs(self) -> list[dict[str, Any]]:
        conn = self._require_conn()
        cursor = await conn.execute(
            """
            SELECT e.*
            FROM execution_logs e
            LEFT JOIN feedback_processed_logs f ON e.id = f.execution_id
            WHERE f.execution_id IS NULL
            ORDER BY e.created_at ASC, e.id ASC;
            """
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]

    async def get_feedback_summary(self) -> dict[str, Any]:
        conn = self._require_conn()
        totals_cursor = await conn.execute(
            """
            SELECT
                COALESCE(SUM(total_logs_examined), 0) AS total_logs_examined,
                COALESCE(SUM(valid_observations_processed), 0) AS valid_observations_processed,
                COALESCE(SUM(observations_skipped), 0) AS observations_skipped,
                MAX(processed_at) AS last_processing_timestamp
            FROM feedback_runs;
            """
        )
        totals = await totals_cursor.fetchone()

        distinct_cursor = await conn.execute(
            """
            SELECT
                COUNT(DISTINCT model_id) AS models_updated,
                COUNT(DISTINCT model_id || '::' || task_category) AS task_categories_updated
            FROM feedback_processed_logs
            WHERE outcome = 'PROCESSED' AND model_id IS NOT NULL;
            """
        )
        distinct_row = await distinct_cursor.fetchone()

        return {
            "total_execution_logs_examined": int(totals["total_logs_examined"]) if totals else 0,
            "valid_observations_processed": int(totals["valid_observations_processed"]) if totals else 0,
            "observations_skipped": int(totals["observations_skipped"]) if totals else 0,
            "models_updated": int(distinct_row["models_updated"]) if distinct_row else 0,
            "task_categories_updated": int(distinct_row["task_categories_updated"]) if distinct_row else 0,
            "last_processing_timestamp": totals["last_processing_timestamp"] if totals else None,
        }
