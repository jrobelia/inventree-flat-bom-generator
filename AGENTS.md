# InvenTree Flat BOM Generator

An InvenTree plugin that flattens a nested BOM into one list of parts to buy, with quantities added up and checked against stock.

Home: OpenRespirator (InvenTree dev server).

- **Toolkit.** At its Home this repo is the folder `plugins/inventree-flat-bom-generator` of the private repo [`jrobelia/inventree-plugin-ai-toolkit`](https://github.com/jrobelia/inventree-plugin-ai-toolkit). The toolkit's `AGENTS.md` and `docs/agents/` apply here too, and this repo's file wins where they differ; a cloud session reads them from the toolkit's own checkout. A session started in this repo does not list the toolkit's skills (`.claude/skills/`): read the testing skill's `SKILL.md` by path. Jon types the deploy skill, from a session started in the toolkit.
- Repo details for the shared skills: `docs/agents/`.

## Overrides

None.
