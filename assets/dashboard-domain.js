/* Model and forecast rules. No DOM, network, storage or presentation dependencies. */
(function (root) {
  'use strict';
  class ValidationError extends Error {
    constructor(message) { super(message); this.name = 'ValidationError'; this.code = 'validation'; }
  }
  const validMonth = month => typeof month === 'string' && /^\d{4}-(0[1-9]|1[0-2])$/.test(month) && Number(month.slice(0, 4)) > 0;
  function freeze(value) {
    if (value && typeof value === 'object' && !Object.isFrozen(value)) {
      Object.values(value).forEach(freeze); Object.freeze(value);
    }
    return value;
  }
  function validateCatalogue(catalogue) {
    if (catalogue?.schema_version !== 1 || !Array.isArray(catalogue.models) || !Array.isArray(catalogue.datasets) || !catalogue.models.length || !catalogue.datasets.length) throw new ValidationError('Unsupported model catalogue.');
    for (const collection of [catalogue.models, catalogue.datasets]) {
      if (collection.some(item => !item?.id) || new Set(collection.map(item => item.id)).size !== collection.length) throw new ValidationError('Catalogue identifiers must be unique.');
    }
    if (!catalogue.models.some(model => model.id === catalogue.default_model) || !validMonth(catalogue.forecast_month)) throw new ValidationError('Catalogue defaults are invalid.');
    for (const model of catalogue.models) {
      if (model.parent && !catalogue.models.some(parent => parent.id === model.parent)) throw new ValidationError('Unknown comparison model.');
      if (!model.evidence || !Array.isArray(model.changes)) throw new ValidationError('Missing model evidence or history.');
      for (const dataset of Object.values(model.evidence)) for (const record of Object.values(dataset)) {
        if (!Array.isArray(record.metrics) || record.metrics.some(metric => !Number.isFinite(metric.value) || !['lower', 'higher'].includes(metric.direction) || metric.before != null && !Number.isFinite(metric.before))) throw new ValidationError('Invalid benchmark metric.');
      }
    }
    return freeze(catalogue);
  }
  const modelFor = (catalogue, id) => catalogue.models.find(model => model.id === id);
  const datasetFor = (catalogue, id) => catalogue.datasets.find(dataset => dataset.id === id);
  function initialSelection(catalogue, route = {}) {
    return Object.freeze({model: modelFor(catalogue, route.model) ? route.model : catalogue.default_model,
      dataset: datasetFor(catalogue, route.dataset) ? route.dataset : catalogue.datasets[0].id,
      horizon: route.horizon === 'h3' ? 'h3' : 'h1', month: catalogue.forecast_month, filter: 'all'});
  }
  function changeSelection(catalogue, selection, field, value) {
    const valid = field === 'model' ? !!modelFor(catalogue, value) : field === 'dataset' ? !!datasetFor(catalogue, value)
      : field === 'horizon' ? ['h1', 'h3'].includes(value) : field === 'month' ? validMonth(value)
        : field === 'filter' && ['all', 'available', 'research'].includes(value);
    if (!valid) throw new ValidationError(`Invalid ${field} selection.`);
    return Object.freeze({...selection, [field]: value});
  }
  function visibleModels(catalogue, filter) {
    return catalogue.models.filter(model => filter === 'all' || (filter === 'research' ? !model.api_model : !!model.api_model));
  }
  function comparison(metric) {
    if (!Number.isFinite(metric.before)) return {delta: null, outcome: 'reference'};
    const delta = metric.value - metric.before;
    return {delta, outcome: delta === 0 ? 'unchanged' : (metric.direction === 'higher' ? delta > 0 : delta < 0) ? 'better' : 'worse'};
  }
  const evidenceFor = (catalogue, selection) => modelFor(catalogue, selection.model).evidence[selection.dataset]?.[selection.horizon] || null;
  function forecastRequest(catalogue, selection, topK = 10) {
    const model = modelFor(catalogue, selection.model), dataset = datasetFor(catalogue, selection.dataset);
    if (!model?.api_model) throw new ValidationError('This model is available as research evidence only.');
    if (!dataset || !validMonth(selection.month) || !Number.isInteger(topK) || topK < 1) throw new ValidationError('Choose a valid dataset, month and result limit.');
    return Object.freeze({dataset: dataset.api_dataset, spatial_method: dataset.method, target_month: selection.month, top_k: topK, model: model.api_model});
  }
  function forecastResult(payload) {
    if (payload?.status !== 'success') throw new Error(payload?.message || 'The forecast is unavailable.');
    if (!Array.isArray(payload.hotspots)) throw new Error('The forecast response has no spatial-unit list.');
    const warnings = Array.isArray(payload.warnings) ? payload.warnings.filter(w => typeof w === 'string') : [];
    if (payload.count_model_info?.totals_reliable === false) warnings.push('Citywide counts for this dataset are flagged as unreliable; interpret expected counts as indicative.');
    return freeze({model: payload.model_variant || null, mode: payload.forecast_mode || null,
      cutoff: payload.history_cutoff_date || null, countModel: payload.count_model_info?.variant_label || payload.count_model_variant || null,
      warnings, rows: payload.hotspots.map(item => ({rank: item.rank, name: item.name, district: item.district || null,
        score: item.relative_model_score ?? item.relative_multigram_score,
        expectedCount: item.expected_count ?? null}))});
  }
  function exportEvidence(catalogue, selection) {
    const evidence = evidenceFor(catalogue, selection);
    if (!evidence) return null;
    return {model: selection.model, compared_with: modelFor(catalogue, selection.model).parent, dataset: selection.dataset,
      horizon: selection.horizon, evidence_as_of: catalogue.evidence_as_of, evidence, notes: catalogue.notes};
  }
  const api = {ValidationError, validMonth, validateCatalogue, modelFor, datasetFor, initialSelection, changeSelection,
    visibleModels, comparison, evidenceFor, forecastRequest, forecastResult, exportEvidence};
  (root.Oculon ||= {}).domain = Object.freeze(api);
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(globalThis);
