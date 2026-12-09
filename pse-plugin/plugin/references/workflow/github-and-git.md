# Git, issue tracking, and delivery

The repository's tracker is the one provided by the Git host named in `origin`:
use `gh` for GitHub and `fj` for Forgejo. For another host, inspect its live
command help before using its tracker. If no tracker exists, Design presents
the complete plan in the conversation; the investigator's acceptance there is
the handoff, and the commit message records the question, reference case,
tolerance and its origin for a correctness check, and comparisons for agreement
with data. Create no additional record file or lifecycle store.

## Issue plans

When a tracker exists, its issue body owns the complete current plan: settled
scientific and architectural choices, owners, implementation sequence,
exclusions, checks, stop conditions, and progress. Comments retain discussion,
review findings, execution reports, and amendment history. Incorporate
accepted amendments into the body and remove superseded
instructions so Build does not assemble an active plan from conflicting
comments. Link equations, methods, decisions, and evidence in their durable
owners rather than copying a second editable scientific source.

Retrieve the exact repository and issue with the host command, read the complete
body and relevant comments, and follow pagination. Do not proceed from search
snippets, truncated output, an earlier summary, or an old local copy. A
temporary reading copy or publication draft stays untracked outside source;
retain the only draft when publication fails, and remove it after successful
publication and read-back. Record the captured body identity and implementation
base in the handoff, not a new plan database.

Write to the tracker only with authority. Keep the body current at meaningful start,
amendment, handoff, review, and completion points. Optional reviewer suggestions
do not expand scope or acceptance until accepted through the existing
authority.

Standalone issues are normal. Use parent or sub-issue relationships only for
genuine decomposition. Labels describe work and remain advisory; preserve
existing labels and ask before creating a repository label set. Tracker
features such as issue types, Projects, blocking relationships, and repository
rules are optional. Inspect live help before using them; request any required
new permission before changing credentials. Milestones, labels, and boards
follow the repository's own conventions; PSE prescribes none.

Native dependency links record real prerequisites; parent relationships record
decomposition. Preserve satisfied links as ordering history and remove or
replace only genuinely obsolete prerequisites under current authority. A closed
cancelled issue, unreadable dependency, or closed-unmerged pull request does
not prove completion. Reconcile live readiness after relevant completion,
reopening, or relationship changes, using a repository's deterministic command
when one exists. Keep readiness, execution authority, scientific acceptance,
and integrated delivery distinct.

After every mutation, reread the issue, relationship, Project membership, pull
request, or repository state. Automated checks are optional repository context
unless the investigator names one as acceptance evidence or branch rules
require it.

## Synchronize before work

Discover the repository root, remotes, remote default branch, canonical
checkout, current worktrees, and branch from live Git and origin-host state. Do
not assume `origin` or `main` exists.

When repository guidance supplies the exact clean base and explicitly forbids
fetch, pull, merge, or other remote synchronization, treat the checked-out
commit as the captured base after verifying it locally. Create the feature
branch directly; that repository-specific prohibition overrides the general
synchronization sequence below.

When no remote exists, verify the intended local base and clean checkout from
live Git state, then create the feature branch or attached worktree from that
local commit. Keep the accepted conversation handoff and delivery local; create
no additional record store. Verify command directory, checkout, branch, and
recorded worktree agree.

When a remote exists, before capturing the implementation base:

1. Fetch the primary remote with pruning.
2. Require the canonical default-branch checkout to be clean.
3. Fast-forward the local default branch to its remote-tracking branch with
   `git merge --ff-only`.
4. Stop on dirty, ahead, diverged, detached, or ambiguous state.
5. Create the feature branch or attached worktree from the synchronized commit.
6. Verify command directory, task-visible checkout, branch, and recorded
   worktree agree.

Never reset, rebase, auto-stash, discard work, or branch from a stale local
default to force preparation through.

## Integration authority

During opening alignment, record whether the endpoint includes commit, push,
pull-request creation, merge, remote-head deletion, local branch removal, and
worktree cleanup. Do not ask again when the exact approved conditions hold.

Private repositories without remote rules may use direct integration when
selected. Public, collaborative, or protected repositories normally use a pull
request. A remote rule that requires a pull request overrides a direct
preference and must be reported.

**Upstream open-source fork (non-invasive mode).** When contributing to an
upstream repository (such as `idaes-pse` or another community library) whose
maintainers do not adopt PSE records, prefer the `skills-only` footprint, which
writes nothing to the repository; when local records help, keep them
fork-local ([Setup footprints](setup-maintenance.md#footprints)) and listed in
`.git/info/exclude`, never in the tracked `.gitignore`. Follow the
upstream repository's own test runner, style, and pull-request conventions, and
carry the scientific rationale in the pull-request description and tests.

### Upstream PR preflight

An upstream pull request carries only what its maintainers asked for, because
anything else is noise they must review or strip. Before opening one, check:

- **The template decides AI disclosure.** Read the repository's
  `.github/PULL_REQUEST_TEMPLATE.md` (or `.github/PULL_REQUEST_TEMPLATE/`) and
  contributing guide first. When it requires LLM-use disclosure, complete that
  checklist or statement truthfully; mandatory disclosure outranks trailer
  removal.
- **Otherwise no AI co-author trailers.** When upstream asks for no disclosure,
  remove `Co-Authored-By` and generated-by lines from commits and the
  description.
- **No local tracker identifiers.** Remove fork issue numbers, run labels,
  internal slugs, and local paths; cite upstream issues only.
- **Slim, verified diff.** Read `git diff <upstream>/<base>...HEAD` in full; drop
  unrelated edits, formatting churn, and debug output, and run upstream's tests.
- **Fork-local scaffolding stays excluded.** `git status` and the diff list no
  `AGENTS.md`, host instruction pointer, `docs/pse/` (or legacy
  `docs/scientific/`), hook configuration, or scratch file.

Before direct integration, synchronize the clean default branch, run a
nonmutating trial merge with `git merge-tree --write-tree`, perform the agreed
scientific review, and use a squash merge when selected. Pull requests may merge
independently; they need not be leaves or members of a larger set.

## Retire work reversibly

**Recover before you remove:** before deleting superseded paths or retiring
a study, `supporting` entry, or replaced `current` set, push an
`archive/<study>/<run-or-revision>` tag on the commit that holds them and
verify that the remote ref resolves and checks out those files. Cut every
consumer, such as notebooks, display generators, and
[`analyses/authority.json`](analysis-sets.md#analysis-authority) keys, over
to the replacement before the live copy goes. Never rewrite history to retire
work: Git history stays reachable, so published commit pins keep resolving.
Never-integrated `.pse-runs/` scratch has no commit to tag; keep its case
tables and unique diagnostics in an approved external store before
cleaning it. Recoverable history preserves negative results and their
provenance without keeping obsolete copies in the active tree.

## Closeout

After the host confirms the pull request merged and the remote head is deleted:

1. Fetch with pruning.
2. Fast-forward the clean canonical default branch when safe.
3. Run `git sync --delete` or a narrowly equivalent guarded cleanup only when
   cleanup authority exists.
4. Remove only outcome-owned, clean merged worktrees and branches.
5. Finish on the synchronized local default branch when the task controls that
   checkout.

Never delete the current branch, a default branch, a branch active in any
worktree, a dirty or diverged branch, or an unverified branch. A squash- or
rebase-merged branch may be force-deleted only when the host confirms its
matching pull request merged. Preserve each skipped target and report why.

Git hooks do not report host-side merges. Keep synchronization explicit at
construction and closeout.
