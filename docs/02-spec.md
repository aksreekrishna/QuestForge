# Layer 0.2: Product spec
## Users
- **Indie dev (primary):** wants a quest skeleton and engine code fast.
- **Game designer (secondary):** wants branches and difficulty tuned without writing code.
- **Student/learner:** wants explained gameplay code with trade-offs.

## User stories
| ID | Story | Priority |
|---|---|---|
| U1 | As a dev, I ask a gameplay coding question for my engine and get streamed, correct code | Must |
| U2 | As a designer, I generate a quest from theme, level and tone | Must |
| U3 | As a dev, I save, reopen and delete quests | Must |
| U4 | As a dev, I convert a quest into engine code | Must |
| U5 | As a designer, I edit objectives and branches and re-validate | Should |
| U6 | As a dev, I export a quest as JSON or engine files | Should |
| U7 | As a user, I have an account and my quests are private | Should |
| U8 | As a user, I see how many tokens and how much cost a request used | Could |
| U9 | As a designer, I view the quest as a node graph | Could |

## Scope
- **In (v1):** U1 to U7, English only, web UI, 4 engines.
- **Out (v1):** runtime NPC dialogue, image or audio generation, multiplayer collaboration, mobile app, payments.

## Non-functional targets
- First streamed token under 2 seconds on typical requests.
- 99% of quest generations return valid schema (measured by evals, Layer 7).
- Works at 375px wide and with keyboard only.
- No API key or secret ever reaches the browser.
- A provider outage shows a clear message and never loses saved data.

## Quest schema v1
`title, hook, difficulty 1-5, objectives[{id,text,type}], branches[{if,then}], rewards[], state_machine_gdscript`
Open question: move the engine-specific field out of the quest (it should be generated on demand per engine).


## Status at v1.0.0
| ID | Story | Status |
|---|---|---|
| U1 | Streamed code answers for my engine | Done |
| U2 | Generate a quest from theme, level and tone | Done (background job, validated structure) |
| U3 | Save, reopen and delete quests | Done (with trash and restore) |
| U4 | Convert a quest into engine code | Done |
| U5 | Edit objectives and branches and re-validate | Done (form editor with versions and conflict detection) |
| U6 | Export a quest as JSON or engine files | Partial: JSON export exists as an operator script (`scripts/export.py`); no download button, no engine files |
| U7 | Account with private quests | Done (no email verification, password reset or MFA) |
| U8 | See tokens and cost per request | Partial: streamed `usage` events and an admin page; no per-user display |
| U9 | Node graph view of a quest | Not done |
Out of scope as planned: runtime NPC dialogue, images and audio, multiplayer collaboration, mobile app, payments.
