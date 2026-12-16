---
name: idaes-scale-init
description: "Scale and initialize IDAES models: CustomScalerBase versus legacy calculate_scaling_factors or set_scaling_factor, magnitudes, Jacobian condition number, InitializerBase, BlockTriangularizationInitializer, SequentialDecomposition, homotopy. Use when scaling or initialization of a block fails."
metadata:
  pse-kind: "tool"
  pse-family: "ecosystem"
  pse-tags: "idaes, scaling, initialization"
  pse-routing:
    direct: [scaling-playbook, initialization-homotopy]
    conditional: [flowsheets, diagnostics-playbook]
---

# Scale and initialize an IDAES model

Read first: [scaling playbook](../../references/idaes/scaling-playbook.md)
and [initialization and homotopy](../../references/idaes/initialization-homotopy.md).

Inspect the block's scaler and initializer before changing either. Use
[flowsheets](../../references/workflow/flowsheets.md) for specifications,
staged initialization and recycle closure.

- Choose one scaling mechanism for the block. Compare characteristic values
  with the [physical magnitudes](../../references/idaes/scaling-playbook.md#physical-magnitude-reference-table)
  and record the units and operating point.
- Audit source first, then compare scaled Jacobians at the same state before
  and after the change. From the plugin root, use the model's interpreter
  and a trusted file that defines `build_model()`.

```sh
python3 scripts/idaes/audit_scaling.py --static model.py --json
python3 scripts/idaes/audit_scaling.py --file model.py --block fs.unit --json
```

Choose the initializer from the block structure. Track tear errors for
recycles and start continuation from a verified feasible case. Check which
variables remain fixed and which constraints remain active after initialization.

Repeat from a cold start. If the solve fails, retain the failed state and
use the [diagnostics playbook](../../references/idaes/diagnostics-playbook.md)
with `pse:idaes-diagnose` to investigate the cause.
