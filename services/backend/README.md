# ATLAS FastAPI Backend (`services/backend/`)

Python + FastAPI + Pydantic + `aiosqlite` backend for **ATLAS**, providing Gemini chat, SQLite conversation persistence, and versioned Application Contracts.

## Running Locally

```powershell
cd services/backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

## Running Tests

```powershell
cd services/backend
.\.venv\Scripts\python.exe -m pytest -v
```

*(All tests use isolated temporary SQLite databases via `tmp_path` and never touch `./data/atlas.db`.)*

---

## API Endpoints & Example Requests

### Health & Providers
- `GET /api/health`
- `GET /api/providers` — returns registration, configuration (`configured`, `adapter_status`), default model, type (`cloud` / `gateway`), and supported features for `gemini`, `nvidia`, `openrouter`, and `groq`.
- `POST /api/providers/{provider_name}/test` — sends a small test prompt (`"Reply with OK."` or custom `{ "model": "...", "prompt": "..." }`) to verify live connectivity for a configured provider.

### Provider Configuration (`services/backend/.env`)
```env
GEMINI_API_KEY=
NVIDIA_API_KEY=
OPENROUTER_API_KEY=
GROQ_API_KEY=

GEMINI_MODEL=gemini-2.5-flash
NVIDIA_MODEL=meta/llama-3.1-8b-instruct
OPENROUTER_MODEL=openai/gpt-4o-mini
GROQ_MODEL=llama-3.1-8b-instant
```
- **Google Gemini:** Uses `google-genai` SDK (`gemini-2.5-flash` default).
- **NVIDIA:** Uses NVIDIA API Catalog (`https://integrate.api.nvidia.com/v1/chat/completions`).
- **OpenRouter (Gateway):** Uses `https://openrouter.ai/api/v1/chat/completions`. OpenRouter acts as a multi-model gateway rather than the model creator; ATLAS records `"provider": "openrouter"` and stores the actual underlying model identifier returned by OpenRouter in `"model"`.
- **Groq:** Uses Groq Cloud OpenAI-compatible endpoint (`https://api.groq.com/openai/v1/chat/completions`, `llama-3.1-8b-instant` default).

### Chat
- `POST /api/chat` *(defaults to `gemini` when `provider` is omitted)*
  ```json
  {
    "message": "Explain Python decorators",
    "conversation_id": null,
    "provider": "openrouter",
    "model": "openai/gpt-4o-mini"
  }
  ```

### Applications
- `POST /api/applications`
  ```json
  {
    "name": "Customer Support Assistant",
    "description": "Handles tier-1 support inquiries"
  }
  ```
- `GET /api/applications`
- `GET /api/applications/{application_id}`

### Application Contracts (Versioned)
- `POST /api/contracts`
  ```json
  {
    "application_id": "app_1234567890ab",
    "contract_name": "Customer Support Contract",
    "hard_constraints": {
      "max_cost_per_request": 0.01,
      "max_latency_ms": 2000,
      "min_quality_score": 0.85,
      "allowed_providers": ["google", "openai"],
      "required_capabilities": ["chat"],
      "privacy_requirements": []
    },
    "soft_preferences": {
      "cost_weight": 0.60,
      "latency_weight": 0.25,
      "quality_weight": 0.15
    }
  }
  ```
- `GET /api/contracts/{contract_id}`
- `GET /api/applications/{application_id}/contracts`
- `PUT /api/contracts/{contract_id}` *(creates a new immutable version `v+1` without overwriting historical versions)*
  ```json
  {
    "hard_constraints": {
      "max_cost_per_request": 0.02,
      "max_latency_ms": 1500,
      "min_quality_score": 0.90,
      "allowed_providers": ["google", "openai"],
      "required_capabilities": ["chat"],
      "privacy_requirements": ["no_training"]
    },
    "soft_preferences": {
      "cost_weight": 0.50,
      "latency_weight": 0.30,
      "quality_weight": 0.20
    }
  }
  ```

### Model Registry
Stores LLM model metadata (Google Gemini, OpenAI, Anthropic, etc.) and task-category performance estimates independently of provider execution adapters and API keys.

- `POST /api/models`
  ```json
  {
    "provider": "google",
    "model_name": "Gemini 2.5 Flash",
    "provider_model_id": "gemini-2.5-flash",
    "supported_capabilities": ["chat", "code", "reasoning"],
    "context_window": 1000000,
    "input_price_per_million_tokens": 0.15,
    "output_price_per_million_tokens": 0.60,
    "is_active": true
  }
  ```
- `GET /api/models` *(optional `?provider=google&is_active=true` filters)*
- `GET /api/models/{model_id}`
- `PUT /api/models/{model_id}`
- `PATCH /api/models/{model_id}/status` (`{ "is_active": false }`)
- `PUT /api/models/{model_id}/performance`
  ```json
  {
    "task_category": "coding",
    "estimated_latency_ms": 850,
    "estimated_quality_score": 0.89,
    "availability_rate": 0.995,
    "observation_count": 42
  }
  ```
- `GET /api/models/{model_id}/performance`
- `GET /api/models/{model_id}/performance/{task_category}`

#### Measured vs. Unmeasured Performance Values
- **Measured values:** When `estimated_latency_ms` (`> 0`), `estimated_quality_score` (`0..1`), or `availability_rate` (`0..1`) have been observed, they store numeric estimates alongside `observation_count >= 0`.
- **Unmeasured values:** When no benchmark or runtime telemetry exists yet for a metric, pass `null` (`None`) and `observation_count: 0`. ATLAS never fabricates default benchmark scores.

### Constraint Evaluation Engine
Evaluates all registered models against an exact immutable Application Contract version (`contract_id`) and task category (`task_category`) **before** any model selection or provider execution. No external provider API calls are made during evaluation.

- `POST /api/evaluations/constraints`
  ```json
  {
    "contract_id": "ctr_1234567890ab",
    "task_category": "coding",
    "estimated_input_tokens": 1000,
    "estimated_output_tokens": 500
  }
  ```
- Example Response (`FEASIBLE`):
  ```json
  {
    "success": true,
    "contract_id": "ctr_1234567890ab",
    "contract_name": "Customer Support Contract",
    "contract_version": 1,
    "task_category": "coding",
    "status": "FEASIBLE",
    "eligible_models": [
      {
        "model_id": "mdl_1234567890ab",
        "provider": "google",
        "model_name": "Gemini 2.5 Flash",
        "estimated_cost": 0.00045,
        "estimated_latency_ms": 850.0,
        "estimated_quality_score": 0.89
      }
    ],
    "rejected_models": [],
    "total_models_evaluated": 1
  }
  ```

#### `FEASIBLE` vs `INFEASIBLE` & Missing-Data Behavior
- **`FEASIBLE`:** At least one active registered model satisfies **every** applicable hard constraint.
- **`INFEASIBLE`:** Zero registered models satisfy all hard constraints (or no models are registered).
- **Missing data never passes:** If required pricing, task-specific latency, task-specific quality, or privacy metadata is unavailable, the model is rejected with an explicit unavailability code rather than assumed compliant.
- **Rejection Reason Codes:**
  - `INACTIVE_MODEL`
  - `DISALLOWED_PROVIDER`
  - `COST_ESTIMATE_UNAVAILABLE` / `MAX_COST_EXCEEDED`
  - `LATENCY_ESTIMATE_UNAVAILABLE` / `MAX_LATENCY_EXCEEDED`
  - `QUALITY_ESTIMATE_UNAVAILABLE` / `MIN_QUALITY_NOT_MET`
  - `MISSING_REQUIRED_CAPABILITY`
  - `UNKNOWN_PRIVACY_ATTRIBUTE`

### Multi-objective Model Ranking
Ranks only models that pass Milestone 3 **Constraint Evaluation** (`FEASIBLE` models) using the exact immutable contract version's `soft_preferences` weights. Soft preferences never override hard constraints.

- `POST /api/rankings/models`
  ```json
  {
    "contract_id": "ctr_1234567890ab",
    "task_category": "coding",
    "estimated_input_tokens": 1000,
    "estimated_output_tokens": 500
  }
  ```
- Example Response (`FEASIBLE`):
  ```json
  {
    "success": true,
    "contract_id": "ctr_1234567890ab",
    "contract_name": "Customer Support Contract",
    "contract_version": 1,
    "task_category": "coding",
    "status": "FEASIBLE",
    "ranked_models": [
      {
        "rank": 1,
        "model_id": "mdl_1234567890ab",
        "provider": "google",
        "model_name": "Gemini 2.5 Flash",
        "total_score": 85.0,
        "objective_scores": {
          "cost_score": 100.0,
          "latency_score": 100.0,
          "quality_score": 0.0
        },
        "estimated_cost": 0.00045,
        "estimated_latency_ms": 850.0,
        "estimated_quality_score": 0.89
      }
    ],
    "rejected_models": [],
    "total_models_evaluated": 1
  }
  ```

#### Scoring, Normalization & Tie-Breaking
- **Min-Max Normalization (`[0, 100]` across eligible candidates):**
  - `cost_score = (max_cost - model_cost) / (max_cost - min_cost) * 100`
  - `latency_score = (max_latency - model_latency) / (max_latency - min_latency) * 100`
  - `quality_score = (model_quality - min_quality) / (max_quality - min_quality) * 100`
  - **Equal values:** If all eligible candidates share the same value for an objective (including a single candidate), every candidate receives `100.0` for that objective (zero-division safe).
- **Weighted Total Score:**
  `total_score = (cost_score * cost_weight) + (latency_score * latency_weight) + (quality_score * quality_weight)`
- **Deterministic Tie-Breaking (after descending `total_score`):**
  1. Higher `estimated_quality_score`
  2. Lower `estimated_cost`
  3. Lower `estimated_latency_ms`
  4. Ascending `model_id`
- **Missing Data:** If a positive-weight objective is missing its metric, the candidate is excluded (`MISSING_RANKING_METRIC`) rather than fabricated. If an objective has `0.0` weight, a missing metric does not invalidate the candidate.
- **Hard Constraints vs. Soft Preferences:** Hard constraints determine eligibility (`FEASIBLE` vs `INFEASIBLE`); soft preferences only rank already-eligible candidates.

### Model Execution & Intelligent Routing
Executes the full ATLAS pipeline: **Contract → Constraint Evaluation → Multi-objective Ranking → Provider Execution → Execution Log Persistence**.

- `POST /api/routing/execute`
  ```json
  {
    "contract_id": "ctr_1234567890ab",
    "task_category": "coding",
    "prompt": "Explain Python decorators in two sentences.",
    "estimated_input_tokens": 200,
    "estimated_output_tokens": 150
  }
  ```
- **Fallback Policy:** Fallback is disabled by default (`hard_constraints.allow_fallback = false`). When `allow_fallback: true` is set on the contract, ATLAS falls back in exact ranking order only across `FEASIBLE` candidates and only on retryable transient errors (`PROVIDER_TIMEOUT`, `PROVIDER_NETWORK_ERROR`, `PROVIDER_RATE_LIMITED`, `PROVIDER_SERVER_ERROR`, `PROVIDER_INVALID_RESPONSE`, `PROVIDER_NOT_CONFIGURED`, `NVIDIA_FUNCTION_DEGRADED`). Non-retryable errors (`PROVIDER_AUTH_ERROR`, `PROVIDER_INVALID_MODEL`, `UNSUPPORTED_OPERATION`) never trigger fallback.
- **Estimated vs. Actual Metrics:** `estimated_cost` is always computed from token estimates and Model Registry pricing. `actual_input_tokens`, `actual_output_tokens`, and `actual_cost` are populated only when the provider returns actual token usage; otherwise they remain `null`. Every run is appended to the `execution_logs` SQLite table.

### Adaptive Feedback & Optimization
Learns from genuine historical `execution_logs` observations and updates `model_performance` estimates for future Constraint Evaluation and Multi-objective Ranking.

- **Endpoints:**
  - `POST /api/feedback/process` *(optional `{ "alpha": 0.2, "quality_evaluations": [...] }`)* — processes unprocessed `execution_logs` idempotently.
  - `GET /api/feedback/summary` — returns cumulative logs examined, valid observations processed, skipped logs, distinct models/categories updated, and last processing timestamp.
  - `GET /api/feedback/models/{model_id}` — returns per-category latency, availability, quality estimates, observation counts, and last update timestamp.
- **EMA Formula:**
  `new_estimate = alpha * new_observation + (1 - alpha) * previous_estimate` (`0 < alpha <= 1`, default `0.2`). The first valid observation initializes the estimate directly.
- **Observation & Safety Rules:**
  - **Latency:** Updated only from `SUCCEEDED` logs with valid `actual_latency_ms > 0`; extreme latency spikes (`> 5x` previous estimate after `>= 5` observations) are clamped to prevent permanent distortion.
  - **Availability:** Updated via EMA using `1.0` for `SUCCEEDED` and `0.0` for `FAILED`.
  - **Quality:** Never inferred from latency or HTTP status. `estimated_quality_score` is preserved unless an explicit validated `quality_evaluations` entry is provided.
  - **Cost & Pricing:** Model per-million-token prices are never overwritten by single-request costs; missing actual measurements are ignored rather than fabricated.
  - **Idempotency & Concurrency:** Processed execution IDs are recorded in `feedback_processed_logs` inside serialized `BEGIN IMMEDIATE` transactions so duplicate runs never double-count observations. Inactive models and `INFEASIBLE` logs are skipped.
  - **Future Routing:** Updated `model_performance` estimates are automatically read by `ConstraintEvaluator` and `ModelRanker` without altering hard-constraint or weighted-ranking formulas.
