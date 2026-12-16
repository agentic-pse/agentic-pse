"""IDAES benzene/toluene recycle. Each builder returns a new solved attempt."""

from copy import deepcopy
import json
from pathlib import Path
import pyomo.environ as pyo
from pyomo.network import Arc, SequentialDecomposition
from idaes.core import FlowsheetBlock
from idaes.core.scaling import CustomScalerBase
from idaes.models.unit_models import Feed, Mixer, Heater, Flash, Separator, Product
from idaes.models.properties.modular_properties.base.generic_property import (
    GenericParameterBlock,
)
from idaes.models.properties.modular_properties.examples.BT_ideal import configuration
from idaes.models.properties.modular_properties.state_definitions import FPhx
import seeded_defects

CASE = json.loads(
    (Path(__file__).resolve().parents[1] / "inputs/case.json").read_text()
)


def assemble(stage, ftpx=False):
    m = pyo.ConcreteModel()
    m.fs = f = FlowsheetBlock(dynamic=False)
    cfg = deepcopy(configuration)
    if not ftpx:
        cfg["state_definition"] = FPhx
    f.props = GenericParameterBlock(**cfg)
    kw = dict(property_package=f.props)
    f.feed = Feed(**kw)
    f.mix = Mixer(**kw, inlet_list=["feed", "recycle"])
    f.heater = Heater(**kw, has_pressure_change=True)
    f.flash = Flash(**kw, has_pressure_change=True)
    f.split = Separator(**kw, outlet_list=["purge", "recycle"])
    f.vap = Product(**kw)
    f.liq = Product(**kw)
    for i, (src, dst) in enumerate(
        [
            (f.feed.outlet, f.mix.feed),
            (f.mix.outlet, f.heater.inlet),
            (f.heater.outlet, f.flash.inlet),
            (f.flash.vap_outlet, f.vap.inlet),
            (f.flash.liq_outlet, f.split.inlet),
            (f.split.purge, f.liq.inlet),
            (f.split.recycle, f.mix.recycle),
        ],
        1,
    ):
        setattr(f, f"a{i}", Arc(source=src, destination=dst))
    pyo.TransformationFactory("network.expand_arcs").apply_to(m)
    f.feed.flow_mol[0].fix(CASE["feed_mol_s"])
    f.feed.properties[0].temperature.fix(CASE["feed_K"])
    f.feed.pressure[0].fix(CASE["feed_Pa"])
    x = CASE["benzene_fraction"]
    f.feed.mole_frac_comp[0, "benzene"].fix(x)
    f.feed.mole_frac_comp[0, "toluene"].fix(1 - x)
    f.heater.control_volume.properties_out[0].temperature.fix(CASE["heater_K"])
    f.heater.deltaP[0].fix(0)
    f.flash.heat_duty[0].fix(0)
    f.flash.vap_outlet.pressure[0].fix(CASE["flash_Pa"])
    f.split.split_fraction[0, "purge"].fix(CASE["purge_fraction"])
    if stage == 0:
        f.mix.recycle.flow_mol[0].fix(CASE["tear_mol_s"])
        seeded_defects.close_pressure_loop(f, CASE["flash_Pa"])
    m.stage = stage
    return m


class LoopScaler(CustomScalerBase):
    def variable_scaling_routine(self, model, overwrite=False, **kwargs):
        for v in model.component_data_objects(pyo.Var):
            key = v.parent_component().local_name
            factor = {
                "flow_mol": 0.01,
                "flow_mol_phase": 0.01,
                "pressure": 1e-5,
                "minimum_pressure": 1e-5,
                "deltaP": 1e-5,
                "heat": 1e-6,
                "enth_mol": 1e-4,
            }.get(key, 1)
            if key.startswith(("temperature", "_t1", "_teq")):
                factor = 0.01
            if v.fixed and v.value and v.name.startswith("fs.props."):
                factor = 1 / abs(v.value)
            self.set_variable_scaling_factor(v, factor, overwrite=overwrite)

    def constraint_scaling_routine(self, model, overwrite=False, **kwargs):
        for c in model.component_data_objects(pyo.Constraint):
            key = c.parent_component().local_name
            if "pressure" in key or key in (
                "eq_temperature_bubble",
                "eq_mole_frac_tbub",
                "eq_mole_frac_tdew",
                "equilibrium_constraint",
            ):
                factor = 1e-5
            elif key.startswith("enthalpy"):
                factor = 1e-6
            elif key.startswith("enth_mol"):
                factor = 1e-4
            elif (
                key.startswith(
                    ("material", "_t1", "_teq", "temperature", "phase_fraction")
                )
                or "flow" in key
            ):
                factor = 0.01
            else:
                factor = 1
            self.set_constraint_scaling_factor(c, factor, overwrite=overwrite)


def initialize(m, ftpx):
    f = m.fs
    sd = SequentialDecomposition()
    sd.options.tear_set = [f.a7]
    sd.options.tear_method = "Wegstein"
    sd.options.iterLim = 1 if m.stage == 3 else 30
    sd.options.tol = 1e-5
    guess = {
        "flow_mol": {0: CASE["tear_mol_s"]},
        "pressure": {0: CASE["flash_Pa"]},
        "mole_frac_comp": {(0, "benzene"): 0.5, (0, "toluene"): 0.5},
    }
    guess.update({"temperature": {0: 365}} if ftpx else {"enth_mol": {0: 35000}})
    sd.set_guesses_for(f.mix.recycle, guess)
    solver = pyo.SolverFactory("ipopt")
    seen = set()
    m.tear_history = []

    def unit(u):
        if u is f.mix:
            m.tear_history.append([v.value for v in f.mix.recycle.iter_vars()])
        if u in seen:
            pyo.assert_optimal_termination(solver.solve(u))
            return
        seen.add(u)
        if u is f.feed and not ftpx:
            s = u.properties[0]
            s.temperature.unfix()
            s.enth_mol.fix(35000)
            u.initialize(outlvl=40)
            s.enth_mol.unfix()
            s.temperature.fix(CASE["feed_K"])
        elif u is f.heater:
            t = u.control_volume.properties_out[0].temperature
            t.unfix()
            u.heat_duty[0].fix(1e6)
            u.initialize(outlvl=40)
            u.heat_duty[0].unfix()
            t.fix(CASE["heater_K"])
        else:
            u.initialize(outlvl=40)
            return
        pyo.assert_optimal_termination(solver.solve(u))

    sd.run(m, unit)


def solve(m, tight=False):
    opts = CASE["strict" if m.stage == 4 else "loose"]
    options = {k: v / (100 if tight else 1) for k, v in opts.items()}
    options.update(nlp_scaling_method="user-scaling", max_iter=100)
    result = pyo.SolverFactory("ipopt").solve(
        m, options=options, load_solutions=False, tee=True
    )
    m.termination = str(result.solver.termination_condition)
    if result.solution:
        m.solutions.load_from(result)
    m.heat_in = m.fs.heater.heat_duty[0].value
    m.work_in = 0


def build(stage, ftpx=False):
    m = assemble(stage, ftpx)
    if stage < 2:
        seeded_defects.scale_seeded(m.fs)
    else:
        LoopScaler().scale_model(m)
    if stage >= 3:
        initialize(m, ftpx)
    solve(m)
    return m


def tighten(model):
    solve(model, tight=True)


def build_stage0():
    return build(0)


def build_stage1():
    return build(1)


def build_stage2():
    return build(2)


def build_stage3():
    return build(3)


def build_stage4():
    return build(4)


build_model = build_stage4
