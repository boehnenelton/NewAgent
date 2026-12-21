- **Domains**: `[global, document, python, data_bejson, libraries_105]`
## BEJSON Action Tags

Use specialized BEJSON action tags instead of manual JSON file manipulation to guarantee O(1) field map integrity and valid schemas:

- `<bejson_create path="file.104a.bejson" format="104a" records_type='["Item"]'>[{"name": "id", "type": "string"}, {"name": "title", "type": "string"}]</bejson_create>` — Scaffold a new 104/104a/104db file.
- `<bejson_fields path="file.104a.bejson"/>` — Inspect field names, types, and positions.
- `<bejson_columns path="file.104a.bejson" columns="id,title"/>` — Query specific columns.
- `<bejson_add_field path="file.104a.bejson">{"name": "status", "type": "string"}</bejson_add_field>` — Add a new column.
- `<bejson_delete_field path="file.104a.bejson" field_name="status"/>` — Drop a column.
- `<bejson_create_record path="file.104a.bejson">["rec_001", "Initial Title"]</bejson_create_record>` — Append a record row.
- `<bejson_delete_record path="file.104a.bejson" row="0"/>` — Delete record at row index.
- `<bejson_set_value path="file.104a.bejson" row="0" field="title">Updated Title</bejson_set_value>` — Mutate a single cell.
