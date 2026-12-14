/* Application use cases. Ports are supplied by the composition root. */
(function (root) {
  'use strict';
  const D = root.Oculon.domain;
  function createDashboard({catalogueRepository, forecastGateway, route = {}, timeoutMs = 60000,
    timers = {setTimeout: (callback, delay) => setTimeout(callback, delay), clearTimeout: id => clearTimeout(id)}}) {
    let state = Object.freeze({status: 'loading', error: null, catalogue: null, selection: null, forecast: Object.freeze({status: 'idle'})});
    const listeners = new Set();
    let active = null, revision = 0, loading = false;
    function publish(patch) {
      if (patch.forecast) Object.freeze(patch.forecast);
      state = Object.freeze({...state, ...patch}); listeners.forEach(listener => listener(state));
    }
    function cancel() {
      revision++;
      if (active) { timers.clearTimeout(active.timer); active.controller.abort(); active = null; }
    }
    async function load() {
      if (loading) return;
      loading = true; publish({status: 'loading', error: null});
      try {
        const catalogue = D.validateCatalogue(await catalogueRepository.load());
        publish({status: 'ready', catalogue, selection: D.initialSelection(catalogue, route), forecast: {status: 'idle'}});
      } catch (error) { publish({status: 'error', error: error.message}); }
      finally { loading = false; }
    }
    function select(field, value) {
      if (state.status !== 'ready') return;
      const selection = D.changeSelection(state.catalogue, state.selection, field, value);
      const resetsForecast = ['model', 'dataset', 'month'].includes(field);
      if (resetsForecast) cancel();
      publish({selection, ...(resetsForecast ? {forecast: {status: 'idle'}} : {})});
    }
    async function runForecast() {
      if (state.status !== 'ready') return;
      const request = D.forecastRequest(state.catalogue, state.selection);
      cancel();
      const current = revision, controller = new AbortController();
      let timedOut = false;
      let timer;
      const deadline = new Promise((_, reject) => {
        timer = timers.setTimeout(() => { timedOut = true; controller.abort(); reject(new Error('Forecast request timed out.')); }, timeoutMs);
      });
      active = {controller, timer}; publish({forecast: {status: 'loading'}});
      try {
        const result = D.forecastResult(await Promise.race([forecastGateway.predict(request, {signal: controller.signal}), deadline]));
        if (revision === current) publish({forecast: {status: 'success', result}});
      } catch (error) {
        if (revision === current) publish({forecast: {status: 'error', code: timedOut ? 'timeout' : 'unavailable', message: error.message}});
      } finally {
        timers.clearTimeout(timer);
        if (revision === current) active = null;
      }
    }
    return Object.freeze({load, select, runForecast, getState: () => state,
      subscribe(listener) { listeners.add(listener); return () => listeners.delete(listener); },
      dispose() { cancel(); listeners.clear(); }});
  }
  const createOnboarding = root.Oculon.onboarding.createOnboarding;
  const api = {createDashboard, createOnboarding};
  (root.Oculon ||= {}).services = Object.freeze(api);
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(globalThis);
