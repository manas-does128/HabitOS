/* HabitOS local reminders. Runs offline while the installed app/browser is active. */
(() => {
  const CHECK_MS = 15000;
  const timePattern = /^([01]\d|2[0-3]):([0-5]\d)$/;
  const habits = () => [...document.querySelectorAll('[data-reminder-time]')]
    .filter(el => timePattern.test(el.dataset.reminderTime || ''));

  function alreadyNotified(key) {
    try { return localStorage.getItem('habitos-reminded-' + key) === '1'; } catch (_) { return false; }
  }
  function remember(key) {
    try { localStorage.setItem('habitos-reminded-' + key, '1'); } catch (_) {}
  }
  async function notify(name, key) {
    if (!('Notification' in window) || Notification.permission !== 'granted' || alreadyNotified(key)) return;
    remember(key);
    const options = {
      body: 'Time for: ' + name,
      icon: '/static/icons/habitos-install-icon.svg',
      badge: '/static/icons/habitos-install-icon.svg',
      tag: 'habitos-' + key,
      renotify: true
    };
    try {
      const registration = await navigator.serviceWorker?.ready;
      if (registration?.showNotification) await registration.showNotification('HabitOS reminder', options);
      else new Notification('HabitOS reminder', options);
    } catch (_) {
      try { new Notification('HabitOS reminder', options); } catch (_) {}
    }
  }
  function checkDue() {
    const now = new Date();
    const hhmm = now.toTimeString().slice(0, 5);
    const dayKey = now.toISOString().slice(0, 10);
    habits().forEach(el => {
      if (el.dataset.reminderTime === hhmm) notify(el.dataset.habitName || 'your habit', dayKey + '-' + el.dataset.reminderTime + '-' + (el.id || el.dataset.habitName));
    });
  }
  async function enable() {
    if (!('Notification' in window)) { alert('Notifications are not supported in this browser.'); return; }
    const permission = await Notification.requestPermission();
    refreshButton();
    if (permission === 'granted') checkDue();
  }
  function refreshButton() {
    const button = document.getElementById('enable-notifications');
    if (!button) return;
    if (!('Notification' in window)) { button.textContent = 'Notifications unavailable'; button.disabled = true; return; }
    if (Notification.permission === 'granted') { button.textContent = 'Reminders enabled ✓'; button.disabled = true; }
    else if (Notification.permission === 'denied') { button.textContent = 'Allow notifications in browser settings'; button.disabled = true; }
  }
  function init() {
    refreshButton();
    document.getElementById('enable-notifications')?.addEventListener('click', enable);
    checkDue();
    setInterval(checkDue, CHECK_MS);
    document.addEventListener('visibilitychange', () => { if (!document.hidden) checkDue(); });
    window.addEventListener('focus', checkDue);
  }
  document.addEventListener('DOMContentLoaded', init);
  window.HabitOSReminders = { checkDue, refreshButton };
})();
