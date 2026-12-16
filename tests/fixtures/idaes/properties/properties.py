"""Small analytical property models for the verifier CLI."""

from types import SimpleNamespace


def properties(state):
    t, p = state.values() if isinstance(state, dict) else state
    return [t**2 + p, t * p]


def derivative(state):
    t, p = state.values() if isinstance(state, dict) else state
    return [[2 * t, 1], [p, t]]


def wrong(state):
    rows = derivative(state)
    rows[1][0] *= 2
    return rows


def margules(x):
    return [1.5 * x[1] ** 2, 1.5 * x[0] ** 2]


def inconsistent(x):
    return [1.5 * x[1] ** 2, 3 * x[0] ** 2]


def split():
    return {
        "phases": ["Liq", "Vap"],
        "x": {"Liq": [0.2, 0.8], "Vap": [0.8, 0.2]},
        "density": {"Liq": 900, "Vap": 1},
    }


def identical():
    result = split()
    for key in ("x", "density"):
        result[key]["Vap"] = result[key]["Liq"]
    return result


def build():
    return SimpleNamespace(
        state=SimpleNamespace(
            define_state_vars=lambda: {"temperature": SimpleNamespace(units="K")},
            mole_frac_comp={"A": 0.3, "B": 0.6},
            mole_frac_phase_comp={
                ("Liq", "A"): 0.2,
                ("Liq", "B"): 0.8,
                ("Vap", "B"): 0.8,
                ("Vap", "A"): 0.2,
            },
            dens_mol_phase={"Liq": 800, "Vap": 800},
        )
    )


def missing_units():
    return SimpleNamespace(define_state_vars=lambda: {"pressure": SimpleNamespace(units=None)})


def azeotrope(state):
    result = identical()
    result["density"]["Vap"] = state["density"]
    return result
