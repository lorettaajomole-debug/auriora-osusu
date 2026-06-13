"""
seed_data.py
─────────────
Run once after app.py creates the database to populate it with
realistic sample data for testing and demonstration.

Usage: python seed_data.py
"""

import sqlite3
import hashlib
from datetime import date, timedelta, datetime

DB = 'auriora_osusu.db'

def h(pw):
    return hashlib.sha256(pw.encode()).hexdigest()

conn = sqlite3.connect(DB)
conn.row_factory = sqlite3.Row
conn.execute("PRAGMA foreign_keys = ON")
c = conn.cursor()

print("Seeding sample data…")

# ── Agents ──────────────────────────────────────────────────────────────
agents = [
    ('Emeka Okafor',  '08011000001', 'Oshodi Market',   3.0, 92.0),
    ('Tunde Lawal',   '08011000002', 'Mushin Area',     2.5, 78.0),
    ('Amina Bello',   '08011000003', 'Kano Road Zone',  3.0, 85.0),
]
for a in agents:
    c.execute("""
        INSERT OR IGNORE INTO agents (full_name,phone,zone,commission_rate,collection_rate)
        VALUES (?,?,?,?,?)
    """, a)

# ── Groups ───────────────────────────────────────────────────────────────
groups = [
    ('Oshodi Market Women Circle',   'Weekly market group – Zone A', 1, 'Monday',   'Oshodi Market', 88.0),
    ('Mushin Traders Cooperative',   'Mixed traders group',          2, 'Wednesday', 'Mushin',        62.0),
    ('Agege Women Empowerment Club', 'Women-only group',             3, 'Friday',    'Agege',         94.0),
]
for g in groups:
    c.execute("""
        INSERT OR IGNORE INTO groups (name,description,agent_id,meeting_day,location,performance)
        VALUES (?,?,?,?,?,?)
    """, g)

# ── Borrower users ───────────────────────────────────────────────────────
borrowers = [
    ('adaeze@osusu.com', 'Adaeze Okonkwo',  '08012345678', 'Adaeze Fresh Foods',       'Food Trader',          45000, 1, 1),
    ('bola@osusu.com',   'Bola Adesanya',   '08023456789', 'Bola Fashion House',        'Clothing & Textiles',  60000, 1, 1),
    ('chioma@osusu.com', 'Chioma Eze',       '08034567890', 'Chioma Provisions',         'Provisions Store',     38000, 2, 2),
    ('fatima@osusu.com', 'Fatima Abdullahi','08045678901', 'Al-Fatima Fabrics',          'Fabric & Materials',   52000, 2, 2),
    ('grace@osusu.com',  'Grace Nwosu',     '08056789012', 'Grace Beauty Supplies',     'Cosmetics & Beauty',   41000, 3, 3),
    ('ifeoma@osusu.com', 'Ifeoma Chukwu',   '08078901234', 'Ifeoma Electronics',        'Electronics',          75000, 3, 3),
    ('josephine@osusu.com','Josephine Obi', '08089012345', 'JoJo Caterers',             'Catering',             55000, 1, 1),
    ('kemi@osusu.com',   'Kemi Adeyemi',    '08090123456', 'Kemi Boutique',             'Retail Fashion',       48000, 2, 2),
    ('mercy@osusu.com',  'Mercy Ikenna',    '08011234567', 'Mercy Phone Accessories',   'Mobile Accessories',   43000, None, None),
    ('rita@osusu.com',   'Rita Nwankwo',    '08055678901', 'Rita Pepper Soup',          'Restaurant & Food',    58000, 3, 3),
]

borrower_ids = []
for email, name, phone, biz, biz_type, income, grp_id, agt_id in borrowers:
    c.execute("""
        INSERT OR IGNORE INTO users (email, password, role, full_name, phone)
        VALUES (?,?,?,?,?)
    """, (email, h('password1'), 'borrower', name, phone))
    conn.commit()
    user_id = c.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()['id']

    c.execute("""
        INSERT OR IGNORE INTO borrowers
        (user_id,full_name,phone,email,business_name,business_type,monthly_income,group_id,agent_id)
        VALUES (?,?,?,?,?,?,?,?,?)
    """, (user_id, name, phone, email, biz, biz_type, income, grp_id, agt_id))
    conn.commit()
    b = c.execute("SELECT id FROM borrowers WHERE email=?", (email,)).fetchone()
    borrower_ids.append(b['id'])

print(f"  Created {len(borrower_ids)} borrowers.")

# ── Guarantors ────────────────────────────────────────────────────────────
c.execute("""
    INSERT OR IGNORE INTO guarantors
    (full_name,phone,id_type,id_number,relationship,borrower_id,is_verified)
    VALUES (?,?,?,?,?,?,?)
""", ('Chuka Okonkwo', '08099000001', 'NIN', 'NIN12345001', 'Spouse', borrower_ids[0], 1))

c.execute("""
    INSERT OR IGNORE INTO guarantors
    (full_name,phone,id_type,id_number,relationship,borrower_id,is_verified)
    VALUES (?,?,?,?,?,?,?)
""", ('Sandra Adesanya', '08099000002', 'Voters Card', 'VC001234', 'Sister', borrower_ids[1], 1))

c.execute("""
    INSERT OR IGNORE INTO guarantors
    (full_name,phone,id_type,id_number,relationship,borrower_id,is_verified)
    VALUES (?,?,?,?,?,?,?)
""", ('Emeka Unknown', '00000000000', '', '', 'Claimed Friend', borrower_ids[2], 0))

conn.commit()

# ── Loans & Repayment Schedules ──────────────────────────────────────────
def make_loan(b_id, principal, rate, weeks, freq, start_days_ago, status='active'):
    interest = round(principal * rate / 100, 2)
    total    = principal + interest
    start    = date.today() - timedelta(days=start_days_ago)
    due      = start + timedelta(weeks=weeks)

    c.execute("""
        INSERT INTO loans (borrower_id,principal,interest_rate,interest_amount,
            total_due,outstanding,duration_weeks,repayment_freq,
            disbursed_at,due_date,status,created_by)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,1)
    """, (b_id, principal, rate, interest, total, total, weeks, freq,
          start.isoformat(), due.isoformat(), status))
    conn.commit()
    loan_id = c.execute("SELECT last_insert_rowid()").fetchone()[0]

    # Generate schedule
    if freq == 'weekly':
        periods, delta = weeks, timedelta(weeks=1)
    elif freq == 'biweekly':
        periods, delta = weeks // 2, timedelta(weeks=2)
    else:
        periods, delta = weeks // 4, timedelta(weeks=4)

    amt_per = round(total / periods, 2)
    cur     = start + delta
    for _ in range(periods):
        c.execute("""
            INSERT INTO repayment_schedule (loan_id, due_date, amount_due)
            VALUES (?,?,?)
        """, (loan_id, cur.isoformat(), amt_per))
        cur += delta
    conn.commit()
    return loan_id

# Active loans
l1 = make_loan(borrower_ids[0], 20000, 10, 12, 'weekly', 60)   # Adaeze – 60 days ago
l2 = make_loan(borrower_ids[1], 35000, 10, 12, 'weekly', 55)   # Bola
l3 = make_loan(borrower_ids[2], 15000, 10, 8,  'weekly', 20)   # Chioma – recent
l4 = make_loan(borrower_ids[3], 25000, 10, 12, 'weekly', 50)   # Fatima
l5 = make_loan(borrower_ids[4], 18000, 10, 12, 'weekly', 48)   # Grace
l6 = make_loan(borrower_ids[5], 50000, 10, 16, 'weekly', 70)   # Ifeoma
l7 = make_loan(borrower_ids[6], 30000, 10, 12, 'weekly', 30)   # Josephine
l8 = make_loan(borrower_ids[7], 22000, 10, 12, 'weekly', 25)   # Kemi
l9 = make_loan(borrower_ids[8], 14000, 10, 8,  'weekly', 10)   # Mercy
l10= make_loan(borrower_ids[9], 28000, 10, 12, 'weekly', 40)   # Rita

print("  Created 10 loans with schedules.")

# ── Mark some payments as paid ────────────────────────────────────────────
def pay_schedules(loan_id, num_paid, agent_id=1):
    schedules = c.execute("""
        SELECT * FROM repayment_schedule WHERE loan_id=? ORDER BY due_date
    """, (loan_id,)).fetchall()

    total_paid = 0
    for i, s in enumerate(schedules[:num_paid]):
        amt = float(s['amount_due'])
        paid_at = s['due_date']  # On time
        c.execute("""
            UPDATE repayment_schedule SET status='paid', amount_paid=?, paid_at=?
            WHERE id=?
        """, (amt, paid_at, s['id']))
        c.execute("""
            INSERT INTO repayments (loan_id, schedule_id, amount, payment_method,
                collected_by, recorded_by, paid_at)
            VALUES (?,?,?,'cash',?,1,?)
        """, (loan_id, s['id'], amt, agent_id, paid_at))
        total_paid += amt

    # Update loan totals
    loan = c.execute("SELECT * FROM loans WHERE id=?", (loan_id,)).fetchone()
    new_repaid = float(loan['amount_repaid']) + total_paid
    new_out    = max(0, float(loan['total_due']) - new_repaid)
    new_status = 'completed' if new_out <= 0 else 'active'
    c.execute("UPDATE loans SET amount_repaid=?, outstanding=?, status=? WHERE id=?",
              (new_repaid, new_out, new_status, loan_id))
    conn.commit()

pay_schedules(l1, 6)   # Adaeze – 6/12 paid (on track)
pay_schedules(l2, 7)   # Bola   – 7/12 paid
pay_schedules(l3, 2)   # Chioma – 2/8 paid
pay_schedules(l4, 5)   # Fatima – 5/12
pay_schedules(l5, 4)   # Grace  – 4/12
pay_schedules(l6, 8)   # Ifeoma – 8/16
pay_schedules(l7, 2)   # Josephine – 2/12
pay_schedules(l8, 1)   # Kemi – 1/12
pay_schedules(l9, 0)   # Mercy – none yet
pay_schedules(l10, 3)  # Rita – 3/12

# ── Mark some past-due schedules as missed ───────────────────────────────
def mark_missed(loan_id, num_missed):
    schedules = c.execute("""
        SELECT * FROM repayment_schedule
        WHERE loan_id=? AND status='pending'
        ORDER BY due_date LIMIT ?
    """, (loan_id, num_missed)).fetchall()
    for s in schedules:
        if s['due_date'] < date.today().isoformat():
            c.execute("UPDATE repayment_schedule SET status='missed' WHERE id=?", (s['id'],))
    conn.commit()

mark_missed(l1, 2)  # Adaeze – 2 missed (risk flags)
mark_missed(l4, 1)  # Fatima – 1 missed
mark_missed(l9, 1)  # Mercy  – 1 missed

print("  Marked overdue schedules.")

# ── Refresh risk scores ───────────────────────────────────────────────────
def refresh_risk(b_id):
    loans = c.execute("SELECT * FROM loans WHERE borrower_id=?", (b_id,)).fetchall()
    score = 0
    for loan in loans:
        scheds = c.execute(
            "SELECT * FROM repayment_schedule WHERE loan_id=?", (loan['id'],)
        ).fetchall()
        total  = len(scheds)
        if not total: continue
        missed = sum(1 for s in scheds if s['status'] == 'missed')
        late   = sum(1 for s in scheds if s['status'] == 'late')
        score += int(missed / total * 40) + int(late / total * 20)
        if loan['status'] == 'defaulted':
            score += 30
    score = min(score, 100)
    if score >= 70:   label = 'Critical'
    elif score >= 50: label = 'High'
    elif score >= 25: label = 'Medium'
    else:             label = 'Low'
    c.execute("UPDATE borrowers SET risk_score=?, risk_label=? WHERE id=?",
              (score, label, b_id))

for b_id in borrower_ids:
    refresh_risk(b_id)
conn.commit()

# ── Notifications ─────────────────────────────────────────────────────────
c.execute("""
    INSERT INTO notifications (user_id, borrower_id, message, type)
    SELECT u.id, b.id,
        'Reminder: Your loan repayment of ₦1,833 is due on Monday. Please ensure funds are ready.',
        'reminder'
    FROM borrowers b
    JOIN users u ON b.user_id = u.id
    WHERE b.email = 'adaeze@osusu.com'
""")

c.execute("""
    INSERT INTO notifications (user_id, borrower_id, message, type)
    SELECT u.id, b.id,
        'NOTICE: You have 2 overdue payments totalling ₦3,666. Please contact your agent immediately.',
        'overdue'
    FROM borrowers b
    JOIN users u ON b.user_id = u.id
    WHERE b.email = 'adaeze@osusu.com'
""")

conn.commit()
conn.close()
print("\nSeed complete!")
print("Login credentials:")
print("  Admin:    admin@auriora.com / admin123")
print("  Borrower: adaeze@osusu.com  / password1")
print("  (All sample borrower passwords: password1)")
