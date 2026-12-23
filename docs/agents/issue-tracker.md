# Issue tracker: GitHub

Issues and PRDs for this repo live as GitHub issues. Use the `gh` CLI for all operations.

## Conventions

- **Create an issue**: `gh issue create --title "..." --body "..."`. Use a heredoc for multi-line bodies.
- **Read an issue**: `gh issue view <number> --comments`, filtering comments by `jq` and also fetching labels.
- **List issues**: `gh issue list --state open --json number,title,body,labels,comments --jq '[.[] | {number, title, body, labels: [.labels[].name], comments: [.comments[].body]}]'` with appropriate `--label` and `--state` filters.
- **Comment on an issue**: `gh issue comment <number> --body "..."`
- **Apply / remove labels**: `gh issue edit <number> --add-label "..."` / `--remove-label "..."`
- **Close**: `gh issue close <number> --comment "..."`

Infer the repo from `git remote -v` — `gh` does this automatically when run inside a clone.

## Relationships

Parents and blockers are native GitHub links, not text in the body.

- **Sub-issue**: `gh issue create --parent <parent> ...`, or `gh issue edit <child> --parent <parent>`.
- **Blocking**: `gh issue create --blocked-by <n>,<n> ...`, or `gh issue edit <child> --add-blocked-by <blocker>`. A ticket can start when every blocker is closed or in the batch being built.
- **Open blockers**: `gh api repos/{owner}/{repo}/issues/<n> --jq .issue_dependencies_summary.blocked_by`; 0 means it can start.
- **Children of a parent**: `gh api repos/{owner}/{repo}/issues/<parent>/sub_issues`.
- **gh older than 2.94** (no `--parent` or `--blocked-by`): `gh api -X POST repos/{owner}/{repo}/issues/<parent>/sub_issues -F sub_issue_id=<child-id>` and `gh api -X POST repos/{owner}/{repo}/issues/<child>/dependencies/blocked_by -F issue_id=<blocker-id>`. Each id is the issue's database id, `gh api repos/{owner}/{repo}/issues/<n> --jq .id`, not its `#number`.

## Milestones

Milestones are Jon's. Agents read them and never create, rename or move them.

- Numbered milestones (`Milestone 3.5`, `Milestone 4`) run in number order: finish the lowest open one first.
- Other open milestones are side tracks, shown beside the current numbered one unranked, unless they have a due date, which sets their place.
- `Parking Lot` and `Icebox` hold parked work and come last in any frontier or list of work.
- List open milestones before filing or picking work: `gh api repos/{owner}/{repo}/milestones --jq '.[] | {title, due_on, open_issues}'`.
- A ticket filed from a spec gets the spec's milestone (`gh issue create --milestone "<title>"`).
- "Build <milestone>" means building its open tickets as one batch, in blocker order.

## Pull requests as a triage surface

**PRs as a request surface: yes.** _(`/triage` reads this flag. The repo is public and gets PRs from outside contributors.)_

PRs run through the same labels and states as issues, using the `gh pr` equivalents. Read an outside PR's diff before running its code.

- **Read a PR**: `gh pr view <number> --comments` and `gh pr diff <number>` for the diff.
- **List external PRs for triage**: `gh pr list --state open --json number,title,body,labels,author,authorAssociation,comments` then keep only `authorAssociation` of `CONTRIBUTOR`, `FIRST_TIME_CONTRIBUTOR`, or `NONE` (drop `OWNER`/`MEMBER`/`COLLABORATOR`).
- **Comment / label / close**: `gh pr comment`, `gh pr edit --add-label`/`--remove-label`, `gh pr close`.

GitHub shares one number space across issues and PRs, so a bare `#42` may be either — resolve with `gh pr view 42` and fall back to `gh issue view 42`.

## When a skill says "publish to the issue tracker"

Create a GitHub issue.

## When a skill says "fetch the relevant ticket"

Run `gh issue view <number> --comments`.

## Wayfinding operations

Used by `/wayfinder`. The **map** is a single issue with **child** issues as tickets.

- **Map**: a single issue labelled `wayfinder:map`, holding the Notes / Decisions-so-far / Fog body. `gh issue create --label wayfinder:map`.
- **Child ticket**: a sub-issue of the map (see **Relationships**). Labels: `wayfinder:<type>` (`research`/`prototype`/`grilling`/`task`). Once claimed, the ticket is assigned to the driving dev.
- **Blocking**: native issue dependencies (see **Relationships**).
- **Frontier query**: list the map's open sub-issues, drop any with an open blocker (see **Relationships**) or an assignee; first in map order wins.
- **Claim**: `gh issue edit <n> --add-assignee @me` — the session's first write.
- **Resolve**: `gh issue comment <n> --body "<answer>"`, then `gh issue close <n>`, then append a context pointer (gist + link) to the map's Decisions-so-far.
