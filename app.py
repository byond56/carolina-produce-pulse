import streamlit as st
import requests
import pandas as pd
import sqlite3
import os
from datetime import datetime

# 1. Setup & Secrets
API_KEY = st.secrets.get("USDA_API_KEY")
REPORTS = {
    "Columbia (SC) - Vegetables": "2295",
    "Columbia (SC) - Fruit": "2294",
    "Raleigh (NC) - All": "2297"
}

def sync_data():
    all_rows = []
    for name, slug in REPORTS.items():
        # Fetching last 5 reports to ensure we have data over weekends/holidays
        url = f"https://marsapi.ams.usda.gov/services/v1.2/reports/{slug}/report%20details?lastReports=5"
        try:
            res = requests.get(url, auth=(API_KEY, ''), timeout=10)
            if res.status_code == 200:
                results = res.json().get('results', [])
                for r in results:
                    # --- PRICE SAFETY ---
                    # Handles cases where USDA returns 'None' instead of a number
                    raw_low = r.get('low_price')
                    raw_high = r.get('high_price')
                    low = float(raw_low) if raw_low is not None else 0.0
                    high = float(raw_high) if raw_high is not None else 0.0
                    avg = (low + high) / 2 if (low + high) > 0 else 0.0

                    # --- UNIT/CONTAINER SAFETY ---
                    # Checks every possible name the USDA uses for "Unit"
                    unit = r.get('container') or r.get('package') or r.get('unit_desc') or 'N/A'

                    all_rows.append({
                        "date": r.get('report_date', 'Unknown'),
                        "market": name,
                        "item": r.get('commodity', 'Unknown'),
                        "variety": r.get('variety', 'N/A'),
                        "unit": unit,
                        "low": low,
                        "high": high,
                        "avg": avg
                    })
        except Exception as e:
            st.sidebar.error(f"Error syncing {name}: {e}")

    if all_rows:
        df = pd.DataFrame(all_rows)
        conn = sqlite3.connect("market.db")
        # Overwrite the table with clean, fresh data
        df.to_sql("prices", conn, if_exists="replace", index=False)
        conn.close()

# 2. Sidebar UI
st.sidebar.title("Carolina Produce Pulse")
if st.sidebar.button("🔄 Sync with USDA"):
    with st.spinner("Fetching latest Carolinas data..."):
        sync_data()
    st.sidebar.success("Database Updated!")

# 3. Main Dashboard
st.title("🍎 Carolina Market Monitor")

# Load Data from Database
if os.path.exists("market.db"):
    conn = sqlite3.connect("market.db")
    df = pd.read_sql("SELECT * FROM prices", conn)
    conn.close()

    # Search Filter
    search = st.text_input("🔍 Search (e.g., Tomatoes, Collards, Raleigh)", "")
    if search:
        mask = df.apply(lambda row: row.astype(str).str.contains(search, case=False).any(), axis=1)
        df = df[mask]

    # Display Table
    st.dataframe(df.sort_values("date", ascending=False), use_container_width=True)
else:
    st.warning("No data found. Please click 'Sync with USDA' in the sidebar.")
