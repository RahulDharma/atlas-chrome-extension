# ATLAS Backend — Phase 2B, Step 1: Secure Backend Foundation

Node.js + Express + TypeScript backend foundation for the **ATLAS — Intelligent AI Model Router** Chrome Extension.

> **Status:** Phase 2B, Step 1 (Foundation Only).
> Provider integrations (Gemini, OpenAI, Anthropic), database persistence, and intelligent routing are intentionally excluded from this step.

## Features

- Express 5 with strict TypeScript (`NodeNext`)
- `GET /api/health` endpoint returning service status, environment, uptime, and timestamp
- Security middleware: `helmet`, explicit `cors` allowlist (rejects `*` in production), and `express-rate-limit`
- Zod-validated environment configuration (`src/config/env.ts`)
- Centralized 404 and error handling middleware (`src/middleware/error.middleware.ts`)

## Setup

1. Copy `.env.example` to `.env` if you need custom local overrides:
   ```bash
   cp .env.example .env
   ```
2. Install dependencies:
   ```bash
   npm install
   ```

## Available Scripts

| Script | Description |
| --- | --- |
| `npm run dev` | Start development server with `tsx watch` on `http://127.0.0.1:4000` |
| `npm run typecheck` | Run TypeScript type checking (`tsc -p tsconfig.json --noEmit`) |
| `npm run build` | Compile TypeScript to `dist/` |
| `npm start` | Run the compiled production server (`node dist/server.js`) |

## Health Check

```http
GET /api/health
```

Returns `200 OK`:
```json
{
  "status": "ok",
  "service": "atlas-backend",
  "environment": "development",
  "uptimeSeconds": 0,
  "timestamp": "2026-12-12T00:00:00.000Z"
}
```
