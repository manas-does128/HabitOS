(() => {
    const intro = document.getElementById('opening');
    if (!intro) return;
    if (!intro.getClientRects().length) return intro.remove();
    setTimeout(() => intro.classList.add('is-done'), 320);
    setTimeout(() => intro.remove(), 540);
})();
