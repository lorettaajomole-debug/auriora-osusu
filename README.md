# Auriora Osusu Intelligence Agent

A complete private back-office command center for community-based microfinance and group lending operations.

---

## What This System Does

Auriora Osusu Intelligence Agent is a two-portal web application:

- **Admin Portal** — For loan officers and management only. Contains all internal KPIs, borrower risk scores, AI insights, and business analytics.
- **Borrower Portal** — For customers only. Shows only their own loan, schedule, and status. No other borrower data is ever visible.

---

## Quick Start (Local VS Code Deployment)

### Step 1 — Make sure Python is installed

```bash
python3 --version
# Should print Python 3.10 or higher
```

### Step 2 — Open the project in VS Code

Open the folder: `Auriora osusu`

### Step 3 — Install dependencies

Open the VS Code terminal (Ctrl + ` or Terminal → New Terminal) and run:

```bash
pip3 install -r requirements.txt
```

### Step 4 — Set up the database

```bash
python3 -c "from app import init_db; init_db()"
```

### Step 5 — Load sample data (optional but recommended)

```bash
python3 seed_data.py
```

### Step 6 — Start the application

```bash
python3 app.py
```

Then open your browser and go to: **http://127.0.0.1:5000**

---

## Login Credentials

| Role     | Email                   | Password    |
|----------|-------------------------|-------------|
| Admin    | admin@auriora.com       | admin123    |
| Borrower | adaeze@osusu.com        | password1   |
| Borrower | bola@osusu.com          | password1   |
| Borrower | (any sample borrower)   | password1   |

---

## Project Structure

```
Auriora osusu/
├── app.py                  # Main Flask application (routes, AI engine, DB)
├── seed_data.py            # Sample data loader (run once)
├── requirements.txt        # Python package list
├── auriora_osusu.db        # SQLite database (auto-created)
├── templates/
│   ├── login.html          # Shared login page (borrower + admin tabs)
│   ├── register.html       # Borrower self-registration
│   ├── base_admin.html     # Admin layout (sidebar, topbar)
│   ├── base_borrower.html  # Borrower layout (simple, mobile)
│   ├── admin_dashboard.html    # Executive KPI dashboard with charts
│   ├── borrowers.html          # Borrower management table + add modal
│   ├── borrower_profile.html   # Individual borrower + AI insight
│   ├── loan_application.html   # Applications table + approve/reject
│   ├── repayments.html         # Schedule tracker + record payment
│   ├── overdue.html            # Overdue loans + AI collection strategy
│   ├── guarantors.html         # Guarantor management
│   ├── groups.html             # Group performance cards
│   ├── ai_insights.html        # Full AI intelligence panel
│   ├── settings.html           # Staff, agents, products, activity log
│   ├── upload.html             # CSV import with preview
│   ├── borrower_dashboard.html # Customer home (own data only)
│   ├── apply_loan.html         # Loan application form
│   ├── documents.html          # Document upload
│   └── support.html            # Contact/support form
├── static/
│   ├── css/style.css           # Complete stylesheet (admin dark + borrower light)
│   └── js/
│       ├── app.js              # Shared utilities (modals, clock, alerts)
│       ├── admin_dashboard.js  # Chart helpers + KPI refresh
│       └── borrower_portal.js  # Borrower UI helpers
└── data/
    ├── sample_borrowers.csv
    ├── sample_loans.csv
    └── sample_repayments.csv
```

---

## Admin Portal Features

| Feature | Location |
|---|---|
| Executive KPI cards | Dashboard |
| Disbursement vs Repayment chart | Dashboard |
| AI Executive Summary | Dashboard / AI Insights |
| Overdue loan alerts | Dashboard / Overdue page |
| Borrower risk scoring | Borrower Profile |
| AI Loan Officer Notes | Borrower Profile / AI Insights |
| AI Collection Strategy | Overdue Loans page |
| Repayment tracking | Repayments page |
| Group performance cards | Groups page |
| Agent management | Settings page |
| CSV data import | Upload Data page |
| Admin activity log | Settings page |

---

## Borrower Portal Features

Customers can only see:
- Their own loan balance and status
- Their own repayment schedule
- Their own notifications
- Loan application form
- Document upload section
- Support/contact form

**Customers cannot see:** Total loans in system, other borrowers, business profit, disbursement totals, repayment rates, risk scores, or any internal KPI.

---

## AI Intelligence Engine

The system uses **rule-based intelligence** (no external API required):

- **Risk Scoring (0–100):** Based on missed payments, late payments, and default history
- **Risk Labels:** Low / Medium / High / Critical
- **Loan Officer Notes:** Auto-generated per borrower with recommendation
- **Collection Strategy:** Escalating action based on number of missed payments
- **Executive Summary:** Portfolio health grade + strategic recommendations
- **Group Monitoring:** Flags groups with performance below 70%

---

## Security

- Passwords are SHA-256 hashed
- Session-based authentication
- Role-based access control (admin / staff / borrower)
- Admin routes are fully blocked from borrowers
- Borrowers can only see their own data
- File uploads are restricted to safe types (JPG, PNG, PDF, CSV)
- All admin actions are logged with timestamps and IP addresses

---

## Changing the Admin Password

After first login:
1. Go to **Settings**
2. Add a new admin account
3. Delete or deactivate the default account

---

## Production Notes

For production deployment:
1. Change `app.secret_key` to a long random string
2. Use HTTPS (SSL certificate)
3. Replace `debug=True` with `debug=False`
4. Consider using PostgreSQL instead of SQLite for high volume
5. Add rate limiting on login routes
