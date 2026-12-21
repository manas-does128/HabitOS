/* ===== HabitOS Dashboard JS ===== */

// Animate stat values on load
document.addEventListener('DOMContentLoaded', () => {
  if (!matchMedia('(prefers-reduced-motion: reduce)').matches) animateStatValues();
  if (matchMedia('(hover:hover) and (prefers-reduced-motion:no-preference)').matches) addCardHoverEffects();
});

function animateStatValues() {
  document.querySelectorAll('.stat-value').forEach(el => {
    const raw = el.textContent.trim();
    // Only animate pure numbers
    if (/^\d+$/.test(raw)) {
      const target = parseInt(raw);
      let current = 0;
      const step = Math.max(1, Math.floor(target / 40));
      const timer = setInterval(() => {
        current = Math.min(current + step, target);
        el.textContent = current;
        if (current >= target) clearInterval(timer);
      }, 20);
    }
  });
}

function addCardHoverEffects() {
  document.querySelectorAll('.stat-card:not([data-tilt])').forEach(card => {
    card.dataset.tilt = 'true';
    card.addEventListener('mousemove', e => {
      const rect = card.getBoundingClientRect();
      const x = ((e.clientX - rect.left) / rect.width - 0.5) * 8;
      const y = ((e.clientY - rect.top) / rect.height - 0.5) * 8;
      card.style.transform = `perspective(600px) rotateX(${-y}deg) rotateY(${x}deg) translateY(-2px)`;
    });
    card.addEventListener('mouseleave', () => {
      card.style.transform = '';
    });
  });
}

// Global modal helpers (shared across pages)
function showModal(id) {
  const el = document.getElementById(id);
  if (el) el.classList.add('active');
}

function closeModal(id) {
  const el = document.getElementById(id);
  if (!el) return;
  el.classList.remove('active');
  if (id === 'addTaskModal') {
    el.querySelectorAll('input,textarea').forEach(input => { input.value = ''; });
    el.querySelector('#taskPriority').value = 'medium';
  }
}

// Close modals on overlay click
document.addEventListener('DOMContentLoaded', () => {
  document.querySelectorAll('.modal-overlay').forEach(m => {
    m.addEventListener('click', e => {
      if (e.target === m) closeModal(m.id);
    });
  });
});

// Keyboard shortcut: Escape closes modals
document.addEventListener('keydown', e => {
  if (e.key === 'Escape') {
    document.querySelectorAll('.modal-overlay.active').forEach(m => closeModal(m.id));
  }
});

/* Refresh saved data without reloading the page or clearing open forms. */
window.HabitOS = (() => {
    let revision = 0;
    let pendingHabits = 0;
    async function refresh() {
        const request = ++revision;
        const response = await fetch(location.href, {cache: 'no-store'});
        if (!response.ok || response.redirected) throw new Error('Saved, but the view could not refresh. Reload to see the latest data.');
        const page = new DOMParser().parseFromString(await response.text(), 'text/html');
        if (request !== revision || pendingHabits) return;
        ['.stats-grid', '.habits-grid', '#kanbanBoard', '.content-row', '#taskProgressCard'].forEach(selector => {
            const current = document.querySelector(selector);
            const next = page.querySelector(selector);
            if (current && next) {
                if (selector === '#kanbanBoard') {
                    current.querySelectorAll('.task-resources[data-dirty]').forEach(form => {
                        const cardId = form.closest('.kanban-card').id;
                        const replacement = next.querySelector('#' + CSS.escape(cardId) + ' .resource-edit');
                        if (replacement) replacement.replaceWith(form.closest('.resource-edit'));
                    });
                }
                current.replaceWith(next);
            }
        });
        if (matchMedia('(hover:hover) and (prefers-reduced-motion:no-preference)').matches) addCardHoverEffects();
        const chartData = page.getElementById('dashboardChartData');
        const chart = window.Chart && Chart.getChart('habitChart');
        if (chartData && chart) {
            const data = JSON.parse(chartData.textContent);
            chart.data.labels = data.labels;
            chart.data.datasets[0].data = data.data;
            chart.update('none');
        }
    }
    function notify(message) {
        let status = document.getElementById('saveStatus');
        if (!status) {
            status = document.createElement('div');
            status.id = 'saveStatus';
            status.setAttribute('role', 'status');
            status.style.cssText = 'position:fixed;bottom:24px;left:50%;transform:translateX(-50%);z-index:10000;padding:12px 20px;border-radius:14px;background:var(--bg-card,#222);color:var(--text-primary,#fff);border:1px solid var(--border-color,#888);box-shadow:0 8px 28px #0002;max-width:90vw;pointer-events:none';
            document.body.appendChild(status);
        }
        status.textContent = message;
        status.hidden = false;
        clearTimeout(status.timer);
        status.timer = setTimeout(() => { status.hidden = true; }, 3500);
    }
    async function saved() {
        notify('Saved ✓');
        try { localStorage.setItem('habitos-data-change', String(Date.now())); } catch (_) {}
        try { await refresh(); } catch (error) { notify(error.message); }
    }
    async function toggleHabit(id, checkbox) {
        if (checkbox.disabled) return;
        const previous = !checkbox.checked;
        checkbox.disabled = true;
        pendingHabits++;
        revision++;
        notify('Saving…');
        try {
            const response = await fetch('/habits/complete/' + id, {method: 'POST'});
            if (!response.ok || response.redirected) throw new Error('Could not save. Please try again.');
            const data = await response.json();
            if (!['completed', 'uncompleted'].includes(data.status)) throw new Error(data.error || 'Could not save.');
            checkbox.checked = data.status === 'completed';
            const card = checkbox.closest('.habit-card, .habit-item');
            if (card) {
                card.classList.toggle(card.classList.contains('habit-card') ? 'habit-done' : 'completed', checkbox.checked);
                const label = card.querySelector('.cb-text');
                if (label) label.textContent = checkbox.checked ? 'Done!' : 'Mark Done';
                if (!matchMedia('(prefers-reduced-motion: reduce)').matches) {
                    card.animate([{transform:'scale(1)'},{transform:'scale(1.015)'},{transform:'scale(1)'}], {duration:260});
                }
            }
            pendingHabits--;
            await saved();
        } catch (error) {
            pendingHabits--;
            checkbox.checked = previous;
            notify(error.message || 'Could not save. Please try again.');
        } finally { checkbox.disabled = false; }
    }
    let otherTabChanged = false;
    function syncOtherTab() {
        if (!otherTabChanged || document.hidden || pendingHabits ||
            document.querySelector('.modal-overlay.active, .resource-edit[open]') ||
            /INPUT|TEXTAREA|SELECT/.test(document.activeElement?.tagName || '')) return;
        if (!document.querySelector('.habits-grid, #kanbanBoard, #habitChart')) return;
        otherTabChanged = false;
        refresh().catch(() => { otherTabChanged = true; });
    }
    window.addEventListener('storage', event => {
        if (event.key === 'habitos-data-change') { otherTabChanged = true; syncOtherTab(); }
    });
    window.addEventListener('focus', syncOtherTab);
    document.addEventListener('visibilitychange', syncOtherTab);
    return {refresh, saved, notify, toggleHabit};
})();
