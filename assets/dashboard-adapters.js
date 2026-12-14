/* Browser storage, HTTP, navigation and downloads implement application ports. */
(function (root) {
  'use strict';
  function storagePort(getStorage) {
    return {get(key) { try { return getStorage().getItem(key); } catch (_) { return null; } },
      set(key, value) { try { getStorage().setItem(key, value); } catch (_) {} }};
  }
  function timerPort(host) {
    return {setTimeout: (callback, delay) => host.setTimeout(callback, delay),
      clearTimeout: id => host.clearTimeout(id)};
  }
  function catalogueRepository({seed, fetcher}) {
    return {async load() {
      if (seed) return seed;
      const response = await fetcher('assets/model-catalogue.json', {cache: 'no-cache'});
      if (!response.ok) throw new Error('The model collection is unavailable.');
      return response.json();
    }};
  }
  function forecastGateway({baseUrl, fetcher}) {
    return {async predict(request, {signal}) {
      const response = await fetcher(`${baseUrl}/api/predict_hotspots`, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(request), signal});
      if (!response.ok) {
        let message;
        try { const body = await response.json(); message = typeof body.message === 'string' ? body.message : null; } catch (_) {}
        throw new Error(message || `Forecast service returned HTTP ${response.status}.`);
      }
      return response.json();
    }};
  }
  function browserNavigation({location, history, localApi}) {
    const local = localApi || /(^|\.)hf\.space$/.test(location.hostname);
    return {baseUrl: local ? location.origin : 'https://abhyudaymishr-oculon.hf.space',
      toolsUrl: local ? '/tools/' : 'https://abhyudaymishr-oculon.hf.space/tools/',
      read() { return Object.fromEntries(new URL(location.href).searchParams); },
      write(selection) {
        const url = new URL(location.href);
        for (const key of ['model', 'dataset', 'horizon']) url.searchParams.set(key, selection[key]);
        try { history.replaceState(null, '', url); } catch (_) {}
      },
      mapUrl(dataset) {
        const url = new URL('maps/four_dataset_hotspot_explorer.html', location.href);
        url.searchParams.set('dataset', dataset.api_dataset); url.searchParams.set('method', dataset.method);
        return url.href;
      }};
  }
  function downloadJson(document, data, filename) {
    const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], {type: 'application/json'}));
    const link = document.createElement('a'); link.href = url; link.download = filename; link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  const api = {storagePort, timerPort, catalogueRepository, forecastGateway, browserNavigation, downloadJson};
  (root.Oculon ||= {}).adapters = Object.freeze(api);
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(globalThis);
