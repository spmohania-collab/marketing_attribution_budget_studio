"""Unit & integration tests for Marketing Attribution & Budget Optimization Studio."""

from __future__ import annotations

import io
import sqlite3
import sys
import unittest
import zipfile
from pathlib import Path

import openpyxl

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.analytics import (  # noqa: E402
    fetch_mta_comparison,
    fit_channel_saturation_curves,
    optimize_budget_allocation,
    simulate_budget_reallocation,
)
from src.exporter import build_cmo_excel_workbook, build_mta_powerbi_zip  # noqa: E402
from src.warehouse import DEFAULT_DB_PATH, ensure_mta_warehouse_seeded  # noqa: E402


class TestMarketingAttributionStudio(unittest.TestCase):
    def test_warehouse_star_schema_seeded(self) -> None:
        db_path = ensure_mta_warehouse_seeded(DEFAULT_DB_PATH)
        conn = sqlite3.connect(str(db_path))
        try:
            tables = {
                r[0]
                for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            self.assertTrue(
                {"dim_channels", "dim_campaigns", "fct_touchpoints", "fct_conversions"}.issubset(tables)
            )
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM dim_channels").fetchone()[0], 5)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM dim_campaigns").fetchone()[0], 15)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM fct_conversions").fetchone()[0], 2400)
        finally:
            conn.close()

    def test_mta_models_reconcile_to_total_revenue(self) -> None:
        df, sql = fetch_mta_comparison(DEFAULT_DB_PATH)
        self.assertIn("OVER (", sql)
        self.assertEqual(len(df), 5)

        conn = sqlite3.connect(str(DEFAULT_DB_PATH))
        try:
            total_conv_rev = float(
                conn.execute("SELECT SUM(conversion_revenue_usd) FROM fct_conversions").fetchone()[0]
            )
        finally:
            conn.close()

        for col in ("first_touch_rev", "last_touch_rev", "linear_rev", "time_decay_rev"):
            self.assertAlmostEqual(float(df[col].sum()), total_conv_rev, delta=5.0)

    def test_saturation_curves_and_optimal_budget_reallocation(self) -> None:
        curve_params, grid_df = fit_channel_saturation_curves(DEFAULT_DB_PATH)
        self.assertEqual(len(curve_params), 5)
        self.assertFalse(grid_df.empty)
        for p in curve_params:
            self.assertGreater(p.a, 0.0)
            self.assertGreater(p.b, 0.0)
            self.assertGreater(p.marginal_roas, 0.0)

        total_budget = sum(p.current_spend for p in curve_params)
        opt_alloc = optimize_budget_allocation(curve_params, total_budget)
        summary, realloc_df = simulate_budget_reallocation(curve_params, opt_alloc)
        self.assertGreaterEqual(summary["incremental_revenue"], 0.0)
        self.assertAlmostEqual(summary["new_spend"], summary["baseline_spend"], delta=10.0)
        self.assertEqual(len(realloc_df), 5)

    def test_excel_cmo_and_powerbi_exports(self) -> None:
        mta_df, _ = fetch_mta_comparison(DEFAULT_DB_PATH)
        curve_params, _ = fit_channel_saturation_curves(DEFAULT_DB_PATH)
        total_budget = sum(p.current_spend for p in curve_params)
        opt_alloc = optimize_budget_allocation(curve_params, total_budget)
        realloc_summary, realloc_df = simulate_budget_reallocation(curve_params, opt_alloc)

        xlsx_bytes = build_cmo_excel_workbook(mta_df, curve_params, realloc_summary, realloc_df)
        wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes))
        self.assertEqual(
            wb.sheetnames,
            [
                "Executive_CMO_Summary",
                "MTA_Model_Comparison",
                "Saturation_Marginal_ROAS",
                "Budget_Reallocation",
            ],
        )

        zip_bytes = build_mta_powerbi_zip(mta_df, curve_params, DEFAULT_DB_PATH)
        with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
            self.assertEqual(
                set(zf.namelist()),
                {
                    "dim_channels.csv",
                    "dim_campaigns.csv",
                    "fct_touchpoints.csv",
                    "fct_conversions.csv",
                    "MTA_Comparison.csv",
                    "Saturation_Parameters.csv",
                    "DAX_Measures_Reference.txt",
                },
            )


if __name__ == "__main__":
    unittest.main()
