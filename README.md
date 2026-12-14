# ATLAS — Intelligent AI Model Router

ATLAS is a Manifest V3 Chrome Extension built with React, TypeScript, Vite, CRXJS, and Tailwind CSS. It is designed to intelligently route prompts across **OpenAI**, **Google Gemini**, and **Anthropic Claude** based on task requirements, latency, and cost.

> **Current Status:** Phase 1 — Foundation Implementation.
> This release establishes the extension architecture, Manifest V3 configuration, developer-tool UI, local storage wrapper, and testing toolchain. **No live AI API integrations, API key storage, or model routing logic are implemented in Phase 1.**

## Features (Phase 1)

- **Extension Popup UI:** Dark, developer-focused dashboard built with Tailwind CSS and Lucide icons.
- **Chat Workspace:** Conversation view, prompt input, empty state explaining ATLAS, model selection placeholder, and automatic routing toggle placeholder.
- **Analytics Dashboard (Placeholder):** Structural cards for Total Requests, Estimated API Cost, Average Latency, Model Usage, and Provider Comparison (no fabricated metrics).
- **Settings & Providers:** General settings, theme preference, routing strategy placeholder, and provider cards for **OpenAI**, **Google Gemini**, and **Anthropic Claude** marked as `Not Connected`.
- **Manifest V3 Background Service Worker:** Minimal lifecycle listener (`onInstalled`) and `storage`-only permissions.

## Technology Stack

- **UI:** React 19, TypeScript, Tailwind CSS v4, Lucide React
- **Extension Build:** Vite, `@crxjs/vite-plugin`, Chrome Manifest V3
- **Storage:** Chrome Storage API (`chrome.storage.local` with `localStorage` fallback for local dev/tests)
- **Testing:** Vitest, Testing Library, Playwright (initial configuration)

## Installation

1. Clone the repository and install dependencies:
   ```bash
   npm install
   ```
2. Build the production extension bundle:
   ```bash
   npm run build
   ```
3. Load the extension in Chrome:
   - Open `chrome://extensions/`
   - Enable **Developer mode** (top right)
   - Click **Load unpacked**
   - Select the generated `dist/` directory

## Development Commands

| Command | Description |
| --- | --- |
| `npm run dev` | Start Vite + CRXJS development server |
| `npm run typecheck` | Run TypeScript compiler type checks (`tsc -b --noEmit`) |
| `npm run test` | Run Vitest unit tests |
| `npm run test:watch` | Run Vitest in watch mode |
| `npm run test:e2e` | Run Playwright E2E tests |
| `npm run build` | Typecheck and build production bundle to `dist/` |

## Production Build

```bash
npm run build
```

The compiled Manifest V3 extension is output to `dist/`.

## Roadmap

- **Phase 1 (Complete):** Project architecture, Manifest V3 setup, developer UI, storage abstraction, and test tooling.
- **Phase 2:** Secure provider configuration, API key management, and direct provider adapters (OpenAI, Gemini, Anthropic).
- **Phase 3:** Intelligent prompt classification and automatic model routing engine.
- **Phase 4:** Live analytics, cost estimation, latency tracking, and routing rule customization.

## License

MIT License — see [LICENSE](./LICENSE).
