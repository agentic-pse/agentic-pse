---
name: idaes-diagnose
description: "Triage IDAES model failures with DiagnosticsToolbox, SVDToolbox, and DegeneracyHunter: structural singularity, degrees of freedom, IPOPT restoration phase, MA27, MA57, or MUMPS linear solver. Use when an IDAES or WaterTAP model is infeasible, IPOPT fails in restoration, or the toolbox warns."
metadata:
  pse-kind: "tool"
  pse-family: "ecosystem"
  pse-tags: "idaes, diagnostics, ipopt"
  pse-routing:
    direct: [diagnostics-playbook, ipopt-restoration-triage]
    conditional: [failure-triage, flowsheets, scaling-playbook, initialization-homotopy]
---

# Diagnose IDAES model failures

Read first: [diagnostics playbook](../../references/idaes/diagnostics-playbook.md)
and [IPOPT restoration triage](../../references/idaes/ipopt-restoration-triage.md).

This skill supplies IDAES instruments. Follow `pse:diagnose` and
[failure triage](../../references/workflow/failure-triage.md) for reproduction,
the cause claim and its numerical proof.

Capture the failing state from a trusted `build_model()` in a fresh process.
Run from the plugin root with the model's interpreter and save the JSON
alongside the solver log. Add `--block <path>` to isolate a suspect block.

```sh
python3 scripts/idaes/collect_idaes_diagnostics.py --file model.py --json
```

Use the [symptom decision tree](../../references/idaes/diagnostics-playbook.md#symptom-decision-tree)
to choose the next measurement.

- Inspect structural warnings and [flowsheet specifications](../../references/workflow/flowsheets.md)
  before interpreting small singular values or dependent equations.
- For restoration, locate the first affected iteration and largest violated
  equation before testing a different linear solver.
- Check [scaling](../../references/idaes/scaling-playbook.md) for disparate row
  norms and [initialization](../../references/idaes/initialization-homotopy.md)
  for sensitivity to the starting state.

Apply the [convergence checklist](../../references/idaes/diagnostics-playbook.md#four-item-convergence-checklist)
before reporting recovery. Keep unresolved cases with the measured violation.
