- **Domains**: `[global, document, python, data_bejson, libraries_105]`
## Subagent Delegation System

Delegate heavy, parallel, or specialized tasks to autonomous sub-agents:

- Enable in config via `subagents_enabled: true`.
- Dispatch subagents via `lib/lib_bejson_newagent_subagent_dispatch.py`.
- Subagents execute in isolated workspaces with dedicated session transcripts and communicate status back to the coordinator.
