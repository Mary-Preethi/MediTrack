# 💊 MediTrack — Pharmacy Audit & Management Dashboard

A professional full-stack pharmacy management dashboard built with Python Flask, SQLite, and a sleek dark UI.

## Features

- **Dashboard** — Live KPIs, revenue chart (Chart.js), stock doughnut chart, active alerts
- **Medicine Management** — Add/edit/delete medicines, auto-detects expired & low stock
- **Sales & Billing** — Process sales, auto-deducts stock, generates printable bill receipts
- **Supplier Management** — Full CRUD for pharmaceutical suppliers, linked to medicines
- **Audit Dashboard** — Compliance checklist, risk scoring (Low/Medium/High), vulnerability tracking, audit logs
- **Reports** — Analytics dashboard + downloadable/printable HTML audit report with all findings

## Tech Stack

| Layer     | Technology                    |
|-----------|-------------------------------|
| Backend   | Python 3 + Flask              |
| Database  | SQLite (via sqlite3)          |
| Frontend  | HTML5 + CSS3 + Vanilla JS     |
| Charts    | Chart.js 4.4                  |
| Fonts     | Google Fonts (Syne + DM Sans) |

## Quick Start

```bash
# 1. Install dependencies
pip install flask

# 2. Run the app
python app.py

# 3. Open in browser
# http://localhost:5000
```

## Sample Data

On first run, the app auto-seeds:
- 15 medicines (mix of expired, low-stock, and healthy)
- 4 suppliers
- 30 sales transactions (last 7 days)
- Audit log entries

## Project Structure

```
meditrack/
├── app.py              # Flask routes & business logic
├── database.py         # SQLite setup & connection
├── requirements.txt
├── instance/
│   └── meditrack.db    # SQLite database (auto-created)
├── templates/
│   ├── base.html       # Sidebar layout
│   ├── dashboard.html
│   ├── medicines.html
│   ├── sales.html
│   ├── suppliers.html
│   ├── audit.html
│   ├── reports.html
│   └── pdf_report.html
└── static/
    ├── css/style.css
    └── js/main.js
```
