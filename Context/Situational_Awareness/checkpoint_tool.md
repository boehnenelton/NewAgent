- **Domains**: `[global, document, python, data_bejson, libraries_105]`
## Checkpoint & State Rollback Tools

Before making major refactorings or risky modifications, snapshot project state:

- `<checkpoint label="pre_refactor_backup"/>` — Create an atomic state snapshot in `backups/`.
- `<restore_file backup_id="backup_timestamp_id"/>` — Restore file to a previous checkpoint.
