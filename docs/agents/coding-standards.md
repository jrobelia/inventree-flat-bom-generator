# Coding standards: flat BOM additions

Extends `/workflow:coding-standards` and the toolkit's `docs/agents/coding-standards.md` ([GitHub](https://github.com/jrobelia/inventree-plugin-ai-toolkit/blob/main/docs/agents/coding-standards.md)).

- **Verify:** the toolkit's `test-inventree-plugin` skill, on container path `/workspace/plugins/inventree-flat-bom-generator` (or a worktree's path). Without the toolkit's devcontainer, run the commands in `.github/workflows/ci.yaml` and list the integration and Playwright tests as unrun.
- **Bundle:** after a change under `frontend/src/`, run `npm ci && npm run build` in `frontend/` and commit the rebuilt `flat_bom_generator/static/Panel.js` in the same PR. InvenTree serves that file, so a source-only fix never reaches users. Build in the devcontainer or on another Linux machine; a build made directly on Windows has embedded the wrong InvenTree API version.
- **Tests that mock `flat_bom_generator.views`** import `FlatBOMView` inside `setUp` (example: `test_stock_enrichment.py`). InvenTree reloads plugin modules mid-suite, so a view imported at the top of the file is the old copy while the mock patches the new one.
- **BOM fixtures** load with `call_command('loaddata', <absolute path>)` (example: `test_complex_bom_structures.py`). Django's `fixtures = [...]` does not find a plugin's files, and InvenTree's validation refuses many test BOMs built in code (ADR 0001).
- **Older docs:** `docs/reference/ARCHITECTURE.md` and `flat_bom_generator/tests/TEST-PLAN.md` describe the code only. The process they still carry (test and deploy commands, code-first tests, manual checklists, documents to keep in sync) is retired; #51 removes the first file.
