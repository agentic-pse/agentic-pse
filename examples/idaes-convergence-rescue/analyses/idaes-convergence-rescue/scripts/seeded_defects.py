"""Deliberate faults isolated from the corrected model."""

from idaes.core.scaling import CustomScalerBase
from idaes.core.util import scaling as iscale


def close_pressure_loop(fs, pressure):
    fs.feed.pressure[0].fix(pressure)
    fs.flash.vap_outlet.pressure[0].unfix()
    fs.flash.deltaP[0].fix(0)


def scale_seeded(fs):
    scaler = CustomScalerBase()
    scaler.set_variable_scaling_factor(fs.flash.deltaP[0], 1e-5)
    iscale.set_scaling_factor(fs.heater.control_volume.heat[0], 1.0)
