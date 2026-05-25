from __future__ import annotations

import math
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import desal_cost_curves as dcc


class DesalCostCurveTests(unittest.TestCase):
    def setUp(self) -> None:
        self.assumptions = dcc.ModelAssumptions()
        self.rows = dcc.calculate_curve(
            [1_000.0, 10_000.0, 35_000.0, 50_000.0, 70_000.0],
            self.assumptions,
        )

    def test_outputs_are_positive_and_finite(self) -> None:
        for row in self.rows:
            for key, value in row.items():
                self.assertTrue(math.isfinite(value), key)
            self.assertGreater(row["capex_total_usd"], 0)
            self.assertGreater(row["opex_total_usd_per_year"], 0)

    def test_feed_flow_rises_as_recovery_falls(self) -> None:
        self.assertGreater(self.rows[0]["recovery_fraction"], self.rows[-1]["recovery_fraction"])
        self.assertLess(self.rows[0]["feed_m3_day"], self.rows[-1]["feed_m3_day"])

    def test_pressure_and_electricity_increase_with_salinity(self) -> None:
        self.assertLess(self.rows[0]["required_pressure_bar"], self.rows[-1]["required_pressure_bar"])
        self.assertLess(
            self.rows[0]["opex_electricity_usd_per_year"],
            self.rows[-1]["opex_electricity_usd_per_year"],
        )

    def test_capex_and_opex_totals_equal_line_items(self) -> None:
        for row in self.rows:
            capex_sum = sum(row[f"capex_{key}_usd"] for key, _label in dcc.CAPEX_ITEMS)
            opex_sum = sum(row[f"opex_{key}_usd_per_year"] for key, _label in dcc.OPEX_ITEMS)
            self.assertAlmostEqual(row["capex_total_usd"], capex_sum, delta=1e-6)
            self.assertAlmostEqual(row["opex_total_usd_per_year"], opex_sum, delta=1e-6)

    def test_reference_specific_energy_is_plausible_for_seawater_ro(self) -> None:
        row = dcc.calculate_point(35_000.0, self.assumptions)
        self.assertGreater(row["specific_energy_kwh_m3"], 2.0)
        self.assertLess(row["specific_energy_kwh_m3"], 5.0)

    def test_capex_and_opex_are_higher_at_70k_than_1k_ppm(self) -> None:
        self.assertLess(self.rows[0]["capex_total_usd"], self.rows[-1]["capex_total_usd"])
        self.assertLess(self.rows[0]["opex_total_usd_per_year"], self.rows[-1]["opex_total_usd_per_year"])

    def test_cli_creates_expected_files(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            result = dcc.main(
                [
                    "--points",
                    "8",
                    "--out-dir",
                    temp_dir,
                ]
            )
            self.assertEqual(result, 0)
            for filename in (
                "capex_vs_feed_ppm.png",
                "opex_vs_feed_ppm.png",
                "desal_cost_curve_data.csv",
            ):
                output_path = Path(temp_dir) / filename
                self.assertTrue(output_path.exists(), filename)
                self.assertGreater(output_path.stat().st_size, 0, filename)


if __name__ == "__main__":
    unittest.main()

