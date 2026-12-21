const { test } = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { runInNewContext } = require('node:vm');

const script = readFileSync(require.resolve('../static/js/sky.js'), 'utf8');

function simulate(hour, minute) {
    const state = { dataset: {}, style: { setProperty(key, val) { this[key] = val; } } };
    const events = {};
    const page = {
        querySelector: () => state,
        addEventListener(name, handler) { events[name] = handler; },
    };
    const clock = {
        now: new Date(2026, 5, 3, hour, minute, 43, 500),
        page, state, events,
    };
    runInNewContext(script, {
        window: page, document: page,
        Date: class { constructor() { return clock.now; } },
        setTimeout(cb, delay) { clock.delay = delay; clock.tick = cb; return 1; },
        clearTimeout() { clock.tick = undefined; },
    });
    return clock;
}

test('sun and moon cross the sky in local time with their highest points at noon and midnight', () => {
    for (const [start, body] of [[6, 'sun'], [18, 'moon']]) {
        const points = [0, 3, 6, 9, 11].map(offset => simulate(start + offset, 0).state);
        assert.ok(points.every(p => p.dataset.orb === body));
        assert.deepEqual(points.map(p => p.style['--travel']), [0, .25, .5, .75, 11/12]);
        assert.equal(points[2].style['--altitude'], 1);
        assert.equal(points[2].style['--stars'], body === 'moon' ? 1 : 0);
    }
});

test('updates on minute boundaries and catches up after the app has been hidden', () => {
    const clock = simulate(5, 59);
    assert.equal(clock.state.dataset.orb, 'moon');
    assert.equal(clock.delay, 16500);
    clock.now.setHours(6, 0, 0, 0);
    clock.tick();
    assert.equal(clock.state.dataset.orb, 'sun');
    assert.equal(clock.delay, 60000);
    clock.page.hidden = true;
    clock.events.visibilitychange();
    assert.equal(clock.tick, undefined);
    clock.now.setHours(18);
    clock.page.hidden = false;
    clock.events.visibilitychange();
    assert.equal(clock.state.dataset.orb, 'moon');
    assert.equal(clock.state.style['--travel'], 0);
});
