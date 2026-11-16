/* Presentation adapter: DOM rendering, formatting, focus and UI events only. */
(function (root) {
  'use strict';
  const D = root.Oculon.domain;
  const guideCopy = [
    ['Welcome to Oculon', 'Start with a question about the data. This short guide shows you how to choose a model, understand its changes and explore the published map.'],
    ['Choose your model', 'Browse the collection and select a card. “Published” marks the model behind the map. “Available” models can run forecasts; “Research” models have saved benchmark evidence.'],
    ['See what changed', 'Every model explains the components it adds or replaces. Change the dataset and horizon to see paired scores, including regressions. Source notes tell you which experiment supports the comparison.'],
    ['Explore with context', 'Run an available model for a chosen month, or load the published map to explore dates and places. Points are approximate reporting locations. You can replay this guide from the header at any time.']
  ];
  function createView(document) {
    const $ = id => document.getElementById(id);
    const fmt = value => Number.isFinite(value) ? value.toFixed(4) : 'Not reported';
    let handlers, previous = {}, guideReturnFocus;
    function el(tag, className, text) {
      const node = document.createElement(tag); if (className) node.className = className;
      if (text !== undefined) node.textContent = text; return node;
    }
    function cards(catalogue, selection) {
      const models = D.visibleModels(catalogue, selection.filter);
      $('model-grid').replaceChildren();
      for (const model of models) {
        const button = el('button', 'model-card'); button.type = 'button'; button.dataset.model = model.id;
        button.setAttribute('aria-pressed', String(model.id === selection.model)); button.setAttribute('aria-label', `Select ${model.name}, ${model.status}`);
        const top = el('div', 'card-top');
        top.append(el('span', 'model-emblem', ['≋', '⋮⋮', '▥', '◔', '⌁', '◎'][Number(model.stage) - 1]), el('span', `status status-${model.status.toLowerCase()}`, model.status));
        const footer = el('div', 'card-footer');
        footer.append(el('span', '', `${model.stage} / ${model.parent ? 'Explore the next step' : 'Where it began'}`), el('span', 'card-arrow', '↗'));
        button.append(top, el('h3', '', model.name), el('p', 'tagline', model.tagline), el('p', 'card-summary', model.summary), footer);
        button.addEventListener('click', () => { handlers.select('model', model.id); $('model-detail').scrollIntoView({block: 'start'}); });
        $('model-grid').append(button);
      }
      $('model-count').textContent = `${models.length} models to explore`;
      document.querySelectorAll('[data-filter]').forEach(button => {
        const active = button.dataset.filter === selection.filter; button.classList.toggle('active', active); button.setAttribute('aria-pressed', String(active));
      });
    }
    function details(catalogue, model) {
      $('model-detail').hidden = false;
      $('detail-stage').textContent = `MODEL ${model.stage} / ${model.tagline.toUpperCase()}`;
      $('detail-title').textContent = model.name; $('detail-summary').textContent = model.summary;
      $('detail-status').textContent = model.status; $('detail-status').className = `status status-${model.status.toLowerCase()}`;
      $('detail-parent').textContent = model.parent ? `Compared with ${D.modelFor(catalogue, model.parent).name}` : 'The reference starting point';
      $('change-list').replaceChildren(...model.changes.map(change => el('li', '', change)));
      $('detail-limitation').textContent = model.limitation;
    }
    function evidence(catalogue, selection, model) {
      const record = D.evidenceFor(catalogue, selection), parent = model.parent ? D.modelFor(catalogue, model.parent).name : null;
      $('comparison-label').textContent = parent ? `${model.name} vs ${parent} · lower loss is better` : `${model.name} · reference scores`;
      $('metric-list').replaceChildren(); $('download-evidence').disabled = !record;
      if (!record) {
        $('metric-list').append(el('p', 'empty-evidence', 'No paired result is published for this horizon. Select 1 month ahead to view the original-versus-learned experiment.'));
        $('evidence-protocol').textContent = 'No value or improvement is inferred from another horizon.'; $('evidence-source').textContent = 'No paired evidence available.'; return;
      }
      for (const metric of record.metrics) {
        const row = el('div', 'metric-row'), description = el('div'), value = el('div', 'metric-value', fmt(metric.value)), change = D.comparison(metric);
        description.append(el('span', 'metric-name', metric.label));
        if (change.outcome !== 'reference') {
          const label = change.outcome === 'unchanged' ? 'No change' : `${change.delta > 0 ? '+' : '−'}${Math.abs(change.delta).toFixed(4)} · ${change.outcome}`;
          value.append(el('span', 'metric-before', `previous ${fmt(metric.before)}`));
          description.append(el('p', `metric-delta${change.outcome === 'worse' ? ' worse' : ''}`, label));
        } else value.append(el('span', 'metric-before', 'reference · no earlier comparison'));
        row.append(description, value); $('metric-list').append(row);
      }
      $('evidence-protocol').textContent = `${record.protocol}. ${record.period}. Descriptive deltas; no statistical significance is implied.`;
      $('evidence-source').textContent = record.source;
    }
    function forecast(status, selection, model, dataset) {
      const loading = status.status === 'loading';
      $('run-forecast').disabled = loading || !model.api_model;
      $('run-forecast').textContent = !model.api_model ? 'Research · evidence only' : loading ? 'Running…' : 'Run selected model ↗';
      $('forecast-result').hidden = status.status !== 'success';
      $('forecast-state').textContent = status.status === 'loading' ? `Requesting ${model.name} for ${selection.month}…`
        : status.status === 'error' ? status.code === 'timeout' ? 'The forecast request timed out. Please try again or use the published map.' : `${status.message} Try again or use the published map.` : '';
      if (status.status !== 'success') return;
      const result = status.result;
      $('forecast-rows').replaceChildren();
      for (const item of result.rows) {
        const row = el('tr');
        for (const value of [item.rank, item.name, item.district || '—', fmt(item.score), Number.isFinite(item.expectedCount) ? item.expectedCount.toFixed(2) : '—']) row.append(el('td', '', String(value ?? '—')));
        $('forecast-rows').append(row);
      }
      $('result-model').textContent = result.model || model.name;
      $('forecast-context').textContent = `${dataset.label} · ${selection.month} · ${result.rows.length} returned units · history cutoff ${result.cutoff || 'not supplied'} · ${result.mode || 'mode not supplied'} · Count model: ${result.countModel || 'not supplied'}`;
      $('forecast-warnings').replaceChildren(...result.warnings.map(w => el('li', '', w)));
      $('forecast-state').textContent = result.rows.length ? 'Forecast received. Review the returned model and any warnings below.' : 'The service returned no spatial units for this request.';
    }
    function render(state, links) {
      $('load-error').hidden = state.status !== 'error';
      if (state.status === 'error') { $('model-grid').replaceChildren(); previous = {}; return; }
      if (state.status !== 'ready') return;
      const {catalogue, selection} = state, model = D.modelFor(catalogue, selection.model), dataset = D.datasetFor(catalogue, selection.dataset);
      const old = previous.selection || {};
      if (catalogue !== previous.catalogue) {
        for (const id of ['evidence-dataset', 'forecast-dataset']) $(id).replaceChildren(...catalogue.datasets.map(ds => { const option = el('option', '', ds.label); option.value = ds.id; return option; }));
        $('data-vintage').textContent = `Evidence: ${catalogue.evidence_as_of} · Source extract: ${Object.values(catalogue.data_as_of).sort().at(-1)} · Historical snapshot`;
      }
      if (selection.model !== old.model || selection.filter !== old.filter) cards(catalogue, selection);
      if (selection.model !== old.model) details(catalogue, model);
      if (selection.model !== old.model || selection.dataset !== old.dataset || selection.horizon !== old.horizon) evidence(catalogue, selection, model);
      $('evidence-dataset').value = selection.dataset; $('forecast-dataset').value = selection.dataset;
      $('evidence-horizon').value = selection.horizon; $('forecast-month').value = selection.month;
      $('workspace-model').textContent = model.name;
      $('workspace-note').textContent = model.api_model ? 'Request a forecast from this model using the historical event stream. Service availability may vary.' : 'This model is a research benchmark. Explore its saved evidence above; the published map remains available below.';
      $('fullscreen-map').href = links.mapUrl; $('advanced-link').href = links.toolsUrl;
      forecast(state.forecast, selection, model, dataset); previous = state;
    }
    function renderGuide(state) {
      const dialog = $('guide');
      if (!state.open) {
        dialog.close();
        if (state.completed) { $('models').scrollIntoView({block: 'start'}); $('model-grid').querySelector('button')?.focus({preventScroll: true}); }
        else guideReturnFocus?.focus?.({preventScroll: true});
        return;
      }
      if (!dialog.open) { guideReturnFocus = document.activeElement; dialog.showModal(); }
      const [title, description] = guideCopy[state.index];
      $('guide-title').textContent = title; $('guide-description').textContent = description;
      $('guide-number').textContent = String(state.index + 1).padStart(2, '0'); $('guide-step').textContent = `STEP ${state.index + 1} OF ${state.count}`;
      $('guide-back').hidden = state.index === 0; $('guide-next').textContent = state.index === state.count - 1 ? 'Start exploring →' : 'Next →';
      $('guide-progress').replaceChildren(...guideCopy.map((_, i) => el('span', i <= state.index ? 'active' : ''))); $('guide-next').focus();
    }
    function bind(commands) {
      handlers = commands;
      document.querySelectorAll('[data-guide]').forEach(button => button.addEventListener('click', commands.openGuide));
      document.querySelectorAll('[data-filter]').forEach(button => button.addEventListener('click', () => commands.select('filter', button.dataset.filter)));
      for (const id of ['evidence-dataset', 'forecast-dataset']) $(id).addEventListener('change', event => commands.select('dataset', event.target.value));
      $('evidence-horizon').addEventListener('change', event => commands.select('horizon', event.target.value));
      $('forecast-month').addEventListener('change', event => { if (event.target.reportValidity()) commands.select('month', event.target.value); });
      $('run-forecast').addEventListener('click', commands.runForecast); $('retry-load').addEventListener('click', commands.retry);
      $('download-evidence').addEventListener('click', commands.downloadEvidence);
      for (const id of ['open-map', 'load-map']) $(id).addEventListener('click', commands.loadMap);
      $('guide-next').addEventListener('click', commands.nextGuide); $('guide-back').addEventListener('click', commands.backGuide);
      for (const id of ['guide-close', 'guide-skip']) $(id).addEventListener('click', commands.closeGuide);
      $('guide').addEventListener('cancel', event => { event.preventDefault(); commands.closeGuide(); });
    }
    function loadMap(url, datasetLabel) {
      $('map-frame').src = url; $('map-frame').hidden = false; $('map-placeholder').hidden = true;
      $('map-label').textContent = `Published exp_decay layers · ${datasetLabel}`; $('fullscreen-map').href = url;
    }
    return Object.freeze({render, renderGuide, bind, loadMap});
  }
  (root.Oculon ||= {}).view = Object.freeze({createView});
})(globalThis);
