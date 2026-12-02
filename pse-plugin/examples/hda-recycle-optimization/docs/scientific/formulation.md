# Process formulation

## Flowsheet structure and species

The steady-state toluene hydrodealkylation (HDA) flowsheet adapts the conceptual
structure of Douglas (1988) and the IDAES HDA teaching flowsheet across five
unit operations: Feed Mixer (`M101`), Reactor (`R101`), High-Pressure Flash
(`F101`), Gas Purge Splitter (`S101`), and Benzene–Toluene Distillation Train
(`D101`), coupled by a feed–effluent heat exchanger (`FEHE`), fired furnace,
cooling-water/chilled-water flash cooler, and vapor recycle compressor.

Species set: hydrogen (\(\text{H}_2\)), methane (\(\text{CH}_4\)), benzene
(\(\text{C}_6\text{H}_6\)), toluene (\(\text{C}_7\text{H}_8\)), and heavy
byproduct diphenyl (\(\text{C}_{12}\text{H}_{10}\)).

- Fresh toluene feed: \(F_{T0} = 100.0\ \text{kmol/h}\) pure \(\text{C}_7\text{H}_8\).
- Fresh makeup gas: \(F_{G0}\) (free state variable), 95 mol% \(\text{H}_2\) and
  5 mol% \(\text{CH}_4\).

## Reaction stoichiometry and selectivity

Main hydrodealkylation and side diphenyl reactions in `R101` at
\(T_R = 925\ \text{K}\) and \(P_R = 35\ \text{bar}\):

\[
\text{C}_7\text{H}_8 + \text{H}_2 \longrightarrow \text{C}_6\text{H}_6 + \text{CH}_4
\quad (\text{extent } \xi_1 = X n_{\text{in},T}),
\]
\[
2\,\text{C}_6\text{H}_6 \longrightarrow \text{C}_{12}\text{H}_{10} + \text{H}_2
\quad \left(\text{extent } \xi_2 = \frac{1 - S(X)}{2}\,\xi_1\right),
\]

where Douglas's (1988) selectivity correlation is
\(S(X) = 1 - 0.0036/(1 - X)^{1.544}\). Both carbon and hydrogen atom balances
close identically for all \(X\). Coke suppression requires the reactor-inlet
hydrogen-to-toluene molar ratio \(n_{\text{in},\text{H}_2} = 5.0\,n_{\text{in},T}\).

## Unit balances and phase equilibrium

- **Mixer (`M101`):** \(n_{\text{in},i} = F_{T0,i} + F_{G0,i} + R_{V,i} + R_{L,i}\).
- **Reactor (`R101`):** \(n_{\text{out},i} = n_{\text{in},i} + \nu_{1,i}\xi_1 + \nu_{2,i}\xi_2\).
- **Flash (`F101`) at \((T_F, P_F = 35\ \text{bar})\):** \(n_{\text{out},i} = V_i + L_i\).
  - **Ideal-VLE optimization model:** Supercritical light gases are treated as
    non-condensable (\(L_{\text{H}_2} = L_{\text{CH}_4} = 0\)), heavy diphenyl
    remains in the liquid (\(V_D = 0\)), and benzene and toluene follow Raoult's
    law \(V_i L_{\text{tot}} = K_i(T_F)\,L_i V_{\text{tot}}\) with
    \(K_i(T_F) = P_i^{\text{sat}}(T_F)/P_F\) from Willingham et al. (1945).
  - **PC-SAFT applicability check (`epcsaft`):** Evaluates four-component
    (\(\text{H}_2, \text{CH}_4, \text{C}_6\text{H}_6, \text{C}_7\text{H}_8\))
    vapor–liquid fugacity equality at \((T_F, 35\ \text{bar})\) using the
    retained `hda-pc-saft` parameters; dissolved \(\text{H}_2\) and
    \(\text{CH}_4\) in the flash liquid are assumed flashed off in a downstream
    stabilizer and credited at fuel value.
- **Gas splitter (`S101`):** Bilinear purge and vapor recycle,
  \(P_i = \phi_p V_i\) and \(R_{V,i} = (1 - \phi_p) V_i\).
- **Distillation (`D101`):** Recoveries \(\eta_B = 0.995\) of liquid benzene to
  product and \(\eta_T = 0.995\) of liquid toluene to liquid recycle; heavy
  diphenyl exits as bottoms fuel.

## Energy balances and annualized economics

Sensible enthalpies of \(\text{H}_2, \text{CH}_4, \text{C}_6\text{H}_6,\) and
\(\text{C}_7\text{H}_8\) are evaluated from the NASA-9 ideal-gas polynomials
(`nasa9_hda_species.json`). Feed–effluent heat exchange recovers 70% of the
effluent sensible heat between \(T_R = 925\ \text{K}\) and 420 K. Cooling below
the cooling-water approach limit \(T_{\text{cw}} = 335\ \text{K}\) transitions
smoothly (\(\tau = 0.9\ \text{K}\)) to mechanical refrigeration with Carnot
lift from \(T_{\text{evap}} = T_F - 10\ \text{K}\) to a 322 K condenser sink
(\(\eta_{\text{Carnot}} = 0.42\)).

Annualized net profit (M$/yr, 8000 h/yr) equals benzene product revenue plus
purge and bottoms fuel credit minus fresh toluene, makeup gas, furnace fuel,
reboiler steam, cooling water, compressor and chiller electricity, and
0.6-exponent annualized equipment capital costs. Because introducing mechanical
refrigeration below 335 K incurs a base chiller package installation cost
(\(0.45\,Q_{\text{ref}}/(Q_{\text{ref}} + 0.25)\ \text{M\$/yr}\)) plus capacity
scaling (\(0.08\,((Q_{\text{ref}} + 0.01)^{0.6} - 0.01^{0.6})\ \text{M\$/yr}\)),
the profit surface is nonconvex across \(T_F\) and exhibits two distinct
physically admissible operating regimes: cooling-water operation above 335 K and
chilled-flash operation near 309 K.
