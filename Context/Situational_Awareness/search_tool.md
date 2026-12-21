- **Domains**: `[global, document, python, data_bejson, libraries_105]`
## Codebase Search & Inspection Tools

Use native declarative search tags to explore the directory structure and codebase without spawning noisy shell pipes:

- `<find_files pattern="*.py" base="."/>` — Find files matching glob pattern.
- `<search_text pattern="def assemble_bubble" path="lib/"/>` — Fast regex text search across files.
- `<fuzzy_find query="context bubble"/>` — Fuzzy search file names and paths.
- `<tree_view path="." depth="3"/>` — Visual ASCII directory tree up to depth.
