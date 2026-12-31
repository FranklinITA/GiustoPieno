// La mappa nuova: globo 3D con MapLibre GL. Offre a index.html gli stessi comandi di Leaflet che la pagina usava gia'.
// Se il telefono non regge il 3D, o la libreria non arriva, si carica la mappa classica di prima.
(() => {
  const regge = () => { try { return !!document.createElement('canvas').getContext('webgl2') } catch { return false } };
  if (!window.maplibregl || location.search.includes('classica') || !regge()) {
    document.write('<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"><script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"><\/script>');
    return;
  }
  const CHIAVE = 'mappa_tema', CALMO = matchMedia('(prefers-reduced-motion: reduce)').matches;
  let tema = 'notte'; try { if (localStorage.getItem(CHIAVE) === 'giorno') tema = 'giorno' } catch {}
  const T = {
    notte: { terra: '#0c1528', acqua: '#040916', bosco: '#0d1f2c', citta: '#121d36', casa: '#22355f', vie: '#22335a', grandi: '#3d64ab', auto: '#ffb14a', alone: '#ff8a1f', scritte: '#eaf0ff', strade: '#9db2db', bordo: '#030712', confini: '#7cc0ff',
      foto: 'https://gibs.earthdata.nasa.gov/wmts/epsg3857/best/VIIRS_Black_Marble/default/2016-01-01/GoogleMapsCompatible_Level8/{z}/{y}/{x}.png', max: 8, firma: 'Luci notturne: <a href="https://earthdata.nasa.gov/gibs">NASA GIBS</a>', cielo: '#04060f', orizzonte: '#3f7dff' },
    giorno: { terra: '#f2f4f8', acqua: '#9fcdf3', bosco: '#cde7cc', citta: '#e6e9f1', casa: '#d3d8e4', vie: '#ffffff', grandi: '#ffffff', auto: '#ffae3d', alone: '#d97a00', scritte: '#141c30', strade: '#4a556e', bordo: '#ffffff', confini: '#5a6b91',
      foto: 'https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless_3857/default/g/{z}/{y}/{x}.jpg', max: 12, firma: '<a href="https://cloudless.eox.at">EOxCloudless</a> by <a href="https://eox.at">EOX IT Services GmbH</a> (Contains modified Copernicus Sentinel data 2016 &amp; 2017)', cielo: '#5aa9f5', orizzonte: '#dcefff' }
  };
  const zoom = (...a) => ['interpolate', ['exponential', 1.5], ['zoom'], ...a], dritto = (...a) => ['interpolate', ['linear'], ['zoom'], ...a];
  const uno = (k, ...v) => ['match', ['get', k], v, true, false], nome = ['coalesce', ['get', 'name:it'], ['get', 'name']];
  function stile() {
    const c = T[tema], V = (id, type, strato, resto) => ({ id, type, source: 'ofm', 'source-layer': strato, ...resto });
    const via = (id, filter, minzoom, colore, spesso, altro) => V(id, 'line', 'transportation', { minzoom, filter, layout: { 'line-cap': 'round', 'line-join': 'round' }, paint: { 'line-color': colore, 'line-width': spesso, ...altro } });
    const luogo = (id, filter, minzoom, maxzoom, grande, font) => V(id, 'symbol', 'place', { minzoom, maxzoom, filter, layout: { 'text-field': nome, 'text-font': [font || 'Noto Sans Regular'], 'text-size': grande, 'text-max-width': 8 }, paint: { 'text-color': c.scritte, 'text-halo-color': c.bordo, 'text-halo-width': 1.4 } });
    const grandi = uno('class', 'trunk', 'primary', 'secondary', 'tertiary'), auto = ['==', ['get', 'class'], 'motorway'];
    return {
      version: 8, projection: { type: 'globe' }, glyphs: 'https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf',
      sky: { 'sky-color': c.cielo, 'horizon-color': c.orizzonte, 'fog-color': c.terra, 'sky-horizon-blend': .6, 'horizon-fog-blend': .6, 'fog-ground-blend': .8, 'atmosphere-blend': dritto(0, 1, 5, 1, 7, 0) },
      light: { anchor: 'map', position: [1.5, 90, 80] },
      sources: { ofm: { type: 'vector', url: 'https://tiles.openfreemap.org/planet' }, foto: { type: 'raster', tiles: [c.foto], tileSize: 256, maxzoom: c.max, attribution: c.firma } },
      layers: [
        { id: 'terra', type: 'background', paint: { 'background-color': c.terra } },
        V('citta', 'fill', 'landuse', { filter: uno('class', 'residential', 'commercial', 'industrial', 'retail'), paint: { 'fill-color': c.citta } }),
        V('bosco', 'fill', 'landcover', { filter: uno('class', 'wood', 'grass'), paint: { 'fill-color': c.bosco, 'fill-opacity': .8 } }),
        V('acqua', 'fill', 'water', { filter: ['!=', ['get', 'brunnel'], 'tunnel'], paint: { 'fill-color': c.acqua } }),
        V('fiumi', 'line', 'waterway', { minzoom: 9, paint: { 'line-color': c.acqua, 'line-width': zoom(9, .8, 18, 8) } }),
        { id: 'foto', type: 'raster', source: 'foto', maxzoom: tema === 'notte' ? 9 : 11, paint: { 'raster-opacity': tema === 'notte' ? dritto(5.5, 1, 9, 0) : dritto(7, 1, 11, 0), 'raster-fade-duration': 200 } },
        V('confini', 'line', 'boundary', { filter: ['all', ['<=', ['get', 'admin_level'], 4], ['!=', ['get', 'maritime'], 1]], paint: { 'line-color': c.confini, 'line-width': ['match', ['get', 'admin_level'], 2, 1.4, .7], 'line-opacity': .55 } }),
        via('vie', uno('class', 'minor', 'service'), 12, c.vie, zoom(12, .6, 14, 2, 18, 13)),
        via('grandi_sotto', grandi, 11, tema === 'notte' ? c.bordo : '#c9d0de', zoom(11, 2.6, 14, 6, 18, 25)),
        via('grandi', grandi, 7, c.grandi, zoom(7, .5, 11, 1.6, 14, 4, 18, 21)),
        via('auto_alone', auto, 6, c.alone, zoom(6, 3, 11, 9, 14, 16, 18, 44), { 'line-blur': zoom(6, 3, 11, 7, 18, 18), 'line-opacity': tema === 'notte' ? .45 : .25 }),
        via('auto', auto, 5, c.auto, zoom(5, .6, 9, 1.8, 14, 5, 18, 24)),
        V('case', 'fill-extrusion', 'building', { minzoom: 14, filter: ['!=', ['get', 'hide_3d'], true], paint: { 'fill-extrusion-color': c.casa, 'fill-extrusion-height': dritto(14, 0, 15, ['coalesce', ['get', 'render_height'], 6]), 'fill-extrusion-base': dritto(14, 0, 15, ['coalesce', ['get', 'render_min_height'], 0]), 'fill-extrusion-opacity': .8 } }),
        V('nomi_strade', 'symbol', 'transportation_name', { minzoom: 13, filter: ['!=', ['get', 'class'], 'motorway'], layout: { 'symbol-placement': 'line', 'text-field': nome, 'text-font': ['Noto Sans Regular'], 'text-size': dritto(13, 11, 17, 14) }, paint: { 'text-color': c.strade, 'text-halo-color': c.bordo, 'text-halo-width': 1.3 } }),
        V('sigle', 'symbol', 'transportation_name', { minzoom: 8, filter: ['all', ['==', ['get', 'class'], 'motorway'], ['has', 'ref']], layout: { 'symbol-placement': 'line', 'symbol-spacing': 320, 'text-field': ['get', 'ref'], 'text-font': ['Noto Sans Bold'], 'text-size': 12, 'text-rotation-alignment': 'viewport' }, paint: { 'text-color': c.auto === '#ffae3d' ? '#8a4b00' : c.auto, 'text-halo-color': c.bordo, 'text-halo-width': 1.6 } }),
        luogo('quartieri', uno('class', 'suburb', 'neighbourhood', 'hamlet'), 13, 17, 12),
        luogo('paesi', ['==', ['get', 'class'], 'village'], 11, 16, 13),
        luogo('cittadine', ['==', ['get', 'class'], 'town'], 9, 16, dritto(9, 12, 14, 17)),
        luogo('grandi_citta', ['==', ['get', 'class'], 'city'], 4.5, 15, dritto(5, 12, 11, 20), 'Noto Sans Bold'),
        luogo('stati', ['==', ['get', 'class'], 'country'], 1.5, 6, dritto(2, 11, 5, 16), 'Noto Sans Bold')
      ]
    };
  }

  let ml, pronto = false, chiesto = false, n = 0; const ascolta = {}, linee = new Set, suona = k => (ascolta[k] || []).forEach(f => f());
  const sfondo = () => { const e = ml.getContainer(); e.classList.toggle('notte', tema === 'notte'); e.classList.toggle('giorno', tema === 'giorno') };
  const togli = l => { if (ml.getLayer(l.id)) ml.removeLayer(l.id); if (ml.getSource(l.id)) ml.removeSource(l.id) };
  const traccia = l => { if (!pronto) return; togli(l); const o = l.o;
    ml.addSource(l.id, { type: 'geojson', data: { type: 'Feature', properties: {}, geometry: { type: 'LineString', coordinates: l.g.map(p => [p[1], p[0]]) } } });
    const paint = { 'line-color': tema === 'notte' && o.color === '#2450f5' ? '#3f86ff' : o.color, 'line-width': o.weight || 3, 'line-opacity': o.opacity ?? 1 }; if (o.dashArray) paint['line-dasharray'] = o.dashArray.split(/[ ,]+/).map(x => x / (o.weight || 3));
    ml.addLayer({ id: l.id, type: 'line', source: l.id, layout: o.dashArray ? {} : { 'line-cap': 'round', 'line-join': 'round' }, paint }, ml.getLayer('nomi_strade') ? 'nomi_strade' : undefined) };

  // pulsanti: globo, vista in 3D, giorno e notte
  const ICONE = { globo: '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c5 5 5 13 0 18M12 3c-5 5-5 13 0 18"/></svg>', notte: '<svg viewBox="0 0 24 24" width="20" height="20" fill="currentColor" aria-hidden="true"><path d="M20 14.5A8.5 8.5 0 0 1 9.5 4 8.5 8.5 0 1 0 20 14.5z"/></svg>', giorno: '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M5 5l2 2M17 17l2 2M19 5l-2 2M7 17l-2 2"/></svg>' };
  class Pulsanti {
    onAdd() {
      const d = this.d = document.createElement('div'); d.className = 'maplibregl-ctrl maplibregl-ctrl-group';
      const b = (html, testo, f) => { const e = document.createElement('button'); e.type = 'button'; e.className = 'mpb'; e.innerHTML = html; e.setAttribute('aria-label', testo); e.title = testo; e.onclick = () => f(e); d.append(e); return e };
      let prima = null;
      b(ICONE.globo, 'Vedi il globo e torna indietro', () => { chiesto = true; if (ml.getZoom() > 3 || !prima) { prima = { center: ml.getCenter(), zoom: Math.max(4, ml.getZoom()) }; ml.flyTo({ center: [12.5, 38], zoom: 1, pitch: 0, bearing: 0, duration: 2500 }) } else { ml.flyTo({ ...prima, duration: 2500 }); prima = null } });
      const tre = b('<b>3D</b>', 'Vista inclinata in 3D', () => { const su = ml.getPitch() < 20; ml.easeTo({ pitch: su ? 60 : 0, bearing: su ? -20 : 0, zoom: su ? Math.max(ml.getZoom(), 15) : ml.getZoom(), duration: 900 }) });
      ml.on('pitchend', () => tre.setAttribute('aria-pressed', ml.getPitch() >= 20)); tre.setAttribute('aria-pressed', false);
      const etichetta = e => { const altro = tema === 'notte' ? 'giorno' : 'notte'; e.innerHTML = ICONE[altro]; e.title = altro === 'giorno' ? 'Mappa di giorno' : 'Mappa di notte'; e.setAttribute('aria-label', e.title) };
      etichetta(b('', '', e => { tema = tema === 'notte' ? 'giorno' : 'notte'; try { localStorage.setItem(CHIAVE, tema) } catch {} etichetta(e); sfondo(); pronto = false; ml.setStyle(stile(), { diff: false }) }));
      return d;
    }
    onRemove() { this.d.remove() }
  }

  const mappa = {
    setView([la, lo], z) {
      const casa = { center: [lo, la], zoom: z - (ml.getContainer().clientHeight < 420 ? 1.3 : .8) };
      if (CALMO) ml.jumpTo(casa);
      else { ml.jumpTo({ center: [-25, 28], zoom: .9 }); ml.once('style.load', () => setTimeout(() => { if (!chiesto) ml.flyTo({ ...casa, duration: 3800 }) }, 700)) }
      return mappa;
    },
    on(k, f) { (ascolta[k] ??= []).push(f); return mappa },
    getCenter: () => ml.getCenter(), getZoom: () => ml.getZoom() + 1,
    getBounds: () => { const b = ml.getBounds(); return { contains: ([la, lo]) => b.contains([lo, la]) } },
    latLngToLayerPoint: ([la, lo]) => ml.project([lo, la]),
    fitBounds(v, o = {}) {
      chiesto = true; const e = ml.getContainer(), W = e.clientWidth, H = e.clientHeight, [l, t] = o.paddingTopLeft || o.padding || [20, 20], [r, b] = o.paddingBottomRight || o.padding || [20, 20], kx = Math.min(1, W * .7 / (l + r)), ky = Math.min(1, H * .7 / (t + b));
      const la = v.map(p => p[0]), lo = v.map(p => p[1]);
      ml.fitBounds([[Math.min(...lo), Math.min(...la)], [Math.max(...lo), Math.max(...la)]], { padding: { left: l * kx, right: r * kx, top: t * ky, bottom: b * ky }, maxZoom: (o.maxZoom ?? 19) - 1, pitch: 0, bearing: 0, duration: ml.getZoom() < 7 ? 2600 : 900 });
      return mappa;
    }
  };
  const gruppo = () => { const g = { v: [], su: false, addTo() { if (!g.su) { g.su = true; g.v.forEach(x => x.metti()) } return g }, remove() { g.su = false; g.v.forEach(x => x.leva()); return g }, clearLayers() { if (g.su) g.v.forEach(x => x.leva()); g.v = []; return g }, piu(x) { g.v.push(x); if (g.su) x.metti() } }; return g };

  window.L = {
    map(id) {
      ml = new maplibregl.Map({ container: id, style: stile(), center: [12.3, 42.3], zoom: 2, minZoom: .5, maxZoom: 18, maxPitch: 70, attributionControl: false });
      sfondo(); ml.addControl(new maplibregl.AttributionControl({ compact: true, customAttribution: 'percorsi <a href="https://routing.openstreetmap.de/about.html">FOSSGIS</a>' }), 'bottom-right');
      ml.on('style.load', () => { pronto = true; linee.forEach(x => x.traccia()) });
      ml.on('moveend', () => { suona('zoomend'); suona('moveend') });
      // se le strade nuove non arrivano restano le strade classiche di OpenStreetMap
      let arrivate = false, manca = false;
      const ripiego = () => { if (arrivate || !manca || !pronto || ml.getSource('osm')) return; ml.addSource('osm', { type: 'raster', tiles: ['https://tile.openstreetmap.org/{z}/{x}/{y}.png'], tileSize: 256, maxzoom: 19, attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>' }); ml.addLayer({ id: 'osm', type: 'raster', source: 'osm', minzoom: 6 }, 'nomi_strade'); linee.forEach(x => x.traccia()) };
      ml.on('data', e => { if (e.sourceId === 'ofm' && e.tile) arrivate = true });
      ml.on('error', e => { console.warn('Mappa:', e.error?.message); if (e.sourceId === 'ofm') { manca = true; ripiego() } }); ml.on('style.load', ripiego);
      return mappa;
    },
    control: { zoom: () => ({ addTo() { ml.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right'); ml.addControl(new Pulsanti, 'top-right') } }) },
    tileLayer: () => ({ addTo() {} }), layerGroup: gruppo, divIcon: x => x,
    // colonne in 3D, una per provincia: [{la, lo, alta (da 0 a 1), colore, dato}]
    colonne(v, tocca) {
      const id = 'colonne', tappo = e => { const f = e.features?.[0]; if (f) tocca(v[f.properties.i].dato) }, mano = () => { ml.getCanvas().style.cursor = 'pointer' }, via = () => { ml.getCanvas().style.cursor = '' };
      const c = { id, traccia() { if (!pronto) return; togli(c);
          ml.addSource(id, { type: 'geojson', data: { type: 'FeatureCollection', features: v.map((x, i) => { const g = []; for (let k = 0; k <= 6; k++) { const a = k * Math.PI / 3; g.push([x.lo + Math.cos(a) * .13 / Math.cos(x.la * Math.PI / 180), x.la + Math.sin(a) * .13]) } return { type: 'Feature', properties: { i, h: 12000 + x.alta * 130000, c: x.colore }, geometry: { type: 'Polygon', coordinates: [g] } } }) } });
          ml.addLayer({ id, type: 'fill-extrusion', source: id, paint: { 'fill-extrusion-color': ['get', 'c'], 'fill-extrusion-height': ['get', 'h'], 'fill-extrusion-opacity': .92 } }) },
        addTo() { linee.add(c); c.traccia(); ml.on('click', id, tappo); ml.on('mouseenter', id, mano); ml.on('mouseleave', id, via); chiesto = true; ml.flyTo({ center: [12.4, 41.4], zoom: ml.getContainer().clientHeight < 460 ? 3.9 : 4.8, pitch: 50, bearing: -12, duration: 2600 }); return c },
        remove() { linee.delete(c); togli(c); ml.off('click', id, tappo); ml.off('mouseenter', id, mano); ml.off('mouseleave', id, via); via() } };
      return c;
    },
    polyline: (g, o) => { const l = { id: 'linea' + ++n, g, o, traccia: () => traccia(l), metti() { linee.add(l); traccia(l) }, leva() { linee.delete(l); togli(l) }, addTo(gr) { gr.piu(l); return l } }; return l },
    marker([la, lo], o) {
      const e = document.createElement('div'), [w, h] = o.icon.iconSize; e.innerHTML = o.icon.html; e.style.cssText = `width:${w}px;height:${h}px`;
      const f = document.createElement('div'); f.style.zIndex = Math.round((o.zIndexOffset || 0) + (90 - la) * 15); f.append(e);
      if (o.interactive === false) { f.style.pointerEvents = 'none'; f.setAttribute('aria-hidden', 'true') } else { f.style.cursor = 'pointer'; if (o.title) f.title = o.title }
      const s = new maplibregl.Marker({ element: f, anchor: 'center' }).setLngLat([lo, la]);
      const m = { metti() { s.addTo(ml); if (o.interactive === false) return; f.tabIndex = 0; f.setAttribute('role', 'button'); f.setAttribute('aria-label', o.alt || o.title || 'Punto sulla mappa') }, leva() { s.remove() },
        on(k, g) { if (k === 'click') { f.addEventListener('click', ev => { ev.stopPropagation(); g() }); f.addEventListener('keydown', ev => { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); g() } }) } return m }, addTo(gr) { gr.piu(m); return m } };
      return m;
    }
  };
})();
