// Run with: node --test tests/frontend/
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { createRequire } from 'node:module';
import test from 'node:test';
import vm from 'node:vm';

const require = createRequire(import.meta.url);
const file = name => new URL(`../../frontend/${name}`, import.meta.url);

// chat_stream.js is a plain browser script, so load it the way a browser does.
const page = { TextDecoder, JSON, module: { exports: {} } };
vm.runInNewContext(fs.readFileSync(file('chat_stream.js'), 'utf8'), page);
const { createChatStreamParser } = page.module.exports;

const ANSWER = 'Bail:\n- granted on 20.01.2024\n\nعدالت نے ضمانت منظور کی ⚖';
const SOURCES = [{ document_id: 7, filename: 'order.pdf', page: null, matched: true }];
const sse = e => `data: ${JSON.stringify(e)}\n\n`;
const body = [...ANSWER].map(t => sse({ type: 'token', text: t })).join('')
    + sse({ type: 'sources', sources: SOURCES });
const done = sse({ type: 'done' });

function run(text, size) {
    const events = [];
    const parser = createChatStreamParser(e => events.push(e));
    const bytes = new TextEncoder().encode(text);
    for (let i = 0; i < bytes.length; i += size) parser.push(bytes.slice(i, i + size));
    parser.end();
    return {
        text: events.filter(e => e.type === 'token').map(e => e.text).join(''),
        sources: events.find(e => e.type === 'sources')?.sources,
        incomplete: events.some(e => e.type === 'incomplete'),
    };
}

test('all text and sources survive any split', () => {
    for (const size of [1, 2, 3, 7, 64, 100000]) {
        const r = run(body + done, size);
        assert.equal(r.text, ANSWER);
        assert.equal(JSON.stringify(r.sources), JSON.stringify(SOURCES));
        assert.equal(r.incomplete, false);
    }
});

test('a cut connection or damaged event is reported', () => {
    assert.equal(run(body, 7).incomplete, true);
    assert.equal(run('data: {broken\n\n' + done, 7).incomplete, true);
});

// ── app.js: values from the database are shown as text ─────────────────────

function loadApp() {
    const escape = s => String(s).replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;');
    const element = () => {
        const el = {
            innerHTML: '', textContent: '', className: '', dataset: {}, style: {}, children: [],
            classList: { add() {}, remove() {}, toggle() {}, contains: () => false },
            addEventListener() {}, scrollTo() {},
            appendChild(child) { el.children.push(child); if (child.isText) el.innerHTML += escape(child.data); return child; },
            append(...c) { c.forEach(el.appendChild); },
            querySelector: () => element(), querySelectorAll: () => [],
        };
        return el;
    };
    const byId = {};
    const document = {
        readyState: 'loading', addEventListener() {}, createElement: element,
        createTextNode: data => ({ isText: true, data }),
        getElementById: id => (byId[id] ??= element()),
        querySelector: () => element(), querySelectorAll: () => [],
    };
    const context = vm.createContext({ document, console, createChatStreamParser });
    vm.runInContext(fs.readFileSync(file('app.js'), 'utf8'), context);
    return { byId, js: code => vm.runInContext(code, context) };
}

const EVIL = '<img src=x onerror=alert(1)>';

test('script text in dates, statuses and names is escaped', () => {
    const { byId, js } = loadApp();
    js(`renderTimeline([{event_date: ${JSON.stringify(EVIL)}, event_desc: ${JSON.stringify(EVIL)}, source_file: ${JSON.stringify(EVIL)}}], 'x')`);
    js(`allCases = [{id: 1, case_name: ${JSON.stringify(EVIL)}, status: ${JSON.stringify('"' + EVIL)}, doc_count: 0}]; renderCasesList()`);
    const html = [...byId['timeline-events'].children, ...byId['cases-list'].children].map(c => c.innerHTML);
    assert.equal(html.length, 2);
    for (const h of html) {
        assert.ok(h.includes('&lt;img'));
        assert.ok(!h.includes('<img'));
    }
    assert.ok(!js(`badgeClass('x" onclick="alert(1)')`));
});

test("the AI's own text can't create a document link", () => {
    const { js } = loadApp();
    assert.ok(!js(`markdownToHtml('[order.pdf] — [DOC_ID:5] ' + ${JSON.stringify(EVIL)})`).match(/<a |<img/));
});
