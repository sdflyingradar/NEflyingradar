// Region panel, classic view (graphic): clouds H/M/L (oktas), wind ground / 5k ft (arrows on speed colour),
// then a time x height grid of expected climb (m/s) in hourly columns, cumulus as cloud icons.
// panelSVG(data, dayIndex) -> SVG string; panelText(data, dayIndex) -> HTML. data = data/region/sd.json

const PANEL_CLIMB = [[0, '#eeebf7'], [0.5, '#c3c8ee'], [1, '#94d2dc'], [1.5, '#9ddfa6'], [2, '#d4ea78'], [2.5, '#f7d45a'], [3, '#f5a25a'], [3.5, '#ec7363'], [4, '#d2457a']];   // climb m/s, cool to warm: lilac, periwinkle, teal, mint, lime, sun, tangerine, coral, rose
const PANEL_WIND = [[0, '#eef1f4'], [4, '#a6e3b3'], [9.5, '#f9eb87'], [15.5, '#f7bb7a'], [19, '#f08486'], [22.5, '#3a3f45']];   // over 36 km/h: dark (as the detailed chart's black, a touch softer)   // the detailed chart's wind colours, lighter
const pick = (scale, v) => { let c = scale[0][1]; for (const [k, col] of scale) if (v >= k - 1e-9) c = col; return c; };
const OKTA = ['#eef4fb', '#e3e7ec', '#d6dbe1', '#c6ccd3', '#b4bbc3', '#9fa7b0', '#8a929c', '#747c86', '#5f6670'];   // the same cloud shades as the detailed chart

// the models give hourly values, so the chart shows full hours only (HALF_HOURS adds made-up half-past columns,
// the mean of the two hours: off)
const HALF_HOURS = false;
// half-hour columns from hourly data: on the hour as forecast, half past = mean of the two hours
function halfHours(day) {
  const hrs = Object.keys(day.hours).map(Number).sort((a, b) => a - b);
  const cols = [];
  hrs.forEach((h, k) => {
    cols.push({ t: h, d: day.hours[h] });
    const n = hrs[k + 1];
    if (HALF_HOURS && n === h + 1) {
      const a = day.hours[h], b = day.hours[n], g = {};
      for (const z of new Set([...Object.keys(a.grid || {}), ...Object.keys(b.grid || {})])) {
        const va = (a.grid || {})[z], vb = (b.grid || {})[z];
        if (va === 'c' && vb === 'c') g[z] = 'c';
        else if (va === 'c' || vb === 'c') g[z] = typeof va === 'number' ? va : typeof vb === 'number' ? vb : 'c';
        else if (va != null && vb != null) g[z] = Math.round((va + vb)) / 2;
        else if (va != null || vb != null) g[z] = (va ?? vb) > 0.5 ? Math.round((va ?? vb)) / 2 : 0;
      }
      const mid = (x, y) => (x == null ? y : y == null ? x : (x + y) / 2);
      const wmid = (x, y) => (x && y && x[1] != null && y[1] != null ? [x[0], Math.round((x[1] + y[1]) / 2), x[2]] : x || y);
      cols.push({ t: h + 0.5, d: { grid: g, okta: (a.okta || [0, 0, 0]).map((v, i) => Math.round(mid(v, (b.okta || [])[i]))), rain_mm: mid(a.rain_mm, b.rain_mm), cu: mid(a.cu, b.cu), cape: mid(a.cape, b.cape), sfc: wmid(a.sfc, b.sfc), w5k: wmid(a.w5k, b.w5k) } });
    }
  });
  return cols;
}
const tlab = t => `${Math.floor(t) > 12 ? Math.floor(t) - 12 : Math.floor(t)}:${t % 1 ? '30' : '00'}`;

function panelSVG(data, di = 0) {
  const day = data.days[di];
  // compact (inside a radar site card, phone width): whole hours 9 am - 6 pm on a narrower canvas, so the text stays readable
  const cols = halfHours(day);
  const W = 1000, L = 74, R = 8, cw = (W - L - R) / cols.length;
  const INK = '#1f2328', MUTED = '#6b7280', GRID = '#dfe2e6', GRID2 = '#b9bec5';
  // rows: from the lowest used height to well above the highest (the open sky above is shown too)
  const zs = new Set();
  for (const c of cols) for (const z of Object.keys(c.d.grid || {})) zs.add(+z);
  const marks = data.marks || [];
  const zmin = data.floor_ft != null ? Math.max(0, Math.min(data.floor_ft, zs.size ? Math.min(...zs) : 1e9))
    : Math.max(500, (zs.size ? Math.min(...zs) : 2000) - 500);
  const zmax = Math.max(data.compact ? 4000 : 8000, (zs.size ? Math.max(...zs) : 6000) + 2500, ...marks.map(m => Math.ceil((m.ft + 1000) / 500) * 500));
  const rows = []; for (let z = zmax; z >= zmin; z -= 500) rows.push(z);
  const rh = 24, ch = 25;
  const nW = (data.windRows || [0, 0]).length;
  const yC = data.compact ? 34 : data.verdict ? 96 : 78, yW = yC + 3 * ch + 18, yG = yW + nW * ch + 22;
  const Hh = yG + rows.length * rh + 44;
  const X = k => L + k * cw, f = v => v.toFixed(1);
  const o = [];
  o.push(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${Hh}" font-family="Inter, Roboto, -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif" font-size="13" fill="${INK}">`);
  o.push(`<rect width="${W}" height="${Hh}" fill="#fff"/>`);
  // header (region, date, model + run on the right); compact (inside a radar site card): one quiet line
  const d = new Date(day.date + 'T12:00:00');
  if (data.compact) {
    const gen = new Date(data.generated.replace('Z', ':00Z'));
    o.push(`<text x="14" y="20" font-size="15" font-weight="700">${data.region || ''} <tspan font-weight="400" fill="${MUTED}">· region thermals</tspan></text>`);
    o.push(`<text x="${W - R}" y="20" text-anchor="end" font-size="13" font-style="italic" fill="${MUTED}">${day.model} · ${gen.toLocaleTimeString('en-US', { timeZone: 'America/Los_Angeles', hour: 'numeric', minute: '2-digit' })} PT</text>`);
  } else {
  o.push(`<text x="14" y="34" font-size="30" font-weight="800" letter-spacing="-.01em">${data.title || "SAN DIEGO"}</text>`);
  o.push(`<text x="15" y="56" font-size="17" fill="#374151">${d.toLocaleDateString('en-US', { weekday: 'short' })} ${d.toLocaleDateString('en-US', { month: '2-digit', day: '2-digit', year: 'numeric' })}</text>`);
  const gen = new Date(data.generated.replace('Z', ':00Z'));
  o.push(`<text x="${W - R}" y="54" text-anchor="end" font-size="15" font-style="italic" fill="#374151">${day.model} · ${gen.toLocaleDateString('en-US', { timeZone: 'America/Los_Angeles', month: '2-digit', day: '2-digit', year: 'numeric' })} ${gen.toLocaleTimeString('en-US', { timeZone: 'America/Los_Angeles', hour: 'numeric', minute: '2-digit' })} PT</text>`);
  }
  if (data.verdict && !data.compact) {
    const v = data.verdict;
    o.push(`<rect x="15" y="66" width="12" height="12" rx="6" fill="${v.color}" stroke="#374151" stroke-width=".8"/>`);
    o.push(`<text x="33" y="77" font-size="14.5" fill="${INK}"><tspan font-weight="700">Radar: ${v.site} ${v.score.toFixed(1).replace('.0', '')}/5 · ${v.label}</tspan>${v.why ? `<tspan fill="#6b7280"> · ${v.why}</tspan>` : ''}</text>`);
  }
  const side = (y0, h, t) => o.push(`<text x="16" y="${f(y0 + h / 2)}" transform="rotate(-90 16 ${f(y0 + h / 2)})" text-anchor="middle" font-size="14" font-weight="700">${t}</text>`);
  // clouds
  side(yC, 3 * ch, 'Clouds');
  ['H', 'M', 'L'].forEach((lab, r) => {
    const y = yC + r * ch;
    o.push(`<text x="${L - 22}" y="${y + 17}" text-anchor="middle" font-size="14">${lab}</text>`);
    cols.forEach((c, k) => {
      const ok = Math.max(0, Math.min(8, (c.d.okta || [0, 0, 0])[2 - r] || 0));
      o.push(`<rect x="${f(X(k))}" y="${y}" width="${f(cw)}" height="${ch}" fill="${OKTA[ok]}" stroke="#fff" stroke-width="1.5"/>`);
      if (ok) o.push(`<text x="${f(X(k) + cw / 2)}" y="${y + 17}" text-anchor="middle" font-size="13" fill="${ok >= 6 ? '#f3f4f6' : INK}">${ok}/8</text>`);
    });
    o.push(`<path d="M${L} ${y + ch}H${W - R}" stroke="${GRID}" stroke-width=".8"/>`);
  });
  // wind: ground and 5k ft; arrow shows where the wind blows, colour = speed (mph on tap)
  side(yW, nW * ch, 'Wind');
  const WROWS = data.windRows || [['5k', 'w5k', '5,000 ft'], ['G', 'sfc', 'ground (10 m)']];
  WROWS.forEach(([lab, key, name], r) => {
    const y = yW + r * ch;
    /* the row's symbol: wind aloft (wind + two tiny birds) or launch wind (wind onto a little mountain), as on the site cards */
    const icon = key === 'sfc'
      ? '<path d="M8.5 13.2 L13.6 4.6 L15.6 7.6 L16.8 6.2 L19.6 13.2 Z" fill="#475467" opacity=".55"/><g fill="none" stroke="#475467" stroke-width="1.3" stroke-linecap="round"><path d="M1 6.6 H8.6 a1.7 1.7 0 1 0 -1.7 -1.7"/><path d="M2.2 9.8 H10"/></g>'
      : '<g fill="none" stroke="#475467" stroke-width="1.3" stroke-linecap="round"><path d="M1 6.5 H9.5 a1.8 1.8 0 1 0 -1.8 -1.8"/><path d="M2.5 9.8 H11.5 a1.6 1.6 0 1 1 -1.6 1.6"/><path d="M12.6 4 q1 -1.3 2 0 q1 -1.3 2 0" stroke-width="1"/><path d="M15.4 7.6 q.8 -1 1.6 0 q.8 -1 1.6 0" stroke-width="1"/></g>';
    o.push(`<g transform="translate(${L - 38} ${y + 3}) scale(1.35)"><title>${name}</title>${icon}</g>`);
    cols.forEach((c, k) => {
      const w = c.d[key];
      if (!w || w[1] == null) return;
      o.push(`<g><title>${name}: ${w[1]} mph${w[2] && w[2] > w[1] + 2 ? ' gusts ' + w[2] : ''} from ${w[0]}°</title><rect x="${f(X(k))}" y="${y}" width="${f(cw)}" height="${ch}" fill="${pick(PANEL_WIND, w[1])}" stroke="#fff" stroke-width="1.5"/>`);
      if (w[0] != null && w[1] >= 1) o.push(`<g transform="translate(${f(X(k) + cw / 2)} ${f(y + ch / 2)}) rotate(${(w[0] + 180) % 360})"><path d="M0 -8.5 L5 7.5 L0 4.2 L-5 7.5 Z" fill="${w[1] < 4 ? '#9aa3ad' : '#fff'}" stroke="${w[1] < 4 ? '#9aa3ad' : '#4b5563'}" stroke-width=".9" stroke-linejoin="round"/></g>`);
      o.push('</g>');
    });
  });
  // height grid
  side(yG, rows.length * rh, 'Altitude (ft)');
  rows.forEach((z, r) => {
    const y = yG + r * rh;
    o.push(`<path d="M${L} ${y}H${W - R}" stroke="${z % 2000 === 0 ? GRID2 : GRID}" stroke-width="${z % 2000 === 0 ? 1.2 : .8}"/>`);
    o.push(`<text x="${L - 8}" y="${y + 5}" text-anchor="end" font-size="13">${z.toLocaleString('en-US')}</text>`);
  });
  const yB = yG + rows.length * rh;
  o.push(`<path d="M${L} ${yB}H${W - R}" stroke="${GRID2}"/>`);
  cols.forEach((c, k) => o.push(`<path d="M${f(X(k))} ${yG}V${yB}" stroke="${GRID}" stroke-width=".8"/>`));
  o.push(`<path d="M${W - R} ${yG}V${yB}" stroke="${GRID}" stroke-width=".8"/>`);
  // cumulus shaded like the detailed chart: the more of the sky they cover, the greyer
  const cuShade = (c) => { const cu = c.d.cu || 0; return cu >= 0.7 ? '#b4bbc3' : cu >= 0.4 ? '#cdd2d8' : '#e3e6ea'; };
  const cloud = (cx, cy, fill = '#e3e6ea') => `<g transform="translate(${f(cx)} ${f(cy)})"><path d="M-10 6 H10 a5.2 5.2 0 0 0 .6-10.3 a7.2 7.2 0 0 0-13.6-2.4 a5.4 5.4 0 0 0-7.6 5 a3.9 3.9 0 0 0 0 7.7 z" fill="${fill}" stroke="#111" stroke-width="1.6" stroke-linejoin="round"/></g>`;
  // rain: the clouds get a drop (two when it pours, a flash with thunderstorms); rain without cumulus: one cloud on top
  const drop = (cx, cy) => `<path d="M${f(cx)} ${f(cy - 3.6)} l-2.6 4.4 a2.9 2.9 0 1 0 5.2 0 z" fill="#2563eb" stroke="#fff" stroke-width=".7"/>`;
  const rainy = (c, cx, cy) => {
    const mm = c.d.rain_mm || 0;
    if (mm < 0.2) return '';
    if (mm >= 0.3 && (c.d.cape || 0) >= 800) return `<path d="M${f(cx + 8)} ${f(cy + 1)} l-3.4 5 h2.6 l-1.8 4.6 5.2-6.2 h-2.6 l1.8-3.4z" fill="#f6b51e" stroke="#111" stroke-width=".6" stroke-linejoin="round"/>`;
    return mm >= 1 ? drop(cx + 6, cy + 7) + drop(cx + 11, cy + 4) : drop(cx + 9, cy + 6);
  };
  cols.forEach((c, k) => {
    const g = c.d.grid || {};
    if ((c.d.rain_mm || 0) >= 0.2 && !Object.values(g).includes('c')) {
      const tops = Object.keys(g).map(Number).filter(z => typeof g[String(z)] === 'number' && g[String(z)] > 0);
      // the cell just above the lift; with no lift, at the day's usual cloud level
      const ztop = tops.length ? Math.max(...tops) : Math.max(...cols.flatMap(cc => Object.entries(cc.d.grid || {}).filter(([, v]) => v === 'c').map(([z]) => +z)), -1e9) - 500;
      const r = rows.indexOf(ztop) - 1;
      const y = yG + (r - 1) * rh;
      if (r >= 1) o.push(cloud(X(k) + cw / 2, y + rh / 2 + 1, OKTA[Math.max(3, Math.min(8, (c.d.okta || [0])[0] || 0))]) + rainy(c, X(k) + cw / 2, y + rh / 2 + 1));
    }
    rows.forEach((z, r) => {
      const v = g[String(z)];
      if (v == null) return;
      const y = yG + (r - 1) * rh;            // a cell sits between its height line and the one above
      if (y < yG) return;
      if (v === 'c') { o.push(cloud(X(k) + cw / 2, y + rh / 2 + 1, cuShade(c)) + rainy(c, X(k) + cw / 2, y + rh / 2 + 1)); return; }
      o.push(`<rect x="${f(X(k) + 1)}" y="${y + 1}" width="${f(cw - 2)}" height="${rh - 2}" rx="1.5" fill="${pick(PANEL_CLIMB, v)}"/>`);
      o.push(`<text x="${f(X(k) + cw / 2)}" y="${y + rh / 2 + 4.5}" text-anchor="middle" font-size="12.5" fill="${v >= 4 ? '#fff' : INK}">${v.toFixed(1)}</text>`);
    });
  });
  // the site's flying window and glass-off (radar card): dashed outlines behind the grid; on short winter days
  // they run into each other, then one outline covers both
  const span = w => (w && w.length === 2 ? [w[0], w[1] + 1] : null);   // [10, 12] = 10:00-13:00
  let wins = [];
  const fw = span(data.win), gw = span(data.gwin);
  if (fw && gw && gw[0] <= fw[1]) wins = [[Math.min(fw[0], gw[0]), Math.max(fw[1], gw[1]), 'flying window → glass-off', '#c26a24']];
  else wins = [fw && [fw[0], fw[1], 'flying window', '#c26a24'], gw && [gw[0], gw[1], 'glass-off', '#7c5cc4']].filter(Boolean);
  wins.forEach(([t0, t1, lab, col]) => {
    const ks = cols.map((c, k) => (c.t >= t0 && c.t < t1 ? k : -1)).filter(k => k >= 0);
    if (!ks.length) return;
    const x0 = X(ks[0]), x1 = X(ks[ks.length - 1] + 1);
    o.push(`<rect x="${f(x0)}" y="${yG}" width="${f(x1 - x0)}" height="${f(yB - yG)}" fill="none" stroke="${col}" stroke-width="2" stroke-dasharray="2 4" rx="3" opacity=".75"/>`);
    o.push(`<text x="${f((x0 + x1) / 2)}" y="${yG - 5}" text-anchor="middle" font-size="11.5" font-weight="600" fill="${col}">${lab}</text>`);
  });
  // quiet reference lines: the region's launches, or its peak (close ones share one label, at the right where evenings are empty)
  const ms = marks.filter(m => m.ft >= zmin && m.ft <= zmax).sort((p, q) => p.ft - q.ft);
  const yOf = ft => yG + (zmax - ft) / 500 * rh;
  ms.forEach(m => o.push(`<path d="M${L} ${f(yOf(m.ft))}H${W - R}" stroke="#b5651d" stroke-width="1.2" stroke-dasharray="6 5" opacity=".55"/>`));
  const groups = [];
  ms.forEach(m => { const g = groups[groups.length - 1]; if (g && m.ft - g[g.length - 1].ft < 300) g.push(m); else groups.push([m]); });
  groups.forEach(g => {
    const lab = g.map(m => `${m.kind === 'peak' ? '▲ ' : ''}${m.name} ${m.ft.toLocaleString('en-US')}'`).join(' · ');
    o.push(`<text x="${W - R - 6}" text-anchor="end" y="${f(yOf(g[g.length - 1].ft) - 4)}" font-size="11" font-weight="600" fill="#9a5418" opacity=".85" paint-order="stroke" stroke="#fff" stroke-width="3" stroke-linejoin="round">${lab}</text>`);
  });
  // time axis (labels on the grid lines, every hour)
  cols.forEach((c, k) => { if (c.t % 1 === 0) o.push(`<text x="${f(X(k))}" y="${yB + 18}" text-anchor="middle" font-size="13">${tlab(c.t)}${c.t === 12 ? '' : ''}</text>`); });
  o.push(`<text x="${f((L + W - R) / 2)}" y="${yB + 36}" text-anchor="middle" font-size="13" font-weight="700">Time (ET)</text>`);
  // colour keys: wind bottom left, climb bottom right (chartKeys lives in panel2.js; a plain row if it is missing)
  if (typeof chartKeys === 'function') chartKeys(o, { L, Rx: W - R, y: yB + 27, wind: PANEL_WIND, lift: PANEL_CLIMB, INK, MUTED });
  o.push('</svg>');
  return o.join('\n');
}

// Text view: one line per hour
function panelText(data, di = 0) {
  const day = data.days[di];
  const hrs = Object.keys(day.hours).map(Number).sort((a, b) => a - b);
  const dir = a => (a == null ? '' : ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'][Math.round(a / 45) % 8]);
  const hl = h => (h === 12 ? '12 pm' : h > 12 ? `${h - 12} pm` : `${h} am`);
  const rowsH = hrs.map(h => {
    const x = day.hours[h];
    const cl = x.climb > 0.05 ? `${x.climb.toFixed(1)} m/s to ${x.top_ft.toLocaleString('en-US')} ft` : 'no usable thermals';
    const cu = x.cu >= 0.4 && x.base_ft ? `cumulus ${x.base_ft.toLocaleString('en-US')} ft` : 'blue';
    const w = `ground ${dir(x.sfc[0])} ${x.sfc[1] ?? '–'}${x.sfc[2] && x.sfc[2] > x.sfc[1] + 2 ? 'g' + x.sfc[2] : ''}, 5k ${dir(x.w5k[0])} ${x.w5k[1] ?? '–'} mph`;
    return `<tr><td>${hl(h)}</td><td><span class="sw" style="background:${pick(PANEL_CLIMB, Math.round(x.climb * 2) / 2)}"></span>${cl}</td><td>${cu}</td><td>${w}</td><td>${x.t_f}°F</td></tr>`;
  }).join('');
  return `<table class="tt"><thead><tr><th>Time</th><th>Thermals</th><th>Clouds</th><th>Wind</th><th>Temp</th></tr></thead><tbody>${rowsH}</tbody></table>`;
}

if (typeof module !== 'undefined') module.exports = { panelSVG, panelText, halfHours };
