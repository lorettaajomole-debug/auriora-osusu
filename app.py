"""
Auriora Osusu Intelligence Agent
=================================
A private back-office command center for community-based microfinance
and group lending operations.

Run: python app.py
Then visit: http://127.0.0.1:5000
"""

import os
import csv
import json
import sqlite3
import hashlib
import secrets
import io
from datetime import datetime, date, timedelta
from functools import wraps
from flask import (
    Flask, render_template, request, redirect, url_for,
    session, flash, jsonify, g, send_file
)
from werkzeug.utils import secure_filename

# ─── App Configuration ────────────────────────────────────────────────────────

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', secrets.token_hex(32))
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16 MB upload limit

_on_vercel = bool(os.environ.get('VERCEL'))
app.config['UPLOAD_FOLDER'] = '/tmp/uploads' if _on_vercel else 'uploads'
app.config['DATABASE'] = '/tmp/auriora_osusu.db' if _on_vercel else 'auriora_osusu.db'
ALLOWED_EXTENSIONS = {'csv', 'pdf', 'jpg', 'jpeg', 'png'}

os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# ─── Database Helpers ─────────────────────────────────────────────────────────

def get_db():
    """Open a database connection stored on the Flask 'g' object."""
    if 'db' not in g:
        g.db = sqlite3.connect(app.config['DATABASE'])
        g.db.row_factory = sqlite3.Row   # access columns by name
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db

@app.teardown_appcontext
def close_db(error):
    db = g.pop('db', None)
    if db is not None:
        db.close()

def query_db(sql, args=(), one=False):
    cur = get_db().execute(sql, args)
    rv = cur.fetchall()
    return (rv[0] if rv else None) if one else rv

def execute_db(sql, args=()):
    db = get_db()
    cur = db.execute(sql, args)
    db.commit()
    return cur.lastrowid

# ─── Database Initialisation ──────────────────────────────────────────────────

def init_db():
    """Create all tables and seed the default admin account."""
    db = sqlite3.connect(app.config['DATABASE'])
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")

    schema = """
    -- Users (admin staff + borrowers)
    CREATE TABLE IF NOT EXISTS users (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        email       TEXT UNIQUE NOT NULL,
        password    TEXT NOT NULL,
        role        TEXT NOT NULL DEFAULT 'borrower',  -- 'admin' | 'staff' | 'borrower'
        full_name   TEXT,
        phone       TEXT,
        is_active   INTEGER DEFAULT 1,
        created_at  TEXT DEFAULT (datetime('now'))
    );

    -- Borrowers
    CREATE TABLE IF NOT EXISTS borrowers (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id         INTEGER REFERENCES users(id),
        full_name       TEXT NOT NULL,
        phone           TEXT,
        email           TEXT,
        address         TEXT,
        id_type         TEXT,
        id_number       TEXT,
        business_name   TEXT,
        business_type   TEXT,
        monthly_income  REAL DEFAULT 0,
        group_id        INTEGER REFERENCES groups(id),
        agent_id        INTEGER REFERENCES agents(id),
        risk_score      REAL DEFAULT 0,       -- 0-100, higher = riskier
        risk_label      TEXT DEFAULT 'Low',   -- Low | Medium | High | Critical
        created_at      TEXT DEFAULT (datetime('now')),
        notes           TEXT
    );

    -- Guarantors
    CREATE TABLE IF NOT EXISTS guarantors (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        full_name       TEXT NOT NULL,
        phone           TEXT,
        email           TEXT,
        address         TEXT,
        id_type         TEXT,
        id_number       TEXT,
        relationship    TEXT,
        borrower_id     INTEGER REFERENCES borrowers(id),
        is_verified     INTEGER DEFAULT 0,
        created_at      TEXT DEFAULT (datetime('now'))
    );

    -- Groups
    CREATE TABLE IF NOT EXISTS groups (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        name            TEXT NOT NULL,
        description     TEXT,
        agent_id        INTEGER REFERENCES agents(id),
        meeting_day     TEXT,
        location        TEXT,
        performance     REAL DEFAULT 100,   -- 0-100 performance score
        created_at      TEXT DEFAULT (datetime('now'))
    );

    -- Agents / Community Leaders
    CREATE TABLE IF NOT EXISTS agents (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        full_name       TEXT NOT NULL,
        phone           TEXT,
        email           TEXT,
        zone            TEXT,
        commission_rate REAL DEFAULT 0,
        collection_rate REAL DEFAULT 100,   -- % of payments collected
        is_active       INTEGER DEFAULT 1,
        created_at      TEXT DEFAULT (datetime('now'))
    );

    -- Loan Products (templates)
    CREATE TABLE IF NOT EXISTS loan_products (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        name            TEXT NOT NULL,
        min_amount      REAL,
        max_amount      REAL,
        interest_rate   REAL,               -- percentage
        duration_weeks  INTEGER,
        repayment_freq  TEXT DEFAULT 'weekly',  -- weekly | biweekly | monthly
        is_active       INTEGER DEFAULT 1
    );

    -- Loan Applications
    CREATE TABLE IF NOT EXISTS loan_applications (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        borrower_id     INTEGER REFERENCES borrowers(id),
        amount_requested REAL NOT NULL,
        purpose         TEXT,
        duration_weeks  INTEGER,
        product_id      INTEGER REFERENCES loan_products(id),
        status          TEXT DEFAULT 'pending',  -- pending | approved | rejected | disbursed
        submitted_at    TEXT DEFAULT (datetime('now')),
        reviewed_by     INTEGER REFERENCES users(id),
        reviewed_at     TEXT,
        rejection_reason TEXT,
        notes           TEXT
    );

    -- Loans (approved + disbursed)
    CREATE TABLE IF NOT EXISTS loans (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        application_id  INTEGER REFERENCES loan_applications(id),
        borrower_id     INTEGER REFERENCES borrowers(id),
        principal       REAL NOT NULL,
        interest_rate   REAL NOT NULL,
        interest_amount REAL NOT NULL,
        total_due       REAL NOT NULL,
        amount_repaid   REAL DEFAULT 0,
        outstanding     REAL,
        duration_weeks  INTEGER NOT NULL,
        repayment_freq  TEXT DEFAULT 'weekly',
        disbursed_at    TEXT,
        due_date        TEXT,
        status          TEXT DEFAULT 'active',  -- active | completed | defaulted | paused
        created_by      INTEGER REFERENCES users(id),
        created_at      TEXT DEFAULT (datetime('now'))
    );

    -- Repayment Schedule (auto-generated per loan)
    CREATE TABLE IF NOT EXISTS repayment_schedule (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        loan_id     INTEGER REFERENCES loans(id),
        due_date    TEXT NOT NULL,
        amount_due  REAL NOT NULL,
        amount_paid REAL DEFAULT 0,
        status      TEXT DEFAULT 'pending',  -- pending | paid | partial | missed | late
        paid_at     TEXT
    );

    -- Repayments (actual payments made)
    CREATE TABLE IF NOT EXISTS repayments (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        loan_id         INTEGER REFERENCES loans(id),
        schedule_id     INTEGER REFERENCES repayment_schedule(id),
        amount          REAL NOT NULL,
        payment_method  TEXT DEFAULT 'cash',
        collected_by    INTEGER REFERENCES agents(id),
        recorded_by     INTEGER REFERENCES users(id),
        paid_at         TEXT DEFAULT (datetime('now')),
        notes           TEXT
    );

    -- Documents
    CREATE TABLE IF NOT EXISTS documents (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        borrower_id INTEGER REFERENCES borrowers(id),
        loan_id     INTEGER REFERENCES loans(id),
        doc_type    TEXT,    -- id_card | utility_bill | business_photo | guarantor_form
        filename    TEXT,
        filepath    TEXT,
        uploaded_at TEXT DEFAULT (datetime('now'))
    );

    -- Notifications
    CREATE TABLE IF NOT EXISTS notifications (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id     INTEGER REFERENCES users(id),
        borrower_id INTEGER REFERENCES borrowers(id),
        message     TEXT NOT NULL,
        type        TEXT DEFAULT 'info',  -- info | warning | overdue | reminder
        is_read     INTEGER DEFAULT 0,
        created_at  TEXT DEFAULT (datetime('now'))
    );

    -- AI Insights Log
    CREATE TABLE IF NOT EXISTS ai_insights (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        category    TEXT,       -- risk | collection | executive | recommendation
        subject_id  INTEGER,    -- borrower_id or loan_id depending on category
        insight     TEXT NOT NULL,
        generated_at TEXT DEFAULT (datetime('now'))
    );

    -- Admin Activity Log
    CREATE TABLE IF NOT EXISTS admin_logs (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id     INTEGER REFERENCES users(id),
        action      TEXT NOT NULL,
        details     TEXT,
        ip_address  TEXT,
        logged_at   TEXT DEFAULT (datetime('now'))
    );
    """

    for statement in schema.split(';'):
        s = statement.strip()
        if s:
            db.execute(s)
    db.commit()

    # Seed default admin
    admin_pw = hash_password('admin123')
    db.execute("""
        INSERT OR IGNORE INTO users (email, password, role, full_name, phone)
        VALUES (?, ?, 'admin', 'System Admin', '000-000-0000')
    """, ('admin@auriora.com', admin_pw))

    # Seed sample loan product
    db.execute("""
        INSERT OR IGNORE INTO loan_products (id, name, min_amount, max_amount,
            interest_rate, duration_weeks, repayment_freq)
        VALUES (1, 'Standard Market Loan', 5000, 100000, 10, 12, 'weekly')
    """)
    db.execute("""
        INSERT OR IGNORE INTO loan_products (id, name, min_amount, max_amount,
            interest_rate, duration_weeks, repayment_freq)
        VALUES (2, 'Quick Trade Loan', 2000, 30000, 8, 8, 'weekly')
    """)
    db.commit()
    db.close()

# ─── Utilities ────────────────────────────────────────────────────────────────

def hash_password(pw: str) -> str:
    return hashlib.sha256(pw.encode()).hexdigest()

def allowed_file(filename: str) -> bool:
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def log_action(user_id, action, details=''):
    execute_db(
        "INSERT INTO admin_logs (user_id, action, details, ip_address) VALUES (?,?,?,?)",
        (user_id, action, details, request.remote_addr)
    )

# ─── Auth Decorators ──────────────────────────────────────────────────────────

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please log in to continue.', 'warning')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please log in.', 'warning')
            return redirect(url_for('login'))
        if session.get('role') not in ('admin', 'staff'):
            flash('Access denied.', 'danger')
            return redirect(url_for('borrower_dashboard'))
        return f(*args, **kwargs)
    return decorated

def borrower_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please log in.', 'warning')
            return redirect(url_for('login'))
        if session.get('role') != 'borrower':
            return redirect(url_for('admin_dashboard'))
        return f(*args, **kwargs)
    return decorated

# ─── AI Engine (Rule-Based Intelligence) ─────────────────────────────────────

def calculate_risk_score(borrower_id: int) -> dict:
    """
    Rule-based risk scoring engine.
    Returns a score 0-100 and label. Higher = riskier.
    """
    score = 0
    notes = []

    loans = query_db(
        "SELECT * FROM loans WHERE borrower_id = ?", (borrower_id,)
    )
    if not loans:
        return {'score': 20, 'label': 'Low', 'notes': ['No loan history — first-time borrower.']}

    for loan in loans:
        loan_id = loan['id']
        schedules = query_db(
            "SELECT * FROM repayment_schedule WHERE loan_id = ?", (loan_id,)
        )
        total = len(schedules)
        if total == 0:
            continue
        missed = sum(1 for s in schedules if s['status'] == 'missed')
        late   = sum(1 for s in schedules if s['status'] == 'late')
        paid   = sum(1 for s in schedules if s['status'] == 'paid')

        miss_rate = missed / total
        late_rate = late / total

        if miss_rate >= 0.5:
            score += 40
            notes.append(f'Loan #{loan_id}: {missed}/{total} payments missed — very high risk.')
        elif miss_rate >= 0.3:
            score += 25
            notes.append(f'Loan #{loan_id}: {missed}/{total} payments missed — elevated risk.')
        elif miss_rate > 0:
            score += 10
            notes.append(f'Loan #{loan_id}: {missed}/{total} payments missed.')

        if late_rate >= 0.4:
            score += 20
            notes.append(f'Loan #{loan_id}: {late}/{total} payments late — chronic lateness.')
        elif late_rate > 0.2:
            score += 10
            notes.append(f'Loan #{loan_id}: {late}/{total} late payments.')

        if loan['status'] == 'defaulted':
            score += 30
            notes.append(f'Loan #{loan_id}: DEFAULTED — major risk flag.')

    # Cap at 100
    score = min(score, 100)

    if score >= 70:
        label = 'Critical'
    elif score >= 50:
        label = 'High'
    elif score >= 25:
        label = 'Medium'
    else:
        label = 'Low'

    if not notes:
        notes.append('Repayment history looks healthy.')

    return {'score': score, 'label': label, 'notes': notes}


def generate_executive_summary() -> dict:
    """Generate an AI executive summary for the admin dashboard."""
    total_loans      = query_db("SELECT COUNT(*) as c FROM loans WHERE status='active'", one=True)['c']
    total_disbursed  = query_db("SELECT COALESCE(SUM(principal),0) as s FROM loans", one=True)['s']
    total_repaid     = query_db("SELECT COALESCE(SUM(amount_repaid),0) as s FROM loans", one=True)['s']
    total_outstanding= query_db("SELECT COALESCE(SUM(outstanding),0) as s FROM loans WHERE status='active'", one=True)['s']

    overdue_count = query_db("""
        SELECT COUNT(DISTINCT loan_id) as c FROM repayment_schedule
        WHERE status IN ('missed','late') AND due_date < date('now')
    """, one=True)['c']

    total_borrowers = query_db("SELECT COUNT(*) as c FROM borrowers", one=True)['c']
    high_risk       = query_db("SELECT COUNT(*) as c FROM borrowers WHERE risk_label IN ('High','Critical')", one=True)['c']

    repayment_rate = round((total_repaid / total_disbursed * 100), 1) if total_disbursed > 0 else 0

    health = 'Excellent'
    if repayment_rate < 70 or overdue_count > total_borrowers * 0.3:
        health = 'Critical'
    elif repayment_rate < 80 or overdue_count > total_borrowers * 0.2:
        health = 'Poor'
    elif repayment_rate < 90:
        health = 'Fair'
    elif repayment_rate < 95:
        health = 'Good'

    recommendations = []
    if overdue_count > 0:
        recommendations.append(f'Initiate immediate follow-up on {overdue_count} overdue loan(s).')
    if high_risk > 0:
        recommendations.append(f'Review {high_risk} high-risk borrower(s) before disbursing new loans.')
    if repayment_rate < 85:
        recommendations.append('Repayment rate below 85% — consider group accountability meetings.')
    if total_outstanding > total_disbursed * 0.5:
        recommendations.append('Outstanding balance is over 50% of disbursements — tighten approval criteria.')
    if not recommendations:
        recommendations.append('Portfolio is performing well. Maintain current standards.')

    return {
        'total_loans': total_loans,
        'total_disbursed': total_disbursed,
        'total_repaid': total_repaid,
        'total_outstanding': total_outstanding,
        'overdue_count': overdue_count,
        'total_borrowers': total_borrowers,
        'high_risk': high_risk,
        'repayment_rate': repayment_rate,
        'portfolio_health': health,
        'recommendations': recommendations,
        'generated_at': datetime.now().strftime('%Y-%m-%d %H:%M')
    }


def generate_borrower_insight(borrower_id: int) -> str:
    """Generate a loan officer note for a specific borrower."""
    borrower = query_db("SELECT * FROM borrowers WHERE id=?", (borrower_id,), one=True)
    if not borrower:
        return 'Borrower not found.'

    risk = calculate_risk_score(borrower_id)
    loans = query_db("SELECT * FROM loans WHERE borrower_id=?", (borrower_id,))

    completed = sum(1 for l in loans if l['status'] == 'completed')
    active    = sum(1 for l in loans if l['status'] == 'active')
    defaulted = sum(1 for l in loans if l['status'] == 'defaulted')

    if risk['label'] == 'Critical':
        recommendation = 'PAUSE all new lending. Escalate to senior loan officer immediately.'
    elif risk['label'] == 'High':
        recommendation = 'LOWER loan limit. Require additional guarantor before next cycle.'
    elif risk['label'] == 'Medium':
        recommendation = 'MAINTAIN current limit. Monitor closely for next 4 weeks.'
    else:
        recommendation = 'ELIGIBLE for loan limit increase. Good standing borrower.'

    lines = [
        f"Borrower: {borrower['full_name']}",
        f"Risk Score: {risk['score']}/100 ({risk['label']})",
        f"Loan History: {completed} completed, {active} active, {defaulted} defaulted.",
        f"Recommendation: {recommendation}",
        "Risk Notes: " + " | ".join(risk['notes'])
    ]
    return '\n'.join(lines)


def generate_collection_strategy(loan_id: int) -> str:
    """Recommend a collection action for an overdue loan."""
    loan = query_db("SELECT * FROM loans WHERE id=?", (loan_id,), one=True)
    if not loan:
        return 'Loan not found.'

    borrower = query_db("SELECT * FROM borrowers WHERE id=?", (loan['borrower_id'],), one=True)
    overdue_schedules = query_db("""
        SELECT * FROM repayment_schedule
        WHERE loan_id=? AND status IN ('missed','late')
    """, (loan_id,))

    missed = len(overdue_schedules)
    overdue_amt = sum(s['amount_due'] - s['amount_paid'] for s in overdue_schedules)

    if missed == 1:
        strategy = (f"SOFT REMINDER: Send SMS and WhatsApp message to "
                    f"{borrower['full_name']} for 1 missed payment of ₦{overdue_amt:,.0f}. "
                    "Request payment within 48 hours.")
    elif missed <= 3:
        strategy = (f"PHONE CALL: Agent must call {borrower['full_name']} today. "
                    f"{missed} payments overdue totalling ₦{overdue_amt:,.0f}. "
                    "Set up a repayment arrangement within 7 days.")
    elif missed <= 6:
        strategy = (f"FIELD VISIT: Agent must visit borrower at business location. "
                    f"{missed} payments overdue — ₦{overdue_amt:,.0f}. "
                    "Involve group leader and guarantor for accountability meeting.")
    else:
        strategy = (f"ESCALATION: {missed} payments missed — ₦{overdue_amt:,.0f} overdue. "
                    "Invoke guarantor obligation. Consider legal notice. "
                    "Suspend group lending eligibility until resolved.")

    return strategy


def generate_repayment_schedule(loan_id: int, principal: float, interest_amount: float,
                                 duration_weeks: int, freq: str, start_date: date) -> None:
    """Auto-generate repayment schedule entries for a loan."""
    total_due = principal + interest_amount
    if freq == 'weekly':
        periods = duration_weeks
        delta = timedelta(weeks=1)
    elif freq == 'biweekly':
        periods = duration_weeks // 2
        delta = timedelta(weeks=2)
    else:  # monthly
        periods = duration_weeks // 4
        delta = timedelta(weeks=4)

    amount_per_period = round(total_due / periods, 2)
    current_date = start_date

    for i in range(periods):
        execute_db("""
            INSERT INTO repayment_schedule (loan_id, due_date, amount_due)
            VALUES (?, ?, ?)
        """, (loan_id, current_date.isoformat(), amount_per_period))
        current_date += delta


# ─── Routes: Auth ─────────────────────────────────────────────────────────────

@app.route('/')
def index():
    if 'user_id' in session:
        if session.get('role') in ('admin', 'staff'):
            return redirect(url_for('admin_dashboard'))
        return redirect(url_for('borrower_dashboard'))
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email    = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        portal   = request.form.get('portal', 'borrower')  # 'admin' | 'borrower'

        user = query_db("SELECT * FROM users WHERE email=? AND is_active=1", (email,), one=True)

        if user and user['password'] == hash_password(password):
            if portal == 'admin' and user['role'] not in ('admin', 'staff'):
                flash('You do not have admin access.', 'danger')
                return redirect(url_for('login'))
            if portal == 'borrower' and user['role'] not in ('borrower',):
                # Admin staff can use borrower portal redirect to admin
                session['user_id']  = user['id']
                session['role']     = user['role']
                session['name']     = user['full_name']
                return redirect(url_for('admin_dashboard'))

            session['user_id']  = user['id']
            session['role']     = user['role']
            session['name']     = user['full_name']

            if user['role'] in ('admin', 'staff'):
                log_action(user['id'], 'LOGIN', f'Admin login from {request.remote_addr}')
                return redirect(url_for('admin_dashboard'))
            else:
                return redirect(url_for('borrower_dashboard'))
        else:
            flash('Invalid email or password.', 'danger')

    return render_template('login.html')

@app.route('/logout')
def logout():
    if 'user_id' in session:
        log_action(session['user_id'], 'LOGOUT', '')
    session.clear()
    flash('You have been logged out.', 'info')
    return redirect(url_for('login'))

@app.route('/register', methods=['GET', 'POST'])
def register():
    """Self-registration for borrowers only."""
    if request.method == 'POST':
        email     = request.form.get('email', '').strip().lower()
        password  = request.form.get('password', '')
        full_name = request.form.get('full_name', '').strip()
        phone     = request.form.get('phone', '').strip()

        if not email or not password or not full_name:
            flash('All fields are required.', 'danger')
            return redirect(url_for('register'))

        existing = query_db("SELECT id FROM users WHERE email=?", (email,), one=True)
        if existing:
            flash('Email already registered.', 'danger')
            return redirect(url_for('register'))

        user_id = execute_db(
            "INSERT INTO users (email, password, role, full_name, phone) VALUES (?,?,?,?,?)",
            (email, hash_password(password), 'borrower', full_name, phone)
        )
        # Create borrower record linked to user
        execute_db(
            "INSERT INTO borrowers (user_id, full_name, phone, email) VALUES (?,?,?,?)",
            (user_id, full_name, phone, email)
        )
        flash('Account created! Please log in.', 'success')
        return redirect(url_for('login'))

    return render_template('register.html')

# ─── Routes: Admin Dashboard ──────────────────────────────────────────────────

@app.route('/admin')
@admin_required
def admin_dashboard():
    summary = generate_executive_summary()

    # KPI data
    pending_apps = query_db(
        "SELECT COUNT(*) as c FROM loan_applications WHERE status='pending'", one=True
    )['c']

    recent_repayments = query_db("""
        SELECT r.*, b.full_name, l.principal
        FROM repayments r
        JOIN loans l ON r.loan_id = l.id
        JOIN borrowers b ON l.borrower_id = b.id
        ORDER BY r.paid_at DESC LIMIT 5
    """)

    overdue_loans = query_db("""
        SELECT DISTINCT l.*, b.full_name, b.phone,
               COUNT(rs.id) as missed_count,
               SUM(rs.amount_due - rs.amount_paid) as overdue_amt
        FROM loans l
        JOIN borrowers b ON l.borrower_id = b.id
        JOIN repayment_schedule rs ON rs.loan_id = l.id
        WHERE rs.status IN ('missed','late') AND rs.due_date < date('now')
        GROUP BY l.id
        ORDER BY missed_count DESC LIMIT 5
    """)

    high_risk_borrowers = query_db("""
        SELECT * FROM borrowers WHERE risk_label IN ('High','Critical')
        ORDER BY risk_score DESC LIMIT 5
    """)

    # Chart data — trend for last 8 weeks
    chart_weeks = []
    chart_disbursed = []
    chart_repaid = []
    for i in range(7, -1, -1):
        week_start = (date.today() - timedelta(weeks=i)).isoformat()
        week_end   = (date.today() - timedelta(weeks=i-1)).isoformat()
        disbursed_week = query_db("""
            SELECT COALESCE(SUM(principal),0) as s FROM loans
            WHERE disbursed_at >= ? AND disbursed_at < ?
        """, (week_start, week_end), one=True)['s']
        repaid_week = query_db("""
            SELECT COALESCE(SUM(amount),0) as s FROM repayments
            WHERE paid_at >= ? AND paid_at < ?
        """, (week_start, week_end), one=True)['s']
        chart_weeks.append(week_start)
        chart_disbursed.append(float(disbursed_week))
        chart_repaid.append(float(repaid_week))

    return render_template('admin_dashboard.html',
        summary=summary,
        pending_apps=pending_apps,
        recent_repayments=recent_repayments,
        overdue_loans=overdue_loans,
        high_risk_borrowers=high_risk_borrowers,
        chart_weeks=json.dumps(chart_weeks),
        chart_disbursed=json.dumps(chart_disbursed),
        chart_repaid=json.dumps(chart_repaid)
    )

# ─── Routes: Borrower Management ─────────────────────────────────────────────

@app.route('/admin/borrowers')
@admin_required
def borrowers():
    search = request.args.get('q', '')
    risk   = request.args.get('risk', '')
    if search:
        rows = query_db("""
            SELECT b.*, g.name as group_name, a.full_name as agent_name
            FROM borrowers b
            LEFT JOIN groups g ON b.group_id = g.id
            LEFT JOIN agents a ON b.agent_id = a.id
            WHERE b.full_name LIKE ? OR b.phone LIKE ? OR b.business_name LIKE ?
        """, (f'%{search}%', f'%{search}%', f'%{search}%'))
    elif risk:
        rows = query_db("""
            SELECT b.*, g.name as group_name, a.full_name as agent_name
            FROM borrowers b
            LEFT JOIN groups g ON b.group_id = g.id
            LEFT JOIN agents a ON b.agent_id = a.id
            WHERE b.risk_label = ?
        """, (risk,))
    else:
        rows = query_db("""
            SELECT b.*, g.name as group_name, a.full_name as agent_name
            FROM borrowers b
            LEFT JOIN groups g ON b.group_id = g.id
            LEFT JOIN agents a ON b.agent_id = a.id
            ORDER BY b.created_at DESC
        """)

    groups = query_db("SELECT * FROM groups")
    agents = query_db("SELECT * FROM agents WHERE is_active=1")
    return render_template('borrowers.html', borrowers=rows, groups=groups, agents=agents)

@app.route('/admin/borrowers/add', methods=['POST'])
@admin_required
def add_borrower():
    data = request.form
    b_id = execute_db("""
        INSERT INTO borrowers (full_name, phone, email, address, id_type, id_number,
            business_name, business_type, monthly_income, group_id, agent_id)
        VALUES (?,?,?,?,?,?,?,?,?,?,?)
    """, (
        data.get('full_name'), data.get('phone'), data.get('email'),
        data.get('address'), data.get('id_type'), data.get('id_number'),
        data.get('business_name'), data.get('business_type'),
        float(data.get('monthly_income') or 0),
        data.get('group_id') or None, data.get('agent_id') or None
    ))
    log_action(session['user_id'], 'ADD_BORROWER', f'Borrower ID {b_id}')
    flash(f'Borrower registered successfully (ID: {b_id}).', 'success')
    return redirect(url_for('borrowers'))

@app.route('/admin/borrowers/<int:bid>')
@admin_required
def borrower_profile(bid):
    borrower  = query_db("SELECT * FROM borrowers WHERE id=?", (bid,), one=True)
    if not borrower:
        flash('Borrower not found.', 'danger')
        return redirect(url_for('borrowers'))

    loans      = query_db("SELECT * FROM loans WHERE borrower_id=?", (bid,))
    guarantors = query_db("SELECT * FROM guarantors WHERE borrower_id=?", (bid,))
    documents  = query_db("SELECT * FROM documents WHERE borrower_id=?", (bid,))
    schedule   = query_db("""
        SELECT rs.*, l.principal FROM repayment_schedule rs
        JOIN loans l ON rs.loan_id = l.id
        WHERE l.borrower_id=? ORDER BY rs.due_date
    """, (bid,))

    # Refresh risk score
    risk = calculate_risk_score(bid)
    execute_db("UPDATE borrowers SET risk_score=?, risk_label=? WHERE id=?",
               (risk['score'], risk['label'], bid))

    insight = generate_borrower_insight(bid)
    groups  = query_db("SELECT * FROM groups")
    agents  = query_db("SELECT * FROM agents WHERE is_active=1")

    return render_template('borrower_profile.html',
        borrower=borrower, loans=loans, guarantors=guarantors,
        documents=documents, schedule=schedule, risk=risk,
        insight=insight, groups=groups, agents=agents
    )

# ─── Routes: Loan Applications ────────────────────────────────────────────────

@app.route('/admin/applications')
@admin_required
def applications():
    apps = query_db("""
        SELECT la.*, b.full_name, b.phone, b.risk_label,
               u.full_name as reviewed_by_name
        FROM loan_applications la
        JOIN borrowers b ON la.borrower_id = b.id
        LEFT JOIN users u ON la.reviewed_by = u.id
        ORDER BY la.submitted_at DESC
    """)
    products = query_db("SELECT * FROM loan_products WHERE is_active=1")
    borrowers_list = query_db("SELECT id, full_name FROM borrowers ORDER BY full_name")
    return render_template('loan_application.html', applications=apps,
                           products=products, borrowers=borrowers_list)

@app.route('/admin/applications/approve/<int:app_id>', methods=['POST'])
@admin_required
def approve_application(app_id):
    app_data = query_db("SELECT * FROM loan_applications WHERE id=?", (app_id,), one=True)
    if not app_data or app_data['status'] != 'pending':
        flash('Application not found or already processed.', 'warning')
        return redirect(url_for('applications'))

    product = query_db("SELECT * FROM loan_products WHERE id=?",
                       (app_data['product_id'],), one=True)
    interest_rate   = float(product['interest_rate']) if product else 10.0
    principal       = float(app_data['amount_requested'])
    interest_amount = round(principal * interest_rate / 100, 2)
    total_due       = principal + interest_amount
    duration_weeks  = int(app_data['duration_weeks'] or 12)
    freq            = product['repayment_freq'] if product else 'weekly'
    start_date      = date.today() + timedelta(weeks=1)
    due_date        = start_date + timedelta(weeks=duration_weeks)

    loan_id = execute_db("""
        INSERT INTO loans (application_id, borrower_id, principal, interest_rate,
            interest_amount, total_due, outstanding, duration_weeks, repayment_freq,
            disbursed_at, due_date, created_by)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
    """, (
        app_id, app_data['borrower_id'], principal, interest_rate,
        interest_amount, total_due, total_due, duration_weeks, freq,
        date.today().isoformat(), due_date.isoformat(), session['user_id']
    ))

    generate_repayment_schedule(loan_id, principal, interest_amount,
                                 duration_weeks, freq, start_date)

    execute_db("""
        UPDATE loan_applications SET status='approved', reviewed_by=?, reviewed_at=?
        WHERE id=?
    """, (session['user_id'], datetime.now().isoformat(), app_id))

    log_action(session['user_id'], 'APPROVE_LOAN', f'App {app_id} -> Loan {loan_id}')
    flash(f'Loan approved and disbursed. Loan ID: {loan_id}', 'success')
    return redirect(url_for('applications'))

@app.route('/admin/applications/reject/<int:app_id>', methods=['POST'])
@admin_required
def reject_application(app_id):
    reason = request.form.get('reason', 'Rejected by admin.')
    execute_db("""
        UPDATE loan_applications SET status='rejected', reviewed_by=?,
            reviewed_at=?, rejection_reason=?
        WHERE id=?
    """, (session['user_id'], datetime.now().isoformat(), reason, app_id))
    log_action(session['user_id'], 'REJECT_LOAN', f'App {app_id}: {reason}')
    flash('Application rejected.', 'warning')
    return redirect(url_for('applications'))

# ─── Routes: Repayments ───────────────────────────────────────────────────────

@app.route('/admin/repayments')
@admin_required
def repayments():
    loan_id = request.args.get('loan_id')
    if loan_id:
        schedule = query_db("""
            SELECT rs.*, b.full_name, l.principal
            FROM repayment_schedule rs
            JOIN loans l ON rs.loan_id = l.id
            JOIN borrowers b ON l.borrower_id = b.id
            WHERE rs.loan_id = ?
            ORDER BY rs.due_date
        """, (loan_id,))
    else:
        schedule = query_db("""
            SELECT rs.*, b.full_name, l.principal
            FROM repayment_schedule rs
            JOIN loans l ON rs.loan_id = l.id
            JOIN borrowers b ON l.borrower_id = b.id
            ORDER BY rs.due_date DESC LIMIT 100
        """)

    loans = query_db("""
        SELECT l.id, l.principal, b.full_name
        FROM loans l JOIN borrowers b ON l.borrower_id=b.id
        WHERE l.status='active' ORDER BY b.full_name
    """)
    agents = query_db("SELECT * FROM agents WHERE is_active=1")
    return render_template('repayments.html', schedule=schedule,
                           loans=loans, agents=agents, selected_loan=loan_id)

@app.route('/admin/repayments/record', methods=['POST'])
@admin_required
def record_repayment():
    schedule_id    = int(request.form.get('schedule_id'))
    amount         = float(request.form.get('amount', 0))
    payment_method = request.form.get('payment_method', 'cash')
    agent_id       = request.form.get('agent_id') or None
    notes          = request.form.get('notes', '')

    sch = query_db("SELECT * FROM repayment_schedule WHERE id=?", (schedule_id,), one=True)
    if not sch:
        flash('Schedule entry not found.', 'danger')
        return redirect(url_for('repayments'))

    execute_db("""
        INSERT INTO repayments (loan_id, schedule_id, amount, payment_method,
            collected_by, recorded_by, notes)
        VALUES (?,?,?,?,?,?,?)
    """, (sch['loan_id'], schedule_id, amount, payment_method,
          agent_id, session['user_id'], notes))

    new_paid = float(sch['amount_paid']) + amount
    if new_paid >= float(sch['amount_due']):
        status = 'paid'
        # Check if it was overdue
        if sch['due_date'] < date.today().isoformat():
            status = 'late'
    else:
        status = 'partial'

    execute_db("""
        UPDATE repayment_schedule SET amount_paid=?, status=?, paid_at=?
        WHERE id=?
    """, (new_paid, status, datetime.now().isoformat(), schedule_id))

    # Update loan totals
    loan = query_db("SELECT * FROM loans WHERE id=?", (sch['loan_id'],), one=True)
    new_repaid      = float(loan['amount_repaid']) + amount
    new_outstanding = max(0, float(loan['total_due']) - new_repaid)
    loan_status = 'completed' if new_outstanding <= 0 else loan['status']

    execute_db("""
        UPDATE loans SET amount_repaid=?, outstanding=?, status=?
        WHERE id=?
    """, (new_repaid, new_outstanding, loan_status, sch['loan_id']))

    log_action(session['user_id'], 'RECORD_REPAYMENT',
               f'Loan {sch["loan_id"]} +₦{amount:,.0f}')
    flash(f'Payment of ₦{amount:,.0f} recorded.', 'success')
    return redirect(url_for('repayments', loan_id=sch['loan_id']))

# ─── Routes: Overdue ──────────────────────────────────────────────────────────

@app.route('/admin/overdue')
@admin_required
def overdue():
    overdue_list = query_db("""
        SELECT l.id as loan_id, b.id as borrower_id,
               b.full_name, b.phone, b.risk_label,
               l.principal, l.outstanding,
               COUNT(rs.id) as missed_count,
               SUM(rs.amount_due - rs.amount_paid) as overdue_amt,
               MIN(rs.due_date) as oldest_due
        FROM loans l
        JOIN borrowers b ON l.borrower_id = b.id
        JOIN repayment_schedule rs ON rs.loan_id = l.id
        WHERE rs.status IN ('missed','late') AND rs.due_date < date('now')
          AND l.status = 'active'
        GROUP BY l.id
        ORDER BY missed_count DESC
    """)

    strategies = {}
    for row in overdue_list:
        strategies[row['loan_id']] = generate_collection_strategy(row['loan_id'])

    return render_template('overdue.html', overdue_list=overdue_list, strategies=strategies)

@app.route('/admin/overdue/mark-missed', methods=['POST'])
@admin_required
def mark_missed():
    """Mark all past-due pending schedules as missed."""
    execute_db("""
        UPDATE repayment_schedule SET status='missed'
        WHERE status='pending' AND due_date < date('now')
    """)
    flash('Overdue schedules marked as missed.', 'info')
    return redirect(url_for('overdue'))

# ─── Routes: Guarantors ───────────────────────────────────────────────────────

@app.route('/admin/guarantors')
@admin_required
def guarantors():
    rows = query_db("""
        SELECT g.*, b.full_name as borrower_name
        FROM guarantors g
        LEFT JOIN borrowers b ON g.borrower_id = b.id
        ORDER BY g.created_at DESC
    """)
    borrowers_list = query_db("SELECT id, full_name FROM borrowers ORDER BY full_name")
    return render_template('guarantors.html', guarantors=rows, borrowers=borrowers_list)

@app.route('/admin/guarantors/add', methods=['POST'])
@admin_required
def add_guarantor():
    data = request.form
    execute_db("""
        INSERT INTO guarantors (full_name, phone, email, address, id_type,
            id_number, relationship, borrower_id)
        VALUES (?,?,?,?,?,?,?,?)
    """, (
        data.get('full_name'), data.get('phone'), data.get('email'),
        data.get('address'), data.get('id_type'), data.get('id_number'),
        data.get('relationship'), data.get('borrower_id') or None
    ))
    flash('Guarantor added.', 'success')
    return redirect(url_for('guarantors'))

# ─── Routes: Groups ───────────────────────────────────────────────────────────

@app.route('/admin/groups')
@admin_required
def groups():
    rows = query_db("""
        SELECT g.*, a.full_name as agent_name,
               COUNT(DISTINCT b.id) as member_count
        FROM groups g
        LEFT JOIN agents a ON g.agent_id = a.id
        LEFT JOIN borrowers b ON b.group_id = g.id
        GROUP BY g.id
        ORDER BY g.performance DESC
    """)
    agents = query_db("SELECT * FROM agents WHERE is_active=1")
    return render_template('groups.html', groups=rows, agents=agents)

@app.route('/admin/groups/add', methods=['POST'])
@admin_required
def add_group():
    data = request.form
    execute_db("""
        INSERT INTO groups (name, description, agent_id, meeting_day, location)
        VALUES (?,?,?,?,?)
    """, (
        data.get('name'), data.get('description'),
        data.get('agent_id') or None, data.get('meeting_day'),
        data.get('location')
    ))
    flash('Group created.', 'success')
    return redirect(url_for('groups'))

# ─── Routes: AI Insights ──────────────────────────────────────────────────────

@app.route('/admin/ai-insights')
@admin_required
def ai_insights():
    summary = generate_executive_summary()

    # Borrowers sorted by risk
    risky_borrowers = query_db("""
        SELECT * FROM borrowers WHERE risk_label IN ('High','Critical')
        ORDER BY risk_score DESC
    """)

    # Underperforming groups (performance < 70)
    weak_groups = query_db("""
        SELECT g.*, a.full_name as agent_name,
               COUNT(DISTINCT b.id) as members
        FROM groups g
        LEFT JOIN agents a ON g.agent_id=a.id
        LEFT JOIN borrowers b ON b.group_id=g.id
        WHERE g.performance < 70
        GROUP BY g.id
    """)

    # Recent insights from log
    recent_insights = query_db("""
        SELECT * FROM ai_insights ORDER BY generated_at DESC LIMIT 20
    """)

    borrowers_list = query_db("SELECT id, full_name, risk_label FROM borrowers ORDER BY full_name")

    return render_template('ai_insights.html',
        summary=summary, risky_borrowers=risky_borrowers,
        weak_groups=weak_groups, recent_insights=recent_insights,
        borrowers=borrowers_list
    )

@app.route('/admin/ai-insights/generate/<int:bid>', methods=['POST'])
@admin_required
def generate_insight_for_borrower(bid):
    insight_text = generate_borrower_insight(bid)
    execute_db("""
        INSERT INTO ai_insights (category, subject_id, insight)
        VALUES ('borrower_risk', ?, ?)
    """, (bid, insight_text))
    return jsonify({'insight': insight_text})

@app.route('/admin/ai-insights/refresh-risks', methods=['POST'])
@admin_required
def refresh_all_risks():
    borrowers_all = query_db("SELECT id FROM borrowers")
    for b in borrowers_all:
        risk = calculate_risk_score(b['id'])
        execute_db("UPDATE borrowers SET risk_score=?, risk_label=? WHERE id=?",
                   (risk['score'], risk['label'], b['id']))
    flash(f'Risk scores refreshed for {len(borrowers_all)} borrowers.', 'success')
    return redirect(url_for('ai_insights'))

# ─── Routes: CSV Upload ───────────────────────────────────────────────────────

@app.route('/admin/upload', methods=['GET', 'POST'])
@admin_required
def upload_data():
    preview = None
    columns = []
    upload_type = ''

    if request.method == 'POST':
        upload_type = request.form.get('upload_type', '')
        file = request.files.get('file')

        if not file or not allowed_file(file.filename):
            flash('Please upload a valid CSV file.', 'danger')
            return redirect(url_for('upload_data'))

        content = file.read().decode('utf-8')
        reader  = csv.DictReader(io.StringIO(content))
        rows    = list(reader)
        columns = reader.fieldnames or []
        preview = rows[:5]

        if request.form.get('import_now') == '1':
            imported = 0
            errors   = []

            if upload_type == 'borrowers':
                for row in rows:
                    try:
                        execute_db("""
                            INSERT INTO borrowers (full_name, phone, email, business_name,
                                business_type, monthly_income)
                            VALUES (?,?,?,?,?,?)
                        """, (
                            row.get('full_name','').strip(),
                            row.get('phone','').strip(),
                            row.get('email','').strip(),
                            row.get('business_name','').strip(),
                            row.get('business_type','').strip(),
                            float(row.get('monthly_income',0) or 0)
                        ))
                        imported += 1
                    except Exception as e:
                        errors.append(str(e))

            elif upload_type == 'repayments':
                for row in rows:
                    try:
                        loan_id = int(row.get('loan_id', 0))
                        amount  = float(row.get('amount', 0))
                        execute_db("""
                            INSERT INTO repayments (loan_id, amount, payment_method, paid_at)
                            VALUES (?,?,?,?)
                        """, (loan_id, amount,
                              row.get('payment_method','cash'),
                              row.get('paid_at', date.today().isoformat())))
                        # Update loan
                        loan = query_db("SELECT * FROM loans WHERE id=?", (loan_id,), one=True)
                        if loan:
                            new_repaid = float(loan['amount_repaid']) + amount
                            new_outstanding = max(0, float(loan['total_due']) - new_repaid)
                            execute_db("UPDATE loans SET amount_repaid=?, outstanding=? WHERE id=?",
                                       (new_repaid, new_outstanding, loan_id))
                        imported += 1
                    except Exception as e:
                        errors.append(str(e))

            log_action(session['user_id'], f'CSV_IMPORT_{upload_type.upper()}',
                       f'{imported} records imported')
            flash(f'{imported} records imported. {len(errors)} errors.', 'success')
            return redirect(url_for('upload_data'))

    return render_template('upload.html', preview=preview, columns=columns,
                           upload_type=upload_type)

# ─── Routes: Settings ─────────────────────────────────────────────────────────

@app.route('/admin/settings')
@admin_required
def settings():
    staff_users = query_db("SELECT * FROM users ORDER BY created_at DESC")
    products    = query_db("SELECT * FROM loan_products")
    agents_list = query_db("SELECT * FROM agents")
    logs        = query_db("""
        SELECT al.*, u.full_name FROM admin_logs al
        LEFT JOIN users u ON al.user_id = u.id
        ORDER BY al.logged_at DESC LIMIT 50
    """)
    return render_template('settings.html', users=staff_users,
                           products=products, agents=agents_list, logs=logs)

@app.route('/admin/settings/add-staff', methods=['POST'])
@admin_required
def add_staff():
    if session.get('role') != 'admin':
        flash('Only the main admin can add staff.', 'danger')
        return redirect(url_for('settings'))
    email     = request.form.get('email', '').strip().lower()
    full_name = request.form.get('full_name', '').strip()
    role      = request.form.get('role', 'staff')
    password  = request.form.get('password', 'change123')
    execute_db(
        "INSERT OR IGNORE INTO users (email, password, role, full_name) VALUES (?,?,?,?)",
        (email, hash_password(password), role, full_name)
    )
    flash(f'Staff account created for {full_name}.', 'success')
    return redirect(url_for('settings'))

@app.route('/admin/settings/add-agent', methods=['POST'])
@admin_required
def add_agent():
    data = request.form
    execute_db("""
        INSERT INTO agents (full_name, phone, email, zone, commission_rate)
        VALUES (?,?,?,?,?)
    """, (
        data.get('full_name'), data.get('phone'), data.get('email'),
        data.get('zone'), float(data.get('commission_rate') or 0)
    ))
    flash('Agent/community leader added.', 'success')
    return redirect(url_for('settings'))

# ─── Routes: Borrower Portal ──────────────────────────────────────────────────

@app.route('/portal')
@borrower_required
def borrower_dashboard():
    user_id  = session['user_id']
    borrower = query_db("SELECT * FROM borrowers WHERE user_id=?", (user_id,), one=True)

    if not borrower:
        flash('Your borrower profile is being set up. Please contact support.', 'info')
        return render_template('borrower_dashboard.html', borrower=None,
                               loans=[], schedule=[], notifications=[])

    loans = query_db("""
        SELECT * FROM loans WHERE borrower_id=? ORDER BY created_at DESC
    """, (borrower['id'],))

    active_loan = next((l for l in loans if l['status'] == 'active'), None)
    schedule = []
    if active_loan:
        schedule = query_db("""
            SELECT * FROM repayment_schedule WHERE loan_id=? ORDER BY due_date
        """, (active_loan['id'],))

    notifications = query_db("""
        SELECT * FROM notifications WHERE user_id=? ORDER BY created_at DESC LIMIT 10
    """, (user_id,))

    return render_template('borrower_dashboard.html',
        borrower=borrower, loans=loans, active_loan=active_loan,
        schedule=schedule, notifications=notifications
    )

@app.route('/portal/apply', methods=['GET', 'POST'])
@borrower_required
def apply_loan():
    user_id  = session['user_id']
    borrower = query_db("SELECT * FROM borrowers WHERE user_id=?", (user_id,), one=True)

    if not borrower:
        flash('Please complete your profile first.', 'warning')
        return redirect(url_for('borrower_dashboard'))

    # Block if they have pending or active application
    existing = query_db("""
        SELECT id FROM loan_applications WHERE borrower_id=? AND status IN ('pending','approved')
    """, (borrower['id'],), one=True)

    products = query_db("SELECT * FROM loan_products WHERE is_active=1")

    if request.method == 'POST':
        if existing:
            flash('You already have a pending or active loan application.', 'warning')
            return redirect(url_for('borrower_dashboard'))

        amount   = float(request.form.get('amount', 0))
        purpose  = request.form.get('purpose', '')
        weeks    = int(request.form.get('duration_weeks', 12))
        prod_id  = request.form.get('product_id') or None

        execute_db("""
            INSERT INTO loan_applications (borrower_id, amount_requested, purpose,
                duration_weeks, product_id)
            VALUES (?,?,?,?,?)
        """, (borrower['id'], amount, purpose, weeks, prod_id))

        flash('Loan application submitted successfully! We will review it shortly.', 'success')
        return redirect(url_for('borrower_dashboard'))

    return render_template('apply_loan.html', borrower=borrower,
                           products=products, existing=existing)

@app.route('/portal/documents', methods=['GET', 'POST'])
@borrower_required
def upload_documents():
    user_id  = session['user_id']
    borrower = query_db("SELECT * FROM borrowers WHERE user_id=?", (user_id,), one=True)
    docs     = query_db("SELECT * FROM documents WHERE borrower_id=?", (borrower['id'],))

    if request.method == 'POST':
        doc_type = request.form.get('doc_type', 'other')
        file     = request.files.get('document')

        if file and allowed_file(file.filename):
            filename = secure_filename(f"{borrower['id']}_{doc_type}_{file.filename}")
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(filepath)
            execute_db("""
                INSERT INTO documents (borrower_id, doc_type, filename, filepath)
                VALUES (?,?,?,?)
            """, (borrower['id'], doc_type, filename, filepath))
            flash('Document uploaded successfully.', 'success')
        else:
            flash('Invalid file. Please upload JPG, PNG, or PDF.', 'danger')

        return redirect(url_for('upload_documents'))

    return render_template('documents.html', borrower=borrower, docs=docs)

@app.route('/portal/support', methods=['GET', 'POST'])
@borrower_required
def support():
    if request.method == 'POST':
        message = request.form.get('message', '')
        execute_db("""
            INSERT INTO notifications (user_id, message, type)
            VALUES (?,?,?)
        """, (session['user_id'], f"[SUPPORT REQUEST] {message}", 'info'))
        flash('Your message has been sent to our support team.', 'success')
        return redirect(url_for('borrower_dashboard'))
    return render_template('support.html')

# ─── API Endpoints for Charts ─────────────────────────────────────────────────

@app.route('/api/admin/kpis')
@admin_required
def api_kpis():
    summary = generate_executive_summary()
    return jsonify(summary)

@app.route('/api/admin/group-performance')
@admin_required
def api_group_performance():
    groups = query_db("""
        SELECT g.name, g.performance,
               COUNT(DISTINCT b.id) as members,
               COALESCE(SUM(l.amount_repaid),0) as total_repaid,
               COALESCE(SUM(l.total_due),0) as total_due
        FROM groups g
        LEFT JOIN borrowers b ON b.group_id=g.id
        LEFT JOIN loans l ON l.borrower_id=b.id
        GROUP BY g.id
    """)
    return jsonify([dict(g) for g in groups])

# ─── Entry Point ──────────────────────────────────────────────────────────────

# Initialise DB on Vercel cold start (filesystem is fresh each time)
if _on_vercel:
    init_db()

if __name__ == '__main__':
    print("=" * 60)
    print("  Auriora Osusu Intelligence Agent")
    print("  Initialising database...")
    init_db()
    print("  Database ready.")
    print("")
    print("  Admin login:    admin@auriora.com / admin123")
    print("  Borrower login: register at /register")
    print("")
    print("  Starting server at http://127.0.0.1:5000")
    print("=" * 60)
    app.run(debug=True, host='127.0.0.1', port=5000)
