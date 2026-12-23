# Domain Docs

How the engineering skills should consume this repo's domain documentation when exploring the codebase.

## Before exploring, read these

- **The suite glossary**, for words shared by the Flat BOM, Build Order and Purchase List plugins: `docs/reference/inventree-bom-build-buy-suite/GLOSSARY.md` in the toolkit ([GitHub](https://github.com/jrobelia/inventree-plugin-ai-toolkit/blob/main/docs/reference/inventree-bom-build-buy-suite/GLOSSARY.md), private). `BOUNDARIES.md` beside it says which plugin owns what, and `docs/adr/` beside it holds the decisions that span them.
- **`GLOSSARY.md`** at this repo's root, for words only this plugin uses (Build Margin, Cut List). It does not exist yet: `/mattpocock-skills:domain-modeling` creates it when the first such word is settled.
- **`docs/adr/`**: read the ADRs that touch the area you're about to work in.

`docs/archive/` is frozen history, never a source.

If any of these files don't exist or can't be opened, **proceed silently**.

## Use the glossary's vocabulary

When your output names a domain concept (in an issue title, a refactor proposal, a hypothesis, a test name), use the term as the glossaries define it. Don't drift to synonyms they explicitly avoid.

If the concept you need isn't in either glossary yet, that's a signal: either you're inventing language the project doesn't use (reconsider) or there's a real gap (note it for `/mattpocock-skills:domain-modeling`).

## Flag ADR conflicts

If your output contradicts an existing ADR, surface it explicitly rather than silently overriding:

> _Contradicts ADR-0007 (planning lives in issues), but worth reopening because…_
