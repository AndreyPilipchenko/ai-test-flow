# Specs

One folder per spec, containing `spec.md` and `test-cases.md`. A spec counts as approved only after a person approves its pull request. The first spec arrives in M1a.

`npm run check:traceability` reads these formats:

- Folder `SPEC-001-short-name`, with a `spec.md` that starts with `# SPEC-001: `
- Criteria in `spec.md`: `- **AC-1:** text`
- Cases in `test-cases.md`: a table row `| TC-001 | title | AC-1, AC-2 | ...`
- Status lines in `test-cases.md`: `- **Automated:** TC-001` and `- **Planned:** TC-002`
- Tests carry the case as a tag: `{ tag: '@TC-001' }`
