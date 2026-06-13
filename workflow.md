# Auriora Osusu — System Workflow Guide

This document explains how the business processes are handled inside the system, step by step.

---

## How a Loan Cycle Works

### Step 1 — Borrower Registers
- Borrower visits the app and creates an account at `/register`
- A borrower record is automatically linked to their user account
- Admin can also register borrowers manually from the **Borrowers** page

### Step 2 — Guarantors Are Added
- Admin or loan officer registers guarantors from the **Guarantors** page
- Guarantors are linked to specific borrowers
- Unverified guarantors are flagged with a red badge

### Step 3 — Borrower Submits a Loan Application
- Borrower logs in to their portal and fills the loan application form
- They select loan product, amount, and duration
- Application status is set to **Pending**

### Step 4 — Admin Reviews the Application
- Admin sees pending applications on the **Loan Applications** page
- The borrower's risk label is shown alongside the application
- Admin can **Approve** or **Reject** with a reason

### Step 5 — Loan is Disbursed
- When admin approves, the system:
  1. Creates a Loan record with principal, interest, and total due
  2. Automatically generates a full repayment schedule
  3. Sets the loan status to **Active**
  4. Calculates the due date based on duration

### Step 6 — Repayments Are Tracked
- Each week (or set interval), the agent collects payments
- Admin/staff records payments on the **Repayments** page
- Each payment is matched to a schedule entry
- The system auto-updates: amount repaid, outstanding balance, and schedule status

### Step 7 — Overdue Detection
- Admin can click "Mark Past-Due as Missed" on the Overdue page
- The system scans all pending schedules where due_date < today
- Those are marked as **Missed**
- The AI generates a collection strategy for each overdue loan

### Step 8 — Risk Score Updates
- Admin clicks "Refresh All Risk Scores" on the AI Insights page
- The system re-calculates each borrower's risk score based on:
  - % of payments missed
  - % of payments late
  - Number of defaulted loans
- Risk label is updated: Low / Medium / High / Critical

### Step 9 — Loan Completes
- When all schedule entries are marked Paid, the loan status changes to **Completed**
- The borrower becomes eligible for their next loan cycle

---

## How the AI Engine Works

### Risk Scoring
```
Score = 0
For each loan the borrower has:
  missed_rate = missed_payments / total_payments
  if missed_rate >= 50%: score += 40  (very high risk)
  elif missed_rate >= 30%: score += 25
  elif missed_rate > 0: score += 10

  late_rate = late_payments / total_payments
  if late_rate >= 40%: score += 20
  elif late_rate > 20%: score += 10

  if loan is defaulted: score += 30

Final score = min(score, 100)
```

### Risk Labels
| Score    | Label    | Action |
|----------|----------|--------|
| 0–24     | Low      | Eligible for loan limit increase |
| 25–49    | Medium   | Maintain limit, monitor closely |
| 50–69    | High     | Lower limit, require extra guarantor |
| 70–100   | Critical | Pause all new lending immediately |

### Collection Strategy
| Missed Payments | Strategy |
|---|---|
| 1 | SMS/WhatsApp soft reminder |
| 2–3 | Phone call + repayment arrangement |
| 4–6 | Field visit + group leader involvement |
| 7+ | Guarantor invocation + legal notice |

### Portfolio Health Grade
| Repayment Rate | Grade |
|---|---|
| 95%+ | Excellent |
| 90–94% | Good |
| 80–89% | Fair |
| 70–79% | Poor |
| Below 70% | Critical |

---

## How CSV Upload Works

1. Admin goes to **Upload Data**
2. Selects the data type (Borrowers or Repayments)
3. Uploads a CSV file
4. System previews first 5 rows
5. Admin confirms import
6. System validates and inserts records into SQLite
7. Errors are counted and reported

### Required CSV Columns

**Borrowers:**
```
full_name, phone, email, business_name, business_type, monthly_income
```

**Repayments:**
```
loan_id, amount, payment_method, paid_at
```

---

## Role Access Summary

| Feature | Admin | Staff | Borrower |
|---|---|---|---|
| View KPIs and analytics | ✅ | ✅ | ❌ |
| Approve/reject loans | ✅ | ✅ | ❌ |
| Register borrowers | ✅ | ✅ | ❌ |
| View all borrowers | ✅ | ✅ | ❌ |
| View AI insights | ✅ | ✅ | ❌ |
| Add staff accounts | ✅ | ❌ | ❌ |
| View own loan only | ❌ | ❌ | ✅ |
| Submit application | ❌ | ❌ | ✅ |
| Upload documents | ❌ | ❌ | ✅ |
| Contact support | ❌ | ❌ | ✅ |

---

## Database Tables Reference

| Table | Purpose |
|---|---|
| users | All user accounts (admin, staff, borrower) |
| borrowers | Borrower profiles linked to users |
| guarantors | Guarantor records per borrower |
| groups | Lending groups with performance scores |
| agents | Community leaders/field agents |
| loan_products | Loan templates (amount, rate, duration) |
| loan_applications | All loan requests submitted |
| loans | Approved and disbursed loans |
| repayment_schedule | Auto-generated payment schedule per loan |
| repayments | Actual payments recorded |
| documents | Uploaded files per borrower |
| notifications | Messages sent to borrowers |
| ai_insights | Saved AI-generated notes |
| admin_logs | Admin activity audit trail |
