const {test} = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {runInNewContext} = require('node:vm');
const script = readFileSync(require.resolve('../static/js/habit-day.js'), 'utf8');

function openDay(now) {
    const events = {};
    const page = {
        currentScript: {dataset: {tracking: 'yes'}},
        cookie: 'habitos_zone=' + Intl.DateTimeFormat().resolvedOptions().timeZone,
        addEventListener(name, handler) { events[name] = handler; },
        querySelector() { return page.formOpen; },
        querySelectorAll() { return []; },
    };
    const clock = {now, page, events, reloads: 0};
    runInNewContext(script, {
        window: page, document: page, Intl,
        location: {reload() { clock.reloads++; }},
        Date: class extends Date {
            constructor(...args) { super(...(args.length ? args : [clock.now])); }
        },
        setTimeout(fn, delay) { clock.delay = delay; clock.next = fn; return 1; },
        clearTimeout() { clock.next = undefined; },
    });
    return clock;
}

test('no reset at midnight or 01:59, reload on the 02:00 boundary', () => {
    const clock = openDay(new Date(2026, 0, 5, 23, 59));
    assert.equal(clock.delay, 121 * 60000);
    clock.now = new Date(2026, 0, 6, 0, 0);
    clock.events.focus();
    assert.equal(clock.reloads, 0);
    clock.now = new Date(2026, 0, 6, 1, 59, 59);
    clock.events.focus();
    assert.equal(clock.reloads, 0);
    assert.equal(clock.delay, 1000);
    clock.now = new Date(2026, 0, 6, 2, 0);
    clock.next();
    assert.equal(clock.reloads, 1);
});

test('a background page catches up after 2 AM without interrupting edits', () => {
    const clock = openDay(new Date(2026, 0, 6, 1, 45));
    clock.page.hidden = true;
    clock.events.visibilitychange();
    assert.equal(clock.next, undefined);
    clock.now = new Date(2026, 0, 6, 8);
    clock.page.formOpen = true;
    clock.page.hidden = false;
    clock.events.visibilitychange();
    assert.equal(clock.reloads, 0);
    clock.page.formOpen = false;
    clock.next();
    assert.equal(clock.reloads, 1);
});
