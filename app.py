"""Marketing Attribution & Budget Optimization Studio — Streamlit Application (Port 8519)."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.analytics import (
    fetch_mta_comparison,
    fit_channel_saturation_curves,
    optimize_budget_allocation,
    simulate_budget_reallocation,
)
from src.exporter import build_cmo_excel_workbook, build_mta_powerbi_zip
from src.warehouse import DEFAULT_DB_PATH, ensure_mta_warehouse_seeded

st.set_page_config(
    page_title="Marketing Attribution & Budget Optimization Studio",
    page_icon="📣",
    layout="wide",
    initial_sidebar_state="expanded",
)


def _fmt_currency(val: float) -> str:
    abs_v = abs(val)
    sign = "-" if val < 0 else ""
    if abs_v >= 1_000_000:
        return f"{sign}${abs_v / 1_000_000:,.2f}M"
    if abs_v >= 1_000:
        return f"{sign}${abs_v / 1_000:,.1f}K"
    return f"{sign}${abs_v:,.0f}"


def main() -> None:
    ensure_mta_warehouse_seeded(DEFAULT_DB_PATH)

    mta_df, mta_sql = fetch_mta_comparison(DEFAULT_DB_PATH)
    curve_params, curve_grid_df = fit_channel_saturation_curves(DEFAULT_DB_PATH)
    total_baseline_budget = sum(p.current_spend for p in curve_params)
    optimal_alloc = optimize_budget_allocation(curve_params, total_baseline_budget)

    with st.sidebar:
        st.title("📣 Marketing Mix Controls")
        st.caption(f"Warehouse: `{DEFAULT_DB_PATH.name}` (2,400 Journeys · 5 Channels)")

        st.subheader("1. Budget Reallocator Presets")
        if st.button("⚡ Apply SciPy Optimal Budget", type="primary", use_container_width=True):
            for ch_name, opt_val in optimal_alloc.items():
                st.session_state[f"budget_{ch_name}"] = int(opt_val)
        if st.button("↩️ Reset to Baseline Spend", use_container_width=True):
            for p in curve_params:
                st.session_state[f"budget_{p.channel_name}"] = int(p.current_spend)

        st.subheader("2. Channel Spend Sliders ($)")
        new_budgets = {}
        for p in curve_params:
            key = f"budget_{p.channel_name}"
            if key not in st.session_state:
                # Default to optimal shift preview or baseline
                st.session_state[key] = int(optimal_alloc[p.channel_name])
            new_budgets[p.channel_name] = float(
                st.slider(
                    f"{p.channel_name} (Base: ${p.current_spend:,.0f})",
                    min_value=5000,
                    max_value=220000,
                    step=2500,
                    key=key,
                )
            )

        realloc_summary, realloc_df = simulate_budget_reallocation(curve_params, new_budgets)

        st.divider()
        st.subheader("3. Automated CMO & BI Exports")
        excel_bytes = build_cmo_excel_workbook(mta_df, curve_params, realloc_summary, realloc_df)
        pbi_zip_bytes = build_mta_powerbi_zip(mta_df, curve_params, DEFAULT_DB_PATH)

        st.download_button(
            label="📥 Export Excel CMO Report (.xlsx)",
            data=excel_bytes,
            file_name="CMO_Attribution_Budget_Report.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
        )
        st.download_button(
            label="📊 Export Power BI Star-Schema (.zip)",
            data=pbi_zip_bytes,
            file_name="Marketing_MTA_PowerBI_Star_Schema.zip",
            mime="application/zip",
            use_container_width=True,
        )

    st.title("Marketing Attribution & Budget Optimization Studio")
    st.caption(
        "Relational SQLite Warehouse (`dim_campaigns`, `dim_channels`, `fct_touchpoints`, `fct_conversions`) | Port 8519"
    )

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("90d Total Spend", _fmt_currency(realloc_summary["baseline_spend"]))
    c2.metric("Attributed Revenue (Base)", _fmt_currency(realloc_summary["baseline_revenue"]))
    c3.metric("Reallocated Revenue", _fmt_currency(realloc_summary["new_revenue"]))
    c4.metric(
        "Incremental Revenue Gain",
        _fmt_currency(realloc_summary["incremental_revenue"]),
        delta=f"{realloc_summary['incremental_revenue_pct']:+.2f}%",
    )
    c5.metric(
        "Blended ROAS",
        f"{realloc_summary['new_blended_roas']:.2f}x",
        delta=f"{realloc_summary['new_blended_roas'] - realloc_summary['baseline_blended_roas']:+.2f}x vs Base",
    )

    tab_mta, tab_sat, tab_realloc = st.tabs(
        [
            "⚖️ Multi-Touch Attribution Comparator",
            "📈 Channel Saturation & Marginal ROAS",
            "🎚️ Interactive Budget Reallocator",
        ]
    )

    with tab_mta:
        st.subheader("SQL Multi-Touch Attribution: First-Touch vs. Last-Touch vs. Linear vs. Time-Decay")
        rev_melt = mta_df.melt(
            id_vars="channel_name",
            value_vars=["first_touch_rev", "last_touch_rev", "linear_rev", "time_decay_rev"],
            var_name="Model",
            value_name="Attributed Revenue ($)",
        )
        rev_melt["Model"] = rev_melt["Model"].replace(
            {
                "first_touch_rev": "First-Touch",
                "last_touch_rev": "Last-Touch",
                "linear_rev": "Linear",
                "time_decay_rev": "Time-Decay",
            }
        )

        roas_melt = mta_df.melt(
            id_vars="channel_name",
            value_vars=["first_touch_roas", "last_touch_roas", "linear_roas", "time_decay_roas"],
            var_name="Model",
            value_name="ROAS (x)",
        )
        roas_melt["Model"] = roas_melt["Model"].replace(
            {
                "first_touch_roas": "First-Touch",
                "last_touch_roas": "Last-Touch",
                "linear_roas": "Linear",
                "time_decay_roas": "Time-Decay",
            }
        )

        col_r1, col_r2 = st.columns(2)
        with col_r1:
            fig_rev = px.bar(
                rev_melt,
                x="channel_name",
                y="Attributed Revenue ($)",
                color="Model",
                barmode="group",
                title="Attributed Revenue ($) by Channel & MTA Model",
            )
            fig_rev.update_layout(
                template="plotly_dark",
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(15,23,42,0.45)",
                height=400,
                margin=dict(l=20, r=20, t=50, b=20),
            )
            st.plotly_chart(fig_rev, use_container_width=True)

        with col_r2:
            fig_roas = px.bar(
                roas_melt,
                x="channel_name",
                y="ROAS (x)",
                color="Model",
                barmode="group",
                title="Return on Ad Spend (ROAS) by Channel & MTA Model",
            )
            fig_roas.update_layout(
                template="plotly_dark",
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(15,23,42,0.45)",
                height=400,
                margin=dict(l=20, r=20, t=50, b=20),
            )
            st.plotly_chart(fig_roas, use_container_width=True)

        st.dataframe(mta_df, use_container_width=True, hide_index=True)

        with st.expander("🔍 Audited SQL Window Function MTA Query"):
            st.code(mta_sql, language="sql")

    with tab_sat:
        st.subheader("Channel Saturation & Marginal ROAS Curves (`scipy.optimize.curve_fit`)")
        col_s1, col_s2 = st.columns(2)

        with col_s1:
            fig_sat = px.line(
                curve_grid_df,
                x="spend_usd",
                y="predicted_revenue_usd",
                color="channel_name",
                title="Logarithmic Diminishing-Returns Response Curves: R(S) = a·ln(1 + b·S)",
                labels={"spend_usd": "90-Day Spend ($)", "predicted_revenue_usd": "Predicted Revenue ($)"},
            )
            for p in curve_params:
                fig_sat.add_scatter(
                    x=[p.current_spend],
                    y=[p.current_revenue],
                    mode="markers",
                    marker=dict(size=10, symbol="diamond"),
                    name=f"{p.channel_name} (Current)",
                    showlegend=False,
                )
            fig_sat.update_layout(
                template="plotly_dark",
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(15,23,42,0.45)",
                height=410,
                margin=dict(l=20, r=20, t=50, b=20),
            )
            st.plotly_chart(fig_sat, use_container_width=True)

        with col_s2:
            fig_mroas = px.line(
                curve_grid_df,
                x="spend_usd",
                y="marginal_roas",
                color="channel_name",
                title="Marginal ROAS Curves: mROAS(S) = dR/dS",
                labels={"spend_usd": "90-Day Spend ($)", "marginal_roas": "Marginal ROAS ($/$)"},
            )
            fig_mroas.add_hline(
                y=1.0,
                line_dash="dash",
                line_color="#EF4444",
                annotation_text="1.0x Breakeven Floor",
            )
            fig_mroas.update_layout(
                template="plotly_dark",
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(15,23,42,0.45)",
                height=410,
                margin=dict(l=20, r=20, t=50, b=20),
            )
            st.plotly_chart(fig_mroas, use_container_width=True)

        sat_tbl = pd.DataFrame(
            [
                {
                    "Channel": p.channel_name,
                    "Current Spend ($)": f"${p.current_spend:,.0f}",
                    "Attributed Revenue ($)": f"${p.current_revenue:,.0f}",
                    "Average ROAS": f"{p.current_roas:.2f}x",
                    "Marginal ROAS (mROAS)": f"{p.marginal_roas:.2f}x",
                    "Saturation %": f"{p.saturation_pct:.1f}%",
                }
                for p in curve_params
            ]
        )
        st.dataframe(sat_tbl, use_container_width=True, hide_index=True)

    with tab_realloc:
        st.subheader("Interactive Budget Reallocator Simulator")
        col_b1, col_b2 = st.columns(2)

        with col_b1:
            fig_shift = px.bar(
                realloc_df,
                x="channel_name",
                y="spend_delta",
                color="spend_delta",
                color_continuous_scale=["#EF4444", "#64748B", "#10B981"],
                title="Budget Shift vs. Baseline ($)",
                labels={"channel_name": "Channel", "spend_delta": "Spend Change ($)"},
            )
            fig_shift.update_layout(
                template="plotly_dark",
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(15,23,42,0.45)",
                height=390,
                margin=dict(l=20, r=20, t=50, b=20),
                coloraxis_showscale=False,
            )
            st.plotly_chart(fig_shift, use_container_width=True)

        with col_b2:
            fig_inc = px.bar(
                realloc_df,
                x="channel_name",
                y="incremental_revenue",
                color="incremental_revenue",
                color_continuous_scale=["#EF4444", "#64748B", "#38BDF8"],
                title="Incremental Revenue Impact by Channel ($)",
                labels={"channel_name": "Channel", "incremental_revenue": "Incremental Revenue ($)"},
            )
            fig_inc.update_layout(
                template="plotly_dark",
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(15,23,42,0.45)",
                height=390,
                margin=dict(l=20, r=20, t=50, b=20),
                coloraxis_showscale=False,
            )
            st.plotly_chart(fig_inc, use_container_width=True)

        st.dataframe(realloc_df, use_container_width=True, hide_index=True)


if __name__ == "__main__":
    main()
