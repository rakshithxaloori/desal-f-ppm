from __future__ import annotations

import argparse
import csv
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence

os.environ.setdefault("MPLCONFIGDIR", str(Path.cwd() / ".matplotlib-cache"))
os.environ.setdefault("XDG_CACHE_HOME", str(Path.cwd() / ".cache"))

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


BAR_TO_PA = 100_000.0
SECONDS_PER_DAY = 86_400.0
HOURS_PER_DAY = 24.0
DAYS_PER_YEAR = 365.0
OSMOTIC_BAR_PER_PPM = 8.0e-4
SEAWATER_REFERENCE_PPM = 35_000.0


CAPEX_ITEMS: tuple[tuple[str, str], ...] = (
    ("intake_conveyance", "Intake and feed conveyance"),
    ("pretreatment", "Pretreatment"),
    ("high_pressure_pumps", "High-pressure pumps"),
    ("energy_recovery", "Energy recovery devices"),
    ("ro_racks_vessels_skids", "RO racks, vessels, and skids"),
    ("post_treatment_product_handling", "Post-treatment and product handling"),
    (
        "electrical_controls_civil_installation",
        "Electrical, controls, civil, and installation",
    ),
)

OPEX_ITEMS: tuple[tuple[str, str], ...] = (
    ("electricity", "Electricity"),
    ("membrane_replacement", "Membrane replacement"),
    ("chemicals_antiscalant", "Chemicals and antiscalant"),
    ("cartridge_filter_media", "Cartridge/filter media"),
    ("labor", "Labor"),
    ("routine_maintenance", "Routine maintenance"),
    ("brine_management", "Brine management"),
    ("fixed_overhead", "Fixed operating overhead"),
)


@dataclass(frozen=True)
class ModelAssumptions:
    """Editable defaults for a physics-informed RO cost screening model."""

    product_capacity_m3_day: float = 100_000.0
    availability: float = 0.92
    electricity_price_usd_per_kwh: float = 0.10

    recovery_low_ppm: float = 1_000.0
    recovery_low: float = 0.85
    recovery_mid_ppm: float = SEAWATER_REFERENCE_PPM
    recovery_mid: float = 0.45
    recovery_high_ppm: float = 70_000.0
    recovery_high: float = 0.30

    pump_efficiency: float = 0.82
    energy_recovery_efficiency: float = 0.90
    pressure_osmotic_margin: float = 1.12
    hydraulic_allowance_bar: float = 8.0
    minimum_required_pressure_bar: float = 6.0

    membrane_flux_low_lmh: float = 24.0
    membrane_flux_high_lmh: float = 12.0

    feed_auxiliary_kwh_per_m3_feed: float = 0.18
    product_handling_kwh_per_m3_product: float = 0.12

    intake_conveyance_usd_per_m3_day_feed: float = 130.0
    pretreatment_usd_per_m3_day_feed: float = 110.0
    high_pressure_pump_usd_per_kw: float = 900.0
    energy_recovery_usd_per_kw: float = 750.0
    ro_skid_usd_per_m2_membrane: float = 170.0
    ro_balance_usd_per_m3_day_product: float = 80.0
    post_treatment_usd_per_m3_day_product: float = 160.0
    electrical_controls_fraction: float = 0.10
    civil_installation_fraction: float = 0.25

    membrane_replacement_usd_per_m2: float = 25.0
    membrane_replacement_interval_years: float = 5.0
    chemical_usd_per_m3_feed: float = 0.025
    filter_media_usd_per_m3_feed: float = 0.015
    labor_usd_per_year_at_100k_m3_day: float = 2_400_000.0
    maintenance_fraction_of_capex_per_year: float = 0.025
    brine_management_usd_per_m3_brine: float = 0.015
    fixed_overhead_fraction_of_capex_per_year: float = 0.005


def _interp(value: float, anchors: Sequence[tuple[float, float]]) -> float:
    x = np.array([point[0] for point in anchors], dtype=float)
    y = np.array([point[1] for point in anchors], dtype=float)
    return float(np.interp(value, x, y))


def _salinity_index(feed_ppm: float, assumptions: ModelAssumptions) -> float:
    span = assumptions.recovery_high_ppm - assumptions.recovery_low_ppm
    return float(np.clip((feed_ppm - assumptions.recovery_low_ppm) / span, 0.0, 1.0))


def recovery_at_ppm(feed_ppm: float, assumptions: ModelAssumptions) -> float:
    recovery = _interp(
        feed_ppm,
        (
            (assumptions.recovery_low_ppm, assumptions.recovery_low),
            (assumptions.recovery_mid_ppm, assumptions.recovery_mid),
            (assumptions.recovery_high_ppm, assumptions.recovery_high),
        ),
    )
    return float(np.clip(recovery, 0.20, 0.90))


def membrane_flux_lmh(feed_ppm: float, assumptions: ModelAssumptions) -> float:
    flux = _interp(
        feed_ppm,
        (
            (assumptions.recovery_low_ppm, assumptions.membrane_flux_low_lmh),
            (assumptions.recovery_high_ppm, assumptions.membrane_flux_high_lmh),
        ),
    )
    return float(np.clip(flux, 8.0, assumptions.membrane_flux_low_lmh))


def calculate_point(feed_ppm: float, assumptions: ModelAssumptions) -> dict[str, float]:
    if feed_ppm <= 0:
        raise ValueError("feed_ppm must be positive")
    if assumptions.product_capacity_m3_day <= 0:
        raise ValueError("product capacity must be positive")
    if not 0 < assumptions.availability <= 1:
        raise ValueError("availability must be between 0 and 1")

    capacity = assumptions.product_capacity_m3_day
    recovery = recovery_at_ppm(feed_ppm, assumptions)
    salinity_index = _salinity_index(feed_ppm, assumptions)

    feed_m3_day = capacity / recovery
    brine_m3_day = feed_m3_day - capacity
    concentrate_ppm = feed_ppm / (1.0 - recovery)

    annual_product_m3 = capacity * DAYS_PER_YEAR * assumptions.availability
    annual_feed_m3 = feed_m3_day * DAYS_PER_YEAR * assumptions.availability
    annual_brine_m3 = brine_m3_day * DAYS_PER_YEAR * assumptions.availability

    feed_osmotic_bar = feed_ppm * OSMOTIC_BAR_PER_PPM
    brine_osmotic_bar = concentrate_ppm * OSMOTIC_BAR_PER_PPM
    average_osmotic_bar = 0.5 * (feed_osmotic_bar + brine_osmotic_bar)
    required_pressure_bar = max(
        assumptions.minimum_required_pressure_bar,
        assumptions.hydraulic_allowance_bar
        + assumptions.pressure_osmotic_margin * average_osmotic_bar,
    )

    flux_lmh = membrane_flux_lmh(feed_ppm, assumptions)
    membrane_area_m2 = capacity * 1_000.0 / (flux_lmh * HOURS_PER_DAY)

    feed_m3_s = feed_m3_day / SECONDS_PER_DAY
    brine_m3_s = brine_m3_day / SECONDS_PER_DAY
    raw_hp_pump_power_kw = (
        required_pressure_bar
        * BAR_TO_PA
        * feed_m3_s
        / assumptions.pump_efficiency
        / 1_000.0
    )
    recovered_pressure_power_kw = (
        required_pressure_bar
        * BAR_TO_PA
        * brine_m3_s
        * assumptions.energy_recovery_efficiency
        / 1_000.0
    )
    net_hp_pump_power_kw = max(
        raw_hp_pump_power_kw - recovered_pressure_power_kw,
        raw_hp_pump_power_kw * 0.10,
    )
    feed_auxiliary_power_kw = (
        feed_m3_day * assumptions.feed_auxiliary_kwh_per_m3_feed / HOURS_PER_DAY
    )
    product_handling_power_kw = (
        capacity * assumptions.product_handling_kwh_per_m3_product / HOURS_PER_DAY
    )
    total_power_kw = (
        net_hp_pump_power_kw + feed_auxiliary_power_kw + product_handling_power_kw
    )
    specific_energy_kwh_m3 = total_power_kw * HOURS_PER_DAY / capacity

    pretreatment_stress = 1.0 + 0.70 * salinity_index + 0.15 * (1.0 - recovery)
    pressure_class_factor = 1.0 + max(required_pressure_bar - 55.0, 0.0) * 0.012
    salinity_material_factor = 1.0 + 0.35 * salinity_index
    energy_recovery_hydraulic_kw = required_pressure_bar * BAR_TO_PA * brine_m3_s / 1_000.0

    capex: dict[str, float] = {
        "intake_conveyance": feed_m3_day
        * assumptions.intake_conveyance_usd_per_m3_day_feed
        * (1.0 + 0.15 * salinity_index),
        "pretreatment": feed_m3_day
        * assumptions.pretreatment_usd_per_m3_day_feed
        * pretreatment_stress,
        "high_pressure_pumps": raw_hp_pump_power_kw
        * assumptions.high_pressure_pump_usd_per_kw
        * pressure_class_factor,
        "energy_recovery": energy_recovery_hydraulic_kw
        * assumptions.energy_recovery_usd_per_kw
        * salinity_material_factor,
        "ro_racks_vessels_skids": (
            membrane_area_m2
            * assumptions.ro_skid_usd_per_m2_membrane
            * pressure_class_factor
            * salinity_material_factor
        )
        + capacity * assumptions.ro_balance_usd_per_m3_day_product,
        "post_treatment_product_handling": capacity
        * assumptions.post_treatment_usd_per_m3_day_product,
    }
    direct_capex = sum(capex.values())
    capex["electrical_controls_civil_installation"] = direct_capex * (
        assumptions.electrical_controls_fraction + assumptions.civil_installation_fraction
    )
    capex_total = sum(capex.values())

    operating_hours_year = DAYS_PER_YEAR * HOURS_PER_DAY * assumptions.availability
    membrane_pressure_wear_factor = 1.0 + max(required_pressure_bar - 55.0, 0.0) * 0.004
    chemical_stress = 1.0 + 2.0 * salinity_index + 0.5 * (1.0 - recovery)

    opex: dict[str, float] = {
        "electricity": total_power_kw
        * operating_hours_year
        * assumptions.electricity_price_usd_per_kwh,
        "membrane_replacement": membrane_area_m2
        * assumptions.membrane_replacement_usd_per_m2
        * membrane_pressure_wear_factor
        / assumptions.membrane_replacement_interval_years,
        "chemicals_antiscalant": annual_feed_m3
        * assumptions.chemical_usd_per_m3_feed
        * chemical_stress,
        "cartridge_filter_media": annual_feed_m3
        * assumptions.filter_media_usd_per_m3_feed
        * (1.0 + 0.75 * salinity_index),
        "labor": assumptions.labor_usd_per_year_at_100k_m3_day
        * (capacity / 100_000.0) ** 0.55,
        "routine_maintenance": capex_total
        * assumptions.maintenance_fraction_of_capex_per_year,
        "brine_management": annual_brine_m3
        * assumptions.brine_management_usd_per_m3_brine
        * (1.0 + salinity_index),
        "fixed_overhead": capex_total
        * assumptions.fixed_overhead_fraction_of_capex_per_year,
    }
    opex_total = sum(opex.values())

    row: dict[str, float] = {
        "feed_ppm": feed_ppm,
        "recovery_fraction": recovery,
        "product_m3_day": capacity,
        "feed_m3_day": feed_m3_day,
        "brine_m3_day": brine_m3_day,
        "concentrate_ppm": concentrate_ppm,
        "annual_product_m3": annual_product_m3,
        "annual_feed_m3": annual_feed_m3,
        "annual_brine_m3": annual_brine_m3,
        "feed_osmotic_bar": feed_osmotic_bar,
        "brine_osmotic_bar": brine_osmotic_bar,
        "required_pressure_bar": required_pressure_bar,
        "membrane_flux_lmh": flux_lmh,
        "membrane_area_m2": membrane_area_m2,
        "raw_hp_pump_power_kw": raw_hp_pump_power_kw,
        "recovered_pressure_power_kw": recovered_pressure_power_kw,
        "net_hp_pump_power_kw": net_hp_pump_power_kw,
        "feed_auxiliary_power_kw": feed_auxiliary_power_kw,
        "product_handling_power_kw": product_handling_power_kw,
        "total_power_kw": total_power_kw,
        "specific_energy_kwh_m3": specific_energy_kwh_m3,
    }
    row.update({f"capex_{key}_usd": value for key, value in capex.items()})
    row["capex_total_usd"] = capex_total
    row.update({f"opex_{key}_usd_per_year": value for key, value in opex.items()})
    row["opex_total_usd_per_year"] = opex_total
    return row


def calculate_curve(
    feed_ppm_values: Iterable[float], assumptions: ModelAssumptions
) -> list[dict[str, float]]:
    return [calculate_point(float(feed_ppm), assumptions) for feed_ppm in feed_ppm_values]


def write_csv(rows: Sequence[dict[str, float]], output_path: Path) -> None:
    if not rows:
        raise ValueError("cannot write an empty curve")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def _plot_stacked_costs(
    rows: Sequence[dict[str, float]],
    items: Sequence[tuple[str, str]],
    value_field_template: str,
    total_key: str,
    title: str,
    ylabel: str,
    output_path: Path,
) -> None:
    feed_ppm = np.array([row["feed_ppm"] for row in rows], dtype=float)
    series = [
        np.array([row[value_field_template.format(key=key)] for row in rows], dtype=float)
        / 1_000_000.0
        for key, _label in items
    ]
    total = np.array([row[total_key] for row in rows], dtype=float) / 1_000_000.0

    fig, ax = plt.subplots(figsize=(11, 6.5))
    labels = [label for _key, label in items]
    ax.stackplot(feed_ppm, series, labels=labels, alpha=0.88)
    ax.plot(feed_ppm, total, color="black", linewidth=2.5, label="Total")

    if feed_ppm.min() <= SEAWATER_REFERENCE_PPM <= feed_ppm.max():
        ax.axvline(
            SEAWATER_REFERENCE_PPM,
            color="black",
            linestyle="--",
            linewidth=1.0,
            alpha=0.65,
        )
        upper_y = ax.get_ylim()[1]
        ax.text(
            SEAWATER_REFERENCE_PPM + 800.0,
            upper_y * 0.92,
            "35,000 ppm seawater",
            rotation=90,
            va="top",
            ha="left",
            fontsize=9,
            color="black",
        )

    ax.set_title(title)
    ax.set_xlabel("Feed salt concentration (ppm)")
    ax.set_ylabel(ylabel)
    ax.grid(True, alpha=0.25)
    ax.margins(x=0)
    ax.legend(loc="upper left", bbox_to_anchor=(1.02, 1.0), borderaxespad=0)
    fig.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, dpi=180, bbox_inches="tight")
    plt.close(fig)


def write_plots(rows: Sequence[dict[str, float]], output_dir: Path) -> tuple[Path, Path]:
    capex_path = output_dir / "capex_vs_feed_ppm.png"
    opex_path = output_dir / "opex_vs_feed_ppm.png"
    _plot_stacked_costs(
        rows=rows,
        items=CAPEX_ITEMS,
        value_field_template="capex_{key}_usd",
        total_key="capex_total_usd",
        title="RO Desalination CAPEX vs Feed Salinity",
        ylabel="Total installed CAPEX (USD millions)",
        output_path=capex_path,
    )
    _plot_stacked_costs(
        rows=rows,
        items=OPEX_ITEMS,
        value_field_template="opex_{key}_usd_per_year",
        total_key="opex_total_usd_per_year",
        title="RO Desalination Annual OPEX vs Feed Salinity",
        ylabel="Annual OPEX (USD millions/year)",
        output_path=opex_path,
    )
    return capex_path, opex_path


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate physics-informed RO desalination CAPEX/OPEX curves.",
    )
    parser.add_argument("--capacity-m3-day", type=float, default=100_000.0)
    parser.add_argument("--min-ppm", type=float, default=1_000.0)
    parser.add_argument("--max-ppm", type=float, default=70_000.0)
    parser.add_argument("--points", type=int, default=200)
    parser.add_argument("--out-dir", type=Path, default=Path("outputs"))
    parser.add_argument("--availability", type=float, default=0.92)
    parser.add_argument("--electricity-price-usd-kwh", type=float, default=0.10)
    parser.add_argument("--low-recovery", type=float, default=0.85)
    parser.add_argument("--seawater-recovery", type=float, default=0.45)
    parser.add_argument("--high-recovery", type=float, default=0.30)
    args = parser.parse_args(argv)

    if args.capacity_m3_day <= 0:
        parser.error("--capacity-m3-day must be positive")
    if args.min_ppm <= 0 or args.max_ppm <= 0:
        parser.error("--min-ppm and --max-ppm must be positive")
    if args.min_ppm >= args.max_ppm:
        parser.error("--min-ppm must be less than --max-ppm")
    if args.points < 2:
        parser.error("--points must be at least 2")
    if not 0 < args.availability <= 1:
        parser.error("--availability must be between 0 and 1")
    for name in ("low_recovery", "seawater_recovery", "high_recovery"):
        value = getattr(args, name)
        if not 0.20 <= value <= 0.90:
            parser.error(f"--{name.replace('_', '-')} must be between 0.20 and 0.90")

    return args


def assumptions_from_args(args: argparse.Namespace) -> ModelAssumptions:
    return ModelAssumptions(
        product_capacity_m3_day=args.capacity_m3_day,
        availability=args.availability,
        electricity_price_usd_per_kwh=args.electricity_price_usd_kwh,
        recovery_low=args.low_recovery,
        recovery_mid=args.seawater_recovery,
        recovery_high=args.high_recovery,
    )


def run(args: argparse.Namespace) -> tuple[list[dict[str, float]], tuple[Path, Path], Path]:
    assumptions = assumptions_from_args(args)
    feed_ppm_values = np.linspace(args.min_ppm, args.max_ppm, args.points)
    rows = calculate_curve(feed_ppm_values, assumptions)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    csv_path = args.out_dir / "desal_cost_curve_data.csv"
    write_csv(rows, csv_path)
    plot_paths = write_plots(rows, args.out_dir)
    return rows, plot_paths, csv_path


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    rows, plot_paths, csv_path = run(args)
    seawater_row = calculate_point(SEAWATER_REFERENCE_PPM, assumptions_from_args(args))
    print(f"Wrote {plot_paths[0]}")
    print(f"Wrote {plot_paths[1]}")
    print(f"Wrote {csv_path}")
    print(
        "35,000 ppm reference: "
        f"CAPEX ${seawater_row['capex_total_usd'] / 1_000_000:.1f}M, "
        f"OPEX ${seawater_row['opex_total_usd_per_year'] / 1_000_000:.1f}M/year, "
        f"specific energy {seawater_row['specific_energy_kwh_m3']:.2f} kWh/m3"
    )
    print(f"Modeled {len(rows)} feed salinity points.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
