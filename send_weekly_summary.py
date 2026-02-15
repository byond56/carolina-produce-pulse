import os
import requests
import pandas as pd
from fpdf import FPDF
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.base import MIMEBase
from email import encoders
from datetime import datetime, timedelta

# 1. Setup - Pull secrets from GitHub Environment
API_KEY = os.environ.get("USDA_API_KEY")
EMAIL_USER = os.environ.get("EMAIL_USER")
EMAIL_PASS = os.environ.get("EMAIL_PASS")
RECIPIENT = EMAIL_USER # Sends to yourself by default

def fetch_data():
    # Columbia, SC Vegetables Slug ID: 2295
    url = f"https://marsapi.ams.usda.gov/services/v1.2/reports/2295/report%20details?lastReports=1"
    response = requests.get(url, auth=(API_KEY, ''))
    if response.status_code == 200:
        return pd.DataFrame(response.json().get('results', []))
    return pd.DataFrame()

def create_pdf(df):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", 'B', 16)
    pdf.cell(0, 10, "Weekly Carolinas Market Report", ln=True, align='C')
    pdf.ln(10)
    
    pdf.set_font("Helvetica", size=10)
    pdf.cell(0, 10, f"Generated on: {datetime.now().strftime('%Y-%m-%d')}", ln=True)
    pdf.ln(5)

    # Simple Table Header
    pdf.set_font("Helvetica", 'B', 10)
    pdf.cell(60, 10, "Commodity", 1)
    pdf.cell(40, 10, "Variety", 1)
    pdf.cell(40, 10, "Avg Price", 1, ln=True)

    # Table Rows
    pdf.set_font("Helvetica", size=9)
    for _, row in df.head(20).iterrows():
        pdf.cell(60, 10, str(row.get('commodity', 'N/A'))[:30], 1)
        pdf.cell(40, 10, str(row.get('variety', 'N/A'))[:20], 1)
        pdf.cell(40, 10, f"${row.get('avg_price', 0)}", 1, ln=True)

    file_name = "weekly_report.pdf"
    pdf.output(file_name)
    return file_name

def send_email(file_path):
    msg = MIMEMultipart()
    msg['Subject'] = f"📈 Weekly Produce Pulse: {datetime.now().strftime('%b %d')}"
    msg['From'] = EMAIL_USER
    msg['To'] = RECIPIENT
    
    with open(file_path, "rb") as f:
        part = MIMEBase("application", "octet-stream")
        part.set_payload(f.read())
        encoders.encode_base64(part)
        part.add_header("Content-Disposition", f"attachment; filename={file_path}")
        msg.attach(part)
    
    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
        server.login(EMAIL_USER, EMAIL_PASS)
        server.sendmail(EMAIL_USER, RECIPIENT, msg.as_string())

if __name__ == "__main__":
    print("🚀 Starting Weekly Report Job...")
    data = fetch_data()
    if not data.empty:
        pdf_file = create_pdf(data)
        send_email(pdf_file)
        print("✅ Report sent successfully!")
    else:
        print("❌ No data found to report.")
