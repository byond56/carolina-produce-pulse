import streamlit as st
import pandas as pd
import plotly.express as px
import sqlite3
import requests
import smtplib
from email.mime.text import MIMEText
from datetime import datetime

# --- CONFIG & SECRETS ---
# In production, use st.secrets for these
API_KEY = st.secrets.get("USDA_API_KEY", "YOUR_KEY_HERE")
EMAIL_USER = st.secrets.get("EMAIL_USER", "your-email@gmail.com")
EMAIL_PASS = st.secrets.get("EMAIL_PASS", "your-app-password")

# Market Report IDs (Slugs)
REPORTS = {
    "Columbia, SC - Veg": "2295", "Asheville, NC - Veg": "3914",
    "Raleigh, NC - Shipping Pt": "2405", "Columbia, SC - Fruit": "2294"
}

# --- DATABASE SETUP ---
def init_db():
    conn = sqlite3.connect("market.db")
    conn.execute('''CREATE TABLE IF NOT EXISTS prices
                 (date TEXT, market TEXT, item TEXT, variety TEXT, 
                  unit TEXT, low REAL, high REAL, avg REAL, UNIQUE(date, market, item, variety, unit))''')
    conn.close()

# --- FETCH DATA ---
def sync_data():
    all_rows = []
    for name, slug in REPORTS.items():
        url = f"https://marsapi.ams.usda.gov/services/v1.2/reports/{slug}/report%20details?lastReports=5"
        try:
            res = requests.get(url, auth=(API_KEY, ''), timeout=10)
            if res.status_code == 200:
                results = res.json().get('results', [])
                for r in results:
                    # --- SAFETY WRAPPER FOR NUMBERS ---
                    raw_low = r.get('low_price')
                    raw_high = r.get('high_price')
                    
                    low = float(raw_low) if raw_low is not None else 0.0
                    high = float(raw_high) if raw_high is not None else 0.0
                    
                    # Calculate average safely
                    avg = (low + high) / 2 if (low + high) > 0 else 0.0

                    # --- SAFETY WRAPPER FOR TEXT ---
                    # Using .get(key, "") or 'Unknown' prevents 'None' showing in tables
                    all_rows.append({
                        "date": r.get('report_date', datetime.now().strftime('%Y-%m-%d')),
                        "market": name,
                        "item": r.get('commodity', 'Unknown'),
                        "variety": r.get('variety', 'N/A'),
                        "unit": r.get('container') or r.get('unit_desc') or 'N/A',
                        "low": low,
                        "high": high,
                        "avg": avg
                    })
        except Exception as e:
            st.sidebar.error(f"Error syncing {name}: {e}")
            continue

    if all_rows:
        df = pd.DataFrame(all_rows)
        conn = sqlite3.connect("market.db")
        # Use 'REPLACE' to handle updates to the same date/item
        df.to_sql("prices", conn, if_exists="append", index=False, method="multi")
        conn.close()
# --- APP UI ---
st.set_page_config(page_title="Carolina Produce Hub", layout="wide")
st.title("🥬 Carolinas Produce Hub")
init_db()

# Sidebar Sync
if st.sidebar.button("🔄 Sync with USDA"):
    sync_data()
    st.sidebar.success("Data Updated!")

# Load Data
conn = sqlite3.connect("market.db")
df = pd.read_sql("SELECT * FROM prices", conn)
conn.close()

if not df.empty:
    df['date'] = pd.to_datetime(df['date'])
    
    # 1. PRICE ALERTS
    st.subheader("⚠️ Market Alerts")
    latest_date = df['date'].max()
    today_df = df[df['date'] == latest_date]
    
    for _, row in today_df.iterrows():
        hist = df[(df['item'] == row['item']) & (df['date'] < latest_date)]
        if not hist.empty:
            prev_avg = hist['avg'].mean()
            change = ((row['avg'] - prev_avg) / prev_avg) * 100
            if change > 10:
                st.error(f"PRICE SPIKE: **{row['item']}** in {row['market']} is up {change:.1f}%!")

    # 2. SEARCH & CHART
    st.subheader("📈 Search & Trends")
    item_search = st.selectbox("Select Crop", sorted(df['item'].unique()))
    chart_df = df[df['item'] == item_search]
    fig = px.line(chart_df, x="date", y="avg", color="market", markers=True)
    st.plotly_chart(fig, use_container_width=True)

    # 3. DATA TABLE
    st.dataframe(chart_df.sort_values("date", ascending=False), use_container_width=True)
else:
    st.warning("No data found. Please click 'Sync' in the sidebar.")

from fpdf import FPDF
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.base import MIMEBase
from email import encoders

def generate_weekly_pdf(df):
    """Generates a summary of the last 7 days vs the previous week."""
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Arial", 'B', 16)
    pdf.cell(0, 10, "Weekly Carolinas Produce Summary", ln=True, align='C')
    
    # Logic: Filter last 7 days
    last_7 = df[df['date'] >= (datetime.now() - timedelta(days=7))]
    
    pdf.set_font("Arial", size=12)
    pdf.ln(10)
    pdf.cell(0, 10, f"Report Generated: {datetime.now().strftime('%Y-%m-%d')}", ln=True)
    
    # Add a Table of Price Movers
    pdf.set_font("Arial", 'B', 12)
    pdf.cell(40, 10, "Item", 1)
    pdf.cell(40, 10, "Market", 1)
    pdf.cell(40, 10, "Avg Price", 1)
    pdf.cell(40, 10, "% Change", 1, ln=True)
    
    pdf.set_font("Arial", size=10)
    # Simple loop to add rows (Example logic)
    for _, row in last_7.head(10).iterrows():
        pdf.cell(40, 10, str(row['item']), 1)
        pdf.cell(40, 10, str(row['market']), 1)
        pdf.cell(40, 10, f"${row['avg']:.2f}", 1)
        pdf.cell(40, 10, "Check App", 1, ln=True)

    file_path = "weekly_report.pdf"
    pdf.output(file_path)
    return file_path

def send_email_report(receiver_email, file_path):
    sender = st.secrets["EMAIL_USER"]
    password = st.secrets["EMAIL_PASS"]
    
    msg = MIMEMultipart()
    msg['Subject'] = "📈 Your Weekly Produce Price Summary"
    msg['From'] = sender
    msg['To'] = receiver_email
    
    with open(file_path, "rb") as f:
        part = MIMEBase("application", "octet-stream")
        part.set_payload(f.read())
        encoders.encode_base64(part)
        part.add_header("Content-Disposition", f"attachment; filename={file_path}")
        msg.attach(part)
    
    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
        server.login(sender, password)

        server.sendmail(sender, receiver_email, msg.as_string())


