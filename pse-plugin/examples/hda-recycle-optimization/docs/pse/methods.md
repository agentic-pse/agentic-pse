# Numerical methods

## Simultaneous NLP optimization (Pyomo + Ipopt)

`scripts/hda_model.py` constructs the 14-variable, 11-equality-constraint
simultaneous equation-oriented NLP in Pyomo (3 declared degrees of freedom:
\(X, \phi_p, T_F\)) and solves it with Ipopt (`tol = 1e-11`,
`constr_viol_tol = 1e-11`, `bound_relax_factor = 0.0`). Tear-stream variables
are seeded from the exact algebraic steady state at each initial guess before
releasing all equality constraints simultaneously.

## Second-order KKT sufficiency check

Stationarity alone does not establish local optimality. Both `run.py` and
`recompute.py` independently verify first-order stationarity and the
second-order sufficient condition on the reduced profit function
\(J(X, \phi_p, T_F)\) by computing the reduced gradient and the exact
eigenvalues of the free-variable reduced Hessian (2×2 quadratic formula when a
bound is active; 3×3 trigonometric eigenvalue formula for interior points).
Strict negative definiteness of the free reduced Hessian plus strict negative
directional derivative at any active lower bound confirms a strict local
maximum.

## Certified global upper bound (Mean-Value Interval AD sBB)

To obtain a mathematically valid opposing upper bound over the entire declared
box \(\mathcal{B} = [0.45, 0.85] \times [0.05, 0.45] \times [309.0, 354.0]\ \text{K}\)
without relying on local relaxations, `certify_global_bound` exploits the exact
steady-state reduction of the ideal-VLE recycle loop:

1. **Unique flash vapor-to-liquid ratio \(u = V_{\text{tot}}/L_{\text{tot}}\):**
   Eliminating linear flows reduces the coupled flash–recycle balance to a
   single scalar equation \(g(u; X, \phi_p, T_F) = 0\) whose terms are strictly
   increasing in \(u\) with \(g(0) < 0\) and \(\lim_{u\to\infty} g(u) = +\infty\).
   On any sub-box \(B \subseteq \mathcal{B}\), bisecting
   \(\overline{g}_B(u_{\text{lo}}) \le 0\) and
   \(\underline{g}_B(u_{\text{hi}}) \ge 0\) encloses \(u^*(B) \subseteq [u_{\text{lo}}, u_{\text{hi}}]\).
2. **Outward-rounded Interval Automatic Differentiation:** Forward-mode
   three-variable interval AD propagates outward-rounded IEEE-754 bounds
   (two ULPs outward via `math.nextafter`) on both values and first derivatives
   of every stream flow, duty, and economic term, using the Implicit Function
   Theorem \(\nabla u(B) \subseteq -\nabla_{\text{param}} g(u(B), B) / (\partial g/\partial u)(u(B), B)\)
   and verified monotonicity of NASA-9 \(c_p(T)\) and Antoine \(P^{\text{sat}}(T)\).
3. **Mean-Value spatial branch-and-bound:** Each box upper bound takes the
   tighter of the natural interval upper bound and the first-order mean-value
   bound around the box midpoint. Best-first splitting on the largest smear
   sensitivity certifies a global upper bound within 0.002 M$/yr (< 0.01%) in
   1,280 splits (~2.5 s in pure standard-library Python).

## PC-SAFT recycle closure

At fixed \((X, \phi_p, T_F)\), `scripts/run.py` closes the six tear-stream
recycle flows (`vapor_recycle` for 4 species and `liquid_recycle` for benzene
and toluene) using bounded Wegstein acceleration around `epcsaft`
`solve_equilibrium` with warm-started liquid and vapor phase guesses until
every tear stream closes well below the 0.01 kmol/h reporting increment
(stopping criterion in `scripts/run.py`, exact closure values retained in
`results/vle_comparison.csv`).
