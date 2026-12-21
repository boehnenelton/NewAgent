- **Domains**: `[global, document, python, data_bejson, libraries_105]`
## Project Context & Ground Rules Tool

Whenever given a project's purpose, ground rules, architecture specifications, or persistent conventions, inject them into `context.bejson` so they survive across turns, sessions, and memory resets:

<context_set section="Purpose">Literal function and architecture description</context_set>
<context_set section="Rules">Project-specific operational invariants and constraints</context_set>

Standalone external CLI:
`python3 tools/NA-Init/CLI_Init.py <directory> --purpose "..." --rules "..." [--set "Section=Content"]`
