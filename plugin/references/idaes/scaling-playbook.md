# IDAES scaling playbook

Use `pse:idaes-scale-init` to apply the [flowsheet operating-range guidance](../workflow/flowsheets.md#solving-and-diagnosis)
to IDAES variables and equations.

**Scale through one mechanism.** Use `idaes.core.scaling.CustomScalerBase` for
new models or retain the model's legacy `idaes.core.util.scaling` workflow
(`set_scaling_factor`, `calculate_scaling_factors`, `constraint_scaling_transform`).
Never mix them on one model because the last suffix write can silently win and
a transformed equation can receive scaling twice. Audit the result with
`scripts/idaes/audit_scaling.py`.

**Target O(1) scaled variables and constraints.** IDAES uses
`x_scaled = sf * x`, so choose `sf ≈ 1 / typical_magnitude` in the model's
units. For equations, use representative nonzero term magnitudes because a
satisfied equality has zero residual.

## Physical-magnitude reference table

These illustrative factors describe one operating scale. Substitute the
actual throughput, currency basis and property units before applying them.

| Quantity | Typical magnitude in model units | Scaling factor |
| --- | ---: | ---: |
| Molar flow | 10³ mol/s | 10⁻³ |
| Mass flow | 20 kg/s | 5 × 10⁻² |
| Pressure in Pa | 5 × 10⁵ Pa | 2 × 10⁻⁶ |
| Same pressure in bar | 5 bar | 0.2 |
| Temperature | 400 K | 2.5 × 10⁻³ |
| Molar enthalpy magnitude | 10⁴ J/mol | 10⁻⁴ |
| Enthalpy flow | 10⁷ W | 10⁻⁷ |
| Heat duty magnitude | 10⁶ W | 10⁻⁶ |
| Trace concentration | 10⁻³ mol/m³ | 10³ |
| Trace mole fraction | 10⁻⁶ mol/mol | 10⁶ |
| Capital cost | 10⁷ USD | 10⁻⁷ |
| Operating cost | 10⁶ USD/year | 10⁻⁶ |

**Judge conditioning by the Jacobian condition number.** Measure the scaled
Jacobian with `idaes.core.scaling.util.jacobian_cond` or
`scripts/idaes/audit_scaling.py` and treat `< 1e8` as healthy, `1e8–1e12` as
marginal and `> 1e12` as ill-conditioned for screening. For a relative
perturbation of order IEEE-754 double precision `eps ≈ 2.2e-16`, the
first-order relative error bound scales as `cond(J) * eps`, leaving roughly
four significant digits at `1e12` in the worst case.

**Minimal `CustomScalerBase` template.** Call `scale_model` so variable
factors inform nominal equation terms before constraint scaling. This block
has a scalar pressure in Pa and a scalar pressure balance.

```python
from idaes.core.scaling import CustomScalerBase


class PressureScaler(CustomScalerBase):
    DEFAULT_SCALING_FACTORS = {"pressure": 2e-6}

    def variable_scaling_routine(self, model, overwrite=False, submodel_scalers=None):
        self.scale_variable_by_default(model.pressure, overwrite=overwrite)

    def constraint_scaling_routine(self, model, overwrite=False, submodel_scalers=None):
        self.scale_constraint_by_nominal_value(
            model.pressure_balance, overwrite=overwrite
        )


PressureScaler().scale_model(block)
```
