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

    function trackingDay(now) {
        // Use local clock hours, including when daylight saving time changes.
        const day = new Date(now);
        if (day.getHours() < 2) day.setDate(day.getDate() - 1);
        return day.toDateString();
    }
    const initialDay = trackingDay(new Date());
    let timer;
    function checkDay() {
        clearTimeout(timer);
        if (document.hidden) return;
        const now = new Date();
        if (trackingDay(now) !== initialDay || Intl.DateTimeFormat().resolvedOptions().timeZone !== zone) {
            // Don't discard unsaved work or interrupt a pending check-in.
            if (document.querySelector('.modal-overlay.active, .resource-edit[open], .habit-checkbox input:disabled, .habit-cb-input:disabled') ||
                [...document.querySelectorAll('textarea,input[type=password]')].some(el => el.value !== el.defaultValue)) {
                timer = setTimeout(checkDay, 10000);
                return;
            }
            location.reload();
            return;
        }
        const reset = new Date(now);
        if (now.getHours() >= 2) reset.setDate(reset.getDate() + 1);
        reset.setHours(2, 0, 0, 0);
        timer = setTimeout(checkDay, reset - now);
    }
    window.addEventListener('pageshow', checkDay);
    window.addEventListener('focus', checkDay);
    document.addEventListener('visibilitychange', checkDay);
    checkDay();
})();
