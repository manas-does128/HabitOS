/* Local HabitOS reminders: schedules while the installed app is open or backgrounded. */
(() => {
  const timers = new Map();
  const pad = n => String(n).padStart(2, '0');
  function habits() { return [...document.querySelectorAll('[data-reminder-time]')].filter(el => /^\d{2}:\d{2}$/.test(el.dataset.reminderTime)); }
  async function notify(name) {
    if (Notification.permission !== 'granted') return;
    const registration = await navigator.serviceWorker?.ready.catch(() => null);
    if (registration?.showNotification) registration.showNotification('HabitOS reminder', { body: 'Time for: ' + name, icon: '/static/icons/habitos-install-icon.svg', tag: 'habitos-' + name });
    else new Notification('HabitOS reminder', { body: 'Time for: ' + name });
  }
  function schedule(el) {
    const key = el.id || el.dataset.habitName;
    clearTimeout(timers.get(key));
    const [hour, minute] = el.dataset.reminderTime.split(':').map(Number);
    const now = new Date(), next = new Date(now);
    next.setHours(hour, minute, 0, 0);
    if (next <= now) next.setDate(next.getDate() + 1);
    timers.set(key, setTimeout(() => { notify(el.dataset.habitName); schedule(el); }, next - now));
  }
  async function enable() {
    if (!('Notification' in window)) { alert('Notifications are not supported in this browser.'); return; }
    const permission = await Notification.requestPermission();
    const button = document.getElementById('enable-notifications');
    if (button) { button.textContent = permission === 'granted' ? 'Reminders enabled ✓' : 'Enable reminders'; button.disabled = permission === 'granted'; }
    if (permission === 'granted') habits().forEach(schedule);
  }
  function refreshButton() {
    const button = document.getElementById('enable-notifications');
    if (!button) return;
    if (!('Notification' in window)) { button.textContent = 'Notifications unavailable'; button.disabled = true; return; }
    if (Notification.permission === 'granted') { button.textContent = 'Reminders enabled ✓'; button.disabled = true; }
    else if (Notification.permission === 'denied') { button.textContent = 'Allow notifications in browser settings'; button.disabled = true; }
  }
  function init() { refreshButton(); const button = document.getElementById('enable-notifications'); button?.addEventListener('click', enable); if (Notification.permission === 'granted') habits().forEach(schedule); }
  document.addEventListener('DOMContentLoaded', init);
  window.HabitOSReminders = { schedule };
})();
