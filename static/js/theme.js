// Apply the preference before the stylesheets load so navigation keeps the same theme.
(() => {
    const key = 'habitos-theme';
    const system = window.matchMedia('(prefers-color-scheme: dark)');
    let preference;

    function readPreference() {
        try { return localStorage.getItem(key); } catch { return null; }
    }

    function apply() {
        const theme = ['light', 'dark'].includes(preference)
            ? preference : (system.matches ? 'dark' : 'light');
        if (document.documentElement.dataset.theme === theme) return;
        document.documentElement.dataset.theme = theme;
        document.querySelector('meta[name="theme-color"]').content =
            theme === 'light' ? '#faf9f5' : '#181b19';
        window.dispatchEvent(new Event('habitos:themechange'));
    }

    preference = readPreference();
    apply();
    system.addEventListener('change', apply);
    window.addEventListener('storage', event => {
        if (event.key === key || event.key === null) {
            preference = readPreference();
            apply();
        }
    });
    document.addEventListener('click', event => {
        if (!event.target.closest('[data-switch-theme]')) return;
        preference = document.documentElement.dataset.theme === 'light' ? 'dark' : 'light';
        try { localStorage.setItem(key, preference); } catch { /* Use this page's choice. */ }
        apply();
    });
})();
