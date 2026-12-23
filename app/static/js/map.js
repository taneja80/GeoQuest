/* ===================================================
   GeoQuest — Interactive World Map (Safe DOM + Reduced Motion)
   =================================================== */

const CONTINENT_COLORS = {
  'Africa':        '#f59e0b',
  'Asia':          '#22d3ee',
  'Europe':        '#818cf8',
  'North America': '#4ade80',
  'South America': '#c084fc',
  'Oceania':       '#fb923c',
  'Antarctica':    '#94a3b8',
  'Unknown':       '#6b7280',
};

const CONTINENT_EMOJIS = {
  'Africa': '🌍', 'Asia': '🏯', 'Europe': '🗼',
  'North America': '🗽', 'South America': '🌿',
  'Oceania': '🦘', 'Antarctica': '🧊',
};

let map;
let allMarkers = [];
let activeMarker = null;

function prefersReducedMotion() {
  return Boolean(window.REDUCED_MOTION) ||
    (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
}

document.addEventListener('DOMContentLoaded', () => {
  initMap();
  loadCountries();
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

  const isLight = document.documentElement.getAttribute('data-theme') === 'light';
  const tileUrl = isLight
    ? 'https://{s}.basemaps.cartocdn.com/light_nolabels/{z}/{x}/{y}{r}.png'
    : 'https://{s}.basemaps.cartocdn.com/dark_nolabels/{z}/{x}/{y}{r}.png';

  L.tileLayer(tileUrl, {
    attribution:
      '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> ' +
      '&copy; <a href="https://carto.com/attributions">CARTO</a>',
    subdomains: 'abcd',
    maxZoom: 19,
  }).addTo(map);

  map.on('click', () => closeInfoPanel());
}

function loadCountries() {
  setLoading(true);
  fetch('/api/countries')
    .then(r => r.json())
    .then(countries => {
      setLoading(false);
      if (!countries.length) {
        const st = document.getElementById('map-status');
        st.style.display = 'flex';
        st.textContent = 'No country data found. Run flask update-data first.';
        return;
      }
      buildMarkers(countries);
      buildFilters(countries);
      buildLegend();
      updateStatBar(countries);
      initSearch(countries);
    })
    .catch(err => {
      setLoading(false);
      console.error('Map load error:', err);
      const st = document.getElementById('map-status');
      st.style.display = 'flex';
      st.textContent = 'Failed to load country data.';
    });
}

function getColor(continent) {
  return CONTINENT_COLORS[continent] || CONTINENT_COLORS['Unknown'];
}

function getRadius(pop) {
  if (!pop || pop < 1000) return 5;
  return Math.max(5, Math.min(22, (Math.log10(pop) - 3) * 2.4));
}

function fmtPop(n) {
  if (!n) return 'N/A';
  if (n >= 1e9) return (n / 1e9).toFixed(2) + 'B';
  if (n >= 1e6) return (n / 1e6).toFixed(1) + 'M';
  if (n >= 1e3) return Math.round(n / 1e3) + 'K';
  return String(n);
}

function fmtArea(n) {
  if (!n) return 'N/A';
  return n.toLocaleString(undefined, { maximumFractionDigits: 0 }) + ' km²';
}

function setLoading(on) {
  document.getElementById('map-status').style.display = on ? 'flex' : 'none';
}

function buildTooltipNode(c) {
  const wrap = document.createElement('div');
  wrap.className = 'gq-tip-inner';
  if (c.flag_svg) {
    const img = document.createElement('img');
    img.src = c.flag_svg;
    img.className = 'tip-flag';
    img.alt = '';
    wrap.appendChild(img);
  }
  const textDiv = document.createElement('div');
  const strong = document.createElement('strong');
  strong.textContent = c.name;
  textDiv.appendChild(strong);
  if (c.capital) {
    textDiv.appendChild(document.createElement('br'));
    const small = document.createElement('small');
    small.textContent = `🏙️ ${c.capital}`;
    textDiv.appendChild(small);
  }
  wrap.appendChild(textDiv);
  return wrap;
}

function buildMarkers(countries) {
  countries.forEach(country => {
    const color = getColor(country.continent);
    const radius = getRadius(country.population);
    const marker = L.circleMarker([country.lat, country.lng], {
      radius,
      fillColor: color,
      fillOpacity: 0.82,
      color,
      weight: 1.5,
      opacity: 0.95,
    });
    marker._data = country;
    marker._radius = radius;
    marker._color = color;

    marker.bindTooltip(buildTooltipNode(country), {
      direction: 'top',
      offset: L.point(0, -radius - 6),
      className: 'gq-tooltip',
      sticky: false,
    });

    marker.on('mouseover', function() {
      if (this !== activeMarker) {
        this.setStyle({ fillOpacity: 1, weight: 2.5 });
        this.setRadius(radius + 4);
      }
    });
    marker.on('mouseout', function() {
      if (this !== activeMarker) {
        this.setStyle({ fillOpacity: 0.82, weight: 1.5 });
        this.setRadius(radius);
      }
    });
    marker.on('click', function(e) {
      L.DomEvent.stopPropagation(e);
      selectMarker(this);
    });
    marker.addTo(map);
    allMarkers.push(marker);
  });
}

function selectMarker(marker) {
  if (activeMarker && activeMarker !== marker) {
    const prev = activeMarker;
    prev.setStyle({ fillOpacity: 0.82, weight: 1.5, color: prev._color });
    prev.setRadius(prev._radius);
  }
  activeMarker = marker;
  marker.setStyle({ fillOpacity: 1, weight: 3, color: '#ffffff' });
  marker.setRadius(marker._radius + 5);
  showInfoPanel(marker._data);

  const targetZoom = Math.max(map.getZoom(), 4);
  if (prefersReducedMotion()) {
    map.setView([marker._data.lat, marker._data.lng], targetZoom, { animate: false });
  } else {
    map.flyTo([marker._data.lat, marker._data.lng], targetZoom, { duration: 0.9, easeLinearity: 0.4 });
  }
}

function deselectMarker() {
  if (activeMarker) {
    activeMarker.setStyle({ fillOpacity: 0.82, weight: 1.5, color: activeMarker._color });
    activeMarker.setRadius(activeMarker._radius);
    activeMarker = null;
  }
}

function makeStatRow(icon, label, value) {
  const row = document.createElement('div');
  row.className = 'pstat';
  const ic = document.createElement('div');
  ic.className = 'pstat-icon';
  ic.textContent = icon;
  const info = document.createElement('div');
  const lbl = document.createElement('div');
  lbl.className = 'pstat-label';
  lbl.textContent = label;
  const val = document.createElement('div');
  val.className = 'pstat-val';
  val.textContent = value;
  info.appendChild(lbl);
  info.appendChild(val);
  row.appendChild(ic);
  row.appendChild(info);
  return row;
}

function showInfoPanel(c) {
  const panel = document.getElementById('info-panel');
  const body = document.getElementById('panel-body');
  const color = getColor(c.continent);
  const emoji = CONTINENT_EMOJIS[c.continent] || '🌍';

  body.innerHTML = '';

  const flagWrap = document.createElement('div');
  flagWrap.className = 'panel-flag-wrap';
  if (c.flag_svg) {
    const img = document.createElement('img');
    img.src = c.flag_svg;
    img.className = 'panel-flag';
    img.alt = `Flag of ${c.name}`;
    flagWrap.appendChild(img);
  } else {
    const ph = document.createElement('div');
    ph.className = 'panel-flag-ph';
    ph.textContent = '🌐';
    flagWrap.appendChild(ph);
  }
  body.appendChild(flagWrap);

  const nameEl = document.createElement('div');
  nameEl.className = 'panel-name';
  nameEl.textContent = c.name;
  body.appendChild(nameEl);

  const tag = document.createElement('span');
  tag.className = 'panel-continent-tag';
  tag.style.background = `${color}22`;
  tag.style.color = color;
  tag.style.border = `1px solid ${color}44`;
  tag.textContent = `${emoji} ${c.continent}`;
  body.appendChild(tag);

  const stats = document.createElement('div');
  stats.className = 'panel-stats';
  if (c.capital) stats.appendChild(makeStatRow('🏙️', 'Capital', c.capital));
  if (c.population) stats.appendChild(makeStatRow('👥', 'Population', fmtPop(c.population)));
  if (c.area) stats.appendChild(makeStatRow('📐', 'Area', fmtArea(c.area)));
  body.appendChild(stats);

  const link = document.createElement('a');
  link.href = c.url;
  link.className = 'panel-link-btn';
  link.textContent = `Explore ${c.name} →`;
  body.appendChild(link);

  panel.classList.add('open');
}

function closeInfoPanel() {
  document.getElementById('info-panel').classList.remove('open');
  deselectMarker();
}

function buildFilters(countries) {
  const continents = ['All', ...new Set(countries.map(c => c.continent).filter(Boolean).sort())];
  const wrap = document.getElementById('filter-wrap');
  wrap.innerHTML = '';

  continents.forEach(cont => {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'gq-filter' + (cont === 'All' ? ' active' : '');
    btn.dataset.continent = cont;
    if (cont !== 'All') {
      const color = getColor(cont);
      btn.style.borderColor = `${color}55`;
      btn.style.color = color;
    }
    btn.textContent = `${CONTINENT_EMOJIS[cont] || ''} ${cont}`.trim();
    wrap.appendChild(btn);
  });

  wrap.addEventListener('click', e => {
    const btn = e.target.closest('.gq-filter');
    if (!btn) return;
    wrap.querySelectorAll('.gq-filter').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    applyFilter(btn.dataset.continent);
  });
}

function applyFilter(continent) {
  closeInfoPanel();
  allMarkers.forEach(m => {
    const visible = continent === 'All' || m._data.continent === continent;
    m.setStyle({ fillOpacity: visible ? 0.82 : 0.06, opacity: visible ? 0.95 : 0.15 });
  });

  if (continent !== 'All') {
    const visible = allMarkers.filter(m => m._data.continent === continent);
    if (visible.length) {
      const group = L.featureGroup(visible);
      if (prefersReducedMotion()) {
        map.fitBounds(group.getBounds().pad(0.3), { animate: false });
      } else {
        map.flyToBounds(group.getBounds().pad(0.3), { duration: 1.1 });
      }
    }
  } else {
    if (prefersReducedMotion()) {
      map.setView([20, 10], 2, { animate: false });
    } else {
      map.flyTo([20, 10], 2, { duration: 1.0 });
    }
  }
}

function buildLegend() {
  const wrap = document.getElementById('legend-wrap');
  wrap.innerHTML = '';
  Object.entries(CONTINENT_COLORS)
    .filter(([k]) => k !== 'Unknown')
    .forEach(([cont, color]) => {
      const item = document.createElement('div');
      item.className = 'leg-item';
      const dot = document.createElement('span');
      dot.className = 'leg-dot';
      dot.style.background = color;
      dot.style.boxShadow = `0 0 6px ${color}88`;
      const lbl = document.createElement('span');
      lbl.className = 'leg-label';
      lbl.textContent = cont;
      item.appendChild(dot);
      item.appendChild(lbl);
      wrap.appendChild(item);
    });
}

function updateStatBar(countries) {
  document.getElementById('stat-total').textContent = countries.length;
  const conts = new Set(countries.map(c => c.continent).filter(c => c && c !== 'Unknown'));
  document.getElementById('stat-conts').textContent = conts.size;
}

function initSearch(countries) {
  const input = document.getElementById('map-search-input');
  const results = document.getElementById('map-search-results');

  input.addEventListener('input', () => {
    const q = input.value.trim().toLowerCase();
    results.innerHTML = '';
    if (q.length < 2) {
      results.hidden = true;
      return;
    }
    const hits = countries.filter(c => c.name.toLowerCase().includes(q)).slice(0, 7);
    if (!hits.length) {
      results.hidden = true;
      return;
    }
    hits.forEach(c => {
      const item = document.createElement('button');
      item.type = 'button';
      item.className = 'sr-item';
      item.dataset.name = c.name;
      if (c.flag_svg) {
        const img = document.createElement('img');
        img.src = c.flag_svg;
        img.className = 'sr-flag';
        img.alt = '';
        item.appendChild(img);
      } else {
        const ph = document.createElement('span');
        ph.className = 'sr-flag-ph';
        ph.textContent = '🌐';
        item.appendChild(ph);
      }
      const nm = document.createElement('span');
      nm.className = 'sr-name';
      nm.textContent = c.name;
      item.appendChild(nm);
      if (c.capital) {
        const cap = document.createElement('span');
        cap.className = 'sr-cap';
        cap.textContent = c.capital;
        item.appendChild(cap);
      }
      results.appendChild(item);
    });
    results.hidden = false;
  });

  results.addEventListener('click', e => {
    const item = e.target.closest('.sr-item');
    if (!item) return;
    const marker = allMarkers.find(m => m._data.name === item.dataset.name);
    if (marker) selectMarker(marker);
    input.value = item.dataset.name;
    results.hidden = true;
  });

  document.addEventListener('click', e => {
    if (!e.target.closest('#map-search-wrap')) results.hidden = true;
  });

  input.addEventListener('keydown', e => {
    if (e.key === 'Escape') {
      results.hidden = true;
      input.blur();
    }
  });
}
