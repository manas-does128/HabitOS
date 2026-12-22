// Send only the time zone. The server supplies the clock and stores UTC timestamps.
(() => {
    const zone = Intl.DateTimeFormat().resolvedOptions().timeZone;
    if (!zone) return;
    const cookie = 'habitos_zone=' + zone;
    const matches = () => document.cookie.split('; ').includes(cookie);
    const trackingPage = document.currentScript.dataset.tracking === 'yes';
    if (!matches()) {
        document.cookie = cookie + '; Path=/; SameSite=Lax; Max-Age=31536000' +
            (location.protocol === 'https:' ? '; Secure' : '');
        // An existing signed-in browser may have opened a page before setting its zone.
        if (trackingPage && matches()) {
            location.replace(location.href);
            return;
        }
    }
    if (!trackingPage) return;

    const initialDay = new Date().toDateString();
    function checkDay() {
        if (document.hidden || document.querySelector('.modal-overlay.active, .resource-edit[open]')) return;
        if ([...document.querySelectorAll('textarea,input[type=password]')].some(el => el.value !== el.defaultValue)) return;
        if (document.querySelector('.habit-checkbox input:disabled,.habit-cb-input:disabled')) return;
        if (new Date().toDateString() !== initialDay ||
            Intl.DateTimeFormat().resolvedOptions().timeZone !== zone) location.reload();
    }
    window.addEventListener('pageshow', checkDay);
    window.addEventListener('focus', checkDay);
    document.addEventListener('visibilitychange', checkDay);
    setInterval(checkDay, 60000);
})();
