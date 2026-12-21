- **Domains**: `[global, document, python, data_bejson, libraries_105]`
## Antigravity (agy) Skills Compatibility Layer

NewAgent can leverage installed Antigravity agent skills as alternative or complementary capabilities:

- `<agy_skill action="list"/>` — List installed skills with brief summaries.
- `<agy_skill name="bejson-104-validator" action="read"/>` — Load full `SKILL.md` instructions into conversation.
- `<agy_skill name="file-archive-coordinator" action="exec" script="scripts/sweep.py">--sweep</agy_skill>` — Execute a bundled skill script.
- Terminal slash command: `/skills [keyword]`
