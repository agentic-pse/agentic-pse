# Code-surface review

Use this reference for Design, Build, and Review when scientific code is added,
repaired, replaced, or removed.
For consolidation and deliverable-led cleanup, activate
[streamlining](streamlining.md).

## Earn every addition

Treat every new executable line, symbol, wrapper, fallback, dependency,
configuration option, test, fixture, and public name as removable until a
specific equation, method, numerical risk, input/output requirement, retained
format, or identified external caller earns it.

For every material addition, record:

- file and responsibility;
- requirement that earns retention;
- superseded implementation, caller, wrapper, test, fixture, configuration, or
  explanation removed;
- why each removal is obsolete;
- executable lines added and removed, separate from tests, documents, and
  generated files.

## Exhaust and extend, never bypass

Before writing new code, locate the owning module, solver, library, or
data pipeline and exercise it as designed. On failure, diagnose inputs,
configuration, scaling, initialization, and usage, then retry through that path; a first error
does not justify abandoning it. Only concrete evidence that it lacks a needed
capability or has a defect, rather than a usage or setup error, justifies
revising or extending it, and the change is made in place so all callers
benefit. A parallel implementation splits the science: later fixes, safeguards,
and validation evidence no longer reach every result.

An ad-hoc parallel script, shadow implementation, or one-off bypass without
evidence why the owner cannot be used or extended is a review defect. An
unavoidable temporary bypass requires explicit investigator approval.
Independent reference methods that check the owner are not bypasses.

## Agree the code budget

When the owner sets a ceiling on gross added lines in executable files, Design
records it, the explicit base commit, and the rationale in the existing task or
issue. Use the accounting report's executable additions,
including comments and blanks; report tests, documents, generated files, and
other changes separately. Inspect classification rather than hiding runtime
code in another category. There is no universal ceiling, minimum, or target
to fill. Deletions do not buy extra additions.

At a set ceiling, or when an overrun is foreseeable, Build pauses further
additions and proposes the smallest revised ceiling. Account for all additions
already made and still proposed, grouped by responsibility: what is genuinely
new relative to the existing code, which accepted requirement needs it, and
why reuse or replacement cannot avoid it. Novelty means missing capability,
not an excuse to invent a new algorithm. Identify inspected alternatives and
remaining obsolete code. The user, or an acceptance
authority the user names other than the implementer, must approve the increase in the same
task or issue before further additions.

Keep the base and counting scope fixed across commits and resumptions. If an
overrun is discovered late, disclose it and withhold Supported until approved or
reduced. Preserve readable code, safeguards, and useful evidence: compression,
comment stripping, unrelated deletion, and weaker checks cannot satisfy the
budget. Staying below it proves neither correctness nor complete replacement.

**Seams over line caps:** do not invent line-count ceilings per layer, module,
or file, or split an owner's budget into them. Judge structure by
[semantic ownership](#semantic-ownership-pass) and clear module seams. A hard
cap is brittle: it stalls valid changes and rewards moving or compressing code
to meet a number that says nothing about which module owns the science. When an
existing cap blocks a well-owned change, report that to whoever set it.

## Produce the accounting evidence

When this reference is active (lifecycle replacement, path retirement, or an
owner-set code budget), Build owns the one change-accounting run against the
final tree and active base and includes it in the Build handoff:

```bash
python3 scripts/workflow/change_accounting.py --repo <project-root> --base <base-ref>
```

Use `--json` when the report must be retained or consumed by another command.
The report includes committed, staged, unstaged, and untracked non-ignored
files from the resolved merge base. It separates executable code, tests,
documents, generated files, and other files; reports binary changes without
inventing line counts.

Build reports its changed surface and focused validation. This command
measures change composition only; it does not decide whether an addition is
earned, a removal is relevant, or a generated path is correctly classified.
Rerun with an explicit `--base` whenever
automatic default-branch detection does not represent the active issue
boundary.

## Replace an owned lifecycle

For replacement work, put one concise statement in the existing task or issue:
**Owner** (where the responsibility remains), **Callers** (paths that must use
it), **Retirement** (what disappears and why removal is safe), and **Evidence**
(behavior and reference cases that must survive). Build reconciles the final
tree with that statement; no parallel record is required.

When diagnosis establishes that an implementation path is fundamentally
wrong, prefer one fresh canonical path. Remove the superseded implementation,
callers, wrappers, aliases, fallbacks, tests, fixtures, configuration,
documentation, and generated interpretation that it alone owned. Preserve
unrelated valid behavior in the same file.

Inspect beyond the diff for another owner of the same responsibility. One-call
wrappers, one-implementation abstractions, duplicate formulas or solvers,
unused public symbols, speculative configuration, test-only routes, and one
campaign's bounds or filenames in generic numerical code require concrete
retention evidence.

Protect justified equation traceability, units and bases, numerical stability,
physical safeguards, calibration, provenance, uncertainty, independent
reference methods, established domain libraries, required interfaces, and
retained formats. Minimal code must preserve scientific meaning and visible
failure behavior.

## Reconcile the implementation before Supported

Before returning Supported, compare the implementation with every acceptance
condition, hard removal, and non-goal in the active issue. Passing numerical or
interface checks cannot override a structural contradiction. Copied or renamed
code counts as retained code when it preserves the displaced owner's
responsibility or lifecycle.

When the correction is clear, authorized, and inside the accepted issue,
return Not supported (or Revise during design readiness) and continue through
the existing Design and Build route without an unnecessary user stop. Preserve
passing evidence whose claim and dependencies are unaffected. When correction
would change ownership, mathematics, safeguards, scope, or an acceptance
condition, name the exact contradiction and return Not supported (or Block or
Revise during design readiness) to Design before implementation or a completion
claim.

## Semantic ownership pass

For every added or materially changed scientific execution path, Review checks:

- **Numerical ownership:** equations, derivatives, normalization, projection,
  unit conversion, and physical transformation run in the accepted owner;
  validation and mapping transport named values and do not reconstruct native
  calculations.
- **Result-field meaning:** every changed field has one named producer,
  meaning, unit or basis, and availability rule. Shared values across distinct
  fields require mathematical and semantic identity evidence; positional values
  trace to named meanings, and unavailable values are explicit.
- **Failure preservation:** every changed `break`, `continue`, early return,
  exception conversion, missing row, `None`, nonfinite value, or fallback is
  inspected against [Build's result retention rule](operating-model.md#result-retention).
  Mapping keeps typed failure visible.
- **Single scientific owner:** repeated equations, derivatives, limits,
  constants, bounds, tolerances, and physical defaults trace to their owner;
  secondary views use that owner rather than inline repetition. Give each
  shared constant one named definition with its source. Resolve disagreeing
  copies against that source.
- **Executable falsification:** each changed scientific branch or failure
  transition has the smallest result-level check that can expose its loss.
  Success cases do not replace missing-input, boundary, conditioning, or
  failure-preservation cases. No helper-by-helper suite or prose parser is
  added.

### Tool-package boundaries (`repository role: tool`)

- **Single-boundary input admission:** validate physical domain, units, basis,
  array shapes, and finiteness once at public entry points; internal kernels
  rely on admitted inputs without duplicating defensive re-checks downstream.
- **Typed outcomes without sentinels:** distinguish `not_requested`,
  `unavailable`, and `refused` explicitly in returned structures; never encode
  failure as sentinel magic numbers (`-1`, `0.0`, `NaN`) or silent fallbacks.
- **Kernel ownership of math:** keep governing equations and exact analytical
  first and second derivatives inside the compiled or native numerical kernel
  rather than reconstructing formulas in Python wrappers.
- **No hidden physical defaults:** require callers to declare reference states,
  phase lists, standard states, and model parameters explicitly, or expose the
  single named source of each default at the public entry point.

Review examines complete changed functions and their direct callers and
callees. Line accounting is composition evidence only. A material executable
change is reviewed independently against an explicit merge base and one
identified final commit or frozen tree; the reviewer did not implement it and
uses primary source and execution evidence. Any implementation correction
invalidates the prior delivered Supported verdict; after the last correction,
Review repeats the complete semantic ownership pass.

## Review result

For replacements, explicitly answer: **Did this replace the responsibility, or
add another implementation?** Cite the final owner, affected callers, retired
paths, and exact locations and reasons for any intentional retention. Renaming
or wrapping the old owner is not retirement. If the owner set a ceiling, check
it and any approved increase independently of the structural conclusion.

Use the shared [Review verdicts](scientific-review.md#claim-verdicts):

- **Design readiness (`Ready`, `Revise`, `Block`):** return **Block** for
  unsupported science, numerical risk, unearned code surface, a prohibited
  test, or disagreement with the active issue; return **Revise** when the
  objective remains valid and Design must correct the accepted plan before
  Build proceeds; return **Ready** when the plan is settled for Build.
- **Delivered review (`Supported`, `Not supported`, `pending`):** return
  **Supported** when the issue, implementation, evidence, retained tests, and
  selected outputs agree for the stated use and domain; return **Not supported**
  when unsupported science, numerical risk, unearned code surface, a prohibited
  test, or structural disagreement remains; mark **pending** when unresolved
  evidence prevents a decision.

Review reports exact findings and routes required changes to the owning stage.
Design updates the active issue when accepted ownership, mathematics,
safeguards, scope, or required checks change. Build updates the implementation,
Analyze regenerates affected evidence, and Review runs again.
