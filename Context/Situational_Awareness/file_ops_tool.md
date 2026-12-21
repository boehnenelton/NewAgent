- **Domains**: `[global, document, python, data_bejson, libraries_105]`
## Native File Operations Tools

Prefer declarative action tags over raw shell redirection for precise diffing and backup protection:

- `<read_file path="path/to/file"/>` — Read file contents.
- `<write_file path="path/to/file">content</write_file>` — Create or overwrite file with automated checkpoint.
- `<edit_file path="path/to/file"><old_text>exact match</old_text><new_text>replacement</new_text></edit_file>` — Surgical single-block text replacement.
- `<copy_file src="source/path" dst="destination/path"/>` — Copy file.
- `<diff_file path="path/to/file"/>` — Inspect unstaged diff against last checkpoint.
- `<delete_file path="path/to/file"/>` — Delete file.
