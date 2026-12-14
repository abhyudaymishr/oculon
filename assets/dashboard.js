/* Composition root: connect application ports to the browser and the view. */
(() => {
  'use strict';
  const {domain: D, services: S, adapters: A, view: V} = globalThis.Oculon;
  const navigation = A.browserNavigation({location, history, localApi: document.documentElement.dataset.api === 'local'});
  const fetcher = (url, options) => window.fetch(url, options);
  const app = S.createDashboard({route: navigation.read(), timers: A.timerPort(window),
    catalogueRepository: A.catalogueRepository({seed: window.OCULON_CATALOGUE, fetcher}),
    forecastGateway: A.forecastGateway({baseUrl: navigation.baseUrl, fetcher})});
  const guide = S.createOnboarding(A.storagePort(() => localStorage));
  const view = V.createView(document);
  let guideConsidered = false;
  const showGuide = action => () => view.renderGuide(guide[action]());
  view.bind({select: app.select, runForecast: app.runForecast, retry: app.load,
    openGuide: showGuide('open'), nextGuide: showGuide('next'), backGuide: showGuide('back'), closeGuide: showGuide('close'),
    downloadEvidence() {
      const {catalogue, selection} = app.getState(); if (!catalogue) return;
      const data = D.exportEvidence(catalogue, selection);
      if (data) A.downloadJson(document, data, `oculon-${selection.model}-${selection.dataset}-${selection.horizon}.json`);
    },
    loadMap() {
      const {catalogue, selection} = app.getState(); if (!catalogue) return;
      const dataset = D.datasetFor(catalogue, selection.dataset); view.loadMap(navigation.mapUrl(dataset), dataset.label);
    }});
  app.subscribe(state => {
    const dataset = state.catalogue && state.selection ? D.datasetFor(state.catalogue, state.selection.dataset) : null;
    view.render(state, {mapUrl: dataset ? navigation.mapUrl(dataset) : '', toolsUrl: navigation.toolsUrl});
    if (state.status !== 'ready') return;
    navigation.write(state.selection);
    if (!guideConsidered) { guideConsidered = true; if (guide.shouldOpen()) view.renderGuide(guide.open()); }
  });
  app.load();
})();
