# Goal: Persistent task-checklist system, HTML report tool, project tracker tool, keyword-triggered tool docs
- **Domains**: `[global, document, python, data_bejson, libraries_105]`

- [ ] Task checklist BEJSON schema + 4 action tags (create/check/add/view)
- [ ] Auto-cleanup: scan cwd for completed checklists >24h old on every cwd navigation, delete them
- [ ] HTML report template (becss-styled) + 2 action tags (create/append)
- [ ] Project tracker tool: append a properly-formatted entry to .bejson_project.json
- [ ] 4 situational docs + trigger rows: report, task, plan, project
- [ ] Register all new tags in ACTION_PATTERN + brief system-prompt pointers
- [ ] Test everything (unit + end-to-end)
- [ ] Propose additional workflow-keyword suggestions (NOT implemented, per explicit instruction)
- [ ] Version bump, changelog, package
