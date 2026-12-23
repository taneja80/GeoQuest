/* ===================================================
   GeoQuest v3 — Multi-Layer Interactive World Atlas
   =================================================== */

const CONTINENT_COLORS = {
  'Africa':        '#d97706',
  'Asia':          '#0284c7',
  'Europe':        '#6366f1',
  'North America': '#16a34a',
  'South America': '#9333ea',
  'Oceania':       '#ea580c',
  'Antarctica':    '#64748b',
  'Unknown':       '#6b7280',
};

const FEATURE_COLORS = {
  oceans: '#0284c7',
  mountains: '#78716c',
  rivers: '#0ea5e9',
  deserts: '#d97706',
  forests: '#16a34a',
  volcanoes: '#ef4444',
  islands: '#10b981',
  lagoons: '#06b6d4',
  straits: '#3b82f6',
  deltas: '#eab308',
  fjords: '#818cf8',
  plateaus: '#ea580c',
};

const BASEMAPS = {
  light: {
    url: 'https://{s}.basemaps.cartocdn.com/light_nolabels/{z}/{x}/{y}{r}.png',
    attr: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> &copy; <a href="https://carto.com/attributions">CARTO</a>',
    maxZoom: 19,
  },
  dark: {
    url: 'https://{s}.basemaps.cartocdn.com/dark_nolabels/{z}/{x}/{y}{r}.png',
    attr: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> &copy; <a href="https://carto.com/attributions">CARTO</a>',
    maxZoom: 19,
  },
  terrain: {
    url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Physical_Map/MapServer/tile/{z}/{y}/{x}',
    attr: 'Tiles &copy; Esri &mdash; U.S. National Park Service Physical Map',
    maxZoom: 8,
  },
};

// Approximate Pacific Ring of Fire polyline arc
const RING_OF_FIRE = [
  [-42, 173], [-20, 178], [-6, 152], [-8, 120], [1, 126],
  [14, 123], [24, 122], [35, 139], [45, 148], [55, 160],
  [54, -165], [60, -150], [46, -123], [35, -120], [19, -104],
  [9, -84], [-5, -80], [-20, -70], [-42, -73],
];

let map;
let basemapLayer;
let countriesLayer;
let refLinesGroup;
let graticuleGroup;
let climateBandsGroup;
const featureLayers = {};
let allMarkers = [];
let activeMarker = null;

function prefersReducedMotion() {
  return Boolean(window.REDUCED_MOTION) ||
    (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
}

document.addEventListener('DOMContentLoaded', () => {
  initMap();
  initLayerControls();
  loadCountries();

  const closeBtn = document.getElementById('panel-close');
  if (closeBtn) closeBtn.addEventListener('click', closeInfoPanel);

  // Support deep link e.g. /map?layer=volcanoes
  const params = new URLSearchParams(window.location.search);
  const preLayer = params.get('layer');
  if (preLayer) {
    const cb = document.querySelector(`.feat-toggle[data-feat="${preLayer}"]`);
    if (cb) {
      cb.checked = true;
      toggleFeatureLayer(preLayer, true);
      const panel = document.getElementById('layers-panel');
      const btn = document.getElementById('layers-toggle-btn');
      if (panel && btn) {
        panel.hidden = false;
        btn.setAttribute('aria-expanded', 'true');
      }
    }
  }
});

function initMap() {
  map = L.map('map', {
    center: [20, 10],
    zoom: 2,
    minZoom: 2,
    maxZoom: 10,
    zoomControl: false,
    worldCopyJump: true,
  });

  L.control.zoom({ position: 'bottomright' }).addTo(map);

  const activeTheme = document.documentElement.getAttribute('data-theme');
  const initialBm = activeTheme === 'dark' ? 'dark' : 'light';
  setBasemap(initialBm);

  countriesLayer = L.layerGroup().addTo(map);
  refLinesGroup = buildReferenceLines().addTo(map);
  graticuleGroup = buildGraticule();
  climateBandsGroup = buildClimateBands();

  map.on('click', () => closeInfoPanel());
  map.on('mousemove', e => updateCoordHud(e.latlng.lat, e.latlng.lng));
  updateCoordHud(20, 10);
}

function setBasemap(key) {
  const cfg = BASEMAPS[key] || BASEMAPS.light;
  if (basemapLayer) map.removeLayer(basemapLayer);
  basemapLayer = L.tileLayer(cfg.url, {
    attribution: cfg.attr,
    maxZoom: cfg.maxZoom,
  }).addTo(map);
  basemapLayer.bringToBack();
  document.querySelectorAll('.bm-btn').forEach(b => b.classList.toggle('active', b.dataset.bm === key));
}

function buildReferenceLines() {
  const g = L.layerGroup();
  const parallels = [
    { lat: 0, label: 'Equator (0°)', color: '#f59e0b', weight: 2.2, dash: null },
    { lat: 23.4366, label: 'Tropic of Cancer (23.44° N)', color: '#d97706', weight: 1.4, dash: '6,5' },
    { lat: -23.4366, label: 'Tropic of Capricorn (23.44° S)', color: '#d97706', weight: 1.4, dash: '6,5' },
    { lat: 66.5634, label: 'Arctic Circle (66.56° N)', color: '#38bdf8', weight: 1.4, dash: '6,5' },
    { lat: -66.5634, label: 'Antarctic Circle (66.56° S)', color: '#38bdf8', weight: 1.4, dash: '6,5' },
  ];
  parallels.forEach(p => {
    L.polyline([[p.lat, -180], [p.lat, 180]], {
      color: p.color, weight: p.weight, dashArray: p.dash, opacity: 0.85, interactive: false,
    }).addTo(g);
    L.marker([p.lat, -155], {
      interactive: false,
      icon: L.divIcon({ className: 'graticule-label', html: p.label, iconSize: [160, 14] }),
    }).addTo(g);
  });

  // Prime Meridian & International Date Line
  L.polyline([[-82, 0], [82, 0]], { color: '#ef4444', weight: 1.8, dashArray: '6,4', opacity: 0.85, interactive: false }).addTo(g);
  L.marker([58, 2], {
    interactive: false,
    icon: L.divIcon({ className: 'graticule-label', html: 'Prime Meridian (0°)', iconSize: [130, 14] }),
  }).addTo(g);

  L.polyline([[-82, 180], [82, 180]], { color: '#94a3b8', weight: 1.6, dashArray: '4,5', opacity: 0.8, interactive: false }).addTo(g);
  L.marker([58, -178], {
    interactive: false,
    icon: L.divIcon({ className: 'graticule-label', html: 'Date Line (180°)', iconSize: [120, 14] }),
  }).addTo(g);
  return g;
}

function buildGraticule() {
  const g = L.layerGroup();
  for (let lat = -75; lat <= 75; lat += 15) {
    if (lat === 0) continue;
    L.polyline([[lat, -180], [lat, 180]], { color: '#64748b', weight: 0.6, opacity: 0.4, interactive: false }).addTo(g);
  }
  for (let lng = -165; lng <= 165; lng += 15) {
    if (lng === 0) continue;
    L.polyline([[-82, lng], [82, lng]], { color: '#64748b', weight: 0.6, opacity: 0.4, interactive: false }).addTo(g);
    const hrs = Math.round(lng / 15);
    const lbl = hrs >= 0 ? `UTC+${hrs}` : `UTC${hrs}`;
    L.marker([4, lng], {
      interactive: false,
      icon: L.divIcon({ className: 'graticule-label', html: `${lng}° (${lbl})`, iconSize: [70, 12] }),
    }).addTo(g);
  }
  return g;
}

function buildClimateBands() {
  const g = L.layerGroup();
  // Tropical
  L.rectangle([[-23.4366, -180], [23.4366, 180]], { color: 'transparent', fillColor: '#f59e0b', fillOpacity: 0.11, interactive: false }).addTo(g);
  // Temperate
  L.rectangle([[23.4366, -180], [66.5634, 180]], { color: 'transparent', fillColor: '#22c55e', fillOpacity: 0.09, interactive: false }).addTo(g);
  L.rectangle([[-66.5634, -180], [-23.4366, 180]], { color: 'transparent', fillColor: '#22c55e', fillOpacity: 0.09, interactive: false }).addTo(g);
  // Polar
  L.rectangle([[66.5634, -180], [85, 180]], { color: 'transparent', fillColor: '#38bdf8', fillOpacity: 0.14, interactive: false }).addTo(g);
  L.rectangle([[-85, -180], [-66.5634, 180]], { color: 'transparent', fillColor: '#38bdf8', fillOpacity: 0.14, interactive: false }).addTo(g);
  return g;
}

function updateCoordHud(lat, lng) {
  const wrappedLng = ((((lng + 180) % 360) + 360) % 360) - 180;
  const latStr = `${Math.abs(lat).toFixed(2)}° ${lat >= 0 ? 'N' : 'S'}`;
  const lngStr = `${Math.abs(wrappedLng).toFixed(2)}° ${wrappedLng >= 0 ? 'E' : 'W'}`;
  let zone = 'Tropical';
  if (Math.abs(lat) > 66.5634) zone = 'Polar';
  else if (Math.abs(lat) > 23.4366) zone = 'Temperate';
  const offset = Math.round(wrappedLng / 15);
  const utcStr = offset >= 0 ? `Solar UTC+${offset}` : `Solar UTC${offset}`;

  document.getElementById('hud-lat').textContent = latStr;
  document.getElementById('hud-lng').textContent = lngStr;
  document.getElementById('hud-zone').textContent = zone;
  document.getElementById('hud-utc').textContent = utcStr;
}

function initLayerControls() {
  const btn = document.getElementById('layers-toggle-btn');
  const panel = document.getElementById('layers-panel');
  if (btn && panel) {
    btn.addEventListener('click', () => {
      const willOpen = panel.hidden;
      panel.hidden = !willOpen;
      btn.setAttribute('aria-expanded', willOpen ? 'true' : 'false');
    });
  }

  document.querySelectorAll('.bm-btn').forEach(b => {
    b.addEventListener('click', () => setBasemap(b.dataset.bm));
  });

  document.getElementById('lyr-ref-lines').addEventListener('change', e => {
    if (e.target.checked) refLinesGroup.addTo(map);
    else map.removeLayer(refLinesGroup);
  });
  document.getElementById('lyr-graticule').addEventListener('change', e => {
    if (e.target.checked) graticuleGroup.addTo(map);
    else map.removeLayer(graticuleGroup);
  });
  document.getElementById('lyr-climate-bands').addEventListener('change', e => {
    if (e.target.checked) climateBandsGroup.addTo(map);
    else map.removeLayer(climateBandsGroup);
  });
  document.getElementById('lyr-countries').addEventListener('change', e => {
    if (e.target.checked) countriesLayer.addTo(map);
    else map.removeLayer(countriesLayer);
  });

  document.querySelectorAll('.feat-toggle').forEach(cb => {
    cb.addEventListener('change', () => toggleFeatureLayer(cb.dataset.feat, cb.checked));
  });
}

function toggleFeatureLayer(featType, show) {
  if (!show) {
    if (featureLayers[featType] && map.hasLayer(featureLayers[featType])) {
      map.removeLayer(featureLayers[featType]);
    }
    return;
  }
  if (featureLayers[featType]) {
    featureLayers[featType].addTo(map);
    return;
  }
  fetch(`/api/features?type=${encodeURIComponent(featType)}`)
    .then(r => r.json())
    .then(fc => {
      const g = L.layerGroup();
      const color = FEATURE_COLORS[featType] || '#1e5f74';

      if (featType === 'volcanoes') {
        L.polyline(RING_OF_FIRE, { color: '#ef4444', weight: 2.2, dashArray: '6,5', opacity: 0.75 })
          .bindTooltip('Pacific Ring of Fire (approx.)').addTo(g);
      }

      (fc.features || []).forEach(f => {
        const [lng, lat] = f.geometry.coordinates;
        const p = f.properties || {};
        const m = L.circleMarker([lat, lng], {
          radius: 6, fillColor: color, color: '#ffffff', weight: 1.5, fillOpacity: 0.92,
        });
        const box = document.createElement('div');
        const title = document.createElement('strong');
        title.textContent = p.name || '';
        box.appendChild(title);
        if (p.subtitle || p.metric) {
          const meta = document.createElement('div');
          meta.style.fontSize = '11px';
          meta.style.color = '#475569';
          meta.textContent = [p.subtitle, p.metric].filter(Boolean).join(' · ');
          box.appendChild(meta);
        }
        if (p.description) {
          const desc = document.createElement('p');
          desc.style.fontSize = '11px';
          desc.style.margin = '4px 0 0';
          desc.textContent = p.description;
          box.appendChild(desc);
        }
        m.bindPopup(box);
        m.addTo(g);
      });

      featureLayers[featType] = g;
      g.addTo(map);
    })
    .catch(err => console.error('Feature overlay error:', err));
}

function loadCountries() {
  const status = document.getElementById('map-status');
  status.style.display = 'flex';
  fetch('/api/countries')
    .then(r => r.json())
    .then(countries => {
      status.style.display = 'none';
      if (!countries.length) return;
      buildMarkers(countries);
      buildFilters(countries);
      document.getElementById('stat-total').textContent = countries.length;
      const conts = new Set(countries.map(c => c.continent).filter(c => c && c !== 'Unknown'));
      document.getElementById('stat-conts').textContent = conts.size;
      initSearch(countries);
    })
    .catch(() => {
      status.textContent = 'Failed to load country data.';
    });
}

function getColor(continent) { return CONTINENT_COLORS[continent] || CONTINENT_COLORS['Unknown']; }
function getRadius(pop) { return (!pop || pop < 1000) ? 5 : Math.max(5, Math.min(18, (Math.log10(pop) - 3) * 2.1)); }
function fmtPop(n) {
  if (!n) return 'N/A';
  if (n >= 1e9) return (n / 1e9).toFixed(2) + 'B';
  if (n >= 1e6) return (n / 1e6).toFixed(1) + 'M';
  return n.toLocaleString();
}
function fmtArea(n) { return n ? n.toLocaleString(undefined, { maximumFractionDigits: 0 }) + ' km²' : 'N/A'; }

function buildMarkers(countries) {
  countries.forEach(c => {
    const color = getColor(c.continent);
    const radius = getRadius(c.population);
    const marker = L.circleMarker([c.lat, c.lng], {
      radius, fillColor: color, fillOpacity: 0.78, color: '#ffffff', weight: 1, opacity: 0.9,
    });
    marker._data = c;
    marker._radius = radius;
    marker._color = color;

    const tip = document.createElement('div');
    tip.className = 'gq-tip-inner';
    if (c.flag_svg) {
      const img = document.createElement('img');
      img.src = c.flag_svg; img.className = 'tip-flag'; img.alt = '';
      tip.appendChild(img);
    }
    const tdiv = document.createElement('div');
    const st = document.createElement('strong'); st.textContent = c.name; tdiv.appendChild(st);
    if (c.capital) {
      tdiv.appendChild(document.createElement('br'));
      const sm = document.createElement('small'); sm.textContent = c.capital; tdiv.appendChild(sm);
    }
    tip.appendChild(tdiv);
    marker.bindTooltip(tip, { direction: 'top', offset: L.point(0, -radius - 4), className: 'gq-tooltip' });

    marker.on('click', e => { L.DomEvent.stopPropagation(e); selectMarker(marker); });
    marker.addTo(countriesLayer);
    allMarkers.push(marker);
  });
}

function selectMarker(marker) {
  if (activeMarker && activeMarker !== marker) {
    activeMarker.setStyle({ fillOpacity: 0.78, weight: 1, color: '#ffffff' });
    activeMarker.setRadius(activeMarker._radius);
  }
  activeMarker = marker;
  marker.setStyle({ fillOpacity: 1, weight: 2.5, color: '#0f172a' });
  marker.setRadius(marker._radius + 4);
  showInfoPanel(marker._data);
  const targetZoom = Math.max(map.getZoom(), 4);
  if (prefersReducedMotion()) map.setView([marker._data.lat, marker._data.lng], targetZoom, { animate: false });
  else map.flyTo([marker._data.lat, marker._data.lng], targetZoom, { duration: 0.8 });
}

function closeInfoPanel() {
  document.getElementById('info-panel').classList.remove('open');
  if (activeMarker) {
    activeMarker.setStyle({ fillOpacity: 0.78, weight: 1, color: '#ffffff' });
    activeMarker.setRadius(activeMarker._radius);
    activeMarker = null;
  }
}

function showInfoPanel(c) {
  const body = document.getElementById('panel-body');
  body.innerHTML = '';
  const color = getColor(c.continent);
  if (c.flag_svg) {
    const img = document.createElement('img');
    img.src = c.flag_svg; img.className = 'panel-flag'; img.alt = `Flag of ${c.name}`;
    body.appendChild(img);
  }
  const nm = document.createElement('div'); nm.className = 'panel-name'; nm.textContent = c.name; body.appendChild(nm);
  const tag = document.createElement('span');
  tag.className = 'panel-continent-tag';
  tag.style.border = `1px solid ${color}`; tag.style.color = color;
  tag.textContent = c.continent;
  body.appendChild(tag);

  const stats = document.createElement('div'); stats.className = 'panel-stats';
  const add = (lbl, val) => {
    const r = document.createElement('div'); r.className = 'pstat';
    const l = document.createElement('div'); l.className = 'pstat-label'; l.textContent = lbl;
    const v = document.createElement('div'); v.className = 'pstat-val'; v.textContent = val;
    r.appendChild(l); r.appendChild(v); stats.appendChild(r);
  };
  if (c.capital) add('Capital', c.capital);
  if (c.population) add('Population', fmtPop(c.population));
  if (c.area) add('Land Area', fmtArea(c.area));
  add('Coordinates', `${Math.abs(c.lat).toFixed(2)}° ${c.lat >= 0 ? 'N' : 'S'}, ${Math.abs(c.lng).toFixed(2)}° ${c.lng >= 0 ? 'E' : 'W'}`);
  body.appendChild(stats);

  const a = document.createElement('a');
  a.href = c.url; a.className = 'panel-link-btn'; a.textContent = `Open ${c.name} Profile`;
  body.appendChild(a);
  document.getElementById('info-panel').classList.add('open');
}

function buildFilters(countries) {
  const conts = ['All', ...new Set(countries.map(c => c.continent).filter(Boolean).sort())];
  const wrap = document.getElementById('filter-wrap');
  wrap.innerHTML = '';
  conts.forEach(cont => {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'gq-filter' + (cont === 'All' ? ' active' : '');
    btn.textContent = cont;
    btn.addEventListener('click', () => {
      wrap.querySelectorAll('.gq-filter').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      closeInfoPanel();
      const vis = [];
      allMarkers.forEach(m => {
        const show = cont === 'All' || m._data.continent === cont;
        m.setStyle({ fillOpacity: show ? 0.78 : 0.08, opacity: show ? 0.9 : 0.12 });
        if (show) vis.push(m);
      });
      if (cont !== 'All' && vis.length) map.fitBounds(L.featureGroup(vis).getBounds().pad(0.25));
      else map.setView([20, 10], 2);
    });
    wrap.appendChild(btn);
  });
}

function initSearch(countries) {
  const input = document.getElementById('map-search-input');
  const results = document.getElementById('map-search-results');
  input.addEventListener('input', () => {
    const q = input.value.trim().toLowerCase();
    results.innerHTML = '';
    if (q.length < 2) { results.hidden = true; return; }
    const hits = countries.filter(c => c.name.toLowerCase().includes(q)).slice(0, 7);
    if (!hits.length) { results.hidden = true; return; }
    hits.forEach(c => {
      const btn = document.createElement('button');
      btn.type = 'button'; btn.className = 'sr-item';
      if (c.flag_svg) {
        const img = document.createElement('img'); img.src = c.flag_svg; img.className = 'sr-flag'; img.alt = '';
        btn.appendChild(img);
      }
      const nm = document.createElement('span'); nm.className = 'sr-name'; nm.textContent = c.name; btn.appendChild(nm);
      if (c.capital) {
        const cap = document.createElement('span'); cap.className = 'sr-cap'; cap.textContent = c.capital; btn.appendChild(cap);
      }
      btn.addEventListener('click', () => {
        const m = allMarkers.find(x => x._data.name === c.name);
        if (m) selectMarker(m);
        input.value = c.name; results.hidden = true;
      });
      results.appendChild(btn);
    });
    results.hidden = false;
  });
  document.addEventListener('click', e => {
    if (!e.target.closest('#map-search-wrap')) results.hidden = true;
  });
}
