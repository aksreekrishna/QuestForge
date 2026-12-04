# Frontend (React + TypeScript + Vite)
Folder: `frontend/`. `npm ci`, then `npm run dev` (http://localhost:5173, proxies `/api` to port 8000), `npm test`, `npm run build`. FastAPI serves `frontend/dist` when it exists, otherwise a basic fallback page.

## Screens
| Route | Screen | Notes |
|---|---|---|
| (not signed in) | Sign in / create account | Labelled fields, password hint, server errors shown; any 401 later returns you here |
| `#/forge` | Forge | Submits a background job and polls it; "Stop waiting" cancels polling (the quest may still appear in the library) |
| `#/library` | Library | Debounced search, paged "Load more", trash view, empty/loading/error states |
| `#/library/{id}` | Quest editor | Edit title, hook, difficulty, objectives, branches, rewards; save as a new version with conflict detection; history and revert; trash and restore; stream engine code |
| `#/chat` | Assistant | Saved sessions (id kept in localStorage and cleared on sign-out), streaming, Stop, Ctrl+Enter, new chat |
| `#/admin` | Operations (admins only) | Counts, jobs, AI usage per task, error rate and latency over the last 5 minutes |

## Design system (`src/tokens.css`)
Tokens for colour, spacing, radius, shadow, type and code colours, in light and dark themes. Identity: celadon paper, pine ink, magenta accent, brass shadows. Components are plain classes (`btn`, `card`, `row`, `banner`, `empty`, `msg`, `code`, `grid`, `stat`).

## Quality decisions
- **Typed API client** (`src/api.ts`): response types mirror the backend; failures become `ApiError` with code, message, request id and field details, shown in an alert banner with a reference number.
- **No `dangerouslySetInnerHTML`:** markdown is parsed to data and rendered as React elements, so model output cannot inject HTML (unit and flow tested).
- **Accessibility built in:** skip link, focus moves on navigation, `aria-current`, labels on every control (a test checks each screen), `role=alert` for errors, `aria-live` regions, visible focus rings, 44px touch targets, reduced-motion support, scoped table headers.
- **Streaming:** SSE parsed by a tested function; requests are abortable; leaving a screen cancels in-flight calls.
- **Responsive:** single column under 600px.

## Tests
23 vitest tests (parsers, markdown safety, and flow tests for sign-in, expired sessions, forge, library, editor, chat and admin against a fake server). Playwright specs in `frontend/e2e/` cover the full journey in Chrome desktop and a phone viewport, account isolation, keyboard-only use, axe accessibility checks and sideways scroll. They are typechecked and run in CI, but have not been run in a real browser by the author yet.

## Not done
- A node-graph view of quest branches (the editor is form-based).
- Manual checks at 375px, keyboard-only and with a screen reader.
- Buttons for account deletion (the API exists), settings and export.
- Syntax highlighting is a small built-in tokenizer, not a full grammar.
