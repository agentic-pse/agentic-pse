# Peng–Robinson derivative kernel (`repository role: tool`)

This self-contained example demonstrates the PSE `repository role: tool`
workflow for a reusable thermodynamic equation-of-state kernel built with
Python and NumPy only.

It implements a pure-component and binary-mixture Peng–Robinson (1976)
compressibility, residual-energy, and fugacity-coefficient evaluator.

- **Boundary validation:** single-boundary input checks aligned with CAPE-OPEN
  Thermo v1.1 principles (principle alignment without binary COM/COBIA).
- **Typed outcomes:** explicit `ok`, `refused`, `unavailable`, and
  `not_requested` outcomes without sentinel magic numbers or silent fallbacks.
- **Root selection:** minimum-Gibbs-energy compressibility ($Z$) root selection
  discarding the mechanically unstable middle root ($(\partial P / \partial V)_T > 0$).
- **Exact derivatives:** analytical $\partial P/\partial V$,
  $\partial^2 P/\partial V^2$, $\partial P/\partial T$, $\ln \phi_i$, and
  implicit derivatives of $\ln \phi_i$ with respect to $T$, $P$, and molar
  composition.
- **Work counters:** deterministic Newton iteration, residual, Jacobian, and
  Hessian evaluation counts for persistent work-count checks.

## Tool-role workflow

1. **`pse:setup`** confirms `repository role: tool` and scaffolds the
   package-focused [scientific context](docs/scientific/CONTEXT.md).
2. **`pse:design` (Capability shape)** defines the governing Peng–Robinson
   equations, physical scaling tolerances, derivative falsifiers, boundary
   refusals, and deterministic work-count ceilings.
3. **`pse:build`** implements the single numerical owner in
   [eos_kernel.py](eos_kernel.py) with one public validation boundary.
4. **`pse:review` (Capability lens)** verifies exact derivatives against
   central finite differences on natural physical scales, checks Gibbs–Duhem
   and Maxwell symmetry, verifies minimum-Gibbs root selection and typed
   refusals, and confirms work-count ceilings stay bounded.

## Run the falsifier suite

From **this example directory**, run with Python 3.11+ and NumPy:

```bash
python3 -m unittest discover -s tests -p 'test_*.py' -v
```

From `pse-plugin/`, the plugin validation suite runs the wrapper test:

```bash
python3 -m unittest discover -s tests -p test_eos_derivative_kernel_example.py -v
```
