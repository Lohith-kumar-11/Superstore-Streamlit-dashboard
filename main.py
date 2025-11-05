import pandas as pd
import numpy as np
import streamlit as st
import plotly.express as px
from pathlib import Path

st.set_page_config(page_title="Superstore Dashboard", page_icon="📊", layout="wide")

@st.cache_data(show_spinner=False)
def load_data(default_path: str = "Sample-Superstore.csv", uploaded=None):
    """Load Superstore CSV from default path or uploaded file.
    Tries latin1 first (common for this dataset), then falls back to cp1252 and utf-8.
    Returns a cleaned DataFrame.
    """
    df = None
    if uploaded is not None:
        # Uploaded file is a BytesIO; pass directly
        for enc in ("latin1", "cp1252", "utf-8", "utf-8-sig"):
            try:
                df = pd.read_csv(uploaded, encoding=enc)
                break
            except Exception:
                uploaded.seek(0)
                continue
    else:
        # Try reading from disk
        csv_path = Path(default_path)
        if not csv_path.exists():
            st.error(f"Couldn't find {default_path}. Upload a file from the sidebar.")
            return pd.DataFrame()
        for enc in ("latin1", "cp1252", "utf-8", "utf-8-sig"):
            try:
                df = pd.read_csv(csv_path, encoding=enc)
                break
            except Exception:
                continue

    if df is None or df.empty:
        st.warning("No data loaded.")
        return pd.DataFrame()

    # Standardize column names (strip spaces)
    df.columns = [c.strip() for c in df.columns]

    # Parse dates
    for col in ["Order Date", "Ship Date", "Order Date "]:
        if col in df.columns:
            df["Order Date"] = pd.to_datetime(df[col], errors="coerce", dayfirst=False, infer_datetime_format=True)
            break

    # Coerce numeric fields commonly present
    for num_col in ["Sales", "Profit", "Quantity", "Discount", "Shipping Cost", "Row ID"]:
        if num_col in df.columns:
            df[num_col] = pd.to_numeric(df[num_col], errors="coerce")

    # Ensure text columns are strings
    for txt in ["Category", "Sub-Category", "Region", "State", "City", "Segment", "Ship Mode"]:
        if txt in df.columns:
            df[txt] = df[txt].astype("string").str.strip()

    # Derive helpers
    if "Order Date" in df.columns:
        df["Year"] = df["Order Date"].dt.year
        df["Month"] = df["Order Date"].dt.to_period("M").dt.to_timestamp()
    if "Order ID" in df.columns:
        df["Order ID"] = df["Order ID"].astype("string")

    return df

# Sidebar — data source and filters
with st.sidebar:
    st.header("⚙️ Controls")
    uploaded = st.file_uploader("Upload Superstore CSV", type=["csv"])
    df = load_data(uploaded=uploaded)

    if df.empty:
        st.stop()

    # Date range filter
    if "Order Date" in df.columns and df["Order Date"].notna().any():
        min_date = pd.to_datetime(df["Order Date"]).min()
        max_date = pd.to_datetime(df["Order Date"]).max()
        start, end = st.date_input(
            "Order Date Range",
            value=(min_date.date(), max_date.date()),
            min_value=min_date.date(),
            max_value=max_date.date()
        )
    else:
        start = end = None

    # Categorical filters
    def multiselect_if(col_name, label=None):
        if col_name in df.columns:
            opts = sorted([x for x in df[col_name].dropna().unique().tolist()])
            return st.multiselect(label or col_name, opts, default=opts)
        return None

    cat_filter = multiselect_if("Category", "Category")
    seg_filter = multiselect_if("Segment", "Segment")
    reg_filter = multiselect_if("Region", "Region")

# Apply filters
filtered = df.copy()
if start and end and "Order Date" in filtered.columns:
    mask_date = (filtered["Order Date"].dt.date >= start) & (filtered["Order Date"].dt.date <= end)
    filtered = filtered.loc[mask_date]

if cat_filter is not None:
    filtered = filtered[filtered["Category"].isin(cat_filter)]
if seg_filter is not None:
    filtered = filtered[filtered["Segment"].isin(seg_filter)]
if reg_filter is not None:
    filtered = filtered[filtered["Region"].isin(reg_filter)]

# Header
st.title("📊 Superstore Sales Dashboard")
st.caption("Interactive analysis of sales, profit, and customer trends using Plotly + Streamlit")

# KPIs
kpi_cols = st.columns(4)

total_sales = float(filtered["Sales"].sum()) if "Sales" in filtered.columns else np.nan
total_profit = float(filtered["Profit"].sum()) if "Profit" in filtered.columns else np.nan
orders = filtered["Order ID"].nunique() if "Order ID" in filtered.columns else len(filtered)

aov = np.nan
if "Sales" in filtered.columns and "Order ID" in filtered.columns and orders:
    aov = float(filtered.groupby("Order ID")["Sales"].sum().mean())

kpi_cols[0].metric("Total Sales", f"${total_sales:,.0f}" if not np.isnan(total_sales) else "–")
kpi_cols[1].metric("Total Profit", f"${total_profit:,.0f}" if not np.isnan(total_profit) else "–")
kpi_cols[2].metric("# Orders", f"{orders:,}")
kpi_cols[3].metric("Avg Order Value", f"${aov:,.0f}" if not np.isnan(aov) else "–")

st.markdown("---")

# Row 1: Time series + Category breakdown
row1_col1, row1_col2 = st.columns((2, 1), gap="large")

if "Order Date" in filtered.columns and "Sales" in filtered.columns:
    ts = filtered.dropna(subset=["Order Date"]).set_index("Order Date").resample("MS")["Sales"].sum().reset_index()
    fig_ts = px.line(ts, x="Order Date", y="Sales", title="Monthly Sales Trend")
    row1_col1.plotly_chart(fig_ts, use_container_width=True)
else:
    row1_col1.info("Time series unavailable: missing 'Order Date' or 'Sales'.")

if "Category" in filtered.columns and "Sales" in filtered.columns:
    cat = filtered.groupby("Category", as_index=False)["Sales"].sum().sort_values("Sales", ascending=False)
    fig_cat = px.bar(cat, x="Category", y="Sales", title="Sales by Category", text_auto=True)
    row1_col2.plotly_chart(fig_cat, use_container_width=True)

# Row 2: State profit + Scatter
row2_col1, row2_col2 = st.columns((1, 1), gap="large")

if "State" in filtered.columns and "Profit" in filtered.columns:
    st_profit = (filtered.groupby("State", as_index=False)["Profit"].sum()
                 .sort_values("Profit", ascending=False))
    topn = st.slider("Top N states by Profit (bar chart)", 5, min(25, len(st_profit)), 10)
    fig_state = px.bar(st_profit.head(topn), x="State", y="Profit", title=f"Top {topn} States by Profit")
    row2_col1.plotly_chart(fig_state, use_container_width=True)

if set(["Sales", "Profit"]).issubset(filtered.columns):
    size_col = "Quantity" if "Quantity" in filtered.columns else None
    color_col = "Category" if "Category" in filtered.columns else None
    fig_scatter = px.scatter(
        filtered, x="Sales", y="Profit", size=size_col, color=color_col,
        hover_data=[c for c in ["Order ID", "State", "Sub-Category"] if c in filtered.columns],
        title="Sales vs Profit (bubble)"
    )
    row2_col2.plotly_chart(fig_scatter, use_container_width=True)

# Data preview
with st.expander("🔎 View filtered data"):
    st.dataframe(filtered.head(1000))

# Download filtered data
csv = filtered.to_csv(index=False).encode("utf-8")
st.download_button("⬇️ Download filtered CSV", csv, file_name="superstore_filtered.csv", mime="text/csv")
