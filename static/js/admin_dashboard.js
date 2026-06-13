/* ─────────────────────────────────────────────────────────────────────────
   admin_dashboard.js — Admin-only chart helpers and live KPI refresh
   ───────────────────────────────────────────────────────────────────────── */

// Refresh KPI cards via API (called on demand — no auto-poll)
async function refreshKPIs() {
  try {
    const res  = await fetch('/api/admin/kpis');
    const data = await res.json();

    updateEl('kpi-active-loans',  data.total_loans);
    updateEl('kpi-disbursed',     '₦' + commas(data.total_disbursed));
    updateEl('kpi-repaid',        '₦' + commas(data.total_repaid));
    updateEl('kpi-outstanding',   '₦' + commas(data.total_outstanding));
    updateEl('kpi-overdue',       data.overdue_count);
    updateEl('kpi-rate',          data.repayment_rate + '%');
    updateEl('kpi-health',        data.portfolio_health);
  } catch (e) {
    console.warn('KPI refresh failed:', e);
  }
}

function updateEl(id, value) {
  const el = document.getElementById(id);
  if (el) el.textContent = value;
}

function commas(n) {
  return Number(n).toLocaleString('en-NG', { minimumFractionDigits: 0 });
}

// Draw a group performance bar chart if canvas exists
async function drawGroupChart() {
  const canvas = document.getElementById('groupChart');
  if (!canvas || typeof Chart === 'undefined') return;

  const res    = await fetch('/api/admin/group-performance');
  const groups = await res.json();

  new Chart(canvas.getContext('2d'), {
    type: 'bar',
    data: {
      labels: groups.map(g => g.name),
      datasets: [{
        label: 'Performance %',
        data:  groups.map(g => g.performance),
        backgroundColor: groups.map(g =>
          g.performance >= 80 ? '#22c55e' :
          g.performance >= 50 ? '#fbbf24' : '#ef4444'
        ),
        borderRadius: 6
      }]
    },
    options: {
      responsive: true,
      plugins: {
        legend: { display: false }
      },
      scales: {
        x: { ticks: { color: '#999' }, grid: { color: '#333' } },
        y: {
          min: 0, max: 100,
          ticks: { color: '#999', callback: v => v + '%' },
          grid: { color: '#333' }
        }
      }
    }
  });
}

// Initialise on DOM ready
document.addEventListener('DOMContentLoaded', () => {
  drawGroupChart();
});
