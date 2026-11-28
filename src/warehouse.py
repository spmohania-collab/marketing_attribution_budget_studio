"""Relational SQLite warehouse (marketing_mta.db) seeder for Marketing Attribution & Budget Studio."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Tuple

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "marketing_mta.db"

CHANNELS: List[Tuple[str, str, str, float, float]] = [
    ("CH-SEARCH", "Paid Search", "Bottom-of-Funnel", 120000.0, 2.40),
    ("CH-SOCIAL", "Paid Social", "Top-of-Funnel", 145000.0, 1.15),
    ("CH-EMAIL", "Email", "Retention / Nurture", 28000.0, 0.25),
    ("CH-AFFIL", "Affiliates", "Mid-Funnel", 52000.0, 1.40),
    ("CH-DISPLAY", "Display", "Awareness", 85000.0, 0.85),
]

CAMPAIGNS: List[Tuple[str, str, str, str, float, str]] = [
    ("CMP-01", "Search_Brand_Exact", "CH-SEARCH", "Capture", 45000.0, "2026-09-01"),
    ("CMP-02", "Search_NonBrand_HighIntent", "CH-SEARCH", "Capture", 48000.0, "2026-09-01"),
    ("CMP-03", "Search_Competitor_Conquest", "CH-SEARCH", "Capture", 27000.0, "2026-09-01"),
    ("CMP-04", "Social_Meta_Prospecting", "CH-SOCIAL", "Awareness", 62000.0, "2026-09-01"),
    ("CMP-05", "Social_LinkedIn_ABM", "CH-SOCIAL", "Consideration", 48000.0, "2026-09-01"),
    ("CMP-06", "Social_Retargeting_DPA", "CH-SOCIAL", "Conversion", 35000.0, "2026-09-01"),
    ("CMP-07", "Email_Onboarding_Drip", "CH-EMAIL", "Nurture", 10000.0, "2026-09-01"),
    ("CMP-08", "Email_Promo_Winback", "CH-EMAIL", "Conversion", 11000.0, "2026-09-01"),
    ("CMP-09", "Email_Cart_Recovery", "CH-EMAIL", "Conversion", 7000.0, "2026-09-01"),
    ("CMP-10", "Affil_SaaS_Review_Sites", "CH-AFFIL", "Consideration", 24000.0, "2026-09-01"),
    ("CMP-11", "Affil_Creator_Partners", "CH-AFFIL", "Awareness", 16000.0, "2026-09-01"),
    ("CMP-12", "Affil_Cashback_Coupons", "CH-AFFIL", "Conversion", 12000.0, "2026-09-01"),
    ("CMP-13", "Display_Programmatic_Video", "CH-DISPLAY", "Awareness", 38000.0, "2026-09-01"),
    ("CMP-14", "Display_Native_Feed", "CH-DISPLAY", "Awareness", 27000.0, "2026-09-01"),
    ("CMP-15", "Display_Banner_Retarget", "CH-DISPLAY", "Consideration", 20000.0, "2026-09-01"),
]


def ensure_mta_warehouse_seeded(db_path: Path = DEFAULT_DB_PATH, seed: int = 42) -> Path:
    """Create and seed marketing_mta.db with dim_channels, dim_campaigns, fct_touchpoints, fct_conversions."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    try:
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS dim_channels (
                channel_id TEXT PRIMARY KEY,
                channel_name TEXT NOT NULL,
                funnel_stage TEXT NOT NULL,
                budget_90d_usd REAL NOT NULL,
                cpc_benchmark REAL NOT NULL
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS dim_campaigns (
                campaign_id TEXT PRIMARY KEY,
                campaign_name TEXT NOT NULL,
                channel_id TEXT NOT NULL,
                objective TEXT NOT NULL,
                spend_90d_usd REAL NOT NULL,
                start_date TEXT NOT NULL,
                FOREIGN KEY (channel_id) REFERENCES dim_channels(channel_id)
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS fct_touchpoints (
                touchpoint_id INTEGER PRIMARY KEY AUTOINCREMENT,
                journey_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                channel_id TEXT NOT NULL,
                campaign_id TEXT NOT NULL,
                touch_timestamp TEXT NOT NULL,
                touch_order INTEGER NOT NULL,
                days_to_conversion REAL NOT NULL,
                touch_cost_usd REAL NOT NULL,
                FOREIGN KEY (channel_id) REFERENCES dim_channels(channel_id),
                FOREIGN KEY (campaign_id) REFERENCES dim_campaigns(campaign_id)
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS fct_conversions (
                conversion_id TEXT PRIMARY KEY,
                journey_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                conversion_timestamp TEXT NOT NULL,
                conversion_revenue_usd REAL NOT NULL,
                order_margin_usd REAL NOT NULL
            )
            """
        )

        if cur.execute("SELECT COUNT(*) FROM dim_channels").fetchone()[0] == 0:
            cur.executemany("INSERT INTO dim_channels VALUES (?, ?, ?, ?, ?)", CHANNELS)

        if cur.execute("SELECT COUNT(*) FROM dim_campaigns").fetchone()[0] == 0:
            cur.executemany("INSERT INTO dim_campaigns VALUES (?, ?, ?, ?, ?, ?)", CAMPAIGNS)

        if cur.execute("SELECT COUNT(*) FROM fct_conversions").fetchone()[0] == 0:
            rng = np.random.default_rng(seed)
            camp_by_ch = {}
            for cmp in CAMPAIGNS:
                camp_by_ch.setdefault(cmp[2], []).append(cmp[0])

            # Funnel weights: First-touch favors Social/Display; Last-touch favors Search/Email
            top_probs = [0.16, 0.36, 0.08, 0.14, 0.26]
            mid_probs = [0.24, 0.22, 0.22, 0.20, 0.12]
            bot_probs = [0.40, 0.14, 0.28, 0.13, 0.05]
            ch_ids = [c[0] for c in CHANNELS]

            start_dt = datetime(2026, 9, 1, 9, 0, 0)
            touch_rows = []
            conv_rows = []

            n_journeys = 2400
            for j_idx in range(1, n_journeys + 1):
                journey_id = f"JRN-{j_idx:05d}"
                user_id = f"USR-{((j_idx - 1) % 1800) + 1:04d}"
                n_touches = int(rng.choice([1, 2, 3, 4, 5], p=[0.18, 0.27, 0.28, 0.17, 0.10]))

                conv_day_offset = int(rng.integers(5, 90))
                conv_dt = start_dt + timedelta(days=conv_day_offset, hours=int(rng.integers(0, 12)))

                # Higher-intent multi-touch journeys with Search/Email yield higher AOV
                base_rev = float(rng.uniform(320.0, 1450.0))
                rev = round(base_rev * (1.0 + 0.08 * (n_touches - 1)), 2)
                margin = round(rev * float(rng.uniform(0.58, 0.72)), 2)

                conv_rows.append(
                    (
                        f"CNV-{j_idx:05d}",
                        journey_id,
                        user_id,
                        conv_dt.isoformat(),
                        rev,
                        margin,
                    )
                )

                # Generate ordered touchpoints leading up to conversion
                day_gaps = sorted(rng.uniform(0.2, 21.0, size=n_touches), reverse=True)
                for t_ord, days_before in enumerate(day_gaps, start=1):
                    if t_ord == 1 and n_touches > 1:
                        probs = top_probs
                    elif t_ord == n_touches:
                        probs = bot_probs
                    else:
                        probs = mid_probs

                    ch_id = str(rng.choice(ch_ids, p=probs))
                    cmp_id = str(rng.choice(camp_by_ch[ch_id]))
                    t_dt = conv_dt - timedelta(days=float(days_before))
                    t_cost = round(float(rng.uniform(1.5, 18.0)), 2)

                    touch_rows.append(
                        (
                            journey_id,
                            user_id,
                            ch_id,
                            cmp_id,
                            t_dt.isoformat(),
                            t_ord,
                            round(float(days_before), 2),
                            t_cost,
                        )
                    )

            cur.executemany(
                """
                INSERT INTO fct_touchpoints (
                    journey_id, user_id, channel_id, campaign_id,
                    touch_timestamp, touch_order, days_to_conversion, touch_cost_usd
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                touch_rows,
            )
            cur.executemany(
                "INSERT INTO fct_conversions VALUES (?, ?, ?, ?, ?, ?)",
                conv_rows,
            )

        conn.commit()
    finally:
        conn.close()
    return db_path
