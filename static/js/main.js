// ── TOAST ──────────────────────────────────────────────────────────────────

function toast(msg, type = 'info') {
  const icons = { success: '✓', error: '✗', info: 'ℹ' };
  const c = document.getElementById('toast-container');
  const el = document.createElement('div');
  el.className = `toast ${type}`;
  el.innerHTML = `<span>${icons[type] || 'ℹ'}</span><span>${msg}</span>`;
  c.appendChild(el);
  setTimeout(() => { el.style.opacity = '0'; el.style.transform = 'translateX(60px)'; el.style.transition = '0.3s'; setTimeout(() => el.remove(), 300); }, 3500);
}

// ── MODAL ──────────────────────────────────────────────────────────────────

function openModal(id) {
  const m = document.getElementById(id);
  if (m) { m.classList.add('open'); document.body.style.overflow = 'hidden'; }
}

function closeModal(id) {
  const m = document.getElementById(id);
  if (m) { m.classList.remove('open'); document.body.style.overflow = ''; }
}

document.addEventListener('click', e => {
  if (e.target.classList.contains('modal-overlay')) closeModal(e.target.id);
});

document.addEventListener('keydown', e => {
  if (e.key === 'Escape') document.querySelectorAll('.modal-overlay.open').forEach(m => m.classList.remove('open'));
});

// ── API HELPER ─────────────────────────────────────────────────────────────

async function api(url, method = 'GET', data = null) {
  const opts = { method, headers: { 'Content-Type': 'application/json' } };
  if (data) opts.body = JSON.stringify(data);
  try {
    const res = await fetch(url, opts);
    return await res.json();
  } catch (e) {
    toast('Network error', 'error');
    return null;
  }
}

// ── SEARCH / FILTER TABLES ─────────────────────────────────────────────────

function filterTable(inputId, tableId) {
  const val = document.getElementById(inputId).value.toLowerCase();
  document.querySelectorAll(`#${tableId} tbody tr`).forEach(row => {
    row.style.display = row.textContent.toLowerCase().includes(val) ? '' : 'none';
  });
}

// ── DATE ───────────────────────────────────────────────────────────────────

document.addEventListener('DOMContentLoaded', () => {
  const el = document.getElementById('current-date');
  if (el) {
    const d = new Date();
    el.textContent = d.toLocaleDateString('en-IN', { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric' });
  }
});

// ── CONFIRM DELETE ─────────────────────────────────────────────────────────

function confirmDelete(msg, fn) {
  if (confirm(msg)) fn();
}

// ── NUMBER FORMAT ──────────────────────────────────────────────────────────

function fmt(n) { return '₹' + parseFloat(n).toFixed(2).replace(/\B(?=(\d{3})+(?!\d))/g, ','); }
