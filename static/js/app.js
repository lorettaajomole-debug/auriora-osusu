/* ─────────────────────────────────────────────────────────────────────────
   app.js — Shared utilities used across admin and borrower portals
   ───────────────────────────────────────────────────────────────────────── */

// Toggle a modal open/closed by its ID
function toggleModal(modalId) {
  const modal = document.getElementById(modalId);
  if (!modal) return;
  modal.classList.toggle('open');
  // Close when clicking outside the modal box
  modal.addEventListener('click', function closeOnOutside(e) {
    if (e.target === modal) {
      modal.classList.remove('open');
      modal.removeEventListener('click', closeOnOutside);
    }
  });
}

// Toggle the sidebar on mobile
function toggleSidebar() {
  const sidebar = document.getElementById('sidebar');
  sidebar.classList.toggle('open');
}

// Close alerts after 5 seconds
document.addEventListener('DOMContentLoaded', () => {
  document.querySelectorAll('.alert').forEach(el => {
    setTimeout(() => {
      el.style.transition = 'opacity 0.4s';
      el.style.opacity = '0';
      setTimeout(() => el.remove(), 400);
    }, 5000);
  });

  // Live clock in the admin topbar
  const clockEl = document.getElementById('clock');
  if (clockEl) {
    function updateClock() {
      const now = new Date();
      clockEl.textContent = now.toLocaleTimeString('en-NG', {
        hour: '2-digit', minute: '2-digit', second: '2-digit'
      });
    }
    updateClock();
    setInterval(updateClock, 1000);
  }

  // Highlight current nav link (fallback for Jinja active class)
  const path = window.location.pathname;
  document.querySelectorAll('.nav-item').forEach(link => {
    if (link.getAttribute('href') === path) {
      link.classList.add('active');
    }
  });
});

// Format number with commas (Nigerian style)
function formatNaira(amount) {
  return '₦' + Number(amount).toLocaleString('en-NG', {
    minimumFractionDigits: 0,
    maximumFractionDigits: 0
  });
}

// Simple confirmation wrapper used in templates
function confirmAction(message) {
  return window.confirm(message || 'Are you sure?');
}
