/* HabitOS local reminders. Runs offline while the installed app/browser is active. */
(() => {
  const control = document.getElementById('enable-notifications');
  if (!control) return;
  if (control.dataset.app) {
    control.textContent = 'Connecting…';
    control.disabled = true;
    const failed = () => {
      control.disabled = false;
      control.textContent = 'Retry reminders';
      control.onclick = () => location.reload();
    };
    const timeout = setTimeout(failed, 15000);
    window.OneSignalDeferred = window.OneSignalDeferred || [];
    window.OneSignalDeferred.push(async sdk => {
      try {
        await sdk.init({
          appId: control.dataset.app,
          serviceWorkerPath: 'static/push/OneSignalSDKWorker.js',
          serviceWorkerParam: {scope: '/static/push/'}
        });
        clearTimeout(timeout);
        const sub = sdk.User.PushSubscription;
        async function sync() {
          if (!sub.optedIn || !sub.id) {
            control.disabled = false;
            control.textContent = 'Enable reminders';
            control.onclick = async () => {
              try {
                await sub.optIn();
                if (Notification.permission === 'denied') {
                  alert('Allow notifications for HabitOS in your browser settings.');
                } else await sync();
              } catch { failed(); }
            };
            return;
          }
          const result = await fetch('/push/device', {
            method:'POST', headers:{'Content-Type':'application/json','X-HabitOS':'push'},
            body:JSON.stringify({id:sub.id,zone:Intl.DateTimeFormat().resolvedOptions().timeZone})
          });
          if (!result.ok || result.redirected || !(await result.json()).ok) throw Error();
          control.textContent = 'Reminders on ✓';
          control.disabled = true;
        }
        sub.addEventListener('change', () => sync().catch(failed));
        await sync();
      } catch { clearTimeout(timeout); failed(); }
    });
    return;
  }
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
    const dayKey = [now.getFullYear(), String(now.getMonth()+1).padStart(2,'0'), String(now.getDate()).padStart(2,'0')].join('-');
    habits().forEach(el => {
      const { taskDate, reminderTime, title, habitName, taskId } = el.dataset;
      if (taskDate && taskDate !== dayKey) return;
      if (reminderTime === hhmm) notify(habitName || title || 'your habit',
        dayKey + '-' + reminderTime + '-' + (taskId || el.id || habitName));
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
