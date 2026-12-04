# Layer 0.1: Research notes
Status: written from general knowledge, not live browsing. Before publishing, open each tool and verify the "Gap" column yourself.

| Tool category | Examples | Strength | Gap QuestForge targets |
|---|---|---|---|
| General code assistants | GitHub Copilot, Claude, ChatGPT | Strong code completion and chat | No game-design context, no quest structure, answers are not tied to a saved design |
| AI NPC / dialogue tools | Inworld, Convai | Runtime character dialogue | Focus on NPC speech, not designer-side quest logic or engine code |
| AI narrative games | AI Dungeon | Fun open-ended story | Output is prose for players, not structured data for developers |
| Quest/dialogue authoring | Articy:draft, Yarn Spinner, Twine | Mature node-based authoring | No generation; manual work from a blank page |

## Positioning
QuestForge sits between authoring tools and code assistants: it generates a **structured quest** (objectives, branches, rewards) and converts that same design into **engine-specific state-machine code**.

## Technical research questions (answer these in Layers 3 and 7)
1. How reliable is "JSON only" prompting versus tool use or structured output for quest schemas?
2. How should long chat history be trimmed without losing the engine and design context?
3. What makes a generated quest "good"? (Valid JSON, reachable objectives, consistent difficulty, no dead-end branches.)
4. How do we measure generated code quality? (Compiles or parses, covers every objective, handles each branch.)
5. What does one quest cost in tokens, and how much does caching save?
