"""Automated Excel CMO Report (openpyxl) & Power BI Star-Schema ZIP Bundle exporter."""

from __future__ import annotations

import io
import sqlite3
import zipfile
from pathlib import Path
from typing import Dict, List

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
import pandas as pd

from src.analytics import SaturationCurveParam
from src.warehouse import DEFAULT_DB_PATH, ensure_mta_warehouse_seeded

DAX_MEASURES_TEXT = """// Power BI DAX Measures Reference — Marketing Attribution & Budget Studio
Total Channel Spend = SUM(dim_channels[budget_90d_usd])
Total Conversion Revenue = SUM(fct_conversions[conversion_revenue_usd])
Total Order Margin = SUM(fct_conversions[order_margin_usd])
Blended ROAS = DIVIDE([Total Conversion Revenue], [Total Channel Spend], 0)
Total Touchpoints = COUNTROWS(fct_touchpoints)
Avg Touches per Journey = DIVIDE([Total Touchpoints], DISTINCTCOUNT(fct_conversions[journey_id]), 0)
"""


def _write_styled_sheet(ws: openpyxl.worksheet.worksheet.Worksheet, df: pd.DataFrame) -> None:
    header_fill = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
    header_font = Font(color="F8FAFC", bold=True)

    headers = [str(c) for c in df.columns]
    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center")

    for row in df.itertuples(index=False, name=None):
        ws.append(list(row))

    for col_idx, col_name in enumerate(headers, start=1):
        max_len = max([len(col_name)] + [len(str(v)) for v in df.iloc[:, col_idx - 1].head(50)])
        ws.column_dimensions[get_column_letter(col_idx)].width = min(38, max(12, max_len + 4))


def build_cmo_excel_workbook(
    mta_df: pd.DataFrame,
    curve_params: List[SaturationCurveParam],
    realloc_summary: Dict[str, float],
    realloc_df: pd.DataFrame,
) -> bytes:
    """Build a 4-tab formatted openpyxl Excel CMO Report in memory."""
    wb = openpyxl.Workbook()

    ws_exec = wb.active
    ws_exec.title = "Executive_CMO_Summary"
    exec_df = pd.DataFrame(
        [
            {"Metric": "Baseline 90d Spend ($)", "Value": realloc_summary["baseline_spend"]},
            {"Metric": "Reallocated 90d Spend ($)", "Value": realloc_summary["new_spend"]},
            {"Metric": "Baseline Attributed Revenue ($)", "Value": realloc_summary["baseline_revenue"]},
            {"Metric": "Reallocated Predicted Revenue ($)", "Value": realloc_summary["new_revenue"]},
            {"Metric": "Incremental Revenue Gained ($)", "Value": realloc_summary["incremental_revenue"]},
            {"Metric": "Incremental Revenue Lift (%)", "Value": realloc_summary["incremental_revenue_pct"]},
            {"Metric": "Baseline Blended ROAS (x)", "Value": realloc_summary["baseline_blended_roas"]},
            {"Metric": "New Blended ROAS (x)", "Value": realloc_summary["new_blended_roas"]},
        ]
    )
    _write_styled_sheet(ws_exec, exec_df)

    ws_mta = wb.create_sheet("MTA_Model_Comparison")
    _write_styled_sheet(ws_mta, mta_df)

    sat_df = pd.DataFrame(
        [
            {
                "channel_name": p.channel_name,
                "current_spend": p.current_spend,
                "current_revenue": p.current_revenue,
                "current_roas": p.current_roas,
                "marginal_roas": p.marginal_roas,
                "saturation_pct": p.saturation_pct,
                "curve_a": round(p.a, 2),
                "curve_b": p.b,
            }
            for p in curve_params
        ]
    )
    ws_sat = wb.create_sheet("Saturation_Marginal_ROAS")
    _write_styled_sheet(ws_sat, sat_df)

    ws_real = wb.create_sheet("Budget_Reallocation")
    _write_styled_sheet(ws_real, realloc_df)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.getvalue()


def build_mta_powerbi_zip(
    mta_df: pd.DataFrame,
    curve_params: List[SaturationCurveParam],
    db_path: Path = DEFAULT_DB_PATH,
) -> bytes:
    """Export all 4 Star-Schema tables + MTA & Saturation summaries + DAX Measures as a ZIP bundle."""
    ensure_mta_warehouse_seeded(db_path)
    ro_uri = f"file:{db_path.resolve().as_posix()}?mode=ro"
    conn = sqlite3.connect(ro_uri, uri=True)
    try:
        tables = {
            "dim_channels.csv": pd.read_sql_query("SELECT * FROM dim_channels", conn),
            "dim_campaigns.csv": pd.read_sql_query("SELECT * FROM dim_campaigns", conn),
            "fct_touchpoints.csv": pd.read_sql_query("SELECT * FROM fct_touchpoints", conn),
            "fct_conversions.csv": pd.read_sql_query("SELECT * FROM fct_conversions", conn),
        }
    finally:
        conn.close()

    tables["MTA_Comparison.csv"] = mta_df
    tables["Saturation_Parameters.csv"] = pd.DataFrame(
        [
            {
                "channel_name": p.channel_name,
                "current_spend": p.current_spend,
                "current_revenue": p.current_revenue,
                "current_roas": p.current_roas,
                "marginal_roas": p.marginal_roas,
                "saturation_pct": p.saturation_pct,
                "curve_a": p.a,
                "curve_b": p.b,
            }
            for p in curve_params
        ]
    )

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for fname, df in tables.items():
            zf.writestr(fname, df.to_csv(index=False))
        zf.writestr("DAX_Measures_Reference.txt", DAX_MEASURES_TEXT)
    buf.seek(0)
    return buf.getvalue()
