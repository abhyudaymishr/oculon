// Maintained map runtime. Embedded by sync_dashboard.py; forecast payload stays separate.
const NS='http://www.w3.org/2000/svg',svg=document.getElementById('map'),scene=document.getElementById('scene'),slider=document.getElementById('time'),monthSelect=document.getElementById('month-select'),datasetSelect=document.getElementById('dataset'),methodSelect=document.getElementById('method');
const ids=Object.keys(D.datasets),names={missing_persons:'Missing persons',unidentified_bodies:'Unidentified bodies',missing_mobiles:'Missing mobiles',stolen_vehicles:'Stolen vehicles'};
const colors=Object.fromEntries(ids.map(k=>[k,D.datasets[k].color]));let months=[],zoom=1,tx=0,ty=0,drag=null,currentData=null;
function project(lon,lat){return[(lon-77.0933)*Math.cos(28.62*Math.PI/180)*1450+440,(28.644-lat)*1450+410]}
function clear(id){const g=document.getElementById(id);while(g.firstChild)g.removeChild(g.firstChild)}
function addPoint(group,item,key,layer){const [x,y]=project(item.lon,item.lat);let el;if(layer==='predicted'){el=document.createElementNS(NS,'rect');el.setAttribute('x',x-3.3);el.setAttribute('y',y-3.3);el.setAttribute('width',6.6);el.setAttribute('height',6.6);el.setAttribute('transform',`rotate(45 ${x} ${y})`)}else if(layer==='forecast'){el=document.createElementNS(NS,'path');el.setAttribute('d',`M${x} ${y-6} L${x+5.4} ${y+4.5} L${x-5.4} ${y+4.5} Z`)}else{el=document.createElementNS(NS,'circle');el.setAttribute('cx',x);el.setAttribute('cy',y);let n=item.count||1;el.setAttribute('r',Math.max(2.5,Math.min(11,2+Math.sqrt(n)*.42)))}el.setAttribute('fill',colors[key]);el.setAttribute('class','p_'+layer);let title=document.createElementNS(NS,'title');title.textContent=`${names[key]} · ${item.name} · ${item.count||0} events${item.score?' · relative score '+item.score:''}`;el.appendChild(title);el.addEventListener('click',()=>document.getElementById('map-status').textContent=title.textContent);group.appendChild(el)}
function methodData(row,key){if(!row)return null;if(key==='stolen_vehicles'&&row.methods)return row.methods[methodSelect.value];return row}
function monthRange(keys,last){if(!keys.length)return[];let start=keys[0],end=last||keys[keys.length-1],parts=start.split('-').map(Number),ep=end.split('-').map(Number),y=parts[0],m=parts[1],out=[];while(y<ep[0]||(y===ep[0]&&m<=ep[1])){out.push(`${y}-${String(m).padStart(2,'0')}`);m++;if(m===13){m=1;y++}if(out.length>1000)break}return out}
function refreshDataset(preferMonth){const key=datasetSelect.value,d=D.datasets[key],monthsObj=d.months||{};let known=Object.keys(monthsObj).sort();if(key==='missing_mobiles')known=Object.keys(d.monthly_counts||{}).sort();months=monthRange(known,d.forecast_month);if(!months.length)months=known;let ix=preferMonth&&months.includes(preferMonth)?months.indexOf(preferMonth):months.indexOf(d.forecast_month);if(ix<0)ix=months.length-1;monthSelect.innerHTML='';months.forEach((m,i)=>{let o=document.createElement('option');o.value=i;o.textContent=m;monthSelect.appendChild(o)});slider.max=Math.max(0,months.length-1);slider.value=ix;monthSelect.value=ix;document.getElementById('method-wrap').hidden=key!=='stolen_vehicles';document.getElementById('police-toggle').checked=false;document.getElementById('dataset-legend').innerHTML=`<span><i class="swatch" style="background:${d.color}"></i>${d.label}</span><span>○ training events</span><span>● held-out actual</span><span><i class="key"></i> predicted hotspot</span><span>▲ forecast</span><span><i class="swatch" style="background:#0a8069"></i>Delhi metro reference</span><span>Delhi base: postal-area outlines + rail/metro layers</span>`;document.getElementById('mobile-note').textContent=D.datasets.missing_mobiles.source_note+' Train '+D.datasets.missing_mobiles.coverage.train_rows.toLocaleString()+' / test '+D.datasets.missing_mobiles.coverage.test_rows.toLocaleString()+' (80/20).';draw()}

// --- UPGRADED HEATMAP & LOCATION SEARCH ENGINE ---
let activePinnedMarker = null;

function drawHeatmap(group, key, items, isHotspot) {
  if (!document.getElementById('heatmap-toggle') || !document.getElementById('heatmap-toggle').checked) return;
  for (const item of items || []) {
    if (!item.lon || !item.lat) continue;
    const [x, y] = project(item.lon, item.lat);
    const circle = document.createElementNS(NS, 'circle');
    circle.setAttribute('cx', x);
    circle.setAttribute('cy', y);
    let r = isHotspot 
      ? Math.max(26, Math.min(72, 24 + (item.score || 0.05) * 220))
      : Math.max(16, Math.min(50, 14 + Math.sqrt(item.count || 1) * 4.2));
    circle.setAttribute('r', r);
    circle.setAttribute('fill', `url(#grad-heat-${key})`);
    circle.setAttribute('opacity', isHotspot ? '0.80' : '0.62');
    circle.setAttribute('style', 'pointer-events: none;');
    group.appendChild(circle);
  }
}

function pinLocation(lon, lat, name, district, score) {
  // --- Leaflet Street Map Centering ---
  if (streetMap && document.getElementById('street-map').style.display !== 'none') {
    streetMap.flyTo([lat, lon], 15, { animate: true, duration: 1.1 });

    if (streetReticleMarker) {
      streetMap.removeLayer(streetReticleMarker);
      streetReticleMarker = null;
    }

    const pulseIcon = L.divIcon({
      className: 'leaflet-pulse-icon',
      html: '<div style="position:relative;"><div class="pulse-ring"></div><div class="pulse-dot"></div></div>',
      iconSize: [20, 20],
      iconAnchor: [10, 10]
    });

    streetReticleMarker = L.marker([lat, lon], { icon: pulseIcon }).addTo(streetMap);
    const tileKey = getTileXYZ(lat, lon, 16);
    streetReticleMarker.bindPopup(`
      <div style="min-width:240px;max-width:320px;font-family:system-ui,-apple-system,sans-serif">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:4px">
          <div style="font-weight:800;font-size:13px;color:#dc2626">📍 ${esc(name)}</div>
          <span style="font-size:9px;background:#0284c7;color:#fff;padding:2px 5px;border-radius:3px;font-weight:700">LIVE AERIAL</span>
        </div>
        <div style="font-size:11px;color:#64748b;margin-bottom:6px">District: ${esc(district || 'Delhi')}</div>
        
        <!-- Live Aerial Satellite Preview Card -->
        <div class="aerial-thumb-card" onclick="openLiveAerialView(${lat}, ${lon}, '${esc(name)}', '${esc(district || '')}', ${score || 0}, 0, 'hotspot')" style="position:relative;height:100px;border-radius:6px;overflow:hidden;margin-bottom:8px;cursor:pointer;border:1px solid #0284c7;box-shadow:0 2px 8px rgba(2,132,199,0.3);background:#020617;">
          <div style="position:absolute;inset:0;background:url('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/${tileKey}') center/cover no-repeat;filter:contrast(1.08);"></div>
          <div style="position:absolute;inset:0;background:radial-gradient(circle at center, transparent 40%, rgba(0,0,0,0.65) 100%);"></div>
          <div style="position:absolute;top:6px;left:6px;background:rgba(15,23,42,0.88);backdrop-filter:blur(4px);color:#38bdf8;padding:2px 6px;border-radius:4px;font-size:9px;font-weight:800;display:flex;align-items:center;gap:4px;border:1px solid rgba(56,189,248,0.4)">
            <span style="display:inline-block;width:6px;height:6px;border-radius:50%;background:#ef4444;box-shadow:0 0 6px #ef4444;"></span>
            AERIAL LIVE VIEW
          </div>
          <div style="position:absolute;bottom:6px;right:6px;background:#0284c7;color:#fff;padding:3px 8px;border-radius:4px;font-size:10px;font-weight:700;box-shadow:0 2px 4px rgba(0,0,0,0.4)">
            🛰️ Open Aerial HUD ↗
          </div>
          <div style="position:absolute;top:50%;left:50%;transform:translate(-50%,-50%);width:26px;height:26px;border:1.5px solid #ef4444;border-radius:50%;pointer-events:none;box-shadow:0 0 6px rgba(239,68,68,0.8)">
            <div style="position:absolute;top:50%;left:0;right:0;height:1px;background:#ef4444"></div>
            <div style="position:absolute;left:50%;top:0;bottom:0;width:1px;background:#ef4444"></div>
          </div>
        </div>

        <div style="font-size:12px;line-height:1.4;background:#f8fafc;padding:6px 8px;border-radius:6px;border:1px solid #e2e8f0;margin-bottom:6px">
          Risk Score: <b>${score !== undefined ? score : 'N/A'}</b><br>
          GPS: <b>[${lat.toFixed(4)}, ${lon.toFixed(4)}]</b>
        </div>
        
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:4px;margin-bottom:6px">
          <button onclick="openLiveAerialView(${lat}, ${lon}, '${esc(name)}', '${esc(district || '')}', ${score || 0}, 0, 'hotspot')" style="background:#0284c7;color:#fff;border:none;padding:6px 8px;border-radius:4px;font-size:11px;font-weight:700;cursor:pointer">
            🛰️ Full Aerial HUD
          </button>
          <button onclick="switchToAerialAndFocus(${lat}, ${lon})" style="background:#f1f5f9;color:#0f172a;border:1px solid #cbd5e1;padding:6px 8px;border-radius:4px;font-size:11px;font-weight:600;cursor:pointer">
            🗺️ Satellite Map
          </button>
        </div>
      </div>
    `, { className: 'oculon-popup' }).openPopup();

    document.getElementById('map-status').textContent = `📍 Focused on Street Map: ${name} · ${district ? district + ' · ' : ''}Score: ${score || 'N/A'} · Coordinates: [${lat.toFixed(4)}, ${lon.toFixed(4)}]`;
    return;
  }

  const [x, y] = project(lon, lat);
  
  // Smoothly center the map view
  tx = 440 - x;
  ty = 410 - y;
  zoom = Math.max(zoom, 2.5);
  view();
  
  // Clear and draw reticle
  clear('layer-reticle');
  const retGroup = document.getElementById('layer-reticle');
  
  // Outer pulsing circle
  const pulse = document.createElementNS(NS, 'circle');
  pulse.setAttribute('cx', x);
  pulse.setAttribute('cy', y);
  pulse.setAttribute('class', 'target-pulse');
  pulse.setAttribute('stroke', '#ef4444');
  pulse.setAttribute('fill', 'rgba(239,68,68,0.25)');
  retGroup.appendChild(pulse);
  
  // Inner center dot
  const dot = document.createElementNS(NS, 'circle');
  dot.setAttribute('cx', x);
  dot.setAttribute('cy', y);
  dot.setAttribute('r', 5);
  dot.setAttribute('fill', '#ef4444');
  dot.setAttribute('stroke', '#ffffff');
  dot.setAttribute('stroke-width', 2);
  retGroup.appendChild(dot);
  
  // Floating text label
  const txt = document.createElementNS(NS, 'text');
  txt.setAttribute('x', x);
  txt.setAttribute('y', y - 14);
  txt.setAttribute('text-anchor', 'middle');
  txt.setAttribute('class', 'district-label');
  txt.setAttribute('style', 'font-size:12px;font-weight:700;fill:#dc2626;stroke:#fff;stroke-width:3px;');
  txt.textContent = `${name} (${district || 'Delhi'})`;
  retGroup.appendChild(txt);
  
  document.getElementById('map-status').textContent = `📍 Focused on: ${name} · ${district ? district + ' · ' : ''}Score: ${score || 'N/A'} · Coordinates: [${lat.toFixed(4)}, ${lon.toFixed(4)}]`;
}


// ======================================================================
// 🗺️ DELHI STREET MAP ENGINE (LEAFLET + OPENSTREETMAP + CARTO VOYAGER)
// ======================================================================
let streetMap = null;
let streetTileLayer = null;
let currentTileKey = 'osm';
let streetMarkersGroup = null;
let streetHeatLayer = null;
let streetReticleMarker = null;

const tileServers = {
  osm: {
    url: 'https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',
    options: {
      maxZoom: 19,
      subdomains: ['a', 'b', 'c'],
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank">OpenStreetMap</a> contributors · Delhi Street Network'
    }
  },
  voyager: {
    url: 'https://{s}.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}{r}.png',
    options: {
      maxZoom: 19,
      subdomains: 'abcd',
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank">OpenStreetMap</a> contributors &copy; <a href="https://carto.com/attributions" target="_blank">CARTO</a>'
    }
  },
  dark: {
    url: 'https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png',
    options: {
      maxZoom: 19,
      subdomains: 'abcd',
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank">OpenStreetMap</a> contributors &copy; <a href="https://carto.com/attributions" target="_blank">CARTO</a>'
    }
  },
  satellite: {
    url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
    options: {
      maxZoom: 19,
      attribution: '&copy; <a href="https://www.esri.com/" target="_blank">Esri</a>, Maxar, Earthstar Geographics · Live High-Res Aerial'
    }
  },
  hybrid: {
    url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
    options: {
      maxZoom: 19,
      attribution: '&copy; <a href="https://www.esri.com/" target="_blank">Esri</a>, Maxar · Satellite + Street Network'
    }
  }
};

function initStreetMap() {
  if (streetMap || !window.L || !document.getElementById('street-map')) return;
  try {
    const mapEl = document.getElementById('street-map');
    const svgEl = document.getElementById('map');
    const zoomBtns = document.querySelector('.zoom');
    const styleSelect = document.getElementById('map-style-select');
    const chosenStyle = styleSelect ? styleSelect.value : 'osm';

    mapEl.style.display = 'block';

    streetMap = L.map('street-map', {
      center: [28.625, 77.215],
      zoom: 11,
      minZoom: 9,
      maxZoom: 18,
      zoomControl: false,
      preferCanvas: true
    });

    L.control.zoom({ position: 'topright' }).addTo(streetMap);
    const tileConfig = tileServers[chosenStyle === 'vector' ? 'osm' : chosenStyle] || tileServers.osm;
    streetTileLayer = L.tileLayer(tileConfig.url, tileConfig.options).addTo(streetMap);
    streetMarkersGroup = L.layerGroup().addTo(streetMap);

    if (chosenStyle !== 'vector') {
      mapEl.style.display = 'block';
      if (svgEl) svgEl.style.display = 'none';
      if (zoomBtns) zoomBtns.style.display = 'none';
    } else {
      mapEl.style.display = 'none';
      if (svgEl) svgEl.style.display = 'block';
      if (zoomBtns) zoomBtns.style.display = 'grid';
      view();
    }

    [50, 150, 400, 1000].forEach(delay => {
      setTimeout(() => { if (streetMap) streetMap.invalidateSize(); }, delay);
    });
    window.addEventListener('resize', () => {
      if (streetMap) streetMap.invalidateSize();
    });

    if (styleSelect && !styleSelect.dataset.bound) {
      styleSelect.dataset.bound = 'true';
      styleSelect.addEventListener('change', (e) => setMapStyle(e.target.value));
    }

    if (currentData) {
      updateLeafletHotspots(currentData.key, currentData.row);
    }
  } catch (err) {
    console.warn('Leaflet error, falling back to Vector Street Map:', err);
    streetMap = null;
    setMapStyle('vector');
  }
}

function setMapStyle(styleKey) {
  const streetMapEl = document.getElementById('street-map');
  const svgMapEl = document.getElementById('map');
  const zoomBtns = document.querySelector('.zoom');

  if (styleKey === 'vector' || !streetMap) {
    if (streetMapEl) streetMapEl.style.display = 'none';
    if (svgMapEl) svgMapEl.style.display = 'block';
    if (zoomBtns) zoomBtns.style.display = 'grid';
    view();
  } else {
    if (streetMapEl) streetMapEl.style.display = 'block';
    if (svgMapEl) svgMapEl.style.display = 'none';
    if (zoomBtns) zoomBtns.style.display = 'none';

    if (tileServers[styleKey]) {
      if (streetTileLayer) streetMap.removeLayer(streetTileLayer);
      if (window.streetHybridLabelsLayer) {
        streetMap.removeLayer(window.streetHybridLabelsLayer);
        window.streetHybridLabelsLayer = null;
      }
      streetTileLayer = L.tileLayer(tileServers[styleKey].url, tileServers[styleKey].options).addTo(streetMap);
      if (styleKey === 'hybrid') {
        window.streetHybridLabelsLayer = L.tileLayer('https://{s}.basemaps.cartocdn.com/rastertiles/voyager_only_labels/{z}/{x}/{y}{r}.png', {
          maxZoom: 19,
          subdomains: 'abcd',
          zIndex: 400
        }).addTo(streetMap);
      }
      currentTileKey = styleKey;
    }
    setTimeout(() => { if (streetMap) streetMap.invalidateSize(); }, 50);
  }
  draw();
}

function startMapEngine() {
  if (typeof window.L !== 'undefined') {
    initStreetMap();
  } else {
    let tries = 0;
    const interval = setInterval(() => {
      tries++;
      if (typeof window.L !== 'undefined') {
        clearInterval(interval);
        initStreetMap();
      } else if (tries > 35) {
        clearInterval(interval);
        console.warn('Leaflet timed out, falling back to vector.');
        setMapStyle('vector');
      }
    }, 100);
  }
}
function updateLeafletHotspots(key, row) {
  if (!streetMap || !streetMarkersGroup) return;

  streetMarkersGroup.clearLayers();
  if (streetHeatLayer) {
    streetMap.removeLayer(streetHeatLayer);
    streetHeatLayer = null;
  }
  if (!row) return;

  const dColor = key === 'missing_persons' ? '#3b82f6' :
                 key === 'unidentified_bodies' ? '#a855f7' :
                 key === 'missing_mobiles' ? '#f59e0b' : '#ef4444';

  const showTrain = document.querySelector('input[data-layer="train"]') ? document.querySelector('input[data-layer="train"]').checked : true;
  const showActual = document.querySelector('input[data-layer="actual"]') ? document.querySelector('input[data-layer="actual"]').checked : true;
  const showPredicted = document.querySelector('input[data-layer="predicted"]') ? document.querySelector('input[data-layer="predicted"]').checked : true;
  const showForecast = document.querySelector('input[data-layer="forecast"]') ? document.querySelector('input[data-layer="forecast"]').checked : true;
  const showHeatmap = document.getElementById('heatmap-toggle') ? document.getElementById('heatmap-toggle').checked : true;

  const heatPoints = [];

  const addLeafletPoint = (item, kind) => {
    if (!item.lat || !item.lon) return;

    const count = item.count || 0;
    const score = item.score !== undefined ? item.score : 0;

    let radius = 6;
    let fillColor = dColor;
    let strokeColor = '#ffffff';
    let fillOpacity = 0.7;
    let weight = 1.2;
    let dashArray = null;

    if (kind === 'train') {
      radius = Math.max(5, Math.min(22, 5 + Math.sqrt(count) * 2.2));
      fillOpacity = 0.55;
      heatPoints.push([item.lat, item.lon, Math.min(1.0, 0.2 + count * 0.08)]);
    } else if (kind === 'actual') {
      radius = Math.max(7, Math.min(26, 7 + Math.sqrt(count) * 2.8));
      fillColor = '#dc2626';
      fillOpacity = 0.85;
      weight = 1.6;
      heatPoints.push([item.lat, item.lon, Math.min(1.0, 0.4 + count * 0.12)]);
    } else if (kind === 'predicted') {
      radius = Math.max(8, Math.min(28, 8 + score * 80));
      fillColor = '#7c3aed';
      strokeColor = '#312e81';
      fillOpacity = 0.90;
      dashArray = '3, 2';
      weight = 1.8;
      heatPoints.push([item.lat, item.lon, Math.min(1.0, 0.3 + score * 2.5)]);
    } else if (kind === 'forecast') {
      radius = Math.max(9, Math.min(30, 9 + score * 90));
      fillColor = '#f59e0b';
      strokeColor = '#78350f';
      fillOpacity = 0.92;
      weight = 2.0;
      heatPoints.push([item.lat, item.lon, Math.min(1.0, 0.4 + score * 3.0)]);
    }

    const circle = L.circleMarker([item.lat, item.lon], {
      radius,
      fillColor,
      color: strokeColor,
      weight,
      fillOpacity,
      dashArray,
      className: `leaflet-hotspot-marker marker-${kind}`
    });

    const riskBadge = score >= 0.08 ? '<span style="background:#fee2e2;color:#dc2626;padding:2px 6px;border-radius:4px;font-weight:700">CRITICAL HOTSPOT</span>' :
                      score >= 0.03 ? '<span style="background:#fef3c7;color:#d97706;padding:2px 6px;border-radius:4px;font-weight:600">HIGH SURVEILLANCE</span>' :
                      '<span style="background:#e0e7ff;color:#4338ca;padding:2px 6px;border-radius:4px;font-weight:600">MODERATE RISK</span>';

    const tileKey = getTileXYZ(item.lat, item.lon, 16);
    const popupHtml = `
      <div style="font-family:system-ui,-apple-system,sans-serif;min-width:240px;max-width:320px">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:4px">
          <div style="font-weight:800;font-size:13px;color:#0f172a;line-height:1.2">${esc(item.name)}</div>
          <span style="font-size:9px;background:#0284c7;color:#fff;padding:2px 5px;border-radius:3px;font-weight:700">LIVE SATELLITE</span>
        </div>
        <div style="font-size:11px;color:#64748b;margin-bottom:6px">District: ${esc(item.district || 'Delhi')} · ${kind.toUpperCase()}</div>
        <div style="margin-bottom:6px">${riskBadge}</div>
        
        <!-- Live Aerial Satellite Preview Card -->
        <div class="aerial-thumb-card" onclick="openLiveAerialView(${item.lat}, ${item.lon}, '${esc(item.name)}', '${esc(item.district || '')}', ${score}, ${count}, '${kind}')" style="position:relative;height:100px;border-radius:6px;overflow:hidden;margin-bottom:8px;cursor:pointer;border:1px solid #0284c7;box-shadow:0 2px 8px rgba(2,132,199,0.3);background:#020617;">
          <div style="position:absolute;inset:0;background:url('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/${tileKey}') center/cover no-repeat;filter:contrast(1.08);"></div>
          <div style="position:absolute;inset:0;background:radial-gradient(circle at center, transparent 40%, rgba(0,0,0,0.65) 100%);"></div>
          <div style="position:absolute;top:6px;left:6px;background:rgba(15,23,42,0.88);backdrop-filter:blur(4px);color:#38bdf8;padding:2px 6px;border-radius:4px;font-size:9px;font-weight:800;display:flex;align-items:center;gap:4px;border:1px solid rgba(56,189,248,0.4)">
            <span style="display:inline-block;width:6px;height:6px;border-radius:50%;background:#ef4444;box-shadow:0 0 6px #ef4444;"></span>
            AERIAL LIVE VIEW
          </div>
          <div style="position:absolute;bottom:6px;right:6px;background:#0284c7;color:#fff;padding:3px 8px;border-radius:4px;font-size:10px;font-weight:700;box-shadow:0 2px 4px rgba(0,0,0,0.4)">
            🛰️ Click for Full Aerial HUD ↗
          </div>
          <!-- Center Tactical Crosshair -->
          <div style="position:absolute;top:50%;left:50%;transform:translate(-50%,-50%);width:26px;height:26px;border:1.5px solid #ef4444;border-radius:50%;pointer-events:none;box-shadow:0 0 6px rgba(239,68,68,0.8)">
            <div style="position:absolute;top:50%;left:0;right:0;height:1px;background:#ef4444"></div>
            <div style="position:absolute;left:50%;top:0;bottom:0;width:1px;background:#ef4444"></div>
          </div>
        </div>

        <div style="font-size:11px;line-height:1.45;color:#334155;background:#f8fafc;padding:6px 8px;border-radius:6px;border:1px solid #e2e8f0;margin-bottom:6px">
          <div>Incident Count: <b>${count}</b></div>
          <div>Model Risk Score: <b>${score > 0 ? score.toFixed(4) : 'N/A'}</b></div>
          <div>GPS: <b>[${item.lat.toFixed(4)}, ${item.lon.toFixed(4)}]</b></div>
        </div>

        <div style="display:grid;grid-template-columns:1fr 1fr;gap:4px;margin-bottom:6px">
          <button onclick="openLiveAerialView(${item.lat}, ${item.lon}, '${esc(item.name)}', '${esc(item.district || '')}', ${score}, ${count}, '${kind}')" style="background:#0284c7;color:#fff;border:none;padding:6px 8px;border-radius:4px;font-size:11px;font-weight:700;cursor:pointer;display:flex;align-items:center;justify-content:center;gap:4px">
            🛰️ Full Aerial HUD
          </button>
          <button onclick="switchToAerialAndFocus(${item.lat}, ${item.lon})" style="background:#f1f5f9;color:#0f172a;border:1px solid #cbd5e1;padding:6px 8px;border-radius:4px;font-size:11px;font-weight:600;cursor:pointer">
            🗺️ Satellite Map
          </button>
        </div>

        <div style="display:flex;justify-content:space-between;font-size:10px;color:#64748b;padding-top:4px;border-top:1px solid #f1f5f9">
          <a href="https://www.google.com/maps/@${item.lat},${item.lon},18z/data=!3m1!1e3" target="_blank" rel="noopener noreferrer" style="color:#2563eb;text-decoration:none;font-weight:600">Google Maps ↗</a>
          <a href="https://earth.google.com/web/search/${item.lat},${item.lon}" target="_blank" rel="noopener noreferrer" style="color:#0284c7;text-decoration:none;font-weight:600">Google Earth 3D ↗</a>
        </div>
      </div>
    `;

    circle.bindPopup(popupHtml, { className: 'oculon-popup' });
    circle.bindTooltip(`${esc(item.name)} (${count > 0 ? count + ' incidents' : 'Score: ' + score})`, {
      direction: 'top',
      offset: [0, -radius]
    });

    circle.on('click', () => {
      document.getElementById('map-status').textContent = `🛰️ Selected Hotspot: ${item.name} · Coordinates: [${item.lat.toFixed(4)}, ${item.lon.toFixed(4)}] · Click aerial thumbnail for live satellite recon`;
    });

    streetMarkersGroup.addLayer(circle);
  };

  if (showTrain && row.train) row.train.forEach(p => addLeafletPoint(p, 'train'));
  if (showActual && row.actual) row.actual.forEach(p => addLeafletPoint(p, 'actual'));
  if (showPredicted && row.predicted) row.predicted.forEach(p => addLeafletPoint(p, 'predicted'));
  if (showForecast && row.forecast) row.forecast.forEach(p => addLeafletPoint(p, 'forecast'));

  // Leaflet Heatmap Layer
  if (showHeatmap && window.L && L.heatLayer && heatPoints.length > 0) {
    const heatGradients = {
      missing_persons: { 0.2: '#93c5fd', 0.5: '#3b82f6', 0.8: '#1d4ed8', 1.0: '#172554' },
      unidentified_bodies: { 0.2: '#e9d5ff', 0.5: '#c084fc', 0.8: '#9333ea', 1.0: '#581c87' },
      missing_mobiles: { 0.2: '#fde68a', 0.5: '#fbbf24', 0.8: '#d97706', 1.0: '#78350f' },
      stolen_vehicles: { 0.2: '#fecaca', 0.5: '#f87171', 0.8: '#dc2626', 1.0: '#7f1d1d' }
    };

    streetHeatLayer = L.heatLayer(heatPoints, {
      radius: 26,
      blur: 18,
      maxZoom: 15,
      gradient: heatGradients[key] || heatGradients.stolen_vehicles
    }).addTo(streetMap);
  }
}

function draw() {
  const key = datasetSelect.value, d = D.datasets[key], month = months[Number(slider.value) || 0];
  monthSelect.value = slider.value;
  document.getElementById('month-label').textContent = month || '';
  
  for (const layer of ['heatmap', 'train', 'actual', 'predicted', 'forecast', 'police']) {
    clear('layer-' + layer);
  }
  
  if (key === 'missing_mobiles') {
    currentData = null;
    if (streetMarkersGroup) streetMarkersGroup.clearLayers();
    const counts = d.monthly_counts[month] || {train: 0, test: 0, total: 0};
    document.getElementById('metrics').textContent = `${d.label} · ${month} · training ${counts.train} / test ${counts.test} · total ${counts.total} · temporal data only`;
    document.getElementById('map-status').textContent = 'No spatial markers: the source mobile reports contain no physical incident coordinates.';
    document.getElementById('prev').disabled = Number(slider.value) === 0;
    document.getElementById('next').disabled = Number(slider.value) === months.length - 1;
    return;
  }
  const raw = d.months ? d.months[month] : null, v = methodData(raw, key);
  if (!v) {
    document.getElementById('metrics').textContent = `${d.label} · ${month} · no model data for this month.`;
    return;
  }
  
  currentData = { key, month, row: v };
  updateLeafletHotspots(key, v);
  document.getElementById('metrics').textContent = `${d.label} · ${month} · ${v.split === 'forecast' ? 'forecast' : 'train ' + (v.train_events || 0).toLocaleString() + ' / test ' + (v.test_events || 0).toLocaleString()} · ${v.hotspot_note || ''} · ${d.unit}`;
  
  // Render Heatmap Layer First (Soft density glow)
  const heatGroup = document.getElementById('layer-heatmap');
  if (heatGroup) {
    drawHeatmap(heatGroup, key, v.train, false);
    drawHeatmap(heatGroup, key, v.actual, false);
    drawHeatmap(heatGroup, key, v.predicted, true);
    drawHeatmap(heatGroup, key, v.forecast, true);
  }
  
  // Render Discrete Point Markers on Top
  for (const item of v.train || []) addPoint(document.getElementById('layer-train'), item, key, 'train');
  for (const item of v.actual || []) addPoint(document.getElementById('layer-actual'), item, key, 'actual');
  for (const item of v.predicted || []) addPoint(document.getElementById('layer-predicted'), item, key, 'predicted');
  for (const item of v.forecast || []) addPoint(document.getElementById('layer-forecast'), item, key, 'forecast');
  
  document.getElementById('map-status').textContent = '🔥 Density Heatmap & Hotspots rendered. Click any marker or list result to center and inspect.';
  document.getElementById('prev').disabled = Number(slider.value) === 0;
  document.getElementById('next').disabled = Number(slider.value) === months.length - 1;
}

// --- ESSENTIAL STRING ESCAPING & UTILITIES ---
function esc(s) {
  return String(s || '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

// Ensure layer-dynamic exists inside scene
if (!document.getElementById('layer-dynamic')) {
  const dynGroup = document.createElementNS(NS, 'g');
  dynGroup.setAttribute('id', 'layer-dynamic');
  scene.appendChild(dynGroup);
}

// --- CI/CD ASYNC PIPELINE DISPATCH ---
async function dispatchCiCdRequest(dataset, queryText, topK) {
  const pill = document.getElementById('api-status-pill');
  if (!pill) return;
  // status quiet
  
  try {
    const url = `https://abhyudaymishr-oculon.hf.space/api/hotspots?dataset=${dataset}&query=${encodeURIComponent(queryText)}&top_k=${topK}`;
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 3500);
    const resp = await fetch(url, { signal: ctrl.signal });
    clearTimeout(timer);
    if (resp.ok) {
      // status quiet
    } else {
      // status quiet
    }
  } catch (e) {
    // status quiet
  }
}

// --- DYNAMIC SEARCH & MAP RENDERING ENGINE ---
// --- ESSENTIAL STRING ESCAPING & UTILITIES ---
function esc(s) {
  return String(s || '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

// Ensure layer-dynamic exists inside scene
if (!document.getElementById('layer-dynamic')) {
  const dynGroup = document.createElementNS(NS, 'g');
  dynGroup.setAttribute('id', 'layer-dynamic');
  scene.appendChild(dynGroup);
}

// --- CI/CD ASYNC PIPELINE DISPATCH (v2 with v1 fallback) ---
async function dispatchCiCdRequest(dataset, queryText, topK) {
  const pill = document.getElementById('api-status-pill');
  if (!pill) return;
  // status quiet
  
  try {
    const url_v2 = `https://abhyudaymishr-oculon.hf.space/api/v2/hotspots?dataset=${dataset}&query=${encodeURIComponent(queryText)}&top_k=${topK}`;
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 3500);
    const resp = await fetch(url_v2, { signal: ctrl.signal });
    clearTimeout(timer);
    if (resp.ok) {
      // status quiet
    } else {
      // status quiet
    }
  } catch (e) {
    // status quiet
  }
}

// --- DYNAMIC SEARCH & MAP RENDERING ENGINE ---
function query() {
  const q = (document.getElementById('query')?.value || '').trim();
  const district = document.getElementById('district-filter')?.value || '';
  const limit = document.getElementById('limit-filter')?.value || '7';
  const box = document.getElementById('results'); if (!box) return;
  const key = datasetSelect.value;
  const result = globalThis.Oculon.explorer.search({datasets: D.datasets, dataset: key, method: methodSelect.value,
    month: months[Number(slider.value) || 0], query: q, district, limit});
  const {items} = result;
  clear('layer-dynamic');
  const group = document.getElementById('layer-dynamic');
  if ((q || district) && group) {
    for (const item of items) {
      if (!Number.isFinite(item.lon) || !Number.isFinite(item.lat)) continue;
      const [x, y] = project(item.lon, item.lat), marker = document.createElementNS(NS, 'circle');
      for (const [attribute, value] of Object.entries({cx: x, cy: y, r: 8, fill: '#2458d3', stroke: '#ffffff', 'stroke-width': 2})) marker.setAttribute(attribute, value);
      const title = document.createElementNS(NS, 'title'); title.textContent = `${item.name} · ${item.source}`; marker.appendChild(title);
      marker.addEventListener('click', () => pinLocation(item.lon, item.lat, item.name, item.district, item.score)); group.appendChild(marker);
    }
    const first = items.find(item => Number.isFinite(item.lon) && Number.isFinite(item.lat));
    if (first) pinLocation(first.lon, first.lat, first.name, first.district, first.score);
  } else clear('layer-reticle');
  box.replaceChildren();
  if (!items.length) {
    const empty = document.createElement('p'); empty.className = 'unlocated'; empty.textContent = 'No matching locations. Try another station or district.'; box.append(empty); return;
  }
  const heading = document.createElement('p'); heading.style.cssText = 'font-weight:600;font-size:12px;margin-bottom:8px';
  heading.textContent = `${result.label} · ${result.target} · ${items.length} locations`; box.append(heading);
  for (const [index, item] of items.entries()) {
    const card = document.createElement('div'); card.className = 'result-card';
    const location = document.createElement('button'); location.type = 'button'; location.className = 'card-left';
    location.style.cssText = 'border:0;background:transparent;text-align:left;flex:1;min-width:0;padding:0;color:inherit';
    const copy = document.createElement('span'); copy.style.cssText = 'font-size:12px;line-height:1.7';
    copy.textContent = `${index + 1}. ${item.name}${item.district ? ' · ' + item.district : ''}`;
    const provenance = document.createElement('span'); provenance.className = 'badge-district'; provenance.textContent = item.source;
    location.append(copy, provenance);
    location.addEventListener('click', () => { if (Number.isFinite(item.lon) && Number.isFinite(item.lat)) pinLocation(item.lon, item.lat, item.name, item.district, item.score); });
    const values = document.createElement('div'); values.style.cssText = 'text-align:right;font-size:12px';
    const score = document.createElement('div'); score.textContent = Number.isFinite(item.score) ? item.score.toFixed(4) : 'No model score'; values.append(score);
    if (Number.isFinite(item.lon) && Number.isFinite(item.lat)) {
      const aerial = document.createElement('button'); aerial.type = 'button'; aerial.textContent = 'Satellite ↗';
      aerial.style.cssText = 'font-size:10px;border:0;background:transparent;color:#2458d3;padding:7px 0';
      aerial.addEventListener('click', () => openLiveAerialView(item.lat, item.lon, item.name, item.district, item.score || 0, item.count, item.source)); values.append(aerial);
    }
    card.append(location, values); box.append(card);
  }
}

// Reset Map Button
function resetMap() {
  tx = 0;
  ty = 0;
  zoom = 1;
  view();
  clear('layer-reticle');
  clear('layer-dynamic');
  const qInput = document.getElementById('query');
  if (qInput) qInput.value = '';
  const dFilter = document.getElementById('district-filter');
  if (dFilter) dFilter.value = '';
  draw();
  query();
}


// ======================================================================
// 🛰️ LIVE AERIAL TACTICAL RECONNAISSANCE SATELLITE ENGINE
// ======================================================================
let aerialLeafletMap = null;
let aerialSatelliteLayer = null;
let aerialHybridLabelsLayer = null;
let aerialCirclesGroup = null;
let activeAerialLoc = null;

function getTileXYZ(lat, lon, z) {
  const x = Math.floor((lon + 180) / 360 * Math.pow(2, z));
  const latRad = lat * Math.PI / 180;
  const y = Math.floor((1 - Math.log(Math.tan(latRad) + 1 / Math.cos(latRad)) / Math.PI) / 2 * Math.pow(2, z));
  return `${z}/${y}/${x}`;
}

function openLiveAerialView(lat, lon, name, district, score, count, kind) {
  if (typeof lat !== 'number' || typeof lon !== 'number') return;
  activeAerialLoc = { lat, lon, name, district, score, count, kind };

  const modal = document.getElementById('aerial-modal');
  if (!modal) return;
  modal.style.display = 'flex';

  document.getElementById('aerial-loc-title').textContent = name;
  const distText = district ? district + ' · ' : '';
  const scoreText = score !== undefined && score > 0 ? Number(score).toFixed(4) : 'N/A';
  document.getElementById('aerial-loc-subtitle').textContent = 
    `${distText}Score: ${scoreText} · Coordinates: ${lat.toFixed(4)}° N, ${lon.toFixed(4)}° E`;

  const riskEl = document.getElementById('aerial-risk-tag');
  if (riskEl) {
    if (score >= 0.08 || kind === 'forecast') {
      riskEl.className = 'aerial-risk-tag risk-crit';
      riskEl.textContent = 'CRITICAL HOTSPOT';
    } else if (score >= 0.03) {
      riskEl.className = 'aerial-risk-tag risk-high';
      riskEl.textContent = 'HIGH SURVEILLANCE';
    } else {
      riskEl.className = 'aerial-risk-tag risk-mod';
      riskEl.textContent = 'MONITORED ZONE';
    }
  }

  const gpsEl = document.getElementById('hud-gps');
  if (gpsEl) gpsEl.textContent = `${lat.toFixed(5)}° N, ${lon.toFixed(5)}° E`;
  const incEl = document.getElementById('hud-incidents');
  if (incEl) incEl.textContent = count ? `${count} Incidents` : (score > 0 ? `Risk Index ${score.toFixed(4)}` : 'Monitored Unit');

  const gEarth = document.getElementById('aerial-google-earth-link');
  if (gEarth) gEarth.href = `https://earth.google.com/web/search/${lat},${lon}`;
  const gMaps = document.getElementById('aerial-google-maps-link');
  if (gMaps) gMaps.href = `https://www.google.com/maps/@${lat},${lon},18z/data=!3m1!1e3`;

  // Init or re-center Leaflet Aerial Map
  if (!aerialLeafletMap && window.L) {
    aerialLeafletMap = L.map('aerial-map-canvas', {
      center: [lat, lon],
      zoom: 17,
      minZoom: 13,
      maxZoom: 19,
      zoomControl: false,
      attributionControl: true
    });
    L.control.zoom({ position: 'topright' }).addTo(aerialLeafletMap);

    aerialSatelliteLayer = L.tileLayer(
      'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
      {
        maxZoom: 19,
        attribution: '&copy; <a href="https://www.esri.com/" target="_blank">Esri</a>, Maxar, Earthstar Geographics'
      }
    ).addTo(aerialLeafletMap);

    aerialCirclesGroup = L.layerGroup().addTo(aerialLeafletMap);

    aerialLeafletMap.on('mousemove', (e) => {
      const liveGps = document.getElementById('hud-live-crosshair');
      if (liveGps) liveGps.textContent = `${e.latlng.lat.toFixed(5)}° N, ${e.latlng.lng.toFixed(5)}° E`;
    });
  } else if (aerialLeafletMap) {
    aerialLeafletMap.setView([lat, lon], 17);
  }

  // Draw tactical surveillance perimeter rings
  if (aerialCirclesGroup) {
    aerialCirclesGroup.clearLayers();

    // 100m inner cordon (Red)
    L.circle([lat, lon], {
      radius: 100,
      color: '#ef4444',
      weight: 2,
      dashArray: '4, 4',
      fill: true,
      fillColor: '#ef4444',
      fillOpacity: 0.14
    }).addTo(aerialCirclesGroup).bindTooltip('100m Inner Rapid Response Zone', { permanent: false, direction: 'top' });

    // 250m tactical cordon (Amber)
    L.circle([lat, lon], {
      radius: 250,
      color: '#f59e0b',
      weight: 1.6,
      dashArray: '6, 5',
      fill: true,
      fillColor: '#f59e0b',
      fillOpacity: 0.06
    }).addTo(aerialCirclesGroup).bindTooltip('250m Tactical Response Perimeter', { permanent: false, direction: 'top' });

    // 500m area surveillance boundary (Cyan)
    L.circle([lat, lon], {
      radius: 500,
      color: '#06b6d4',
      weight: 1.5,
      dashArray: '8, 6',
      fill: false
    }).addTo(aerialCirclesGroup).bindTooltip('500m Outer Surveillance Radius', { permanent: false, direction: 'top' });

    // Center target reticle marker
    const crosshairIcon = L.divIcon({
      className: 'tactical-target-reticle',
      html: `
        <div style="position:relative;width:40px;height:40px;margin-left:-20px;margin-top:-20px;pointer-events:none;">
          <div style="position:absolute;inset:0;border:2px solid #ef4444;border-radius:50%;box-shadow:0 0 10px #ef4444, inset 0 0 10px rgba(239,68,68,0.5);animation:spinReticle 6s linear infinite;"></div>
          <div style="position:absolute;top:50%;left:0;right:0;height:1px;background:#ef4444;box-shadow:0 0 4px #ef4444"></div>
          <div style="position:absolute;left:50%;top:0;bottom:0;width:1px;background:#ef4444;box-shadow:0 0 4px #ef4444"></div>
          <div style="position:absolute;top:50%;left:50%;width:6px;height:6px;margin:-3px;background:#ffffff;border-radius:50%;box-shadow:0 0 6px #ffffff"></div>
        </div>
      `,
      iconSize: [40, 40],
      iconAnchor: [20, 20]
    });
    L.marker([lat, lon], { icon: crosshairIcon }).addTo(aerialCirclesGroup);
  }

  [50, 150, 350, 600].forEach(delay => {
    setTimeout(() => { if (aerialLeafletMap) aerialLeafletMap.invalidateSize(); }, delay);
  });
}

function closeLiveAerialView() {
  const modal = document.getElementById('aerial-modal');
  if (modal) modal.style.display = 'none';
}

function toggleAerialFullscreen() {
  const box = document.getElementById('aerial-modal-box');
  if (box) {
    box.classList.toggle('fullscreen');
    setTimeout(() => { if (aerialLeafletMap) aerialLeafletMap.invalidateSize(); }, 100);
  }
}

function setAerialSensor(type, btn) {
  document.querySelectorAll('.sensor-btn').forEach(b => b.classList.remove('active'));
  if (btn) btn.classList.add('active');

  const canvas = document.getElementById('aerial-map-canvas');
  if (!canvas) return;

  if (aerialHybridLabelsLayer && aerialLeafletMap) {
    aerialLeafletMap.removeLayer(aerialHybridLabelsLayer);
    aerialHybridLabelsLayer = null;
  }

  canvas.style.filter = 'none';

  if (type === 'satellite') {
    canvas.style.filter = 'contrast(1.05) brightness(1.02)';
  } else if (type === 'hybrid') {
    canvas.style.filter = 'contrast(1.05) brightness(1.02)';
    if (aerialLeafletMap) {
      aerialHybridLabelsLayer = L.tileLayer('https://{s}.basemaps.cartocdn.com/rastertiles/voyager_only_labels/{z}/{x}/{y}{r}.png', {
        maxZoom: 19,
        subdomains: 'abcd',
        zIndex: 400
      }).addTo(aerialLeafletMap);
    }
  } else if (type === 'flir') {
    canvas.style.filter = 'grayscale(100%) brightness(1.3) contrast(1.5) sepia(100%) hue-rotate(85deg) saturate(3.5)';
  } else if (type === 'thermal') {
    canvas.style.filter = 'invert(100%) hue-rotate(180deg) saturate(3) contrast(1.6)';
  }
}

function simulatePatrolDispatch() {
  if (!activeAerialLoc || !aerialLeafletMap) return;
  const { lat, lon, name } = activeAerialLoc;
  
  const statusEl = document.getElementById('hud-status-badge');
  if (statusEl) {
    statusEl.innerHTML = '🚨 <span style="color:#22c55e">3 PATROL UNITS DISPATCHED (CORDON ACTIVE)</span>';
  }

  const patrolUnits = [
    { name: 'PCR Cobra-1', bearing: 45, dist: 0.005, color: '#38bdf8' },
    { name: 'PCR Cheetah-2', bearing: 165, dist: 0.006, color: '#f59e0b' },
    { name: 'PCR Hawk-3', bearing: 285, dist: 0.0055, color: '#ec4899' }
  ];

  patrolUnits.forEach((unit, idx) => {
    const uLat = lat + Math.sin(unit.bearing * Math.PI / 180) * unit.dist;
    const uLon = lon + Math.cos(unit.bearing * Math.PI / 180) * unit.dist;
    
    const carIcon = L.divIcon({
      className: 'patrol-unit-icon',
      html: `
        <div style="background:${unit.color};color:#000;padding:2px 6px;border-radius:4px;font-size:9px;font-weight:800;white-space:nowrap;box-shadow:0 0 8px ${unit.color};display:flex;align-items:center;gap:3px">
          <span>🚓</span> ${unit.name} <span style="font-size:8px;opacity:0.8">ETA 1.${idx+2}m</span>
        </div>
      `,
      iconSize: [80, 24],
      iconAnchor: [40, 12]
    });

    const marker = L.marker([uLat, uLon], { icon: carIcon }).addTo(aerialCirclesGroup);
    
    let step = 0;
    const interval = setInterval(() => {
      step++;
      const curLat = uLat + (lat - uLat) * (step / 30);
      const curLon = uLon + (lon - uLon) * (step / 30);
      marker.setLatLng([curLat, curLon]);
      if (step >= 28) clearInterval(interval);
    }, 100);
  });

  const toast = document.createElement('div');
  toast.className = 'aerial-toast';
  toast.innerHTML = `🚓 <b>3 Delhi Police Patrol Units Dispatched to ${esc(name)}</b><br><span style="font-size:10px;opacity:0.9">500m perimeter cordon established. ETAs: 1.2m, 1.3m, 1.4m.</span>`;
  document.body.appendChild(toast);
  setTimeout(() => toast.remove(), 4000);
}

function copyGpsCoordinates() {
  if (!activeAerialLoc) return;
  const text = `${activeAerialLoc.lat.toFixed(6)}, ${activeAerialLoc.lon.toFixed(6)}`;
  navigator.clipboard.writeText(text).then(() => {
    const toast = document.createElement('div');
    toast.className = 'aerial-toast';
    toast.innerHTML = `📋 <b>Copied Tactical GPS:</b> ${text}`;
    document.body.appendChild(toast);
    setTimeout(() => toast.remove(), 2500);
  });
}

function applyAerialToMainMap() {
  if (!activeAerialLoc) return;
  const { lat, lon } = activeAerialLoc;
  closeLiveAerialView();
  switchToAerialAndFocus(lat, lon);
}

function switchToAerialAndFocus(lat, lon) {
  const styleSelect = document.getElementById('map-style-select');
  if (styleSelect) styleSelect.value = 'satellite';
  setMapStyle('satellite');
  if (streetMap) {
    streetMap.flyTo([lat, lon], 17, { animate: true, duration: 1.2 });
  }
}

datasetSelect.addEventListener('change',()=>refreshDataset());
slider.addEventListener('input',draw);
monthSelect.addEventListener('change',()=>{slider.value=monthSelect.value;draw()});
document.getElementById('prev').onclick=()=>{slider.value=Math.max(0,+slider.value-1);draw()};
document.getElementById('next').onclick=()=>{slider.value=Math.min(months.length-1,+slider.value+1);draw()};
methodSelect.addEventListener('change',()=>{draw();if(document.getElementById('results').textContent)query()});
document.getElementById('run-query').onclick=query;

// Real-time instantaneous search as user types
const qInput = document.getElementById('query');
qInput.addEventListener('input', query);
qInput.addEventListener('keydown', e => { if (e.key === 'Enter') query(); });

const resetBtn = document.getElementById('reset-map-btn');
if (resetBtn) resetBtn.onclick = resetMap;

document.getElementById('police-toggle').addEventListener('change',e=>{const g=document.getElementById('layer-police');g.style.display=e.target.checked?'':'none';if(e.target.checked){const refs=D.datasets[datasetSelect.value].reference_points||[];for(const p of refs)addPoint(g,p,datasetSelect.value,'police')}});
document.querySelectorAll('[data-layer]').forEach(c=>c.addEventListener('change',()=>{const g=document.getElementById('layer-'+c.dataset.layer);g.style.display=c.checked?'':'none'}));
function view(){scene.setAttribute('transform',`translate(${tx} ${ty}) translate(440 410) scale(${zoom}) translate(-440 -410)`)}
document.getElementById('zin').onclick=()=>{zoom=Math.min(8,zoom*1.25);view()};
document.getElementById('zout').onclick=()=>{zoom=Math.max(1,zoom/1.25);view()};
svg.addEventListener('wheel',e=>{e.preventDefault();zoom=Math.max(1,Math.min(8,zoom*(e.deltaY<0?1.1:.9)));view()},{passive:false});
svg.addEventListener('pointerdown',e=>{if(e.target.closest('circle,path,rect,image'))return;drag=[e.clientX,e.clientY,tx,ty];svg.setPointerCapture(e.pointerId)});
svg.addEventListener('pointermove',e=>{if(!drag)return;const r=svg.getBoundingClientRect(),f=820/Math.min(r.width,r.height);tx=drag[2]+(e.clientX-drag[0])*f;ty=drag[3]+(e.clientY-drag[1])*f;view()});
svg.addEventListener('pointerup',()=>drag=null);

document.getElementById('heatmap-toggle').addEventListener('change', draw);
if (document.getElementById('district-filter')) document.getElementById('district-filter').addEventListener('change', query);
if (document.getElementById('limit-filter')) document.getElementById('limit-filter').addEventListener('change', query);

refreshDataset();
query();
startMapEngine();
window.addEventListener("load", () => { if (!streetMap) startMapEngine(); setTimeout(() => { if (streetMap) streetMap.invalidateSize(); }, 300); });

// Date changes re-query the selected month rather than retaining another month's results.
slider.addEventListener('input', query);
monthSelect.addEventListener('change', query);
document.getElementById('prev').addEventListener('click', query);
document.getElementById('next').addEventListener('click', query);
