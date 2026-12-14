/* Inline in exported maps so direct links retain their first-visit navigator. */
(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const params = new URL(location.href).searchParams;
  const dataset = $('dataset'), method = $('method');
  if (dataset && [...dataset.options].some(o => o.value === params.get('dataset'))) {
    dataset.value = params.get('dataset');
    if (typeof refreshDataset === 'function') refreshDataset();
    else dataset.dispatchEvent(new Event('change', {bubbles: true}));
  }
  if (method && [...method.options].some(o => o.value === params.get('method'))) {
    method.value = params.get('method');
    if (typeof refreshDataset === 'function') refreshDataset();
    else method.dispatchEvent(new Event('change', {bubbles: true}));
  }
  if ((params.has('dataset') || params.has('method')) && typeof query === 'function') query();
  // The parent dashboard owns onboarding when the map is embedded.
  if (window.self !== window.top) return;
  const style = document.createElement('style');
  style.textContent = '#oculon-map-help{position:fixed;left:16px;bottom:16px;z-index:1500;border:1px solid #b8c8e8;border-radius:24px;background:#fff;color:#214fae;padding:12px 18px;font:12px system-ui;box-shadow:0 3px 15px #172e6820;cursor:pointer}#oculon-map-guide{border:1px solid #dce1e9;border-radius:20px;background:white;color:#181c25;padding:28px;width:min(450px,calc(100% - 28px));max-height:calc(100dvh - 32px);overflow:auto;font:14px/1.8 system-ui;box-sizing:border-box}#oculon-map-guide::backdrop{background:#17233c70}#oculon-map-guide h2{font-size:27px;font-weight:400;letter-spacing:-1px;margin:12px 0}#oculon-map-guide .guide-kicker{font-size:10px;letter-spacing:1.5px;color:#5d6472}#oculon-map-guide button,#oculon-map-guide a{font:12px system-ui;border:1px solid #c5d0e4;border-radius:22px;background:white;padding:12px 17px;color:#2458d3;cursor:pointer;text-decoration:none}#oculon-map-guide .guide-next{background:#2458d3;color:white;border-color:#2458d3}#oculon-map-guide .guide-actions{display:flex;justify-content:space-between;gap:10px;margin:23px 0 14px}#oculon-map-guide .guide-bottom{display:flex;justify-content:space-between;align-items:center}#oculon-map-guide .guide-bottom button{border:0;padding:10px 0;color:#5d6472}#oculon-map-guide :focus-visible,#oculon-map-help:focus-visible{outline:3px solid #2458d3;outline-offset:3px}';
  document.head.append(style);
  const help = document.createElement('button'); help.id = 'oculon-map-help'; help.textContent = 'Quick guide ↗'; help.type = 'button';
  const dialog = document.createElement('dialog'); dialog.id = 'oculon-map-guide';
  dialog.setAttribute('aria-labelledby', 'oculon-map-guide-title'); dialog.setAttribute('aria-describedby', 'oculon-map-guide-copy');
  dialog.innerHTML = '<div class="guide-kicker"></div><h2 id="oculon-map-guide-title"></h2><p id="oculon-map-guide-copy"></p><div class="guide-actions"><button class="guide-back">Back</button><button class="guide-next">Next →</button></div><div class="guide-bottom"><button class="guide-skip">Skip for now</button><a class="guide-models">Explore models ↗</a></div>';
  dialog.querySelector('.guide-models').href = location.pathname.includes('/maps/') ? '../' : 'index.html';
  document.body.append(help, dialog);
  const steps = [
    ['Make yourself at home', 'This explorer shows historical observations and published forecasts. Use this guide to find the main controls. To compare model development, open the model collection.'],
    ['Choose the data and date', 'Use the dataset selector, then the month slider or month dropdown. Stolen vehicles supports nearest-metro and PIN-centroid views. Missing mobiles has a temporal series only.'],
    ['Find a place', 'Search for a station, district or locality. Choose the result limit and select a result to inspect its approximate reporting location. Use the layer controls to distinguish observations, predictions and forecasts.'],
    ['Read the map with context', 'The map contains saved published forecast layers. Changing a layer does not retrain a model. Station and PIN positions are proxies, not exact incident addresses. The model collection shows changes and paired benchmark scores.']
  ];
  const storage = {
    get(key) { try { return localStorage.getItem(key); } catch (_) { return null; } },
    set(key, value) { try { localStorage.setItem(key, value); } catch (_) {} }
  };
  const guide = globalThis.Oculon.onboarding.createOnboarding(storage, {key: 'oculon.map-guide.v1', count: steps.length});
  function render() {
    const step = guide.getState().index;
    dialog.querySelector('.guide-kicker').textContent = `OCULON / STEP ${step + 1} OF ${steps.length}`;
    $('oculon-map-guide-title').textContent = steps[step][0]; $('oculon-map-guide-copy').textContent = steps[step][1];
    dialog.querySelector('.guide-back').hidden = step === 0;
    dialog.querySelector('.guide-next').textContent = step === steps.length - 1 ? 'Start exploring →' : 'Next →';
    dialog.querySelector('.guide-next').focus();
  }
  function close(completed = false) { guide.close(completed); dialog.close(); help.focus(); }
  help.addEventListener('click', () => { guide.open(); render(); dialog.showModal(); dialog.querySelector('.guide-next').focus(); });
  dialog.querySelector('.guide-next').addEventListener('click', () => {
    const state = guide.next(); if (!state.open) { dialog.close(); help.focus(); } else render();
  });
  dialog.querySelector('.guide-back').addEventListener('click', () => { guide.back(); render(); });
  dialog.querySelector('.guide-skip').addEventListener('click', () => close());
  dialog.addEventListener('cancel', event => { event.preventDefault(); close(); });
  if (guide.shouldOpen() && !storage.get('oculon.guide.v1')) help.click();
})();
