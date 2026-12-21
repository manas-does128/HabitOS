// One illustrated cycle in local civil time. No location or network lookup.
(() => {
    const sky = document.querySelector('.day-sky');
    if (!sky) return;

    // Hour, upper sky, horizon, starlight. The final stop matches midnight.
    const palette = [
        [0,    '#071429', '#415f7e', 1],
        [5,    '#11213f', '#687999', 1],
        [6,    '#655d83', '#ffab83', .25],
        [7,    '#9db5b2', '#ffd598', 0],
        [9,    '#61a6c6', '#ffedc3', 0],
        [12,   '#3288bc', '#c3e8eb', 0],
        [15,   '#4a93bb', '#f3e6cb', 0],
        [17,   '#9499ae', '#ffbf74', 0],
        [18,   '#785780', '#ff8665', .1],
        [19,   '#252953', '#a37694', .7],
        [20,   '#111f3c', '#506a8a', 1],
        [24,   '#071429', '#415f7e', 1],
    ];

    let timer;
    function paint() {
        clearTimeout(timer);
        if (document.hidden) return;

        const now = new Date();
        const hour = now.getHours() + now.getMinutes() / 60;
        const next = palette.findIndex(stop => stop[0] > hour);
        const a = palette[next - 1], b = palette[next];
        const mix = (from, to) => from + (to - from) * (hour - a[0]) / (b[0] - a[0]);
        const color = (from, to) => {
            const channel = (hex, i) => parseInt(hex.slice(i, i + 2), 16);
            const rgb = [1, 3, 5].map(i => Math.round(mix(channel(from, i), channel(to, i))));
            return 'rgb(' + rgb.join(',') + ')';
        };

        // Both bodies travel east to west. The moon's arc continues through midnight.
        const travel = ((hour + 6) % 12) / 12;
        sky.dataset.orb = hour >= 6 && hour < 18 ? 'sun' : 'moon';
        sky.style.setProperty('--travel', travel);
        sky.style.setProperty('--altitude', Math.sin(Math.PI * travel));
        sky.style.setProperty('--zenith', color(a[1], b[1]));
        sky.style.setProperty('--horizon', color(a[2], b[2]));
        sky.style.setProperty('--stars', mix(a[3], b[3]));

        timer = setTimeout(paint, 60000 - now.getSeconds() * 1000 - now.getMilliseconds());
    }

    document.addEventListener('visibilitychange', paint);
    window.addEventListener('pageshow', paint);
    window.addEventListener('focus', paint);
    paint();
})();
