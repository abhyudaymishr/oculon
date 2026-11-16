/* Place search and score provenance; no SVG, Leaflet, HTML or browser dependencies. */
(function (root) {
  'use strict';
  function search({datasets, dataset, method = 'metro', month, query = '', district = '', limit = 7}) {
    const data = datasets[dataset];
    if (!data) throw new Error('Unknown map dataset.');
    const target = month || data.forecast_month;
    const methodRow = row => dataset === 'stolen_vehicles' && row?.methods ? row.methods[method] : row;
    const index = new Map();
    function record(item, source = 'reference') {
      if (!item.name) return null;
      const key = item.name.toLowerCase();
      if (!index.has(key)) index.set(key, {name: item.name, district: item.district || '', lon: item.lon, lat: item.lat,
        score: null, count: 0, historicalCount: 0, source});
      const value = index.get(key);
      if (Number.isFinite(item.lon)) value.lon = item.lon;
      if (Number.isFinite(item.lat)) value.lat = item.lat;
      if (item.district) value.district = item.district;
      return value;
    }
    for (const key of [dataset, 'stolen_vehicles', 'missing_mobiles', 'missing_persons']) {
      for (const item of datasets[key]?.reference_points || []) record(item);
    }
    for (const row of Object.values(data.months || {})) {
      const value = methodRow(row); if (!value) continue;
      for (const item of [...(value.train || []), ...(value.actual || [])]) {
        const value = record(item); if (value) value.historicalCount += Number.isFinite(item.count) ? item.count : 1;
      }
    }
    const row = methodRow(data.months?.[target]);
    const source = row?.forecast?.length ? 'forecast' : row?.predicted?.length ? 'predicted' : 'observed';
    const targetItems = row ? row[source === 'observed' ? 'actual' : source] || [] : [];
    const targets = new Set();
    for (const item of targetItems) {
      const value = record(item, source); if (!value) continue;
      value.source = source; value.score = Number.isFinite(item.score) ? item.score : null;
      value.count = Number.isFinite(item.count) ? item.count : 0; targets.add(value.name.toLowerCase());
    }
    const q = query.trim().toLowerCase(), filter = district.trim().toLowerCase();
    let items = [...index.values()].filter(item => (!q || item.name.toLowerCase().includes(q) || item.district.toLowerCase().includes(q)) && (!filter || item.district.toLowerCase().includes(filter)));
    if (!q && !filter && targets.size) items = items.filter(item => targets.has(item.name.toLowerCase()));
    const priority = {forecast: 0, predicted: 1, observed: 2, reference: 3};
    items.sort((a, b) => priority[a.source] - priority[b.source] || (b.score ?? -1) - (a.score ?? -1) || b.count - a.count || b.historicalCount - a.historicalCount || a.name.localeCompare(b.name));
    const count = limit === 'all' ? items.length : Number(limit);
    if (!Number.isInteger(count) || count < 1 && limit !== 'all') throw new Error('Invalid map result limit.');
    return {items: items.slice(0, count), target, label: data.label, color: data.color};
  }
  (root.Oculon ||= {}).explorer = Object.freeze({search});
  if (typeof module !== 'undefined' && module.exports) module.exports = {search};
})(globalThis);
