/* ─────────────────────────────────────────────────────────────────────────
   borrower_portal.js — Borrower-facing UI helpers
   Note: No sensitive data is ever fetched or displayed on this side.
   ───────────────────────────────────────────────────────────────────────── */

document.addEventListener('DOMContentLoaded', () => {

  // Highlight overdue schedule rows
  document.querySelectorAll('.b-table tbody tr').forEach(row => {
    const statusCell = row.querySelector('.status-badge');
    if (!statusCell) return;
    const status = statusCell.textContent.trim().toLowerCase();
    if (status === 'missed' || status === 'late') {
      row.style.background = 'rgba(239,68,68,0.04)';
    } else if (status === 'paid') {
      row.style.background = 'rgba(34,197,94,0.04)';
    }
  });

  // Animate progress bar on load
  document.querySelectorAll('.progress-fill').forEach(bar => {
    const width = bar.style.width;
    bar.style.width = '0';
    setTimeout(() => { bar.style.width = width; }, 200);
  });

  // Mobile nav toggle
  const header  = document.querySelector('.borrower-header');
  const menuBtn = document.querySelector('.mobile-menu-btn');
  if (menuBtn && header) {
    menuBtn.addEventListener('click', () => {
      header.classList.toggle('nav-open');
    });
  }

  // Auto-dismiss alerts
  document.querySelectorAll('.alert').forEach(el => {
    setTimeout(() => {
      el.style.transition = 'opacity 0.4s';
      el.style.opacity    = '0';
      setTimeout(() => el.remove(), 400);
    }, 6000);
  });

});
