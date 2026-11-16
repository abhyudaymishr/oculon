/* Domain and application tests run in Node, without a browser or DOM doubles. */
const assert = require('node:assert/strict');
const {test} = require('node:test');
const {readFileSync} = require('node:fs');
const {resolve} = require('node:path');
const D = require('../src/oculon/web/assets/dashboard-domain.js');
require('../src/oculon/web/assets/onboarding-service.js');
const S = require('../src/oculon/web/assets/dashboard-services.js');
const A = require('../src/oculon/web/assets/dashboard-adapters.js');
const E = require('../src/oculon/web/assets/explorer-domain.js');
const catalogue = D.validateCatalogue(JSON.parse(readFileSync(resolve(__dirname, '../src/oculon/web/assets/model-catalogue.json'))));
const response = {status: 'success', model_variant: 'expected', hotspots: [], warnings: []};
const deferred = () => { let resolve, reject; const promise = new Promise((a, b) => { resolve = a; reject = b; }); return {promise, resolve, reject}; };
const create = gateway => S.createDashboard({catalogueRepository: {load: async () => catalogue}, forecastGateway: gateway});

test('domain handles higher/lower improvements, ties and reference metrics', () => {
  assert.equal(D.comparison({value: .7, before: .5, direction: 'higher'}).outcome, 'better');
  assert.equal(D.comparison({value: .7, before: .5, direction: 'lower'}).outcome, 'worse');
  assert.equal(D.comparison({value: .5, before: .5, direction: 'higher'}).outcome, 'unchanged');
  assert.equal(D.comparison({value: .5, before: null, direction: 'lower'}).outcome, 'reference');
});

test('selections are immutable, validated and safe for unknown deep links', () => {
  const initial = D.initialSelection(catalogue, {model: 'unknown', dataset: 'unknown'});
  assert.equal(initial.model, 'exp_decay');
  const next = D.changeSelection(catalogue, initial, 'model', 'uss');
  assert.equal(initial.model, 'exp_decay'); assert.equal(next.model, 'uss');
  assert.throws(() => D.changeSelection(catalogue, initial, 'month', '2026-13'), D.ValidationError);
  assert.throws(() => D.forecastRequest(catalogue, next), D.ValidationError);
});

test('research eligibility is enforced before any gateway request', async () => {
  let calls = 0;
  const app = create({predict: async () => { calls++; return response; }});
  await app.load(); app.select('model', 'uss');
  await assert.rejects(app.runForecast(), /research evidence/);
  assert.equal(calls, 0); app.dispose();
});

test('selection changes cancel inference and ignore a late result', async () => {
  const pending = deferred(); let signal;
  const app = create({predict: (_, options) => { signal = options.signal; return pending.promise; }});
  await app.load(); const running = app.runForecast(); app.select('dataset', 'stolen_vehicles_pin');
  assert.equal(signal.aborted, true);
  pending.resolve(response); await running;
  assert.equal(app.getState().forecast.status, 'idle'); app.dispose();
});

test('the newest concurrent request wins even when the gateway ignores cancellation', async () => {
  const first = deferred(), second = deferred(); let calls = 0;
  const app = create({predict: () => (++calls === 1 ? first.promise : second.promise)});
  await app.load(); const one = app.runForecast(), two = app.runForecast();
  second.resolve({...response, model_variant: 'newest'}); await two;
  first.resolve({...response, model_variant: 'outdated'}); await one;
  assert.equal(app.getState().forecast.result.model, 'newest'); app.dispose();
});

test('timeouts are reported by the application without presentation dependencies', async () => {
  let timeout;
  const app = S.createDashboard({catalogueRepository: {load: async () => catalogue},
    forecastGateway: {predict: (_, {signal}) => new Promise((_, reject) => signal.addEventListener('abort', () => reject(Error('aborted'))))},
    timers: {setTimeout(callback) { timeout = callback; return 1; }, clearTimeout() {}}});
  await app.load(); const running = app.runForecast(); timeout(); await running;
  assert.equal(app.getState().forecast.code, 'timeout'); app.dispose();
});

test('failed collection loading supports retry with the same application instance', async () => {
  let attempts = 0;
  const app = S.createDashboard({catalogueRepository: {async load() { if (++attempts === 1) throw Error('offline'); return catalogue; }}, forecastGateway: {}});
  await app.load(); assert.equal(app.getState().status, 'error');
  await app.load(); assert.equal(app.getState().status, 'ready'); app.dispose();
});

test('a timeout completes even when the gateway ignores abort signals', async () => {
  let timeout;
  const app = S.createDashboard({catalogueRepository: {load: async () => catalogue}, forecastGateway: {predict: () => new Promise(() => {})},
    timers: {setTimeout(callback) { timeout = callback; return 1; }, clearTimeout() {}}});
  await app.load(); const running = app.runForecast(); timeout(); await running;
  assert.equal(app.getState().forecast.code, 'timeout');
  assert.equal(Object.isFrozen(app.getState().forecast), true); app.dispose();
});

test('browser storage failures do not change onboarding eligibility or completion', () => {
  const storage = A.storagePort(() => { throw Error('unavailable'); });
  const guide = S.createOnboarding(storage);
  assert.equal(guide.shouldOpen(), true); guide.open();
  for (let i = 0; i < 4; i++) guide.next();
  assert.equal(guide.getState().completed, true); assert.equal(guide.getState().open, false);
});

test('HTTP adapter preserves useful service validation messages', async () => {
  const gateway = A.forecastGateway({baseUrl: 'https://example.invalid', fetcher: async () => ({ok: false, status: 422, json: async () => ({message: 'Invalid forecast month'})})});
  await assert.rejects(gateway.predict({}, {}), /Invalid forecast month/);
});

test('timer adapter preserves the browser host receiver when injected into a service', async () => {
  let scheduled = false, cleared = false;
  const host = {setTimeout() { assert.equal(this, host); scheduled = true; return 17; },
    clearTimeout(id) { assert.equal(this, host); assert.equal(id, 17); cleared = true; }};
  const app = S.createDashboard({catalogueRepository: {load: async () => catalogue},
    forecastGateway: {predict: async () => response}, timers: A.timerPort(host)});
  await app.load(); await app.runForecast();
  assert.equal(app.getState().forecast.status, 'success');
  assert.equal(scheduled, true); assert.equal(cleared, true); app.dispose();
});

test('domain and application sources stay free of UI and infrastructure globals', () => {
  for (const file of ['dashboard-domain.js', 'dashboard-services.js', 'onboarding-service.js', 'explorer-domain.js']) {
    const source = readFileSync(resolve(__dirname, '../src/oculon/web/assets', file), 'utf8');
    assert.doesNotMatch(source, /\b(document|window|localStorage|fetch)\b/);
  }
});

test('map search uses the requested month and keeps reference places unscored', () => {
  const datasets = {missing_persons: {label: 'Persons', forecast_month: '2026-10', reference_points: [{name: 'Reference place', lon: 77, lat: 28}],
    months: {'2026-09': {actual: [{name: 'Historical place', lon: 77, lat: 28, count: 5}]},
      '2026-10': {forecast: [{name: 'Forecast place', lon: 77, lat: 28, score: .2}]}}}};
  const original = JSON.stringify(datasets);
  assert.equal(E.search({datasets, dataset: 'missing_persons', month: '2026-09'}).items[0].name, 'Historical place');
  const reference = E.search({datasets, dataset: 'missing_persons', query: 'Reference'}).items[0];
  assert.equal(reference.score, null); assert.equal(reference.source, 'reference');
  assert.equal(JSON.stringify(datasets), original);
});

test('map search respects vehicle representations and unlimited results', () => {
  const datasets = {stolen_vehicles: {label: 'Vehicles', forecast_month: '2026-10', months: {'2026-10': {methods: {
    metro: {forecast: [{name: 'Metro unit', score: .1}]}, pin: {forecast: [{name: 'PIN unit', score: .2}]}
  }}}}};
  assert.equal(E.search({datasets, dataset: 'stolen_vehicles', method: 'pin', limit: 'all'}).items[0].name, 'PIN unit');
  assert.equal(E.search({datasets, dataset: 'stolen_vehicles', method: 'metro'}).items[0].name, 'Metro unit');
});
