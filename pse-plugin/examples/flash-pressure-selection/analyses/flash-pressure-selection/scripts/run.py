"""Replay the two-pressure flash and retain both purity screens."""

import csv
import json
from pathlib import Path
import sys

from present import present


ANALYSIS = Path(__file__).resolve().parents[1]


def saturation_pressures(case):
    temperature = case["temperature_K"] - case["K_to_degC_offset"]
    pressures = {}
    for name, component in case["components"].items():
        low, high = component["temperature_range_degC"]
        if not low <= temperature <= high:
            raise ValueError(f"{name}: {temperature:g} °C outside the Antoine range")
        constants = component["antoine_mmHg_degC"]
        mmhg = 10 ** (constants["A"] - constants["B"] / (temperature + constants["C"]))
        low, high = component["pressure_range_mmHg"]
        if not low <= mmhg <= high:
            raise ValueError(f"{name}: {mmhg:g} mmHg outside the Antoine range")
        pressures[name] = mmhg * case["mmHg_to_bar"]
    return pressures


def flash(pressure, feed, saturation):
    total_feed = sum(feed.values())
    z = {name: flow / total_feed for name, flow in feed.items()}
    k = {name: saturation[name] / pressure for name in feed}

    def residual(vapor_fraction):
        return sum(
            z[name] * (k[name] - 1) / (1 + vapor_fraction * (k[name] - 1))
            for name in feed
        )

    low, high = 0.0, 1.0
    if not residual(low) > 0 > residual(high):
        raise ValueError(f"{pressure:g} bar: no bracket for an interior two-phase root")
    while high - low > 1e-6:
        mid = (low + high) / 2
        if residual(mid) > 0:
            low = mid
        else:
            high = mid
    vapor_fraction = (low + high) / 2
    liquid = total_feed * (1 - vapor_fraction)
    vapor = total_feed * vapor_fraction

    streams = []
    for name in feed:
        x = z[name] / (1 + vapor_fraction * (k[name] - 1))
        y = k[name] * x
        liquid_flow = liquid * x
        vapor_flow = vapor * y
        streams.append({
            "pressure_bar": pressure,
            "component": name,
            "feed_mol_h": feed[name],
            "liquid_mol_h": liquid_flow,
            "vapor_mol_h": vapor_flow,
            "closure_mol_h": feed[name] - (liquid_flow + vapor_flow),
        })
    return streams


def screen(streams, components, specification):
    vapor = {row["component"]: row["vapor_mol_h"] for row in streams}
    benzene_feed = next(row["feed_mol_h"] for row in streams if row["component"] == "benzene")
    mole_fraction = vapor["benzene"] / sum(vapor.values())
    vapor_mass = {name: flow * components[name]["molar_mass_g_mol"] for name, flow in vapor.items()}
    mass_fraction = vapor_mass["benzene"] / sum(vapor_mass.values())

    # The preliminary screen deliberately treats a mole fraction as a mass fraction.
    return {
        "pressure_bar": streams[0]["pressure_bar"],
        "benzene_recovery_pct": 100 * vapor["benzene"] / benzene_feed,
        "vapor_benzene_mol_pct": 100 * mole_fraction,
        "vapor_benzene_wt_pct": 100 * mass_fraction,
        "minimum_benzene_wt_pct": 100 * specification,
        "preliminary_wrong_basis_margin_pp": 100 * (mole_fraction - specification),
        "preliminary_wrong_basis_pass": mole_fraction >= specification,
        "audited_mass_basis_margin_pp": 100 * (mass_fraction - specification),
        "audited_mass_basis_pass": mass_fraction >= specification,
    }


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def run(output):
    case = json.loads((ANALYSIS / "inputs/case.json").read_text())
    components = case["components"]
    feed = {name: data["feed_mol_h"] for name, data in components.items()}
    saturation = saturation_pressures(case)
    streams, decisions = [], []
    for pressure in case["pressures_bar"]:
        rows = flash(pressure, feed, saturation)
        streams.extend(rows)
        decisions.append(screen(rows, components, case["minimum_benzene_mass_fraction"]))

    for basis in ("preliminary_wrong_basis", "audited_mass_basis"):
        eligible = [row for row in decisions if row[f"{basis}_pass"]]
        winner = max(eligible, key=lambda row: row["benzene_recovery_pct"], default=None)
        for row in decisions:
            row[f"{basis}_selected"] = row is winner

    results = output / "results"
    results.mkdir(parents=True, exist_ok=True)
    write_csv(results / "streams.csv", streams)
    write_csv(results / "decision.csv", decisions)
    present(output)


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ANALYSIS)
