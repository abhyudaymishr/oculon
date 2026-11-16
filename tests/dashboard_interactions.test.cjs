/* Behavior tests with DOM test doubles; visual/browser QA remains separate. */
const assert = require('node:assert/strict');
const {test} = require('node:test');
const {readFileSync} = require('node:fs');
const {resolve} = require('node:path');
const vm = require('node:vm');
const root = resolve(__dirname, '..');
const html = readFileSync(resolve(root, 'src/oculon/web/index.html'), 'utf8');
const modules = ['dashboard-domain.js', 'onboarding-service.js', 'dashboard-services.js', 'dashboard-adapters.js', 'dashboard-view.js', 'dashboard.js'];
const catalogue = JSON.parse(readFileSync(resolve(root, 'src/oculon/web/assets/model-catalogue.json'), 'utf8'));

async function fixture(storage = new Map(), blockedStorage = false, fetchResponse) {
  const elements = new Map();
  let document;
  class Element {
    constructor(tag = 'div', id = '') {
      this.tagName = tag.toUpperCase(); this.id = id; this.children = []; this.listeners = {};
      this.attributes = {}; this.dataset = {}; this.textContent = ''; this.hidden = false;
      this.value = ''; this.open = false; this.disabled = false;
      this.classList = {toggle: () => {}};
    }
    append(...children) { this.children.push(...children); }
    replaceChildren(...children) { this.children = [...children]; }
    setAttribute(key, value) { this.attributes[key] = value; }
    addEventListener(type, listener) { (this.listeners[type] ||= []).push(listener); }
    async dispatch(type, extra = {}) { for (const fn of this.listeners[type] || []) await fn({target: this, preventDefault() {}, ...extra}); }
    click() { return this.dispatch('click'); }
    focus() { document.activeElement = this; }
    scrollIntoView() {}
    showModal() { this.open = true; }
    close() { this.open = false; }
    reportValidity() { return true; }
    querySelector(selector) { return this.children.find(c => c.tagName?.toLowerCase() === selector) || null; }
  }
  for (const match of html.matchAll(/\bid="([^"]+)"/g)) elements.set(match[1], new Element('div', match[1]));
  const guideButtons = [new Element('button'), new Element('button'), new Element('button')];
  const filters = ['all', 'available', 'research'].map(f => { const el = new Element('button'); el.dataset.filter = f; return el; });
  document = {
    activeElement: new Element('body'), documentElement: {dataset: {api: 'local'}},
    getElementById: id => elements.get(id), createElement: tag => new Element(tag),
    querySelectorAll: selector => selector === '[data-guide]' ? guideButtons : filters
  };
  const calls = [];
  const browserWindow = {OCULON_CATALOGUE: catalogue,
    setTimeout(callback, delay) { assert.equal(this, browserWindow); return setTimeout(callback, delay); },
    clearTimeout(id) { assert.equal(this, browserWindow); return clearTimeout(id); },
    async fetch(url, options) {
      assert.equal(this, browserWindow);
      calls.push({url, body: JSON.parse(options.body)});
      return {ok: true, json: async () => fetchResponse || {status: 'success', model_variant: 'multigram (learned weights)',
        forecast_mode: 'forecast', history_cutoff_date: '2026-07-31', count_model_variant: 'total_x_exp_decay',
        warnings: ['Historical snapshot'], hotspots: [{rank: 1, name: 'Test spatial unit', district: 'Test district', relative_multigram_score: .04, expected_count: 2}]}};
    }};
  const context = vm.createContext({document, window: browserWindow,
    location: new URL('http://localhost:7864/'), history: {replaceState() {}}, URL, Blob, AbortController,
    localStorage: {getItem(key) { if (blockedStorage) throw Error('blocked'); return storage.get(key); },
      setItem(key, value) { if (blockedStorage) throw Error('blocked'); storage.set(key, value); }},
    setTimeout, clearTimeout
  });
  for (const module of modules) vm.runInContext(readFileSync(resolve(root, 'src/oculon/web/assets', module), 'utf8'), context, {filename: module});
  await new Promise(setImmediate);
  const $ = id => elements.get(id);
  return {$, guideButtons, filters, storage, calls, cards: () => $('model-grid').children,
    async select(id) { await this.cards().find(card => card.dataset.model === id).click(); }};
}

test('first visit opens guide; skip persists and replay remains available', async () => {
  const app = await fixture();
  assert.equal(app.$('guide').open, true);
  assert.equal(app.$('guide-title').textContent, 'Welcome to Oculon');
  await app.$('guide-skip').click();
  assert.equal(app.$('guide').open, false);
  assert.equal((await fixture(app.storage)).$('guide').open, false);
  await app.guideButtons[0].click();
  assert.equal(app.$('guide').open, true);
  for (let i = 0; i < 4; i++) await app.$('guide-next').click();
  assert.equal(app.$('guide').open, false);
  assert.equal(app.storage.get('oculon.guide.v1'), 'complete');
});

test('blocked storage leaves first visit and model selection usable', async () => {
  const app = await fixture(new Map(), true);
  assert.equal(app.$('guide').open, true);
  await app.$('guide-close').click();
  await app.select('learned');
  assert.equal(app.$('detail-title').textContent, 'Learned multigram');
  assert.equal(app.$('run-forecast').disabled, false);
});

test('research selection disables inference and keeps the observed regression', async () => {
  const app = await fixture();
  await app.select('uss');
  assert.equal(app.$('run-forecast').disabled, true);
  const firstMetric = app.$('metric-list').children[0];
  assert.match(firstMetric.children[0].children[1].textContent, /worse/);
  await app.filters[2].click();
  assert.equal(app.cards().length, 2);
});

test('unpublished multigram horizon shows an explicit evidence gap', async () => {
  const app = await fixture();
  await app.select('learned');
  app.$('evidence-horizon').value = 'h3';
  await app.$('evidence-horizon').dispatch('change');
  assert.match(app.$('metric-list').children[0].textContent, /No paired result/);
  assert.equal(app.$('download-evidence').disabled, true);
});

test('selected model and dataset are sent to the API and response context is shown', async () => {
  const app = await fixture();
  await app.select('learned');
  app.$('forecast-dataset').value = 'stolen_vehicles_pin';
  await app.$('forecast-dataset').dispatch('change');
  await app.$('run-forecast').click();
  assert.equal(app.calls.length, 1);
  assert.equal(app.calls[0].body.model, 'learned');
  assert.equal(app.calls[0].body.dataset, 'stolen_vehicles');
  assert.equal(app.calls[0].body.spatial_method, 'pin');
  assert.equal(app.$('forecast-result').hidden, false);
  assert.equal(app.$('forecast-rows').children.length, 1);
  assert.match(app.$('forecast-context').textContent, /Count model: total_x_exp_decay/);
  assert.equal(app.$('forecast-warnings').children[0].textContent, 'Historical snapshot');
});
