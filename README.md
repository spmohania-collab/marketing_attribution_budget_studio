# Marketing Attribution & Budget Optimization Studio

An interactive **SQLite Star-Schema + SQL Window Functions + SciPy Nonlinear Optimization + Plotly + openpyxl + Streamlit** marketing mix & attribution platform (Port `8519`).

---

## Business Problem
CMOs and Growth teams frequently over-invest in saturated top- or bottom-of-funnel channels when relying on single-touch attribution—missing diminishing marginal returns and leaving incremental revenue on the table.

## Architecture
- **Relational SQLite Warehouse (`src/warehouse.py` → `data/marketing_mta.db`)**:
  - `dim_channels` (`Paid Search`, `Paid Social`, `Email`, `Affiliates`, `Display`)
  - `dim_campaigns` (15 campaigns across funnel objectives)
  - `fct_touchpoints` (~6,800 ordered multi-touch events across 2,400 customer journeys)
  - `fct_conversions` (2,400 conversion events with revenue & order margin)
- **3 Analytical Modules (`src/analytics.py`)**:
  1. **Multi-Touch Attribution Comparator**: Pure SQL window-function query computing **First-Touch**, **Last-Touch**, **Linear**, and **Time-Decay** revenue and ROAS side-by-side.
  2. **Channel Saturation & Marginal ROAS Curves**: Fits logarithmic diminishing-returns curves $R(S) = a \ln(1 + b S)$ using `scipy.optimize.curve_fit` and computes marginal ROAS ($\text{mROAS} = \frac{ab}{1+bS}$).
  3. **Interactive Budget Reallocator**: Slider simulator + `scipy.optimize.minimize` solver showing incremental revenue gained by shifting spend across channels.
- **Automated CMO & BI Exporter (`src/exporter.py`)**:
  - 4-tab formatted `openpyxl` CMO Report (`CMO_Attribution_Budget_Report.xlsx`)
  - Power BI Star-Schema ZIP Bundle (`dim_channels.csv`, `dim_campaigns.csv`, `fct_touchpoints.csv`, `fct_conversions.csv`, `MTA_Comparison.csv`, `Saturation_Parameters.csv`, `DAX_Measures_Reference.txt`)

## Setup & Run
```bash
pip install -r requirements.txt
python -m unittest discover -s tests -v
streamlit run app.py --server.port 8519
```
