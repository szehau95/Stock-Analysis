/* Drawings for the dotcom-vs-AI report. Every value comes from the page's datasets. */
(function () {
  'use strict';
  const S = (window.DVA = window.DVA || {});
  const pick0 = (id, dflt) => { const n = document.getElementById(id); return n && n.value ? n.value : dflt; };
  S.state = { twin: pick0('ctl-twin', 'best'), align: pick0('ctl-align', 'fit'), index: pick0('ctl-index', 'IXIC'), fit: pick0('ctl-fit', '1') };

  const FOCUS = ['NVDA', 'MU', '000660.KS', 'SNDK', '005930.KS', 'WDC', 'STX', '285A.T'];
  const BUCKETS = ['Compute', 'Memory/Storage', 'Networking/Optical', 'Servers/EMS', 'Semicap', 'Power/DC infra', 'Hyperscale/Cloud', 'Software/Apps'];
  const TWINS = ['CSCO', 'YHOO', 'QCOM', 'SUNW', 'JDSU'];
  const enc = encodeURIComponent;

  // ---------- formatting
  const parseDay = d3.utcParse('%Y-%m-%d');
  const fmtDay = d3.utcFormat('%b %-d, %Y');
  const isoDay = d3.utcFormat('%Y-%m-%d');
  const ok = (v) => v !== null && v !== undefined && v !== '' && Number.isFinite(+v);
  const signed = (v, dp) => (+v > 0 ? '+' : +v < 0 ? '-' : '') + Math.abs(+v).toFixed(dp);
  const F = {
    text: (v) => (v === null || v === undefined || v === '' ? '—' : String(v)),
    date: (v) => { if (!v) return '—'; const d = parseDay(String(v).slice(0, 10)); return d ? fmtDay(d) : String(v); },
    mult: (v) => { if (!ok(v)) return '—'; const x = +v; return x.toFixed(x >= 100 ? 0 : x >= 10 ? 1 : 2) + '×'; },
    pe: (v) => (ok(v) ? (+v).toFixed(1) + '×' : '—'),
    pe0: (v) => (ok(v) ? (+v).toFixed(0) + '×' : '—'),
    pct: (v) => (ok(v) ? signed(v, 1) + '%' : '—'),
    pct0: (v) => (ok(v) ? signed(v, 0) + '%' : '—'),
    rmse: (v) => (ok(v) ? (+v).toFixed(3) : '—'),
    rmse2: (v) => (ok(v) ? (+v).toFixed(2) : '—'),
    corr: (v) => (ok(v) ? (+v).toFixed(2) : '—'),
    int: (v) => (ok(v) ? String(Math.round(+v)) : '—'),
    num1: (v) => (ok(v) ? (+v).toFixed(1) : '—'),
    level: (v) => (ok(v) ? (+v).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : '—'),
  };
  S.F = F;

  // ---------- data access
  S.rows = (id) => { const q = dash.data(id); return q && q.status === 'ok' && Array.isArray(q.data) ? q.data : null; };
  S.status = (ids) => {
    let out = 'ok';
    for (const id of ids) {
      const s = (dash.data(id) || {}).status;
      if (s === 'error' || s === 'missing') return 'error';
      if (s === 'loading') out = 'loading';
      else if (s !== 'ok' && out === 'ok') out = 'blocked';
    }
    return out;
  };
  S.find = (rows, where) => {
    if (!rows) return null;
    if (!where) return rows[0] || null;
    const conds = where.split('&').filter(Boolean).map((kv) => kv.split('=').map((s) => decodeURIComponent(s)));
    return rows.find((r) => conds.every(([k, v]) => String(r[k]) === v)) || null;
  };
  S.color = (c) => (typeof c === 'number' ? dash.colors[c % dash.colors.length] : 'var(' + c + ')');
  S.unskel = (el) => {
    el.classList.remove('dash-skeleton');
    const w = el.closest('.dva-tablewrap');
    if (w) w.classList.remove('dash-skeleton');
  };
  // 'chart' | 'table' | 'text': returns true when the drawing has its data
  S.gate = (el, ids, kind) => {
    const st = S.status(ids);
    if (st === 'loading') return false;
    S.unskel(el);
    if (st === 'ok') return true;
    if (kind === 'text') el.textContent = '—';
    else if (st !== 'error') el.replaceChildren();
    else if (kind === 'table') {
      const tr = document.createElement('tr'); const td = document.createElement('td');
      td.colSpan = 20; td.className = 'dva-fail'; td.textContent = "Couldn't load this table's data.";
      tr.append(td); el.replaceChildren(tr);
    } else {
      const p = document.createElement('p'); p.className = 'dva-fail';
      p.textContent = "Couldn't load this chart's data."; el.replaceChildren(p);
    }
    return false;
  };
  S.seriesName = (key) => { const li = document.querySelector('[data-series="' + key + '"]'); return li ? li.textContent.trim() : key; };
  const txt = (s) => document.createTextNode(s);
  const mark = (source, where, field, fmt, row) => {
    const b = document.createElement('b');
    b.dataset.source = source; b.dataset.field = field; b.dataset.where = where;
    b.textContent = (F[fmt] || F.text)(row[field]);
    return b;
  };

  // ---------- legend swatches (style only)
  document.querySelectorAll('[data-swatch]').forEach((n) => {
    const k = n.dataset.swatch;
    n.style.setProperty('--sw', S.color(/^\d+$/.test(k) ? +k : k));
  });
  document.querySelectorAll('[data-ramp]').forEach((n) => n.style.setProperty('--ramp', S.color(+n.dataset.ramp || 0)));

  // ---------- single values in sentences and tiles
  dash.draw('v', (el) => {
    const id = el.dataset.source;
    if (!S.gate(el, [id], 'text')) return;
    const row = S.find(S.rows(id), el.dataset.where);
    el.textContent = row ? (F[el.dataset.fmt] || F.text)(row[el.dataset.field]) : '—';
  });
  dash.draw('asof', (el) => {
    if (!S.gate(el, ['index_paths'], 'text')) return;
    const last = d3.max(S.rows('index_paths'), (r) => (r.era === 'ai' ? r.date : null));
    el.textContent = last ? F.date(last) : '—';
  });

  // ---------- tables
  S.fill = (tbody, rows, cols, keyOf, rowClass) => {
    const frag = document.createDocumentFragment();
    for (const r of rows) {
      const tr = document.createElement('tr');
      tr.dataset.key = keyOf(r);
      const c = rowClass && rowClass(r);
      if (c) tr.className = c;
      for (const col of cols) {
        const td = document.createElement('td');
        if (col.cls) td.className = col.cls;
        if (col.node) col.node(r, td);
        else td.textContent = (F[col.fmt] || F.text)(r[col.f]);
        tr.append(td);
      }
      frag.append(tr);
    }
    tbody.replaceChildren(frag);
  };
  const isTrue = (v) => v === true || v === 'true';
  const winnerCols = (withMark) => [
    { f: 'company', node: withMark ? (r, td) => {
      if (isTrue(r.focus)) { const s = document.createElement('span'); s.className = 'dva-mark'; s.textContent = '●'; td.append(s); }
      td.append(txt(r.company));
    } : null },
    { f: 'ticker' }, { f: 'start', fmt: 'date' }, { f: 'peak_date', fmt: 'date' },
  ];

  dash.draw('five_table', (tb) => {
    if (!S.gate(tb, ['dotcom_winners'], 'table')) return;
    const rows = S.rows('dotcom_winners').filter((r) => isTrue(r.focus));
    S.fill(tb, rows, winnerCols(false).concat([
      { f: 'peak_multiple', fmt: 'mult', cls: 'num' }, { f: 'nasdaq_multiple', fmt: 'mult', cls: 'num' },
      { f: 'spx_multiple', fmt: 'mult', cls: 'num' }, { f: 'vs_nasdaq', fmt: 'mult', cls: 'num' },
      { f: 'vs_spx', fmt: 'mult', cls: 'num' }, { f: 'peak_to_trough_pct', fmt: 'pct', cls: 'num' },
      { f: 'trough_date', fmt: 'date' },
    ]), (r) => enc(r.ticker));
  });

  dash.draw('winners_table', (tb) => {
    if (!S.gate(tb, ['dotcom_winners'], 'table')) return;
    S.fill(tb, S.rows('dotcom_winners'), winnerCols(true).concat([
      { f: 'months_to_peak', fmt: 'num1', cls: 'num' }, { f: 'peak_multiple', fmt: 'mult', cls: 'num' },
      { f: 'vs_nasdaq', fmt: 'mult', cls: 'num' }, { f: 'vs_spx', fmt: 'mult', cls: 'num' },
      { f: 'peak_to_trough_pct', fmt: 'pct', cls: 'num' }, { f: 'end2003_multiple', fmt: 'mult', cls: 'num' },
    ]), (r) => enc(r.ticker), (r) => (isTrue(r.focus) ? 'dva-focus' : ''));
  });

  dash.draw('bench_table', (tb) => {
    if (!S.gate(tb, ['dotcom_benchmarks'], 'table')) return;
    S.fill(tb, S.rows('dotcom_benchmarks'), [
      { f: 'name' }, { f: 'start_level', fmt: 'level', cls: 'num' }, { f: 'peak_date', fmt: 'date' },
      { f: 'peak_level', fmt: 'level', cls: 'num' }, { f: 'peak_multiple', fmt: 'mult', cls: 'num' },
      { f: 'trough_date', fmt: 'date' }, { f: 'peak_to_trough_pct', fmt: 'pct', cls: 'num' },
    ], (r) => enc(r.index));
  });

  const heatCell = (j) => ({
    f: 'fit_' + j.toLowerCase(), cls: 'num heat',
    node: (r, td) => {
      const v = r['fit_' + j.toLowerCase()];
      td.textContent = F.rmse2(v);
      if (!ok(v)) return;
      const t = Math.max(0, Math.min(1, (1.2 - v) / (1.2 - 0.15)));
      const share = Math.round(8 + 84 * t);
      td.style.background = 'color-mix(in srgb, ' + S.color(0) + ' ' + share + '%, transparent)';
      td.style.color = share > 55 ? 'var(--color-bg)' : 'var(--color-fg)';
      if (r.best_analog === j) td.classList.add('dva-best');
    },
  });

  dash.draw('ai_table', (tb) => {
    if (!S.gate(tb, ['ai_names'], 'table')) return;
    const order = (b) => { const i = BUCKETS.indexOf(b); return i < 0 ? 99 : i; };
    const rows = S.rows('ai_names').slice().sort((a, b) => order(a.bucket) - order(b.bucket) || a.fit_rmse - b.fit_rmse);
    S.fill(tb, rows, [
      { f: 'short' }, { f: 'bucket' },
      { f: 'multiple_now', fmt: 'mult', cls: 'num' }, { f: 'peak_multiple', fmt: 'mult', cls: 'num' },
      { f: 'drawdown_pct', fmt: 'pct', cls: 'num' }, { f: 'vs_nasdaq', fmt: 'mult', cls: 'num' },
    ].concat(TWINS.map(heatCell), [
      { f: 'you_are_here', fmt: 'date' }, { f: 'timing' }, { f: 'analog_next_52w_pct', fmt: 'pct', cls: 'num' },
    ]), (r) => enc(r.ticker), (r) => (FOCUS.includes(r.ticker) ? 'dva-focus' : ''));
  });

  const pickTwin = (M, t) => (S.state.twin === 'best'
    ? M.find((r) => r.ticker === t && isTrue(r.best))
    : M.find((r) => r.ticker === t && r.dotcom === S.state.twin));

  dash.draw('focus_table', (tb) => {
    if (!S.gate(tb, ['analog_matrix'], 'table')) return;
    const M = S.rows('analog_matrix');
    const rows = FOCUS.map((t) => pickTwin(M, t)).filter(Boolean);
    S.fill(tb, rows, [
      { f: 'short' }, { f: 'dotcom' },
      { f: 'ai_multiple_now', fmt: 'mult', cls: 'num' }, { f: 'dotcom_multiple_same_week', fmt: 'mult', cls: 'num' },
      { f: 'same_start_rmse', fmt: 'rmse', cls: 'num' }, { f: 'fit_rmse', fmt: 'rmse', cls: 'num' },
      { f: 'fit_corr', fmt: 'corr', cls: 'num' }, { f: 'you_are_here', fmt: 'date' }, { f: 'timing' },
      { f: 'next_26w_pct', fmt: 'pct', cls: 'num' }, { f: 'next_52w_pct', fmt: 'pct', cls: 'num' },
      { f: 'to_low_pct', fmt: 'pct', cls: 'num' },
    ], (r) => enc(r.ticker) + ',' + enc(r.dotcom));
  });

  dash.draw('fits_table', (tb) => {
    if (!S.gate(tb, ['index_fits'], 'table')) return;
    S.fill(tb, S.rows('index_fits'), [
      { f: 'name' }, { f: 'rank', fmt: 'int', cls: 'num' }, { f: 'window_start', fmt: 'date' }, { f: 'window_end', fmt: 'date' },
      { f: 'rmse', fmt: 'rmse', cls: 'num' }, { f: 'timing' }, { f: 'next_26w_pct', fmt: 'pct', cls: 'num' },
      { f: 'next_52w_pct', fmt: 'pct', cls: 'num' }, { f: 'to_2002_low_pct', fmt: 'pct', cls: 'num' },
    ], (r) => enc(r.index) + ',' + enc(r.rank));
  });

  dash.draw('episodes_table', (tb) => {
    if (!S.gate(tb, ['episodes'], 'table')) return;
    S.fill(tb, S.rows('episodes'), [
      { f: 'name' }, { f: 'y1998_drawdown_pct', fmt: 'pct', cls: 'num' }, { f: 'y1998_then_to_2000_peak_pct', fmt: 'pct', cls: 'num' },
      { f: 'y2000_first_2m_drawdown_pct', fmt: 'pct', cls: 'num' }, { f: 'y2000_to_2002_low_pct', fmt: 'pct', cls: 'num' },
      { f: 'now_peak', fmt: 'date' }, { f: 'now_max_drawdown_pct', fmt: 'pct', cls: 'num' }, { f: 'now_drawdown_pct', fmt: 'pct', cls: 'num' },
    ], (r) => enc(r.index));
  });

  const link = (href, label) => {
    if (!/^https?:\/\//i.test(String(href || ''))) { const s = document.createElement('span'); s.textContent = label; return s; }
    const a = document.createElement('a');
    a.href = href; a.target = '_blank'; a.rel = 'noopener noreferrer'; a.textContent = label;
    return a;
  };
  dash.draw('context_table', (tb) => {
    if (!S.gate(tb, ['context'], 'table')) return;
    S.fill(tb, S.rows('context'), [
      { f: 'measure' }, { f: 'dotcom' }, { f: 'now' }, { f: 'note' },
      { node: (r, td) => { td.append(txt('Then: '), link(r.dotcom_url, r.dotcom_source), document.createElement('br'), txt('Now: '), link(r.now_url, r.now_source)); } },
    ], (r) => enc(r.id));
  });

  // Left out, as in the deck: Yahoo's forward P/Es for SK Hynix and Samsung mix units in the won earnings
  // estimates, and its P/S for the TSMC ADR divides a US-dollar market value by Taiwan-dollar sales.
  const LEFT_OUT = { pe_fwd: ['000660.KS', '005930.KS'], ps_ttm: ['TSM'] };
  const valCol = (f) => ({ cls: 'num', node: (r, td) => { td.textContent = (LEFT_OUT[f] || []).includes(r.ticker) ? 'left out' : F.pe(r[f]); } });
  dash.draw('valuation_table', (tb) => {
    if (!S.gate(tb, ['valuation_now'], 'table')) return;
    S.fill(tb, S.rows('valuation_now'), [
      { f: 'short' }, valCol('pe_ttm'), valCol('pe_fwd'),
      valCol('ps_ttm'), { f: 'revenue_growth_pct', fmt: 'pct0', cls: 'num' },
    ], (r) => enc(r.ticker), (r) => (FOCUS.includes(r.ticker) ? 'dva-focus' : ''));
  });

  // ---------- chart helpers
  S.frame = (el, H, m, keep) => {
    const W = Math.max(260, Math.floor(el.clientWidth || 640));
    if (!keep) el.replaceChildren();
    const svg = d3.select(el).append('svg').attr('width', W).attr('height', H).attr('role', 'img');
    const g = svg.append('g').attr('transform', 'translate(' + m.l + ',' + m.t + ')');
    const tip = d3.select(el).append('div').attr('class', 'dva-tip').attr('hidden', '');
    return { el, svg, g, tip, W, H, m, iw: W - m.l - m.r, ih: H - m.t - m.b, keep: !!keep };
  };
  S.logTicks = (lo, hi) => {
    let t = [0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50, 100, 200, 500, 1000].filter((v) => v >= lo && v <= hi);
    if (t.length < 3) t = [0.25, 0.5, 0.75, 1, 1.5, 2, 3, 4, 6, 8, 12, 16, 24].filter((v) => v >= lo && v <= hi);
    return t;
  };
  S.tickMult = (v) => (v < 1 ? String(+v.toFixed(2)) : String(+v.toFixed(1))) + '×';
  S.yAxis = (f, y) => {
    const ticks = S.logTicks(...y.domain());
    f.g.append('g').attr('class', 'dva-grid').selectAll('line').data(ticks).join('line')
      .attr('x1', 0).attr('x2', f.iw).attr('y1', (v) => y(v)).attr('y2', (v) => y(v));
    f.g.append('g').call(d3.axisLeft(y).tickValues(ticks).tickFormat(S.tickMult).tickSize(0).tickPadding(6))
      .call((a) => a.select('.domain').remove());
  };
  S.tipFill = (tip, title, lines) => {
    const node = tip.node();
    node.replaceChildren();
    const h = document.createElement('p'); h.className = 'dva-tip-title'; h.textContent = title; node.append(h);
    for (const ln of lines) {
      const p = document.createElement('p'); p.className = 'dva-tip-row';
      if (ln.color) {
        const i = document.createElement('i'); i.className = 'dva-sw' + (ln.dash ? ' dashed' : '');
        i.style.setProperty('--sw', ln.color); p.append(i);
      }
      const a = document.createElement('span'); a.textContent = ln.label; p.append(a);
      if (ln.value !== null && ln.value !== undefined) { const b = document.createElement('b'); b.textContent = ln.value; p.append(b); }
      node.append(p);
    }
  };
  S.tipPlace = (el, tip, H, x, y, yOffset) => {
    const n = tip.node();
    n.hidden = false;
    const W = el.clientWidth, w = n.offsetWidth, h = n.offsetHeight;
    let left = x + 14;
    if (left + w > W) left = Math.max(0, x - w - 14);
    const top = Math.max(0, Math.min(y - h / 2, H - h)) + (yOffset || 0);
    n.style.left = left + 'px';
    n.style.top = top + 'px';
  };
  // a vertical rule that snaps to the nearest x; onMove(i) -> {title, lines, points} or null
  S.crosshair = (f, xs, toPx, onMove) => {
    const pxs = xs.map(toPx);
    const rule = f.g.append('line').attr('class', 'dva-rule').attr('y1', 0).attr('y2', f.ih).style('display', 'none');
    const dots = f.g.append('g');
    const hide = () => { rule.style('display', 'none'); dots.selectAll('*').remove(); f.tip.attr('hidden', ''); };
    f.g.append('rect').attr('width', Math.max(0, f.iw)).attr('height', Math.max(0, f.ih)).attr('fill', 'transparent').style('cursor', 'crosshair')
      .on('pointermove pointerdown', (ev) => {
        const [mx, my] = d3.pointer(ev, f.g.node());
        const i = Math.max(0, Math.min(pxs.length - 1, d3.bisectCenter(pxs, mx)));
        const res = onMove(i);
        if (!res) { hide(); return; }
        rule.attr('x1', pxs[i]).attr('x2', pxs[i]).style('display', null);
        dots.selectAll('circle').data(res.points || []).join('circle').attr('r', 4)
          .attr('cx', (p) => p.x).attr('cy', (p) => p.y)
          .style('fill', (p) => p.color).style('stroke', 'var(--color-bg)').style('stroke-width', 2);
        S.tipFill(f.tip, res.title, res.lines);
        S.tipPlace(f.el, f.tip, f.H, pxs[i] + f.m.l, my + f.m.t, f.keep ? f.svg.node().getBoundingClientRect().top - f.el.getBoundingClientRect().top : 0);
      })
      .on('pointerleave', hide);
  };

  // ---------- 1. the dotcom five against the benchmarks
  const DOT_SERIES = [
    { key: 'CSCO', c: 0 }, { key: 'YHOO', c: 1 }, { key: 'QCOM', c: 2 }, { key: 'SUNW', c: 3 }, { key: 'JDSU', c: 4 },
    { key: 'IXIC', c: '--color-fg-muted' }, { key: 'GSPC', c: '--color-fg-muted', dash: '5 4' },
  ];
  dash.draw('dot_chart', (el) => {
    if (!S.gate(el, ['dotcom_paths'], 'chart')) return;
    const rows = S.rows('dotcom_paths');
    const by = d3.group(rows, (r) => r.series);
    const series = DOT_SERIES.filter((s) => by.has(s.key)).map((s) => {
      const pts = by.get(s.key).map((r) => ({ t: +parseDay(r.date), v: +r.multiple })).sort((a, b) => a.t - b.t);
      return Object.assign({}, s, { name: S.seriesName(s.key), color: S.color(s.c), pts, at: new Map(pts.map((p) => [p.t, p.v])) });
    });
    const narrow = el.clientWidth < 520;
    const f = S.frame(el, narrow ? 300 : 400, { t: 10, r: 14, b: 26, l: 46 });
    const ts = Array.from(new Set(rows.map((r) => +parseDay(r.date)))).sort((a, b) => a - b);
    const x = d3.scaleUtc().domain([ts[0], ts[ts.length - 1]]).range([0, f.iw]);
    const y = d3.scaleLog().domain([Math.min(0.8, d3.min(rows, (r) => +r.multiple) * 0.9), d3.max(rows, (r) => +r.multiple) * 1.15]).range([f.ih, 0]);
    S.yAxis(f, y);
    f.g.append('g').attr('transform', 'translate(0,' + f.ih + ')').call(d3.axisBottom(x).ticks(narrow ? 5 : 9).tickSizeOuter(0));
    const line = d3.line().x((p) => x(p.t)).y((p) => y(p.v));
    f.g.append('g').selectAll('path').data(series).join('path')
      .attr('fill', 'none').attr('d', (s) => line(s.pts))
      .style('stroke', (s) => s.color).style('stroke-width', 2).style('stroke-dasharray', (s) => s.dash || null).style('stroke-linejoin', 'round');
    f.svg.attr('aria-label', 'Log-scale line chart, 1995 to 2003, of Cisco, Yahoo!, Qualcomm, Sun Microsystems and JDS Uniphase against the Nasdaq Composite and S&P 500, each as a multiple of its starting price.');
    S.crosshair(f, ts, (t) => x(t), (i) => {
      const t = ts[i];
      const vals = series.filter((s) => s.at.has(t)).map((s) => ({ s, v: s.at.get(t) })).sort((a, b) => b.v - a.v);
      return {
        title: 'Week to ' + fmtDay(new Date(t)),
        lines: vals.map((o) => ({ color: o.s.color, dash: !!o.s.dash, label: o.s.name, value: F.mult(o.v) })),
        points: vals.map((o) => ({ x: x(t), y: y(o.v), color: o.s.color })),
      };
    });
  });

  // ---------- 2. where each AI name stands on its twin's timeline
  dash.draw('phase', (el) => {
    if (!S.gate(el, ['ai_names'], 'chart')) return;
    const A = S.rows('ai_names').filter((a) => ok(a.weeks_to_analog_peak));
    const W = Math.max(280, Math.floor(el.clientWidth || 640));
    const r = 5, gap = 2 * r + 2;
    const m = { t: 24, r: 16, b: 26, l: 16 };
    const xs = A.map((a) => -a.weeks_to_analog_peak);
    const x = d3.scaleLinear().domain([Math.min(-10, d3.min(xs)), Math.max(10, d3.max(xs))]).nice().range([m.l, W - m.r]);
    const pts = A.map((a) => ({ a, px: x(-a.weeks_to_analog_peak), foc: FOCUS.includes(a.ticker) })).sort((p, q) => p.px - q.px);
    const placed = [];
    for (const p of pts) {
      let lv = 0;
      while (placed.some((q) => q.lv === lv && Math.abs(q.px - p.px) < gap)) lv++;
      p.lv = lv; placed.push(p);
    }
    const maxLv = d3.max(pts, (p) => p.lv) || 0;
    const H = m.t + (maxLv + 1) * gap + m.b + 6;
    const base = H - m.b - r - 3;
    pts.forEach((p) => { p.py = base - p.lv * gap; });
    el.replaceChildren();
    const svg = d3.select(el).append('svg').attr('width', W).attr('height', H).attr('role', 'img')
      .attr('aria-label', 'Dot plot: each AI name placed by how many weeks before or after its closest dotcom twin\'s peak its matched window ends.');
    const tip = d3.select(el).append('div').attr('class', 'dva-tip').attr('hidden', '');
    svg.append('g').attr('transform', 'translate(0,' + (H - m.b) + ')')
      .call(d3.axisBottom(x).ticks(W < 480 ? 5 : 9).tickFormat((d) => (d > 0 ? '+' + d : String(d))).tickSizeOuter(0));
    svg.append('line').attr('class', 'dva-ref').attr('x1', x(0)).attr('x2', x(0)).attr('y1', m.t - 6).attr('y2', H - m.b);
    svg.append('text').attr('class', 'dva-label').attr('x', x(0)).attr('y', m.t - 10).attr('text-anchor', 'middle').text("Twin's peak");
    svg.append('g').selectAll('circle').data(pts).join('circle')
      .attr('cx', (p) => p.px).attr('cy', (p) => p.py).attr('r', r)
      .style('fill', (p) => S.color(p.foc ? 1 : 0)).style('stroke', 'var(--color-bg)').style('stroke-width', 2);
    const ring = svg.append('circle').attr('r', r + 3).style('fill', 'none').style('stroke', 'var(--color-fg)').style('stroke-width', 1.5).style('display', 'none');
    const del = d3.Delaunay.from(pts, (p) => p.px, (p) => p.py);
    const hide = () => { ring.style('display', 'none'); tip.attr('hidden', ''); };
    svg.append('rect').attr('width', W).attr('height', H).attr('fill', 'transparent')
      .on('pointermove pointerdown', (ev) => {
        const [mx, my] = d3.pointer(ev, svg.node());
        const p = pts[del.find(mx, my)];
        if (!p || Math.hypot(p.px - mx, p.py - my) > 24) { hide(); return; }
        ring.attr('cx', p.px).attr('cy', p.py).style('display', null);
        S.tipFill(tip, p.a.name + ' · ' + p.a.bucket, [
          { label: 'Closest twin', value: p.a.best_analog },
          { label: 'Fit', value: F.rmse(p.a.fit_rmse) },
          { label: 'You are here', value: F.date(p.a.you_are_here) },
          { label: p.a.timing, value: null },
          { label: "Twin's next 52 weeks", value: F.pct(p.a.analog_next_52w_pct) },
        ]);
        S.tipPlace(el, tip, H, p.px, p.py, 0);
      })
      .on('pointerleave', hide);
  });

  // ---------- 3. side-by-side panels
  dash.draw('pair', (el) => {
    if (!S.gate(el, ['ai_paths', 'dotcom_paths', 'analog_matrix', 'dotcom_winners'], 'chart')) return;
    const t = el.dataset.ticker;
    const pick = pickTwin(S.rows('analog_matrix'), t);
    if (!pick) { el.replaceChildren(); return; }
    const J = pick.dotcom;
    const ai = S.rows('ai_paths').filter((r) => r.ticker === t).sort((a, b) => a.week - b.week);
    const dot = S.rows('dotcom_paths').filter((r) => r.series === J).sort((a, b) => a.week - b.week);
    if (!ai.length || !dot.length) { el.replaceChildren(); return; }
    const n = ai.length;
    const fitMode = S.state.align !== 'start';
    let s0 = fitMode ? dot.findIndex((r) => r.date === pick.window_start) : 0;
    if (s0 < 0) s0 = 0;
    const len = Math.min(dot.length - s0, n + 78);
    const b0 = +dot[s0].multiple;
    const tw = d3.range(len).map((i) => ({ i, v: dot[s0 + i].multiple / b0, date: dot[s0 + i].date }));
    const aip = ai.map((r, i) => ({ i, v: +r.multiple, date: r.date }));
    const win = S.rows('dotcom_winners').find((r) => r.ticker === J) || {};
    const pk = win.peak_date ? dot.findIndex((r) => r.date >= win.peak_date) - s0 : -1;

    el.replaceChildren();
    const where = 'ticker=' + enc(t) + '&dotcom=' + enc(J);
    const stat = document.createElement('p');
    stat.className = 'dva-stats';
    const mk = (field, fmt) => mark('analog_matrix', where, field, fmt, pick);
    if (fitMode) {
      stat.append(txt('vs ' + J + ': window ends '), mk('you_are_here', 'date'), txt(', '), mk('timing'),
        txt(' · fit '), mk('fit_rmse', 'rmse'), txt(' · ' + J + ' over the next 52 weeks '), mk('next_52w_pct', 'pct'));
    } else {
      stat.append(txt('Same week: ' + pick.short + ' '), mk('ai_multiple_now', 'mult'), txt(' vs ' + J + ' '),
        mk('dotcom_multiple_same_week', 'mult'), txt(' · fit from the same start '), mk('same_start_rmse', 'rmse'));
    }
    el.append(stat);

    const f = S.frame(el, 220, { t: 12, r: 12, b: 24, l: 42 }, true);
    const maxI = Math.max(len, n) - 1;
    const x = d3.scaleLinear().domain([0, maxI]).range([0, f.iw]);
    const vals = aip.map((d) => d.v).concat(tw.map((d) => d.v));
    const y = d3.scaleLog().domain([d3.min(vals) * 0.85, d3.max(vals) * 1.15]).range([f.ih, 0]);
    S.yAxis(f, y);
    const yearTicks = d3.range(0, maxI + 1, 52);
    f.g.append('g').attr('transform', 'translate(0,' + f.ih + ')')
      .call(d3.axisBottom(x).tickValues(yearTicks).tickFormat((w) => (w === 0 ? 'start' : '+' + w / 52 + 'y')).tickSizeOuter(0));
    const nowX = x(n - 1);
    f.g.append('line').attr('class', 'dva-ref').attr('x1', nowX).attr('x2', nowX).attr('y1', 0).attr('y2', f.ih);
    f.g.append('text').attr('class', 'dva-label').attr('x', nowX + (nowX > f.iw - 36 ? -4 : 4)).attr('y', 10)
      .attr('text-anchor', nowX > f.iw - 36 ? 'end' : 'start').text('now');
    const c0 = S.color(0), c1 = S.color(1);
    const line = d3.line().x((d) => x(d.i)).y((d) => y(d.v));
    f.g.append('path').attr('d', line(tw.filter((d) => d.i <= n - 1))).attr('fill', 'none').style('stroke', c1).style('stroke-width', 2);
    if (len > n) f.g.append('path').attr('d', line(tw.filter((d) => d.i >= n - 1))).attr('fill', 'none').style('stroke', c1).style('stroke-width', 2).style('stroke-dasharray', '4 3');
    f.g.append('path').attr('d', line(aip)).attr('fill', 'none').style('stroke', c0).style('stroke-width', 2);
    if (pk >= 0 && pk < len) {
      f.g.append('circle').attr('cx', x(pk)).attr('cy', y(tw[pk].v)).attr('r', 4.5)
        .style('fill', c1).style('stroke', 'var(--color-bg)').style('stroke-width', 2);
    }
    f.svg.attr('aria-label', pick.short + ' since its start against ' + J + (fitMode ? ' over the closest matching window' : ' from the same start') + ', with what ' + J + ' did next.');
    S.crosshair(f, d3.range(0, maxI + 1), (i) => x(i), (i) => {
      const a = aip[i], d = tw[i];
      const lines = [], points = [];
      if (a) { lines.push({ color: c0, label: pick.short + ', ' + F.date(a.date), value: F.mult(a.v) }); points.push({ x: x(i), y: y(a.v), color: c0 }); }
      if (d) { lines.push({ color: c1, dash: i > n - 1, label: J + ', ' + F.date(d.date), value: F.mult(d.v) }); points.push({ x: x(i), y: y(d.v), color: c1 }); }
      return lines.length ? { title: 'Week ' + i + ' from the start', lines, points } : null;
    });
  });

  // ---------- 4. the market in dotcom time
  const marketPick = () => {
    const I = S.state.index, A = S.state.fit;
    const now = (S.rows('index_now') || []).find((r) => r.index === I) || null;
    const fit = A === 'cal' ? null : (S.rows('index_fits') || []).find((r) => r.index === I && String(r.rank) === String(A)) || null;
    return { I, A, now, fit };
  };
  dash.draw('market_stats', (el) => {
    if (!S.gate(el, ['index_fits', 'index_now'], 'text')) return;
    const { I, A, now, fit } = marketPick();
    el.replaceChildren();
    if (A === 'cal' && now) {
      const w = 'index=' + enc(I);
      const mk = (field, fmt) => mark('index_now', w, field, fmt, now);
      el.append(txt('Same week: '), mk('multiple_now', 'mult'), txt(' since Dec 30, 2022 vs '), mk('dotcom_multiple_same_week', 'mult'),
        txt(' since Dec 30, 1994, on '), mk('same_week_date', 'date'), txt(' · fit '), mk('same_start_rmse', 'rmse'));
    } else if (fit) {
      const w = 'index=' + enc(I) + '&rank=' + enc(fit.rank);
      const mk = (field, fmt) => mark('index_fits', w, field, fmt, fit);
      el.append(txt('Window '), mk('window_start', 'date'), txt(' to '), mk('window_end', 'date'), txt(' · fit '), mk('rmse', 'rmse'),
        txt(' · '), mk('timing'), txt(' · what came next: '), mk('next_26w_pct', 'pct'), txt(' in 26 weeks, '),
        mk('next_52w_pct', 'pct'), txt(' in 52 weeks, '), mk('to_2002_low_pct', 'pct'), txt(' to the 2002 low'));
    } else {
      el.textContent = '—';
    }
  });
  dash.draw('market_chart', (el) => {
    if (!S.gate(el, ['index_paths', 'index_fits', 'index_now'], 'chart')) return;
    const { I, now, fit } = marketPick();
    const P = S.rows('index_paths').filter((r) => r.index === I);
    const dot = P.filter((r) => r.era === 'dotcom').sort((a, b) => a.week - b.week);
    const ai = P.filter((r) => r.era === 'ai').sort((a, b) => a.week - b.week);
    if (!dot.length || !ai.length) { el.replaceChildren(); return; }
    let s0 = fit ? dot.findIndex((r) => r.date === fit.window_start) : 0;
    if (s0 < 0) s0 = 0;
    const lvl = +dot[s0].multiple;
    const ov = [];
    for (let i = 0; i < ai.length && s0 + i < dot.length; i++) ov.push({ t: +parseDay(dot[s0 + i].date), v: lvl * ai[i].multiple, ai: ai[i] });
    const dp = dot.map((r) => ({ t: +parseDay(r.date), v: +r.multiple, date: r.date }));
    const narrow = el.clientWidth < 520;
    const f = S.frame(el, narrow ? 300 : 400, { t: 16, r: 16, b: 26, l: 46 });
    const x = d3.scaleUtc().domain([dp[0].t, dp[dp.length - 1].t]).range([0, f.iw]);
    const vals = dp.map((d) => d.v).concat(ov.map((d) => d.v));
    const y = d3.scaleLog().domain([d3.min(vals) * 0.9, d3.max(vals) * 1.12]).range([f.ih, 0]);
    S.yAxis(f, y);
    f.g.append('g').attr('transform', 'translate(0,' + f.ih + ')').call(d3.axisBottom(x).ticks(narrow ? 5 : 9).tickSizeOuter(0));
    if (now && now.dotcom_peak_date) {
      const px = x(parseDay(now.dotcom_peak_date));
      f.g.append('line').attr('class', 'dva-ref').attr('x1', px).attr('x2', px).attr('y1', 0).attr('y2', f.ih);
    }
    const line = d3.line().x((d) => x(d.t)).y((d) => y(d.v));
    f.g.append('path').attr('d', line(dp)).attr('fill', 'none').style('stroke', 'var(--color-fg-muted)').style('stroke-width', 2);
    f.g.append('path').attr('d', line(ov)).attr('fill', 'none').style('stroke', S.color(0)).style('stroke-width', 2);
    const last = ov[ov.length - 1];
    if (last) {
      const lx = x(last.t), ly = y(last.v), right = lx > f.iw * 0.7;
      f.g.append('circle').attr('cx', lx).attr('cy', ly).attr('r', 5).style('fill', S.color(0)).style('stroke', 'var(--color-bg)').style('stroke-width', 2);
      f.g.append('text').attr('class', 'dva-label').attr('x', lx + (right ? -10 : 10)).attr('y', Math.max(10, ly - 10))
        .attr('text-anchor', right ? 'end' : 'start').text('Now = ' + F.date(isoDay(new Date(last.t))));
    }
    const name = now ? now.name : I;
    f.svg.attr('aria-label', 'Log-scale line chart of the ' + name + ' from 1995 to 2003, with its path since December 2022 laid over the matched 1990s window.');
    const ovAt = new Map(ov.map((d) => [d.t, d]));
    S.crosshair(f, dp.map((d) => d.t), (t) => x(t), (i) => {
      const d = dp[i], o = ovAt.get(d.t);
      const lines = [{ color: 'var(--color-fg-muted)', label: F.date(d.date) + ', since 1994', value: F.mult(d.v) }];
      const points = [{ x: x(d.t), y: y(d.v), color: 'var(--color-fg-muted)' }];
      if (o) {
        lines.push({ color: S.color(0), label: F.date(o.ai.date) + ', since 2022', value: F.mult(o.ai.multiple) });
        points.push({ x: x(d.t), y: y(o.v), color: S.color(0) });
      }
      return { title: name, lines, points };
    });
  });

  // ---------- controls
  const onChange = (id, fn) => document.querySelectorAll('#' + id).forEach((n) => n.addEventListener('change', () => fn(n.value)));
  onChange('ctl-twin', (v) => { S.state.twin = v; dash.draw('pair'); dash.draw('focus_table'); });
  onChange('ctl-align', (v) => { S.state.align = v; dash.draw('pair'); });
  onChange('ctl-index', (v) => { S.state.index = v; dash.draw('market_chart'); dash.draw('market_stats'); });
  onChange('ctl-fit', (v) => { S.state.fit = v; dash.draw('market_chart'); dash.draw('market_stats'); });
})();
