'use strict';
/*
 * Builds dotcom_vs_ai.pptx, a slide deck of the dotcom-vs-AI study, from ../report/datasets/*.json
 * (the same files as the report page).
 *
 *   cd dotcom_vs_ai/deck && npm install && npm run build && python3 audit_deck.py
 *
 * Every number on a slide is read from a dataset field, or counted from the datasets, through R(), Dv()
 * or CQ() below, and recorded in deck_manifest.json with the slide it is on. audit_deck.py then checks
 * the built deck against the datasets on its own: each recorded value, every number in the slide text and
 * notes, and every chart series.
 */
const fs = require('fs');
const path = require('path');
const PptxGenJS = require('pptxgenjs');
const JSZip = require('jszip');

const HERE = __dirname;
const DS_DIR = path.join(HERE, '..', 'report', 'datasets');
const OUT = path.join(HERE, 'dotcom_vs_ai.pptx');
const MANIFEST = path.join(HERE, 'deck_manifest.json');
const EXT = 78; // weeks of the twin's path shown after the matched window, as in the report

// ================================================================ data
const DS = {};
for (const f of fs.readdirSync(DS_DIR).filter((f) => f.endsWith('.json')).sort()) {
  DS[f.replace(/\.json$/, '')] = JSON.parse(fs.readFileSync(path.join(DS_DIR, f), 'utf8')).rows;
}
function check(cond, msg) {
  if (!cond) throw new Error('check failed: ' + msg);
}
function rows(ds, where = {}) {
  check(DS[ds], `dataset ${ds} exists`);
  return DS[ds].filter((r) => Object.entries(where).every(([k, v]) => r[k] === v));
}
function one(ds, where) {
  const m = rows(ds, where);
  check(m.length === 1, `${ds} ${JSON.stringify(where)} matches one row (found ${m.length})`);
  return m[0];
}
function field(ds, where, f) {
  const r = one(ds, where);
  check(r[f] !== null && r[f] !== undefined, `${ds} ${JSON.stringify(where)}.${f} has a value`);
  return r[f];
}
const byWeek = (a, b) => a.week - b.week;
const pathOf = (ds, where) => rows(ds, where).sort(byWeek);

// ================================================================ formats (audit_deck.py re-implements these)
const MINUS = '−';
const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const signed = (v, d) => {
  const a = Math.abs(v).toFixed(d);
  return (v < 0 && Number(a) !== 0 ? MINUS : '') + a;
};
const FMT = {
  mult: (v, d) => signed(v, d ?? (Math.abs(v) >= 100 ? 0 : 1)) + '×', // 323×, 41.0×, 9.5×
  pct: (v, d) => {
    const a = Math.abs(v).toFixed(d ?? 1);
    return (Number(a) === 0 ? '' : v < 0 ? MINUS : '+') + a + '%'; // +139.2%, −42.0%
  },
  up: (v, d) => {
    check(v >= 0, `${v} is a rise`);
    return v.toFixed(d ?? 1) + '%'; // "rose 75.8%"
  },
  fall: (v, d) => {
    check(v <= 0, `${v} is a fall`);
    return Math.abs(v).toFixed(d ?? 1) + '%'; // "fell 98.9%"
  },
  rmse: (v) => v.toFixed(3),
  num: (v, d) => signed(v, d ?? 0),
  int: (v) => {
    check(Number.isInteger(v), `${v} is a whole number`);
    return String(v);
  },
  weeks: (v) => {
    check(Number.isInteger(v), `${v} weeks is a whole number`);
    return String(Math.abs(v)); // the sign is said in words: before / after
  },
  date: (s) => {
    const [y, m, d] = s.slice(0, 10).split('-').map(Number);
    return `${MON[m - 1]} ${d}, ${y}`;
  },
  month: (s) => {
    const [y, m] = s.slice(0, 10).split('-').map(Number);
    return `${MON[m - 1]} ${y}`;
  },
  text: (v) => String(v),
};

// ================================================================ manifest
const MAN = { built_from: 'report/datasets/*.json', ext_weeks: EXT, slides: [], values: [], charts: [], diagrams: [], exclusions: [] };
let SN = 0; // number of the slide being built

/** A dataset value, formatted for a slide and recorded for the audit. */
function R(ds, where, f, kind, d) {
  const raw = field(ds, where, f);
  const text = FMT[kind](raw, d);
  MAN.values.push({ slide: SN, ds, where, field: f, kind, d: d ?? null, raw, text });
  return text;
}
/** A value derived from the datasets (a count, a date, a minimum); audit_deck.py recomputes it from `name`. */
function Dv(name, raw, kind, d) {
  const text = FMT[kind](raw, d);
  MAN.values.push({ slide: SN, derived: name, kind, d: d ?? null, raw, text });
  return text;
}
/** A phrase quoted from a context row, after checking that the row says it; `shown` is how the slide writes it. */
function CQ(id, f, phrase, shown = phrase) {
  const s = field('context', { id }, f);
  check(s.includes(phrase), `context ${id}.${f} says "${phrase}"`);
  MAN.values.push({ slide: SN, ds: 'context', where: { id }, field: f, kind: 'quote', d: null, raw: phrase, text: shown });
  return shown;
}
const W = (t, f, k, d) => R('dotcom_winners', { ticker: t }, f, k, d);
const AN = (t, f, k, d) => R('ai_names', { ticker: t }, f, k, d);
const AM = (t, j, f, k, d) => R('analog_matrix', { ticker: t, dotcom: j }, f, k, d);
const IN = (i, f, k, d) => R('index_now', { index: i }, f, k, d);
const IF = (i, rank, f, k, d) => R('index_fits', { index: i, rank }, f, k, d);
const EP = (i, f, k, d) => R('episodes', { index: i }, f, k, d);
const BM = (i, f, k, d) => R('dotcom_benchmarks', { index: i }, f, k, d);
const VN = (t, f, k, d) => R('valuation_now', { ticker: t }, f, k, d);
const CX = (id, f, k, d) => R('context', { id }, f, k, d);
const fv = (ds, where, f) => field(ds, where, f); // a value used for logic, not shown

// ================================================================ the study's facts, checked before use
const FIVE = ['JDSU', 'YHOO', 'QCOM', 'SUNW', 'CSCO']; // the five followed through the deck, by gain to peak
const FOCUS = ['NVDA', 'MU', '000660.KS', 'WDC', 'STX', 'SNDK', '005930.KS', '285A.T'];
const MEM_SUN = ['MU', '000660.KS', 'WDC', 'STX'];
const AS_OF = DS.ai_paths.reduce((m, r) => (r.date > m ? r.date : m), '');
const AI_T0 = pathOf('index_paths', { index: 'IXIC', era: 'ai' })[0].date;
const DOT_T0 = pathOf('index_paths', { index: 'IXIC', era: 'dotcom' })[0].date;
check(AI_T0 === '2022-12-30' && DOT_T0 === '1994-12-30', 'the two eras start at the last closes of 2022 and 1994 (the slides say so)');
check(DS.index_paths.filter((r) => r.era === 'ai').every((r) => r.date <= AS_OF), 'index paths end by the AI paths date');
check(FOCUS.every((t) => pathOf('ai_paths', { ticker: t }).slice(-1)[0].date === AS_OF), 'focus paths all end on the same date');
check(DS.dotcom_winners.filter((r) => r.focus).map((r) => r.ticker).sort().join() === [...FIVE].sort().join(), 'the five focus names');
check(FIVE.every((t, i) => i === 0 || fv('dotcom_winners', { ticker: FIVE[i - 1] }, 'peak_multiple') > fv('dotcom_winners', { ticker: t }, 'peak_multiple')), 'the five are ordered by gain');
const VAL_AT = [...new Set(DS.valuation_now.map((r) => r.fetched_at_utc))];
check(VAL_AT.length === 1, 'one valuation snapshot time');
for (const t of MEM_SUN) check(fv('ai_names', { ticker: t }, 'best_analog') === 'SUNW', `${t} traces Sun`);
check(fv('ai_names', { ticker: 'NVDA' }, 'best_analog') === 'JDSU', 'Nvidia traces JDSU');
for (const r of DS.analog_matrix) check((r.best === true) === (fv('ai_names', { ticker: r.ticker }, 'best_analog') === r.dotcom), `best flag of ${r.ticker}/${r.dotcom}`);
check(DS.ai_names.every((r) => (r.weeks_to_analog_peak > 0) === (r.phase === "Before its twin's peak")), 'phase agrees with the weeks to the peak');
check(fv('context', { id: 'leader_pe' }, 'now_value') === fv('valuation_now', { ticker: 'NVDA' }, 'pe_fwd'), 'Nvidia forward P/E agrees in context and the snapshot');
// Yahoo's P/S for the TSMC ADR divides a US-dollar market value by Taiwan-dollar sales; the deck leaves it out.
const PS_LEFT_OUT = { TSM: 'Yahoo’s P/S for the TSMC ADR divides a US-dollar market value by Taiwan-dollar sales, so it is left out.' };
check(fv('valuation_now', { ticker: 'TSM' }, 'ps_ttm') < 1, 'TSMC ADR P/S still shows the currency mix-up');
MAN.exclusions.push({ ds: 'valuation_now', ticker: 'TSM', field: 'ps_ttm', reason: PS_LEFT_OUT.TSM });
// fetch_valuations.py leaves these blank: Yahoo's won forward earnings mix units, so its forward P/E is not credible
const FWD_LEFT_OUT = ['000660.KS', '005930.KS'];
const FWD_NOTE = 'Yahoo’s forward P/Es for SK Hynix and Samsung mix units in the won earnings estimates, so they are left out.';
check(FWD_LEFT_OUT.every((t) => one('valuation_now', { ticker: t }).pe_fwd === null), 'forward P/Es left out are blank in the data');
for (const t of FWD_LEFT_OUT) MAN.exclusions.push({ ds: 'valuation_now', ticker: t, field: 'pe_fwd', reason: FWD_NOTE });
// claims made in words on the slides
const MEMORY = DS.ai_names.filter((r) => r.bucket === 'Memory/Storage').map((r) => r.ticker);
check(MEMORY.length === 7 && MEMORY.every((t) => FOCUS.includes(t)), 'the seven memory names are the focus names besides Nvidia');
check(MEMORY.filter((t) => t !== '005930.KS').every((t) => { const d = fv('ai_names', { ticker: t }, 'you_are_here'); return d >= '2000-04-01' && d <= '2000-09-30'; }), 'memory names other than Samsung sit in mid-2000');
check(fv('ai_names', { ticker: '005930.KS' }, 'you_are_here').startsWith('1999'), 'Samsung sits in 1999');
{
  const hq = DS.ai_names.filter((r) => r.bucket === 'Hyperscale/Cloud' && r.best_analog === 'QCOM');
  check(hq.filter((r) => r.you_are_here >= '1998-12-01' && r.you_are_here <= '1999-01-31').length * 2 > hq.length, 'most hyperscalers matched to Qualcomm sit at the turn of 1999');
  const q = (d) => DS.dotcom_paths.filter((r) => r.series === 'QCOM' && r.date <= d).sort((a, b) => a.week - b.week).pop().multiple;
  check(q('1999-04-30') / q('1999-02-26') > 2 && q('1999-02-26') / q('1999-01-29') < 1.25, 'Qualcomm’s surge came that spring, after those windows');
}
check(FOCUS.filter((t) => one('valuation_now', { ticker: t }).pe_fwd === null).sort().join() === ['000660.KS', '005930.KS', '285A.T'].sort().join(), 'no forward P/E for SK Hynix, Samsung and Kioxia only');
check(FOCUS.every((t) => fv('ai_names', { ticker: t }, 'peak_date').startsWith('2026')), 'each focus name’s peak is a 2026 peak');
check(['IXIC', 'GSPC', 'SOX'].every((I) => fv('episodes', { index: I }, 'now_peak').startsWith('2026')), 'index peaks since 2022 are 2026 peaks');
check(fv('index_now', { index: 'IXIC' }, 'weeks_to_dotcom_peak') > 0 && fv('index_now', { index: 'SOX' }, 'weeks_to_dotcom_peak') < 0, 'the Nasdaq sits before its 2000 top, the SOX after');

// ================================================================ design
const THEME = {
  name: 'Dotcom vs AI',
  headFontFace: 'Cambria',
  bodyFontFace: 'Calibri',
  colors: {
    dk1: '191919', lt1: 'FFFFFF', dk2: '0E1726', lt2: 'F3F5F8',
    accent1: '0B5CAD', accent2: '8B5CF6', accent3: '0F9D8A', accent4: 'E8731A', accent5: 'B91C1C', accent6: '6B7280',
    hlink: '0B5CAD', folHlink: '6B7280',
  },
};
const HEX = THEME.colors;
// One colour per dotcom leader, everywhere in the deck (checked all-pairs for colour-vision deficiency).
const TWIN = {
  CSCO: { hex: HEX.accent1, scheme: 'accent1', short: 'Cisco', head: 'Cisco', labelOn: 'FFFFFF' },
  YHOO: { hex: HEX.accent2, scheme: 'accent2', short: 'Yahoo!', head: 'Yahoo!', labelOn: 'FFFFFF' },
  QCOM: { hex: HEX.accent3, scheme: 'accent3', short: 'Qualcomm', head: 'Qualcomm', labelOn: '191919' },
  SUNW: { hex: HEX.accent4, scheme: 'accent4', short: 'Sun', head: 'Sun', labelOn: '191919' },
  JDSU: { hex: HEX.accent5, scheme: 'accent5', short: 'JDSU', head: 'JDS Uniphase', labelOn: 'FFFFFF' },
};
const INK = HEX.dk1; // the AI-era path in every overlay
const GRID = 'E7E7E7';
const AXIS = 'C2C2C2';
const MUTED_HEX = HEX.accent6;
const NASDAQ_GREY = '4B5563';
const SPX_GREY = '8A929F';
const OTHER_BAR = '8A929F';
const LIGHT_BAR = 'A9B0BC';
const ON_DARK = 'B8C2D1';
const GRID_DARK = '2A3A55';
const CARD_DARK = '17243A';

const pres = new PptxGenJS();
pres.layout = 'LAYOUT_WIDE';
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.title = 'Dotcom vs AI: where are we now?';
pres.subject = 'The dotcom winners of 1995 to 2003, the AI names that trace them, and where the market stands in dotcom time';
pres.author = 'Stock-Analysis';
const C = pres.SchemeColor;
const SC = (name) => C[name];

const SW = 13.333;
const MX = 0.6;
const CW = SW - 2 * MX;
const CT = 2.12; // content top on content slides
const CB = 6.7; // content bottom

const ph = (name, type, x, y, w, h, o) => ({ placeholder: { options: { name, type, x, y, w, h, margin: 0, ...o }, text: '' } });
pres.defineSlideMaster({
  title: 'DVA_TITLE',
  background: { color: HEX.dk2 },
  objects: [
    ph('kicker', 'body', MX, 1.1, 6.0, 0.4, { fontSize: 13, bold: true, color: ON_DARK, valign: 'top' }),
    ph('title', 'title', MX, 1.6, 6.0, 2.2, { fontSize: 44, bold: true, color: C.background1, valign: 'top', align: 'left' }),
    ph('sub', 'body', MX, 3.95, 6.0, 1.3, { fontSize: 20, color: ON_DARK, valign: 'top' }),
    ph('source', 'body', MX, 5.75, 6.0, 0.8, { fontSize: 12, color: ON_DARK, valign: 'top' }),
  ],
});
pres.defineSlideMaster({
  title: 'DVA_SECTION',
  background: { color: HEX.dk2 },
  objects: [
    ph('num', 'body', MX, 1.55, 4.0, 1.4, { fontSize: 80, bold: true, color: ON_DARK, valign: 'bottom', fontFace: THEME.headFontFace }),
    ph('title', 'title', MX, 3.05, 11.5, 1.0, { fontSize: 44, bold: true, color: C.background1, valign: 'top', align: 'left' }),
    ph('sub', 'body', MX, 4.2, 10.5, 1.5, { fontSize: 20, color: ON_DARK, valign: 'top' }),
  ],
  slideNumber: { x: 12.2, y: 6.86, w: 0.53, h: 0.32, fontSize: 10, color: ON_DARK, align: 'right' },
});
const contentPh = (dark) => [
  ph('kicker', 'body', MX, 0.36, CW, 0.3, { fontSize: 12, bold: true, color: dark ? ON_DARK : C.accent6, valign: 'top' }),
  ph('title', 'title', MX, 0.66, CW, 0.72, { fontSize: 36, bold: true, color: dark ? C.background1 : C.text1, valign: 'top', align: 'left' }),
  ph('sub', 'body', MX, 1.42, CW, 0.62, { fontSize: 16, color: dark ? ON_DARK : C.accent6, valign: 'top' }),
  ph('source', 'body', MX, 6.86, 11.3, 0.32, { fontSize: 10, color: dark ? ON_DARK : C.accent6, valign: 'top' }),
];
pres.defineSlideMaster({
  title: 'DVA_CONTENT',
  background: { color: HEX.lt1 },
  objects: contentPh(false),
  slideNumber: { x: 12.2, y: 6.86, w: 0.53, h: 0.32, fontSize: 10, color: MUTED_HEX, align: 'right' },
});
pres.defineSlideMaster({
  title: 'DVA_DARK',
  background: { color: HEX.dk2 },
  objects: contentPh(true),
  slideNumber: { x: 12.2, y: 6.86, w: 0.53, h: 0.32, fontSize: 10, color: ON_DARK, align: 'right' },
});

// ================================================================ slide helpers
let SECTION = null;
function section(title) {
  pres.addSection({ title });
  SECTION = title;
}
function newSlide(master) {
  const s = pres.addSlide({ masterName: master, sectionTitle: SECTION });
  SN += 1;
  return s;
}
function header(s, { kicker, title, sub, source, notes, num }) {
  if (num) s.addText(num, { placeholder: 'num' });
  if (kicker) s.addText(kicker.toUpperCase(), { placeholder: 'kicker', charSpacing: 1.5 });
  s.addText(title, { placeholder: 'title' });
  if (sub) s.addText(sub, { placeholder: 'sub' });
  if (source) s.addText(source, { placeholder: 'source' });
  if (notes) s.addNotes(notes);
  MAN.slides.push({ n: SN, section: SECTION, title });
}
const TB = (o) => ({ isTextBox: true, margin: 0, valign: 'top', ...o });
function text(s, t, x, y, w, h, o = {}) {
  s.addText(t, TB({ x, y, w, h, fontSize: 14, color: C.text1, ...o }));
}
function card(s, x, y, w, h, name, fill) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.08, fill: { color: fill || C.background2 }, line: { type: 'none' }, objectName: name });
}
function dot(s, x, y, d, color, name, ring) {
  s.addShape(pres.shapes.OVAL, {
    x, y, w: d, h: d, fill: { color }, objectName: name,
    line: ring ? { color: ring, width: 1.25 } : { type: 'none' },
  });
}
function numCircle(s, x, y, d, label, name) {
  s.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: C.text2 }, line: { type: 'none' }, objectName: name });
  s.addText(label, TB({ x, y, w: d, h: d, align: 'center', valign: 'middle', fontSize: 16, bold: true, color: C.background1 }));
}
function vline(s, x, y, h, color, width, name, dash) {
  s.addShape(pres.shapes.LINE, { x, y, w: 0, h, line: { color, width, ...(dash ? { dashType: dash } : {}) }, objectName: name });
}
function hline(s, x, y, w, color, width, name) {
  s.addShape(pres.shapes.LINE, { x, y, w, h: 0, line: { color, width }, objectName: name });
}
const noBorder = () => ({ type: 'none' });
/** A plain data table: header row with a rule under it, light rules between rows. */
function table(s, x, y, colW, head, body, o = {}) {
  const fsz = o.fontSize ?? 12;
  const align = o.align || head.map((_, i) => (i === 0 ? 'left' : 'right'));
  const H = head.map((h, i) => ({
    text: h,
    options: { bold: true, fontSize: o.headSize ?? fsz, color: C.text1, align: align[i], valign: 'bottom', border: [noBorder(), noBorder(), { pt: 1, color: AXIS }, noBorder()] },
  }));
  const B = body.map((r, ri) => r.map((c, i) => {
    const cell = c !== null && typeof c === 'object' && !Array.isArray(c) ? c : { text: c };
    return {
      text: cell.text,
      options: {
        fontSize: fsz, color: C.text1, align: align[i], valign: 'middle',
        border: [noBorder(), noBorder(), ri === body.length - 1 ? noBorder() : { pt: 0.5, color: GRID }, noBorder()],
        ...(o.rowFill && o.rowFill[ri] ? { fill: { color: o.rowFill[ri] } } : {}),
        ...(cell.options || {}),
      },
    };
  }));
  s.addTable([H, ...B], {
    x, y, w: colW.reduce((a, b) => a + b, 0), colW,
    rowH: o.rowH ?? 0.3, margin: [0.03, 0.06, 0.03, 0.06], autoPage: false, objectName: o.name,
  });
}
/** A name with its leader's colour square in front (identity is never colour alone: the name is there). */
const swatch = (J, label, o = {}) => [
  { text: '■ ', options: { color: SC(TWIN[J].scheme), ...o } },
  { text: label, options: { ...o } },
];
const bullets = (list, o = {}) => list.map((b, i) => ({ text: b, options: { bullet: { indent: 14 }, breakLine: i < list.length - 1, paraSpaceAfter: o.space ?? 4 } }));

// ---------------------------------------------------------------- charts
const CHARTS = []; // in creation order = chart1.xml, chart2.xml, ...
/** Fractional year of an ISO date, for an x axis in calendar years. */
function fy(iso) {
  const [y, m, d] = iso.split('-').map(Number);
  const t = Date.UTC(y, m - 1, d), a = Date.UTC(y, 0, 1), b = Date.UTC(y + 1, 0, 1);
  return Number((y + (t - a) / (b - a)).toFixed(5));
}
const r4 = (v) => (v === null ? null : Number(v.toFixed(4)));
const decade = (lo, hi) => [10 ** Math.floor(Math.log10(lo) + 1e-9), 10 ** Math.ceil(Math.log10(hi) - 1e-9)];
const chartText = (color = '595959') => ({
  catAxisLabelColor: color, valAxisLabelColor: color, catAxisLabelFontSize: 11, valAxisLabelFontSize: 11,
  catAxisLabelFontFace: '+mn-lt', valAxisLabelFontFace: '+mn-lt', legendFontFace: '+mn-lt', legendFontSize: 11, legendColor: color,
  dataLabelFontFace: '+mn-lt', dataLabelFontSize: 11, dataLabelColor: '191919', titleFontFace: '+mn-lt', titleFontSize: 12, titleColor: '191919',
});
/** Plot area placed by hand (inches inside the chart frame), so labels land in the same place in every app. */
const plotIn = (w, h, l, r, t, b) => ({ x: l / w, y: t / h, w: (w - l - r) / w, h: (h - t - b) / h });

function addChart(s, type, data, opts, spec) {
  s.addChart(type, data, opts);
  CHARTS.push({
    slide: SN, type, names: (type === pres.charts.SCATTER ? data.slice(1) : data).map((d) => d.name), post: spec.post || {},
    spec: { slide: SN, ...spec.spec },
  });
}

/** Horizontal bars, one series; colours per bar. */
function barChart(s, box, name, cats, values, colors, o, spec) {
  const neg = values.every((v) => v <= 0);
  check(values.every((v) => v >= o.min && v <= o.max), `bars on slide ${SN} fit the axis`);
  addChart(s, pres.charts.BAR, [{ name, labels: cats, values }], {
    ...box, barDir: 'bar', barGapWidthPct: o.gap ?? 45, chartColors: colors,
    showValue: true, dataLabelPosition: 'outEnd', dataLabelFormatCode: o.labelFmt,
    valAxisMinVal: o.min, valAxisMaxVal: o.max, ...(o.unit ? { valAxisMajorUnit: o.unit } : {}), valAxisLabelFormatCode: o.axisFmt || o.labelFmt,
    valAxisHidden: !!o.hideAxis, valGridLine: o.hideAxis ? { style: 'none' } : { color: GRID, size: 1 }, catGridLine: { style: 'none' },
    catAxisLineShow: false, valAxisLineShow: false, catAxisMajorTickMark: 'none', valAxisMajorTickMark: 'none',
    catAxisLabelPos: neg ? 'low' : 'nextTo', showLegend: false, ...chartText(), ...(o.extra || {}),
  }, { spec });
}

/**
 * Line chart on a calendar x axis (years) and, by default, a log y axis. series: [{name, color, y, dash?}], xs shared.
 * post: dpts (markers on points) and labels (text on points), written into the chart XML after pptxgenjs.
 */
function lineChart(s, box, xs, series, o) {
  const vals = series.flatMap((se) => se.y.filter((v) => v !== null));
  const log = o.log !== false;
  const lo = Math.min(...vals), hi = Math.max(...vals);
  // yClip: on a log axis, the first weeks of a path may dip this share below the axis floor (0.997× drawn at 1×),
  // rather than adding a whole empty decade under the chart; the manifest records how far
  const tol = log ? (o.yClip ?? 0) : 0;
  const [ymin, ymax] = o.yRange || (log ? decade(lo * (1 + tol), hi) : [0, Math.ceil(hi / 2) * 2]);
  check(lo >= ymin * (1 - tol) && hi <= ymax, `chart on slide ${SN} keeps its data inside the y range`);
  // the base week of the 1990s paths (Dec 30, 1994) sits two days before a 1995 axis start: allow that
  check(xs.every((x) => x >= o.xRange[0] - 0.01 && x <= o.xRange[1] + 0.01), `chart on slide ${SN} keeps its dates inside the x range`);
  const legend = o.legend !== false;
  const dark = !!o.dark;
  const opts = {
    x: box.x, y: box.y, w: box.w, h: box.h,
    lineSize: o.lineSize ?? 2, lineDataSymbol: 'none', chartColors: series.map((se) => se.color),
    ...(log ? { valAxisLogScaleBase: 10 } : { valAxisMajorUnit: o.yUnit ?? 2 }),
    valAxisMinVal: ymin, valAxisMaxVal: ymax, valAxisLabelFormatCode: 'General"×"',
    catAxisMinVal: o.xRange[0], catAxisMaxVal: o.xRange[1], catAxisMajorUnit: o.xUnit ?? 1,
    valAxisCrossesAt: 'min', catAxisCrossesAt: 'min', displayBlanksAs: 'gap',
    showLegend: legend, legendPos: 't',
    catGridLine: { style: 'none' }, valGridLine: { color: dark ? GRID_DARK : GRID, size: 1 },
    catAxisLineShow: true, catAxisLineColor: dark ? GRID_DARK : AXIS, valAxisLineShow: false,
    ...chartText(dark ? ON_DARK : '595959'),
    layout: plotIn(box.w, box.h, o.padL ?? 0.62, o.padR ?? 0.25, legend ? (o.padT ?? 0.45) : (o.padT ?? 0.12), o.padB ?? 0.36),
  };
  const data = [{ name: 'X', values: xs }, ...series.map((se) => ({ name: se.name, values: se.y.map(r4) }))];
  const post = {
    xFmt: '0',
    dash: Object.fromEntries(series.filter((se) => se.dash).map((se) => [se.name, se.dash])),
    dpts: o.dpts || [], labels: o.labels || [], labelColor: dark ? 'FFFFFF' : '191919', haloColor: dark ? HEX.dk2 : HEX.lt1,
  };
  addChart(s, pres.charts.SCATTER, data, opts, { post, spec: { ...o.spec, yRange: [ymin, ymax], xRange: o.xRange, log, below_floor: lo < ymin ? lo : null } });
  return { ymin, ymax, opts };
}

/** Paths of an AI name and its dotcom twin, as in the report's side-by-side panels. */
function pairPaths(t, J, mode, ext) {
  const pick = one('analog_matrix', { ticker: t, dotcom: J });
  const ai = pathOf('ai_paths', { ticker: t });
  const dot = pathOf('dotcom_paths', { series: J });
  const n = ai.length;
  const s0 = mode === 'fit' ? dot.findIndex((r) => r.date === pick.window_start) : 0;
  check(s0 >= 0, `${J} has a week starting ${pick.window_start}`);
  const len = ext === 'all' ? dot.length - s0 : Math.min(dot.length - s0, n + ext);
  const b0 = dot[s0].multiple;
  const xs = [], aiY = [], twY = [], nextY = [], dates = [];
  for (let i = 0; i < len; i++) {
    const v = dot[s0 + i].multiple / b0;
    xs.push(fy(dot[s0 + i].date));
    dates.push(dot[s0 + i].date);
    aiY.push(i < n ? ai[i].multiple : null);
    twY.push(i <= n - 1 ? v : null);
    nextY.push(i >= n - 1 ? v : null);
  }
  // The window lines up with the analysis: same end date, same gain, same fit.
  if (mode === 'fit') {
    check(dot[s0 + n - 1].date === pick.you_are_here, `${t}/${J} window ends ${pick.you_are_here}`);
    let ss = 0;
    for (let i = 0; i < n; i++) ss += (Math.log(ai[i].multiple) - Math.log(twY[i])) ** 2;
    const rmse = Math.sqrt(ss / n);
    check(Math.abs(rmse - pick.fit_rmse) < 0.0015, `${t}/${J} fit ${rmse} vs ${pick.fit_rmse}`);
  } else {
    check(Math.abs(twY[n - 1] - pick.dotcom_multiple_same_week) < 0.006, `${t}/${J} same-week multiple`);
  }
  check(Math.abs(ai[n - 1].multiple - pick.ai_multiple_now) < 0.006, `${t} multiple now`);
  // The twin's highest weekly close in view (its peak week, when the view reaches it)
  let pk = 0;
  for (let i = 1; i < len; i++) if (dot[s0 + i].multiple > dot[s0 + pk].multiple) pk = i;
  return { pick, n, s0, len, xs, dates, aiY, twY, nextY, pk, aiDates: ai.map((r) => r.date) };
}
const xRangeOf = (xs) => [Math.floor(xs[0]), Math.ceil(xs[xs.length - 1] + 1e-9)];

function pairChart(s, box, t, J, mode, o = {}) {
  const P = pairPaths(t, J, mode, o.ext ?? EXT);
  const tw = TWIN[J];
  const names = {
    ai: o.aiLabel || `${fv('ai_names', { ticker: t }, 'name')}, ${FMT.month(P.aiDates[0])} to ${FMT.month(P.aiDates[P.n - 1])}`,
    tw: mode === 'fit' ? `${tw.short}, matched window` : `${tw.short}, from ${FMT.month(P.dates[0])}`,
    nx: mode === 'fit' ? `${tw.short}, what came next` : `${tw.short}, after ${FMT.date(P.dates[P.n - 1])}`,
  };
  const series = [
    { name: names.tw, color: tw.hex, y: P.twY },
    { name: names.nx, color: tw.hex, y: P.nextY, dash: 'sysDash' },
    { name: names.ai, color: INK, y: P.aiY },
  ];
  const nowAbove = P.aiY[P.n - 1] >= P.twY[P.n - 1];
  const pkSeries = P.pk <= P.n - 1 ? names.tw : names.nx;
  const dpts = [
    { series: names.ai, idx: P.n - 1, color: INK, size: 9 },
    { series: pkSeries, idx: P.pk, color: tw.hex, size: 8 },
  ];
  // small panels carry no text on the chart (dots explained in the slide's subtitle): in a small frame it lands on the lines
  const labels = o.labels === false ? [] : [
    { series: names.ai, idx: P.n - 1, text: o.nowText, pos: o.nowPos || (nowAbove ? 't' : 'b'), halo: !!o.nowHalo },
    { series: pkSeries, idx: P.pk, text: `${tw.short} peak`, pos: o.peakPos || 't' },
  ].filter((l) => l.text);
  const xr = o.xRange || xRangeOf(P.xs);
  lineChart(s, box, P.xs, series, {
    xRange: xr, yRange: o.yRange, legend: o.legend, dpts, labels, padL: o.padL, padT: o.padT, padB: o.padB, padR: o.padR,
    spec: { kind: 'pair', ticker: t, twin: J, mode, ext: o.ext ?? EXT, series: names },
  });
  return { P, names };
}

// ================================================================ the deck
const N = (t) => fv('ai_names', { ticker: t }, 'name');
const CO = (J) => fv('dotcom_winners', { ticker: J }, 'company');
const asOf = () => Dv('as_of', AS_OF, 'date');
const aiT0 = () => Dv('ai_t0', AI_T0, 'date');
const SHORT = { MU: 'Micron', WDC: 'WD', STX: 'Seagate', '000660.KS': 'SK Hynix', '005930.KS': 'Samsung', '285A.T': 'Kioxia', SNDK: 'SanDisk', NVDA: 'Nvidia' };

// ---------------------------------------------------------------- 1. title
section('Opening');
{
  const s = newSlide('DVA_TITLE');
  const dotP = pathOf('index_paths', { index: 'IXIC', era: 'dotcom' });
  const aiP = pathOf('index_paths', { index: 'IXIC', era: 'ai' });
  const ws = fv('index_fits', { index: 'IXIC', rank: 1 }, 'window_start');
  const s0 = dotP.findIndex((r) => r.date === ws);
  check(s0 >= 0, 'Nasdaq window start found');
  const last = s0 + aiP.length - 1;
  check(dotP[last].date === fv('index_fits', { index: 'IXIC', rank: 1 }, 'window_end'), 'hero overlay ends at the window end');
  header(s, {
    kicker: 'Market history · 1995–2003 vs 2023–2026',
    title: 'Dotcom vs AI: where are we now?',
    sub: 'The dotcom winners, the AI names that trace them, and where today’s market sits on the 1990s clock',
    source: `Weekly closes to ${asOf()} · valuations as of ${Dv('valuation_date', VAL_AT[0].slice(0, 10), 'date')} · price returns in US dollars`,
    notes: `A pattern match on prices. Each path since ${aiT0()} (or a later start) is laid over the 1990s to find the closest stretch of history. On the right: the Nasdaq Composite from 1995 to 2003, with its own path since end-2022 laid over its closest 1990s window, which ends in ${Dv('hero_window_end', dotP[last].date, 'month')}.`,
  });
  const lvl = dotP[s0].multiple;
  const ov = dotP.map((_, i) => (i >= s0 && i <= last ? lvl * aiP[i - s0].multiple : null));
  const box = { x: 6.95, y: 1.05, w: 5.85, h: 4.95 };
  const names = { dot: 'Nasdaq Composite, 1995–2003', ai: 'Nasdaq Composite since Dec 2022, laid on its closest 1990s window' };
  const pk = dotP.reduce((b, r, i) => (r.multiple > dotP[b].multiple ? i : b), 0);
  lineChart(s, box, dotP.map((r) => fy(r.date)), [
    { name: names.dot, color: '7D8BA3', y: dotP.map((r) => r.multiple) },
    { name: names.ai, color: 'FFFFFF', y: ov },
  ], {
    dark: true, legend: false, log: false, xRange: [1995, 2004], xUnit: 2, lineSize: 2.25,
    dpts: [{ series: names.ai, idx: last, color: 'FFFFFF', size: 10, ring: HEX.dk2 }],
    labels: [
      { series: names.ai, idx: last, text: `Today ≈\n${Dv('hero_window_end', dotP[last].date, 'month')}`, pos: 'r', halo: true },
      { series: names.dot, idx: pk, text: '2000 top', pos: 't' },
    ],
    padL: 0.5, padR: 0.15, padT: 0.3, padB: 0.36,
    spec: { kind: 'index_overlay', index: 'IXIC', rank: 1, series: names },
  });
  text(s, 'Nasdaq Composite, multiple of its end-1994 level. White: its path since end-2022, laid on its closest 1990s window.', box.x + 0.5, box.y + box.h + 0.05, box.w - 0.5, 0.5, { fontSize: 11, color: ON_DARK });
}

// ---------------------------------------------------------------- 2. summary
{
  const s = newSlide('DVA_CONTENT');
  check(fv('index_now', { index: 'IXIC' }, 'weeks_to_dotcom_peak') > 0 && fv('index_now', { index: 'SOX' }, 'weeks_to_dotcom_peak') < 0, 'Nasdaq before, SOX after the 2000 top');
  const nv = pairPaths('NVDA', 'CSCO', 'start', 0);
  check(nv.dates[nv.n - 1] === fv('index_now', { index: 'IXIC' }, 'same_week_date'), 'Nvidia’s same week is the index same-week date');
  CQ('leader_pe', 'measure', 'forward P/E');
  const cards = [
    {
      big: IN('IXIC', 'best_fit_end', 'month'),
      head: 'Where the Nasdaq sits',
      body: `Its path since end-2022 best fits the 1990s window ending ${IN('IXIC', 'best_fit_end', 'date')}, ${IN('IXIC', 'weeks_to_dotcom_peak', 'weeks')} weeks before the 2000 top (fit ${IN('IXIC', 'best_fit_rmse', 'rmse')}).`,
    },
    {
      big: IN('SOX', 'best_fit_end', 'month'),
      head: 'Where chips sit',
      body: `The chip index (SOX) best fits the window ending ${IN('SOX', 'best_fit_end', 'date')}, ${IN('SOX', 'weeks_to_dotcom_peak', 'weeks')} weeks after its 2000 top (fit ${IN('SOX', 'best_fit_rmse', 'rmse')}).`,
    },
    {
      big: AM('NVDA', 'CSCO', 'ai_multiple_now', 'mult', 1),
      head: 'Nvidia since end-2022',
      body: `Cisco was up ${AM('NVDA', 'CSCO', 'dotcom_multiple_same_week', 'mult', 1)} after the same number of weeks from end-1994, on ${Dv('nvda_same_week', nv.dates[nv.n - 1], 'date')}.`,
    },
    {
      big: VN('NVDA', 'pe_fwd', 'mult', 1),
      head: 'Nvidia’s forward P/E',
      body: `Cisco traded at ${CX('leader_pe', 'then_value', 'mult', 0)} forward earnings on ${CQ('leader_pe', 'dotcom', 'Mar 24, 2000')}. The S&P 500: ${CX('spx_fwd_pe', 'now_value', 'mult', 1)} now, about ${CX('spx_fwd_pe', 'then_value', 'mult', 0)} then.`,
    },
  ];
  header(s, {
    kicker: 'Summary',
    title: 'The Nasdaq reads 1998; chips read mid-2000',
    sub: 'Each path since the end of 2022 is matched to the closest stretch of the 1995–2003 record: the same index’s, or a dotcom leader’s.',
    source: `Prices: Yahoo Finance and the CMU stock archive, weekly closes to ${asOf()}. Valuations: Yahoo Finance; Cisco and the S&P 500 in 2000: Marketwise; the S&P 500 now: FactSet.`,
    notes: `Four numbers carry the story. The Nasdaq’s path matches late 1998, ${IN('IXIC', 'weeks_to_dotcom_peak', 'weeks')} weeks before the 2000 top. The chip index matches mid-2000, after its top. Nvidia is up about as much as Cisco was at the same point of its run, at a fraction of Cisco’s valuation.`,
  });
  const cw = (CW - 3 * 0.3) / 4;
  cards.forEach((c, i) => {
    const x = MX + i * (cw + 0.3);
    card(s, x, CT, cw, 2.55, `summary-card-${i + 1}`);
    text(s, c.big, x + 0.2, CT + 0.18, cw - 0.4, 0.7, { fontSize: 34, bold: true, fontFace: THEME.headFontFace, valign: 'middle' });
    text(s, c.head, x + 0.2, CT + 0.96, cw - 0.4, 0.32, { fontSize: 15, bold: true });
    text(s, c.body, x + 0.2, CT + 1.3, cw - 0.4, 1.18, { fontSize: 13 });
  });
  for (const t of ['WDC', 'STX']) check(fv('ai_names', { ticker: t }, 'you_are_here') === fv('ai_names', { ticker: 'MU' }, 'you_are_here'), `${t} window ends with Micron's`);
  const y2 = CT + 2.85;
  text(s, 'What the matching says', MX, y2, CW, 0.34, { fontSize: 16, bold: true });
  s.addText(bullets([
    `Memory traces Sun Microsystems: Micron, Western Digital and Seagate to ${AN('MU', 'you_are_here', 'date')} and SK Hynix to ${AN('000660.KS', 'you_are_here', 'date')}, weeks before Sun’s ${W('SUNW', 'peak_date', 'month')} peak.`,
    `Nvidia’s closest twin is JDS Uniphase, matched to ${AN('NVDA', 'you_are_here', 'date')}: ${AN('NVDA', 'weeks_to_analog_peak', 'weeks')} weeks before JDSU’s peak (fit ${AN('NVDA', 'fit_rmse', 'rmse')}).`,
    `Valuations are far below 2000’s, but the Fed is expected to raise rates on ${CQ('fed', 'now', 'Dec 9')}, as it did into the 2000 top.`,
  ]), TB({ x: MX, y: y2 + 0.4, w: CW, h: 1.25, fontSize: 14, color: C.text1 }));
}

// ---------------------------------------------------------------- 3. method
{
  const s = newSlide('DVA_CONTENT');
  const nW = DS.dotcom_winners.length, nA = DS.ai_names.length, nB = new Set(DS.ai_names.map((r) => r.bucket)).size;
  const steps = [
    ['Rank the dotcom winners', `${Dv('n_dotcom_winners', nW, 'int')} dotcom-era tech stocks, each from its start (the end-1994 close, or its first close on record if later) to its highest close before 2002.`],
    ['Benchmark five leaders', 'Cisco, Yahoo!, Qualcomm, Sun Microsystems and JDS Uniphase, each against the Nasdaq Composite and the S&P 500 over its own window.'],
    ['Collect the AI names', `${Dv('n_ai_names', nA, 'int')} AI-era stocks in ${Dv('n_ai_groups', nB, 'int')} groups, from the end-2022 close (or a later start) to ${asOf()}, in US dollars.`],
    ['Slide and score', 'Each AI path is slid along each leader’s 1995–2003 weekly path. The closest window names the twin; its last week is “you are here”.'],
  ];
  header(s, {
    kicker: 'Method',
    title: 'How the matching works',
    sub: 'Weekly closes, split-adjusted, price only (no dividends). Each path is a multiple of its first weekly close: all begin at 1.0×.',
    source: 'Fit: the root-mean-square gap between the two log price paths over the matched weeks. The whole weekly path is matched.',
    notes: 'The fit is a root-mean-square gap in log points: below 0.10 the paths are very close, 0.10 to 0.30 close, 0.30 to 0.50 loose but the same shape, above 0.50 a different path. A low fit with a low correlation means a flat path matched a flat stretch.',
  });
  const cw = (CW - 3 * 0.3) / 4;
  steps.forEach(([h, b], i) => {
    const x = MX + i * (cw + 0.3);
    card(s, x, CT, cw, 2.3, `step-${i + 1}`);
    numCircle(s, x + 0.2, CT + 0.2, 0.5, String(i + 1), `step-${i + 1}-number`);
    text(s, h, x + 0.85, CT + 0.2, cw - 1.0, 0.5, { fontSize: 15, bold: true, valign: 'middle' });
    text(s, b, x + 0.2, CT + 0.85, cw - 0.4, 1.4, { fontSize: 13 });
  });
  // The fit scale, with examples from the study placed on it
  const y0 = CT + 2.62, x0 = MX + 0.1, x1 = MX + CW - 0.1, vmax = 0.6;
  const X = (v) => x0 + ((x1 - x0) * Math.min(v, vmax)) / vmax;
  text(s, 'Reading the fit (lower is closer)', MX, y0, 6, 0.32, { fontSize: 15, bold: true });
  const bands = [[0, 0.1, '0E1726', 'very close'], [0.1, 0.3, '3B4A66', 'close'], [0.3, 0.5, '8A97AD', 'loose, same shape'], [0.5, 0.6, 'D5DBE5', 'a different path']];
  bands.forEach(([a, b, col, lab], i) => {
    s.addShape(pres.shapes.RECTANGLE, { x: X(a), y: y0 + 0.66, w: X(b) - X(a) - 0.03, h: 0.26, fill: { color: col }, line: { type: 'none' }, objectName: `fit-band-${i + 1}` });
    text(s, lab, X(a), y0 + 0.97, X(b) - X(a) - 0.05, 0.3, { fontSize: 12, color: C.accent6 });
  });
  for (const v of [0, 0.1, 0.3, 0.5]) text(s, v.toFixed(2), X(v) - 0.25, y0 + 0.4, 0.5, 0.24, { fontSize: 12, color: C.accent6, align: 'center' });
  const ex = [
    ['Nasdaq', IN('IXIC', 'best_fit_rmse', 'rmse'), fv('index_now', { index: 'IXIC' }, 'best_fit_rmse')],
    ['Seagate', AN('STX', 'fit_rmse', 'rmse'), fv('ai_names', { ticker: 'STX' }, 'fit_rmse')],
    ['Nvidia', AN('NVDA', 'fit_rmse', 'rmse'), fv('ai_names', { ticker: 'NVDA' }, 'fit_rmse')],
    ['SanDisk', AN('SNDK', 'fit_rmse', 'rmse'), fv('ai_names', { ticker: 'SNDK' }, 'fit_rmse')],
  ];
  ex.forEach(([lab, t, v], i) => {
    const x = X(v);
    vline(s, x, y0 + 1.3, 0.2, '191919', 1, `fit-example-tick-${i + 1}`);
    text(s, `${lab} ${t}`, x - 0.75, y0 + 1.53, 1.5, 0.3, { fontSize: 13, bold: true, align: 'center' });
  });
}

// ---------------------------------------------------------------- 4. section 01
section('01 The dotcom winners');
{
  const s = newSlide('DVA_SECTION');
  header(s, {
    num: '01',
    title: 'The dotcom winners',
    sub: 'Who rallied hardest in the dotcom boom, how far five leaders beat the Nasdaq and the S&P 500, and how hard they fell.',
    notes: 'The dotcom side: the full list of winners, the five leaders against the two benchmarks, and the bust.',
  });
}

// ---------------------------------------------------------------- 5. all winners
{
  const s = newSlide('DVA_CONTENT');
  const all = [...DS.dotcom_winners].sort((a, b) => b.peak_multiple - a.peak_multiple);
  const gains = FIVE.map((t) => fv('dotcom_winners', { ticker: t }, 'peak_multiple'));
  header(s, {
    kicker: '01 · The dotcom winners',
    title: `Five dotcom leaders rose ${Dv('five_min_gain', Math.min(...gains), 'mult', 0)} to ${Dv('five_max_gain', Math.max(...gains), 'mult', 0)}`,
    sub: `Gain from each start (the end-1994 close, or the first close on record) to the highest close before 2002, log scale. In colour: the five this deck follows. For scale: the Nasdaq rose ${BM('IXIC', 'peak_multiple', 'mult', 2)} to its 2000 peak.`,
    source: 'Yahoo Finance; CMU stock archive for Yahoo!, Sun, EMC, Nortel, Lucent, Broadcom (1998–2003) and Juniper. Split-adjusted closes.',
    notes: `All ${Dv('n_dotcom_winners', all.length, 'int')} dotcom-era names ranked by their gain from start to peak. The five followed through the deck are in colour; the others are grey.`,
  });
  const halves = [all.slice(0, 18), all.slice(18)];
  halves.forEach((h, k) => {
    const rev = [...h].reverse(); // the first category is drawn at the bottom
    const box = { x: MX + k * (CW / 2 + 0.1) - 0.05, y: CT - 0.05, w: CW / 2 - 0.05, h: CB - CT + 0.05 };
    barChart(s, box, k === 0 ? 'Gain to peak, ranks 1-18' : `Gain to peak, ranks 19-${all.length}`, rev.map((r) => r.company), rev.map((r) => r.peak_multiple),
      rev.map((r) => (r.focus ? TWIN[r.ticker].hex : OTHER_BAR)),
      { min: 1, max: 1000, labelFmt: '[>=100]0"×";0.0"×"', axisFmt: 'General"×"', extra: { valAxisLogScaleBase: 10 } },
      { kind: 'winners_bar', tickers: rev.map((r) => r.ticker) });
  });
}

// ---------------------------------------------------------------- 6. five vs benchmarks, paths
{
  const s = newSlide('DVA_CONTENT');
  header(s, {
    kicker: '01 · The dotcom winners',
    title: 'Five leaders vs the Nasdaq and S&P 500',
    sub: `Weekly closes as a multiple of each start (end-1994; Yahoo! from its first trading day, ${W('YHOO', 'start', 'date')}), log scale.`,
    source: 'Yahoo Finance; CMU stock archive (Yahoo!, Sun). Nasdaq Composite and S&P 500 from Yahoo Finance.',
    notes: 'The five leaders’ paths from 1995 to 2003 against the Nasdaq Composite (dark grey) and the S&P 500 (light grey, dashed). Each multiplied many times more than the indices, then gave most of it back.',
  });
  const base = pathOf('dotcom_paths', { series: 'CSCO' });
  const xs = base.map((r) => fy(r.date));
  const ser = (k) => {
    const m = new Map(rows('dotcom_paths', { series: k }).map((r) => [r.date, r.multiple]));
    check([...m.keys()].every((d) => base.some((b) => b.date === d)), `${k} weeks are on the shared calendar`);
    return base.map((r) => (m.has(r.date) ? m.get(r.date) : null));
  };
  const box = { x: MX - 0.05, y: CT - 0.1, w: 8.45, h: CB - CT + 0.1 };
  lineChart(s, box, xs, [
    ...FIVE.map((t) => ({ name: CO(t), color: TWIN[t].hex, y: ser(t) })),
    { name: 'Nasdaq Composite', color: NASDAQ_GREY, y: ser('IXIC') },
    { name: 'S&P 500', color: SPX_GREY, y: ser('GSPC'), dash: 'sysDash' },
  ], { xRange: [1995, 2004], padT: 0.62, spec: { kind: 'dotcom_paths', series: [...FIVE, 'IXIC', 'GSPC'] } });
  const x = MX + 8.65, w = CW - 8.65;
  text(s, 'Start to peak', x, CT, w, 0.32, { fontSize: 15, bold: true });
  table(s, x, CT + 0.4, [1.75, 0.75, 0.95], ['', 'Gain', 'Peak'], [
    ...FIVE.map((t) => [{ text: swatch(t, CO(t)) }, W(t, 'peak_multiple', 'mult'), W(t, 'peak_date', 'month')]),
    ['Nasdaq Composite', BM('IXIC', 'peak_multiple', 'mult', 2), BM('IXIC', 'peak_date', 'month')],
    ['S&P 500', BM('GSPC', 'peak_multiple', 'mult', 2), BM('GSPC', 'peak_date', 'month')],
  ], { fontSize: 13, rowH: 0.36 });
  text(s, `Gain is a multiple of the start price: ${W('CSCO', 'peak_multiple', 'mult')} means Cisco’s peak close was about ${Dv('csco_gain_whole', Math.round(fv('dotcom_winners', { ticker: 'CSCO' }, 'peak_multiple')), 'int')} times its end-1994 close.`, x, CT + 3.4, w, 0.9, { fontSize: 12, color: C.accent6 });
}

// ---------------------------------------------------------------- 7. benchmarked
{
  const s = newSlide('DVA_CONTENT');
  const vs = FIVE.map((t) => fv('dotcom_winners', { ticker: t }, 'vs_nasdaq'));
  header(s, {
    kicker: '01 · The dotcom winners',
    title: `Each beat the Nasdaq by ${Dv('five_min_vs_nasdaq', Math.min(...vs), 'mult', 0)} to ${Dv('five_max_vs_nasdaq', Math.max(...vs), 'mult', 0)}`,
    sub: 'Gain from each start to its peak, against the Nasdaq Composite and the S&P 500 over the same window. The “vs” columns divide the stock’s gain by the index’s.',
    source: 'Yahoo Finance; CMU stock archive (Yahoo!, Sun). Benchmarks run from the same start date to the same peak date as each stock.',
    notes: `JDS Uniphase’s gain was ${W('JDSU', 'vs_nasdaq', 'mult', 1)} the Nasdaq’s over its window, and Cisco’s ${W('CSCO', 'vs_nasdaq', 'mult', 1)}. Against the S&P 500 the margins are wider: ${W('JDSU', 'vs_spx', 'mult', 1)} and ${W('CSCO', 'vs_spx', 'mult', 1)}.`,
  });
  table(s, MX, CT + 0.05, [2.1, 1.35, 1.25, 0.9, 0.95, 0.95, 0.95, 0.9], ['Leader', 'From', 'Peak', 'Gain', 'Nasdaq', 'S&P 500', 'vs Nasdaq', 'vs S&P'],
    FIVE.map((t) => [
      { text: swatch(t, CO(t)) }, W(t, 'start', 'date'), W(t, 'peak_date', 'date'), W(t, 'peak_multiple', 'mult'),
      W(t, 'nasdaq_multiple', 'mult', 2), W(t, 'spx_multiple', 'mult', 2), W(t, 'vs_nasdaq', 'mult', 1), W(t, 'vs_spx', 'mult', 1),
    ]), { fontSize: 13, rowH: 0.46, align: ['left', 'left', 'left', 'right', 'right', 'right', 'right', 'right'] });
  const box = { x: MX + 9.65, y: CT - 0.1, w: CW - 9.6, h: 2.85 };
  const rev = [...FIVE].reverse();
  barChart(s, box, 'Gain divided by the Nasdaq gain', rev.map((t) => TWIN[t].short), rev.map((t) => fv('dotcom_winners', { ticker: t }, 'vs_nasdaq')), rev.map((t) => TWIN[t].hex),
    { min: 0, max: 60, unit: 20, labelFmt: '0.0"×"', axisFmt: '0"×"', gap: 50, extra: { showTitle: true, title: 'Times the Nasdaq’s gain' } },
    { kind: 'bar_field', ds: 'dotcom_winners', field: 'vs_nasdaq', tickers: rev });
  const y = CT + 2.95;
  text(s, 'The benchmarks, end-1994 to their 2000 peaks', MX, y, CW, 0.32, { fontSize: 15, bold: true });
  const bm = [['IXIC', 'Nasdaq Composite'], ['GSPC', 'S&P 500'], ['SOX', 'Chip index (SOX)']];
  const bw = (CW - 2 * 0.3) / 3;
  bm.forEach(([k, lab], i) => {
    const x = MX + i * (bw + 0.3);
    card(s, x, y + 0.38, bw, 0.9, `benchmark-${k}`);
    text(s, BM(k, 'peak_multiple', 'mult', 2), x + 0.2, y + 0.43, 1.6, 0.8, { fontSize: 30, bold: true, fontFace: THEME.headFontFace, valign: 'middle' });
    text(s, [{ text: lab, options: { bold: true, breakLine: true } }, { text: `peak ${BM(k, 'peak_date', 'date')}` }], x + 1.85, y + 0.48, bw - 2.0, 0.7, { fontSize: 13, valign: 'middle' });
  });
}

// ---------------------------------------------------------------- 8. the bust
{
  const s = newSlide('DVA_CONTENT');
  const p2t = FIVE.map((t) => fv('dotcom_winners', { ticker: t }, 'peak_to_trough_pct'));
  for (const k of ['GSPC', 'SOX']) check(fv('dotcom_benchmarks', { index: k }, 'trough_date') === fv('dotcom_benchmarks', { index: 'IXIC' }, 'trough_date'), 'indices share the 2002 low date');
  check(FIVE.every((t) => fv('dotcom_winners', { ticker: t }, 'end2003_multiple') > 1), 'all five ended 2003 above their starts');
  check(FIVE.every((t) => fv('dotcom_winners', { ticker: t }, 'peak_to_trough_pct') < fv('dotcom_benchmarks', { index: 'IXIC' }, 'peak_to_trough_pct')), 'each fell more than the Nasdaq');
  header(s, {
    kicker: '01 · The dotcom winners',
    title: `Then all five fell ${Dv('five_min_fall', Math.max(...p2t), 'fall', 0)} to ${Dv('five_max_fall', Math.min(...p2t), 'fall', 0)}`,
    sub: `Peak close to the lowest close after it, through 2003. Indices: from the 2000 peak to the ${BM('IXIC', 'trough_date', 'date')} low.`,
    source: 'Yahoo Finance; CMU stock archive (Yahoo!, Sun). End-2003: last close of 2003 as a multiple of each start.',
    notes: `Every leader fell further than the Nasdaq’s ${BM('IXIC', 'peak_to_trough_pct', 'fall')}. Even so, all five ended 2003 above where they started, because their gains to the peak had been so large.`,
  });
  const items = [
    ...[...FIVE].sort((a, b) => fv('dotcom_winners', { ticker: a }, 'peak_to_trough_pct') - fv('dotcom_winners', { ticker: b }, 'peak_to_trough_pct'))
      .map((t) => ({ k: t, label: TWIN[t].short, v: fv('dotcom_winners', { ticker: t }, 'peak_to_trough_pct'), color: TWIN[t].hex })),
    ...[['SOX', 'Chip index (SOX)'], ['IXIC', 'Nasdaq'], ['GSPC', 'S&P 500']].map(([k, label]) => ({ k, label, v: fv('dotcom_benchmarks', { index: k }, 'peak_to_trough_pct'), color: OTHER_BAR })),
  ];
  const rev = [...items].reverse();
  barChart(s, { x: MX - 0.05, y: CT - 0.1, w: 7.6, h: CB - CT + 0.1 }, 'Peak to trough', rev.map((i) => i.label), rev.map((i) => i.v), rev.map((i) => i.color),
    { min: -120, max: 0, hideAxis: true, labelFmt: '0.0"%";"−"0.0"%"', gap: 40 }, { kind: 'bust_bar', keys: rev.map((i) => i.k) });
  const x = MX + 8.0, w = CW - 8.0;
  text(s, 'Still above their starts at the end of 2003', x, CT, w, 0.6, { fontSize: 15, bold: true });
  const byEnd = [...FIVE].sort((a, b) => fv('dotcom_winners', { ticker: b }, 'end2003_multiple') - fv('dotcom_winners', { ticker: a }, 'end2003_multiple'));
  table(s, x, CT + 0.65, [2.2, 0.95, 0.95], ['Leader', 'Peak', 'End-2003'],
    byEnd.map((t) => [{ text: swatch(t, CO(t)) }, W(t, 'peak_multiple', 'mult'), W(t, 'end2003_multiple', 'mult', 1)]), { fontSize: 13, rowH: 0.4 });
  text(s, 'Both columns are multiples of each start price.', x, CT + 3.3, w, 0.5, { fontSize: 12, color: C.accent6 });
}

// ---------------------------------------------------------------- 9. section 02
section('02 AI names that trace them');
{
  const s = newSlide('DVA_SECTION');
  header(s, {
    num: '02',
    title: 'The AI names that trace them',
    sub: `${Dv('n_ai_names', DS.ai_names.length, 'int')} AI-era stocks, each slid along the five leaders’ paths to find its closest dotcom twin, and where that puts it on the twin’s clock.`,
    notes: 'Every AI name matched to its closest dotcom twin.',
  });
}

// ---------------------------------------------------------------- 10. who maps to whom
{
  const s = newSlide('DVA_CONTENT');
  const groups = [...new Set(DS.ai_names.map((r) => r.bucket))];
  const cnt = (b, J) => DS.ai_names.filter((r) => r.bucket === b && r.best_analog === J).length;
  const tot = (J) => DS.ai_names.filter((r) => r.best_analog === J).length;
  const size = (b) => DS.ai_names.filter((r) => r.bucket === b).length;
  const order = Object.keys(TWIN).sort((a, b) => tot(b) - tot(a) || a.localeCompare(b));
  groups.sort((a, b) => size(b) - size(a) || a.localeCompare(b));
  check(order[0] === 'QCOM' && order[1] === 'SUNW', 'Qualcomm and Sun are the two most common twins');
  const top2 = tot('QCOM') + tot('SUNW');
  check(top2 * 2 > DS.ai_names.length, 'Qualcomm and Sun are a majority');
  const leansTo = (b) => {
    const best = Math.max(...Object.keys(TWIN).map((J) => cnt(b, J)));
    const tops = Object.keys(TWIN).filter((J) => cnt(b, J) === best);
    return tops.length === 1 ? tops[0] : null;
  };
  check(leansTo('Memory/Storage') === 'SUNW' && leansTo('Networking/Optical') === 'SUNW' && leansTo('Hyperscale/Cloud') === 'QCOM', 'group leanings named in the notes');
  header(s, {
    kicker: '02 · AI names that trace them',
    title: 'Most AI names trace Qualcomm or Sun',
    sub: `Closest dotcom twin of each of the ${Dv('n_ai_names', DS.ai_names.length, 'int')} AI names, by group. Qualcomm and Sun together: ${Dv('n_qcom_plus_sunw', top2, 'int')}.`,
    source: 'Twin: the dotcom leader whose 1995–2003 path has the window closest to the AI name’s whole weekly path (lowest fit).',
    notes: `${Dv('n_twin:QCOM', tot('QCOM'), 'int')} names trace Qualcomm and ${Dv('n_twin:SUNW', tot('SUNW'), 'int')} trace Sun. Memory and networking lean to Sun; the hyperscalers to Qualcomm, most of them to the turn of 1999, before its surge that spring.`,
  });
  const rev = [...groups].reverse();
  check(Math.max(...groups.map(size)) <= 10, 'the largest group fits the axis');
  addChart(s, pres.charts.BAR, order.map((J) => ({ name: TWIN[J].short, labels: rev, values: rev.map((b) => cnt(b, J)) })), {
    x: MX - 0.05, y: CT - 0.1, w: 8.6, h: CB - CT + 0.1, barDir: 'bar', barGrouping: 'stacked', barGapWidthPct: 45,
    chartColors: order.map((J) => TWIN[J].hex), showValue: true, dataLabelPosition: 'ctr', dataLabelFormatCode: '0;;;',
    valAxisMinVal: 0, valAxisMaxVal: 10, valAxisMajorUnit: 1, valAxisLabelFormatCode: '0', valGridLine: { color: GRID, size: 1 }, catGridLine: { style: 'none' },
    catAxisLineShow: false, valAxisLineShow: false, catAxisMajorTickMark: 'none', valAxisMajorTickMark: 'none', showLegend: true, legendPos: 't', ...chartText(),
  }, { spec: { kind: 'twin_stack', groups: rev, twins: order }, post: { serLabelColor: Object.fromEntries(order.map((J) => [TWIN[J].short, TWIN[J].labelOn])) } });
  const x = MX + 9.0, w = CW - 9.0;
  text(s, 'Closest twin, all groups', x, CT, w, 0.32, { fontSize: 15, bold: true });
  table(s, x, CT + 0.4, [2.1, 1.0], ['Twin', 'AI names'], order.map((J) => [{ text: swatch(J, CO(J)) }, Dv(`n_twin:${J}`, tot(J), 'int')]), { fontSize: 13, rowH: 0.38 });
  const before = DS.ai_names.filter((r) => r.weeks_to_analog_peak > 0).length;
  text(s, `${Dv('n_before_twin_peak', before, 'int')} of the ${Dv('n_ai_names', DS.ai_names.length, 'int')} sit before their twin’s peak on its clock; ${Dv('n_after_twin_peak', DS.ai_names.length - before, 'int')} are past it.`, x, CT + 2.85, w, 0.9, { fontSize: 13 });
}

// ---------------------------------------------------------------- 11. the clock, all 53
{
  const s = newSlide('DVA_CONTENT');
  const before = DS.ai_names.filter((r) => r.weeks_to_analog_peak > 0).length;
  header(s, {
    kicker: '02 · AI names that trace them',
    title: 'Where each AI name sits on its twin’s clock',
    sub: 'Each dot is one AI name: where its matched window ends, in weeks from its twin’s peak, against its fit.',
    source: 'Weeks from the end of the matched window to the twin’s highest close before 2002. Fit: root-mean-square gap between the log price paths.',
    notes: `Most names sit left of the line, before their twin’s peak: ${Dv('n_before_twin_peak', before, 'int')} of ${Dv('n_ai_names', DS.ai_names.length, 'int')}. The US memory names and SK Hynix sit just before Sun’s peak; SanDisk and Kioxia sit after Qualcomm’s and JDSU’s.`,
  });
  const pts = DS.ai_names.map((r) => ({ t: r.ticker, J: r.best_analog, x: -r.weeks_to_analog_peak, y: r.fit_rmse }));
  const xs = pts.map((p) => p.x);
  const xmin = Math.floor((Math.min(...xs) - 10) / 50) * 50, xmax = Math.ceil((Math.max(...xs) + 10) / 50) * 50;
  const ymax = Math.ceil((Math.max(...pts.map((p) => p.y)) + 0.02) * 10) / 10;
  check(Math.min(...pts.map((p) => p.y)) >= 0.1, 'fits sit inside the axis');
  const twins = Object.keys(TWIN);
  const box = { x: MX - 0.05, y: CT - 0.15, w: CW + 0.1, h: CB - CT + 0.15 };
  const opts = {
    ...box, lineSize: 0, lineDataSymbol: 'circle', lineDataSymbolSize: 10, lineDataSymbolLineColor: 'FFFFFF', lineDataSymbolLineSize: 1,
    chartColors: twins.map((J) => TWIN[J].hex), valAxisMinVal: 0.1, valAxisMaxVal: ymax, valAxisMajorUnit: 0.1, valAxisOrientation: 'maxMin',
    valAxisLabelFormatCode: '0.0', catAxisMinVal: xmin, catAxisMaxVal: xmax, catAxisMajorUnit: 50,
    valAxisCrossesAt: 'max', catAxisCrossesAt: 'autoZero', showLegend: true, legendPos: 't',
    catGridLine: { style: 'none' }, valGridLine: { color: GRID, size: 1 }, catAxisLineShow: true, catAxisLineColor: AXIS,
    valAxisLineShow: true, valAxisLineColor: '191919', ...chartText(),
    layout: plotIn(box.w, box.h, 0.8, 0.3, 0.5, 0.62),
    showValAxisTitle: true, valAxisTitle: 'Fit (top: closest)', valAxisTitleFontSize: 11, valAxisTitleColor: '595959', valAxisTitleFontFace: '+mn-lt',
    showCatAxisTitle: true, catAxisTitle: 'Weeks from the twin’s peak (negative: before it)', catAxisTitleFontSize: 11, catAxisTitleColor: '595959', catAxisTitleFontFace: '+mn-lt',
  };
  const data = [{ name: 'X', values: xs }, ...twins.map((J) => ({ name: TWIN[J].short, values: pts.map((p) => (p.J === J ? p.y : null)) }))];
  const pos = { NVDA: 'l', MU: 'r', WDC: 'b', STX: 'l', '000660.KS': 'r', '005930.KS': 'l', SNDK: 't', '285A.T': 'b' };
  const labels = FOCUS.map((t) => {
    const i = pts.findIndex((p) => p.t === t);
    return { series: TWIN[pts[i].J].short, idx: i, text: SHORT[t], pos: pos[t], halo: t === '000660.KS' || t === 'MU' };
  });
  addChart(s, pres.charts.SCATTER, data, opts, {
    spec: { kind: 'clock', tickers: pts.map((p) => p.t), twins },
    post: { xFmt: '0', yTickLblPos: 'low', labels, labelColor: '191919', haloColor: HEX.lt1 },
  });
  const p0 = box.x + box.w * (opts.layout.x + (opts.layout.w * (0 - xmin)) / (xmax - xmin));
  text(s, 'twin’s peak', p0 + 0.06, box.y + box.h * opts.layout.y + 0.04, 1.2, 0.26, { fontSize: 11, color: C.accent6, italic: true });
  MAN.diagrams.push({ slide: SN, kind: 'clock_peak_line', x: 0 });
}

// ---------------------------------------------------------------- 12. grouped by twin
{
  const s = newSlide('DVA_CONTENT');
  const tot = (J) => DS.ai_names.filter((r) => r.best_analog === J).length;
  const order = Object.keys(TWIN).sort((a, b) => tot(b) - tot(a) || a.localeCompare(b));
  const bestOf = (J) => DS.ai_names.filter((r) => r.best_analog === J).sort((a, b) => a.fit_rmse - b.fit_rmse)[0];
  header(s, {
    kicker: '02 · AI names that trace them',
    title: `All ${Dv('n_ai_names', DS.ai_names.length, 'int')} AI names, by closest twin`,
    sub: 'Sorted by fit within each twin (lower is closer). Bold: Nvidia and the memory names covered in section 03.',
    source: 'Fit: root-mean-square gap between the log price paths over the matched window. Each name from the end-2022 close or a later start.',
    notes: `The closest match for each leader: ${order.map((J) => `${TWIN[J].head}, ${bestOf(J).name} (${AN(bestOf(J).ticker, 'fit_rmse', 'rmse')})`).join('; ')}.`,
  });
  const colW = (CW - 4 * 0.18) / 5;
  order.forEach((J, k) => {
    const list = DS.ai_names.filter((r) => r.best_analog === J).sort((a, b) => a.fit_rmse - b.fit_rmse);
    const x = MX + k * (colW + 0.18);
    table(s, x, CT - 0.02, [colW - 0.6, 0.6], [swatch(J, `${TWIN[J].head} (${Dv(`n_twin:${J}`, list.length, 'int')})`), 'Fit'],
      list.map((r) => {
        const f = FOCUS.includes(r.ticker);
        return [{ text: r.name, options: { bold: f } }, { text: AN(r.ticker, 'fit_rmse', 'rmse'), options: { bold: f } }];
      }), { fontSize: 11, headSize: 12, rowH: 0.262 });
  });
}

// ---------------------------------------------------------------- 13. section 03
section('03 Nvidia and memory');
{
  const s = newSlide('DVA_SECTION');
  header(s, {
    num: '03',
    title: 'Nvidia and memory, side by side',
    sub: 'Nvidia against Cisco week for week and against its closest twin, JDS Uniphase; Micron, SK Hynix, Western Digital, Seagate, SanDisk, Samsung and Kioxia against theirs.',
    notes: 'Nvidia and the seven memory and storage names next to their dotcom twins.',
  });
}

// ---------------------------------------------------------------- 14. NVDA vs CSCO, same calendar
{
  const s = newSlide('DVA_CONTENT');
  const box = { x: MX - 0.05, y: CT - 0.1, w: 8.5, h: CB - CT + 0.1 };
  const { P } = pairChart(s, box, 'NVDA', 'CSCO', 'start', {
    ext: 'all', nowText: `Nvidia now ${AM('NVDA', 'CSCO', 'ai_multiple_now', 'mult', 1)}`, nowPos: 'r', nowHalo: true, xRange: [1995, 2004],
  });
  check(P.dates[P.n - 1] === fv('index_now', { index: 'IXIC' }, 'same_week_date'), 'same week is the index same-week date');
  header(s, {
    kicker: '03 · Nvidia and memory',
    title: 'Same week, similar gain: Nvidia vs Cisco',
    sub: `Nvidia since ${aiT0()}, laid on Cisco’s path since the end of 1994, week for week. Log scale.`,
    source: 'Yahoo Finance weekly closes. Both lines start at 1.0× in the first week.',
    notes: `Lining up end-2022 with end-1994, Nvidia today is up about as much as Cisco was on ${Dv('nvda_same_week', P.dates[P.n - 1], 'date')}. The shapes differ: from the same start the fit is ${AM('NVDA', 'CSCO', 'same_start_rmse', 'rmse')}, a different path. Cisco then rose to ${W('CSCO', 'peak_multiple', 'mult')} by ${W('CSCO', 'peak_date', 'date')} and fell ${W('CSCO', 'peak_to_trough_pct', 'fall')} from there.`,
  });
  const x = MX + 8.75, w = CW - 8.75;
  card(s, x, CT, w, 4.45, 'nvda-csco-facts');
  const lines = [
    [`${AM('NVDA', 'CSCO', 'ai_multiple_now', 'mult', 1)} vs ${AM('NVDA', 'CSCO', 'dotcom_multiple_same_week', 'mult', 1)}`, `Nvidia today vs Cisco on ${Dv('nvda_same_week', P.dates[P.n - 1], 'date')}, the same week of its run.`],
    [AM('NVDA', 'CSCO', 'same_start_rmse', 'rmse'), 'Fit of the two paths from the same start: the endpoints nearly match, the paths do not.'],
    [W('CSCO', 'peak_multiple', 'mult'), `Cisco’s peak, on ${W('CSCO', 'peak_date', 'date')}. It then fell ${W('CSCO', 'peak_to_trough_pct', 'fall')}.`],
  ];
  lines.forEach(([big, small], i) => {
    const y = CT + 0.2 + i * 1.42;
    text(s, big, x + 0.22, y, w - 0.44, 0.55, { fontSize: 26, bold: true, fontFace: THEME.headFontFace });
    text(s, small, x + 0.22, y + 0.56, w - 0.44, 0.8, { fontSize: 13 });
  });
}

// ---------------------------------------------------------------- 15. NVDA vs JDSU, closest window
{
  const s = newSlide('DVA_CONTENT');
  check(fv('ai_names', { ticker: 'NVDA' }, 'weeks_to_analog_peak') > 0, 'Nvidia is before its twin’s peak');
  header(s, {
    kicker: '03 · Nvidia and memory',
    title: 'Nvidia’s closest twin: JDS Uniphase',
    sub: `Nvidia’s path laid on JDSU’s closest-matching weeks (${AN('NVDA', 'window_start', 'date')} to ${AN('NVDA', 'you_are_here', 'date')}). Dashed: what JDSU did next. Log scale.`,
    source: 'The twin’s returns run from the window’s last week. “To its low”: from that week to JDSU’s lowest close through 2003.',
    notes: `Nvidia’s path is closest to JDS Uniphase’s from ${AN('NVDA', 'window_start', 'date')} to ${AN('NVDA', 'you_are_here', 'date')}, ${AN('NVDA', 'weeks_to_analog_peak', 'weeks')} weeks before JDSU’s peak. JDSU then rose ${AN('NVDA', 'analog_next_52w_pct', 'up')} in a year, and its later low was ${AN('NVDA', 'analog_to_low_pct', 'fall')} below that week. The fit, ${AN('NVDA', 'fit_rmse', 'rmse')}, is loose, but the shape is the same (correlation ${AN('NVDA', 'fit_corr', 'num', 2)}).`,
  });
  const box = { x: MX - 0.05, y: CT - 0.1, w: 7.9, h: CB - CT + 0.1 };
  // the legend wraps to two rows at this width: drop the plot below it, as on the five-leaders chart
  pairChart(s, box, 'NVDA', 'JDSU', 'fit', { nowText: `Nvidia now ${AM('NVDA', 'JDSU', 'ai_multiple_now', 'mult', 1)}`, nowPos: 'b', padT: 0.62 });
  const x = MX + 8.1, w = CW - 8.1;
  const fits = Object.keys(TWIN).map((J) => ({ J, v: fv('ai_names', { ticker: 'NVDA' }, `fit_${J.toLowerCase()}`) })).sort((a, b) => a.v - b.v);
  for (const f of fits) check(Math.abs(f.v - fv('analog_matrix', { ticker: 'NVDA', dotcom: f.J }, 'fit_rmse')) < 1e-9, `NVDA fit vs ${f.J} agrees`);
  const rev = [...fits].reverse();
  barChart(s, { x: x - 0.1, y: CT - 0.1, w: w + 0.1, h: 2.3 }, 'Nvidia fit by leader', rev.map((f) => TWIN[f.J].short), rev.map((f) => f.v), rev.map((f) => TWIN[f.J].hex),
    { min: 0, max: 1, unit: 0.25, labelFmt: '0.000', axisFmt: '0.00', extra: { showTitle: true, title: 'Nvidia’s fit to each leader (lower is closer)' } },
    { kind: 'ai_fits', ticker: 'NVDA', twins: rev.map((f) => f.J) });
  table(s, x, CT + 2.4, [2.45, 1.4], ['After the matched week, JDSU', ''], [
    ['Next 26 weeks', AN('NVDA', 'analog_next_26w_pct', 'pct')],
    ['Next 52 weeks', AN('NVDA', 'analog_next_52w_pct', 'pct')],
    ['To its low', AN('NVDA', 'analog_to_low_pct', 'pct')],
    ['Weeks to its peak', AN('NVDA', 'weeks_to_analog_peak', 'weeks')],
  ], { fontSize: 13, rowH: 0.34 });
  text(s, `Fit ${AN('NVDA', 'fit_rmse', 'rmse')}, correlation ${AN('NVDA', 'fit_corr', 'num', 2)}: loose, but the same shape.`, x, CT + 4.2, w, 0.3, { fontSize: 12, color: C.accent6 });
}

// ---------------------------------------------------------------- 16. memory vs Sun
{
  const s = newSlide('DVA_CONTENT');
  for (const t of MEM_SUN) check(fv('ai_names', { ticker: t }, 'weeks_to_analog_peak') > 0, `${t} before Sun’s peak`);
  check(fv('analog_matrix', { ticker: 'MU', dotcom: 'SUNW' }, 'to_next_high_pct') > 0 && fv('analog_matrix', { ticker: '000660.KS', dotcom: 'SUNW' }, 'to_next_high_pct') > 0, 'Sun rose from both matched weeks to its peak');
  header(s, {
    kicker: '03 · Nvidia and memory',
    title: 'Four memory names trace Sun Microsystems',
    sub: 'Black: each name since end-2022. Orange: Sun over its closest window, dashed after it. Dots: today and Sun’s peak. Log scale.',
    source: 'The twin’s returns run from the window’s last week. Micron, Western Digital and Seagate share the same window end, so the same Sun returns.',
    notes: `Micron, Western Digital and Seagate all match Sun’s path to the same week, ${AN('MU', 'you_are_here', 'date')}, ${AN('MU', 'weeks_to_analog_peak', 'weeks')} weeks before Sun’s peak; SK Hynix to ${AN('000660.KS', 'you_are_here', 'date')}, ${AN('000660.KS', 'weeks_to_analog_peak', 'weeks')} weeks before. From those weeks Sun rose to its ${W('SUNW', 'peak_date', 'month')} peak, then fell ${W('SUNW', 'peak_to_trough_pct', 'fall')} from it.`,
  });
  const cells = MEM_SUN.map((t) => pairPaths(t, 'SUNW', 'fit', EXT));
  const vals = cells.flatMap((P) => [...P.aiY, ...P.twY, ...P.nextY].filter((v) => v !== null));
  const yr = decade(Math.min(...vals), Math.max(...vals));
  const xr = [Math.min(...cells.map((P) => Math.floor(P.xs[0]))), Math.max(...cells.map((P) => Math.ceil(P.xs[P.xs.length - 1])))];
  const pw = (CW - 0.3) / 2, phh = (CB - CT - 0.2) / 2;
  MEM_SUN.forEach((t, i) => {
    const x = MX + (i % 2) * (pw + 0.3), y = CT - 0.05 + Math.floor(i / 2) * (phh + 0.2);
    text(s, [
      { text: `${N(t)}`, options: { bold: true, fontSize: 14 } },
      { text: `   now ${AM(t, 'SUNW', 'ai_multiple_now', 'mult', 1)} · fit ${AN(t, 'fit_rmse', 'rmse')} · ${AN(t, 'weeks_to_analog_peak', 'weeks')} weeks before Sun’s peak`, options: { fontSize: 12 } },
    ], x, y, pw, 0.28);
    text(s, `Window ends ${AN(t, 'you_are_here', 'date')}. Sun next: ${AN(t, 'analog_next_26w_pct', 'pct')} in 26 weeks, ${AN(t, 'analog_next_52w_pct', 'pct')} in 52.`, x, y + 0.28, pw, 0.26, { fontSize: 12, color: C.accent6 });
    pairChart(s, { x: x - 0.05, y: y + 0.54, w: pw + 0.05, h: phh - 0.56 }, t, 'SUNW', 'fit', {
      legend: false, yRange: yr, xRange: xr, padT: 0.1, padB: 0.32, padL: 0.55,
      labels: false,
    });
  });
}

// ---------------------------------------------------------------- 17. SNDK, Samsung, Kioxia
{
  const s = newSlide('DVA_CONTENT');
  const trio = ['SNDK', '005930.KS', '285A.T'];
  check(fv('ai_names', { ticker: 'SNDK' }, 'weeks_to_analog_peak') < 0 && fv('ai_names', { ticker: '285A.T' }, 'weeks_to_analog_peak') < 0, 'SanDisk and Kioxia are past their twins’ peaks');
  check(fv('ai_names', { ticker: 'SNDK' }, 'best_analog') === 'QCOM' && fv('ai_names', { ticker: '285A.T' }, 'best_analog') === 'JDSU' && fv('ai_names', { ticker: '005930.KS' }, 'best_analog') === 'QCOM', 'twins named in the notes');
  check(fv('ai_names', { ticker: '005930.KS' }, 'weeks_to_analog_peak') > 0, 'Samsung before Qualcomm’s peak');
  header(s, {
    kicker: '03 · Nvidia and memory',
    title: 'SanDisk and Kioxia: past their twins’ peaks',
    sub: 'Black: each name. Colour: its twin over the closest window, dashed after it. Dots: today and the twin’s peak. Log scale.',
    source: `SanDisk from its ${AN('SNDK', 'start', 'date')} listing and Kioxia from its ${AN('285A.T', 'start', 'date')} IPO: shorter paths, looser fits.`,
    notes: `SanDisk and Kioxia have short histories, so their matches are looser (fits ${AN('SNDK', 'fit_rmse', 'rmse')} and ${AN('285A.T', 'fit_rmse', 'rmse')}), and both land after their twins’ peaks: SanDisk ${AN('SNDK', 'weeks_to_analog_peak', 'weeks')} weeks after Qualcomm’s, Kioxia ${AN('285A.T', 'weeks_to_analog_peak', 'weeks')} weeks after JDSU’s. Samsung, a slower climber, matches Qualcomm ${AN('005930.KS', 'weeks_to_analog_peak', 'weeks')} weeks before its peak.`,
  });
  const pw = (CW - 2 * 0.3) / 3;
  trio.forEach((t, i) => {
    const J = fv('ai_names', { ticker: t }, 'best_analog');
    const x = MX + i * (pw + 0.3), y = CT - 0.05;
    const wk = fv('ai_names', { ticker: t }, 'weeks_to_analog_peak');
    text(s, `${N(t)} vs ${TWIN[J].head}`, x, y, pw, 0.3, { fontSize: 15, bold: true });
    text(s, `now ${AM(t, J, 'ai_multiple_now', 'mult', 1)} · fit ${AN(t, 'fit_rmse', 'rmse')} · window ends ${AN(t, 'you_are_here', 'date')}\n${AN(t, 'weeks_to_analog_peak', 'weeks')} weeks ${wk > 0 ? 'before' : 'after'} ${TWIN[J].short}’s peak`, x, y + 0.32, pw, 0.5, { fontSize: 12 });
    pairChart(s, { x: x - 0.05, y: y + 0.85, w: pw + 0.05, h: 2.75 }, t, J, 'fit', {
      legend: false, padT: 0.1, padB: 0.32, padL: 0.55, labels: false,
    });
    text(s, `${TWIN[J].short} next: ${AN(t, 'analog_next_26w_pct', 'pct')} in 26 weeks, ${AN(t, 'analog_next_52w_pct', 'pct')} in 52, ${AN(t, 'analog_to_low_pct', 'pct')} to its low`, x, y + 3.65, pw, 0.5, { fontSize: 12, color: C.accent6 });
  });
  // SanDisk and Kioxia: the weekly line starts at the first weekly close, not the listing-day close
  const foot = ['SNDK', '285A.T'].map((t) => {
    const J = fv('ai_names', { ticker: t }, 'best_analog');
    const first = pathOf('ai_paths', { ticker: t })[0].date;
    return `${N(t)}’s line starts at its first weekly close (${Dv(`first_week:${t}`, first, 'date')}) and ends at ${AM(t, J, 'ai_multiple_now', 'mult', 1)}; from the listing-day close the gain is ${AN(t, 'multiple_now', 'mult', 1)}.`;
  });
  text(s, foot.join(' '), MX, CT + 4.15, CW, 0.45, { fontSize: 11, color: C.accent6 });
}

// ---------------------------------------------------------------- 18. scorecard
{
  const s = newSlide('DVA_CONTENT');
  for (const t of FOCUS) check(fv('ai_names', { ticker: t }, 'peak_date').startsWith('2026'), `${t} peaked in 2026`);
  header(s, {
    kicker: '03 · Nvidia and memory',
    title: 'Nvidia and memory: the scorecard',
    sub: `Gains from end-2022 (or listing) to ${asOf()}, the fall from each name’s 2026 peak, the closest dotcom twin, and what the twin did after the matched week.`,
    source: 'Twin returns run from the last week of the matched window; “to its low”: to the twin’s lowest close through 2003. SK Hynix, Samsung and Kioxia in US dollars.',
    notes: (() => {
      const wk = (t) => fv('ai_names', { ticker: t }, 'weeks_to_analog_peak');
      check(MEM_SUN.every((t) => wk(t) > 0) && Math.min(...MEM_SUN.map(wk)) === wk('000660.KS') && Math.max(...MEM_SUN.map(wk)) === wk('MU'), 'Sun names: SK Hynix nearest the peak, Micron furthest');
      check(fv('ai_names', { ticker: '005930.KS' }, 'best_analog') === 'QCOM' && wk('005930.KS') > 0, 'Samsung before Qualcomm’s peak');
      check(wk('SNDK') < 0 && wk('285A.T') < 0, 'SanDisk and Kioxia past their twins’ peaks');
      check(FOCUS.every((t) => t === 'NVDA' || wk(t) < wk('NVDA')), 'Nvidia sits earliest on its twin’s clock');
      return `Micron, SK Hynix, Western Digital and Seagate share Sun as a twin and sit ${AN('000660.KS', 'weeks_to_analog_peak', 'weeks')} to ${AN('MU', 'weeks_to_analog_peak', 'weeks')} weeks before its peak; Samsung sits ${AN('005930.KS', 'weeks_to_analog_peak', 'weeks')} weeks before Qualcomm’s. SanDisk and Kioxia are past their twins’ peaks. Nvidia sits earliest, ${AN('NVDA', 'weeks_to_analog_peak', 'weeks')} weeks before JDSU’s.`;
    })(),
  });
  const head = ['Name', 'Since start', 'From peak', 'Twin', 'Fit', 'Window ends', 'Twin’s clock', 'Next 26 wks', 'Next 52 wks', 'To its low'];
  const body = FOCUS.map((t) => {
    const J = fv('ai_names', { ticker: t }, 'best_analog');
    const wk = fv('ai_names', { ticker: t }, 'weeks_to_analog_peak');
    return [
      { text: N(t), options: { bold: true } }, AN(t, 'multiple_now', 'mult', 1), AN(t, 'drawdown_pct', 'pct'), { text: swatch(J, TWIN[J].short) },
      AN(t, 'fit_rmse', 'rmse'), AN(t, 'you_are_here', 'date'), `${AN(t, 'weeks_to_analog_peak', 'weeks')} wks ${wk > 0 ? 'before' : 'after'}`,
      AN(t, 'analog_next_26w_pct', 'pct'), AN(t, 'analog_next_52w_pct', 'pct'), AN(t, 'analog_to_low_pct', 'pct'),
    ];
  });
  table(s, MX, CT, [2.15, 1.1, 1.1, 1.2, 0.75, 1.45, 1.35, 1.05, 1.05, 0.9], head, body,
    { fontSize: 13, headSize: 12, rowH: 0.47, align: ['left', 'right', 'right', 'left', 'right', 'left', 'left', 'right', 'right', 'right'] });
}

// ---------------------------------------------------------------- 19. section 04
section('04 The market in dotcom time');
{
  const s = newSlide('DVA_SECTION');
  header(s, {
    num: '04',
    title: 'The market in dotcom time',
    sub: 'Each index’s path since end-2022 laid over its own 1995–2003 history: where it fits best, what came next, and how today’s pullbacks compare.',
    notes: 'The same question, asked of the indices themselves.',
  });
}

// ---------------------------------------------------------------- 20-21. index overlays
function indexOverlay(I, o) {
  const s = newSlide('DVA_CONTENT');
  const dotP = pathOf('index_paths', { index: I, era: 'dotcom' });
  const aiP = pathOf('index_paths', { index: I, era: 'ai' });
  const ws = fv('index_fits', { index: I, rank: 1 }, 'window_start');
  const s0 = dotP.findIndex((r) => r.date === ws);
  check(s0 >= 0, `${I} window start`);
  const last = s0 + aiP.length - 1;
  check(dotP[last].date === fv('index_fits', { index: I, rank: 1 }, 'window_end'), `${I} overlay ends at the window end`);
  check(fv('index_fits', { index: I, rank: 1 }, 'window_end') === fv('index_now', { index: I }, 'best_fit_end'), `${I} rank-1 window is the best fit`);
  const lvl = dotP[s0].multiple;
  let ss = 0;
  for (let i = 0; i < aiP.length; i++) ss += (Math.log(aiP[i].multiple) - Math.log(dotP[s0 + i].multiple / lvl)) ** 2;
  check(Math.abs(Math.sqrt(ss / aiP.length) - fv('index_fits', { index: I, rank: 1 }, 'rmse')) < 0.0015, `${I} overlay fit`);
  const ov = dotP.map((_, i) => (i >= s0 && i <= last ? lvl * aiP[i - s0].multiple : null));
  const name = fv('index_now', { index: I }, 'name');
  const wk = fv('index_fits', { index: I, rank: 1 }, 'weeks_to_dotcom_peak');
  header(s, {
    kicker: '04 · The market in dotcom time',
    title: o.title,
    sub: `${name} since ${aiT0()}, laid on its closest 1990s window (${IF(I, 1, 'window_start', 'date')} to ${IF(I, 1, 'window_end', 'date')}). Fit ${IF(I, 1, 'rmse', 'rmse')}. Log scale.`,
    source: o.source,
    notes: o.notes(),
  });
  const pkI = dotP.reduce((b, r, i) => (r.multiple > dotP[b].multiple ? i : b), 0);
  const box = { x: MX - 0.05, y: CT - 0.1, w: 8.5, h: CB - CT + 0.1 };
  const short = I === 'SOX' ? 'Chip index (SOX)' : name; // short enough for a one-row legend
  const names = { dot: `${short}, 1995–2003`, ai: `${short} since Dec 2022, on its closest window` };
  lineChart(s, box, dotP.map((r) => fy(r.date)), [
    { name: names.dot, color: SPX_GREY, y: dotP.map((r) => r.multiple) },
    { name: names.ai, color: INK, y: ov },
  ], {
    xRange: [1995, 2004], yClip: 0.02,
    dpts: [{ series: names.ai, idx: last, color: INK, size: 10 }, { series: names.dot, idx: pkI, color: SPX_GREY, size: 8 }],
    labels: [
      { series: names.ai, idx: last, text: `Today ≈\n${Dv(`overlay_end:${I}`, dotP[last].date, 'date')}`, pos: o.nowPos, halo: true },
      { series: names.dot, idx: pkI, text: '2000 peak', pos: o.peakPos },
    ],
    spec: { kind: 'index_overlay', index: I, rank: 1, series: names },
  });
  const x = MX + 8.75, w = CW - 8.75;
  card(s, x, CT, w, 4.45, `${I}-facts`);
  text(s, 'What came next in the 1990s', x + 0.22, CT + 0.15, w - 0.44, 0.32, { fontSize: 15, bold: true });
  table(s, x + 0.22, CT + 0.55, [w - 0.44 - 1.0, 1.0], ['From the window’s end', ''], [
    ['Next 26 weeks', IF(I, 1, 'next_26w_pct', 'pct')],
    ['Next 52 weeks', IF(I, 1, 'next_52w_pct', 'pct')],
    ['To the 2002 low', IF(I, 1, 'to_2002_low_pct', 'pct')],
  ], { fontSize: 13, rowH: 0.34 });
  text(s, [
    { text: `${IF(I, 1, 'weeks_to_dotcom_peak', 'weeks')} weeks ${wk > 0 ? 'before' : 'after'}`, options: { bold: true, fontSize: 20, fontFace: THEME.headFontFace, breakLine: true } },
    { text: `the ${IN(I, 'dotcom_peak_date', 'date')} peak, on the closest window.`, options: { fontSize: 13 } },
  ], x + 0.22, CT + 2.0, w - 0.44, 0.9);
  const wk2 = fv('index_fits', { index: I, rank: 2 }, 'weeks_to_dotcom_peak');
  text(s, `Second-closest window: ends ${IF(I, 2, 'window_end', 'date')} (fit ${IF(I, 2, 'rmse', 'rmse')}), ${IF(I, 2, 'weeks_to_dotcom_peak', 'weeks')} weeks ${wk2 > 0 ? 'before' : 'after'} the top.`, x + 0.22, CT + 2.95, w - 0.44, 1.2, { fontSize: 12, color: C.accent6 });
}
check(fv('index_fits', { index: 'IXIC', rank: 1 }, 'next_52w_pct') > 0, 'Nasdaq rose after its matched window');
indexOverlay('IXIC', {
  title: 'The Nasdaq’s path matches late 1998',
  nowPos: 'r', // the 1990s line runs above it from there on
  peakPos: 't',
  source: 'Yahoo Finance (^IXIC), weekly closes. The closest window starts on the calendar alignment itself (end-1994 = end-2022).',
  notes: () => `The Nasdaq Composite since end-2022 is closest to its own path from ${IF('IXIC', 1, 'window_start', 'date')} to ${IF('IXIC', 1, 'window_end', 'date')} (fit ${IF('IXIC', 1, 'rmse', 'rmse')}, very close). From there the index rose ${IF('IXIC', 1, 'next_52w_pct', 'up')} in a year and topped on ${IN('IXIC', 'dotcom_peak_date', 'date')}. Its second-closest window ends ${IF('IXIC', 2, 'window_end', 'date')}, ${IF('IXIC', 2, 'weeks_to_dotcom_peak', 'weeks')} weeks before the top.`,
});
check(fv('index_fits', { index: 'SOX', rank: 1 }, 'next_26w_pct') < 0, 'SOX fell after its matched window');
indexOverlay('SOX', {
  title: 'The chip index matches mid-2000',
  nowPos: 'b', // the 1990s line sits above it and the overlay comes in from above-left
  peakPos: 'l', // the peak is near the top of the axis
  source: 'Yahoo Finance (^SOX), weekly closes.',
  notes: () => `The SOX since end-2022 is closest to its own path from ${IF('SOX', 1, 'window_start', 'date')} to ${IF('SOX', 1, 'window_end', 'date')}, ${IF('SOX', 1, 'weeks_to_dotcom_peak', 'weeks')} weeks after its 2000 peak (fit ${IF('SOX', 1, 'rmse', 'rmse')}). From there the chip index fell ${IF('SOX', 1, 'next_26w_pct', 'fall')} in 26 weeks, and ${IF('SOX', 1, 'to_2002_low_pct', 'fall')} by the 2002 low.`,
});

// ---------------------------------------------------------------- 22. two clocks timeline
{
  const s = newSlide('DVA_CONTENT');
  const g = (k, f) => fv('index_fits', { index: 'GSPC', rank: k }, f);
  check(g(3, 'window_end') < g(1, 'window_end') && g(1, 'window_end') < g(2, 'window_end'), 'S&P windows in the order the notes give');
  check(fv('index_now', { index: 'NDX' }, 'best_fit_end') === fv('index_now', { index: 'IXIC' }, 'best_fit_end'), 'Nasdaq and Nasdaq-100 share the best window end');
  header(s, {
    kicker: '04 · The market in dotcom time',
    title: 'Two clocks: the Nasdaq in 1998, chips in 2000',
    sub: 'Where each closest window ends on the 1990s calendar. Index rows: filled dot = closest window, rings = 2nd and 3rd closest. Grey tick: the 2000 peak.',
    source: 'Index windows come from each index’s own 1995–2003 path. Stock rows sit on their twin’s calendar, and the tick marks the twin’s peak.',
    notes: `The Nasdaq and the Nasdaq-100 sit in ${IN('IXIC', 'best_fit_end', 'month')}. The S&P 500 fits ${IF('GSPC', 1, 'window_end', 'month')} best (${IF('GSPC', 1, 'rmse', 'rmse')}), but ${IF('GSPC', 3, 'window_end', 'month')} (${IF('GSPC', 3, 'rmse', 'rmse')}) and ${IF('GSPC', 2, 'window_end', 'month')} (${IF('GSPC', 2, 'rmse', 'rmse')}) almost as well. The chip index and most memory names sit in mid-2000 (Samsung in ${AN('005930.KS', 'you_are_here', 'month')}); Nvidia’s twin window ends in ${AN('NVDA', 'you_are_here', 'month')}.`,
  });
  const lanes = [
    ...['IXIC', 'NDX', 'GSPC', 'SOX'].map((I) => ({
      kind: 'index', key: I, label: I === 'SOX' ? 'Chip index (SOX)' : fv('index_now', { index: I }, 'name'),
      peak: fv('index_now', { index: I }, 'dotcom_peak_date'),
      marks: [1, 2, 3].map((k) => ({ date: fv('index_fits', { index: I, rank: k }, 'window_end'), rank: k })),
      color: C.text1,
    })),
    ...[['NVDA'], ['MU', 'WDC', 'STX'], ['000660.KS'], ['005930.KS'], ['SNDK'], ['285A.T']].map((ts) => {
      const J = fv('ai_names', { ticker: ts[0] }, 'best_analog');
      for (const t of ts) check(fv('ai_names', { ticker: t }, 'you_are_here') === fv('ai_names', { ticker: ts[0] }, 'you_are_here') && fv('ai_names', { ticker: t }, 'best_analog') === J, 'grouped names share a twin and a window end');
      return {
        kind: 'stock', key: ts.join('+'), label: `${ts.map((t) => SHORT[t]).join(', ')} → ${TWIN[J].short}`, peak: fv('dotcom_winners', { ticker: J }, 'peak_date'),
        marks: [{ date: fv('ai_names', { ticker: ts[0] }, 'you_are_here'), rank: 1 }], color: SC(TWIN[J].scheme),
      };
    }),
  ];
  const t0 = '1998-10-01', t1 = '2001-01-01';
  check(lanes.flatMap((l) => [...l.marks.map((m) => m.date), l.peak]).every((d) => d >= t0 && d < t1), 'all dates fit the timeline');
  const labW = 2.65, x0 = MX + labW + 0.1, x1 = MX + CW - 0.15;
  const X = (d) => x0 + ((x1 - x0) * (fy(d) - fy(t0))) / (fy(t1) - fy(t0));
  const top = CT + 0.35, laneH = (CB - top - 0.12) / lanes.length;
  for (const y of ['1999-01-01', '2000-01-01', '2001-01-01']) {
    vline(s, X(y), top - 0.05, laneH * lanes.length + 0.05, GRID, 1, `year-${y.slice(0, 4)}`);
    text(s, y.slice(0, 4), X(y) - 0.3, top - 0.36, 0.6, 0.28, { fontSize: 12, color: C.accent6, align: 'center' });
  }
  const dateW = 1.0;
  lanes.forEach((l, i) => {
    const yc = top + laneH * (i + 0.5);
    text(s, l.label, MX, yc - 0.16, labW, 0.32, { fontSize: 13, bold: l.kind === 'index', valign: 'middle' });
    hline(s, x0, yc, x1 - x0, 'D5DBE5', 1, `lane-${l.key}`);
    vline(s, X(l.peak), yc - 0.17, 0.34, '8A929F', 2.25, `peak-${l.key}`);
    const best = l.marks.find((m) => m.rank === 1);
    for (const m of [...l.marks].sort((a, b) => b.rank - a.rank)) {
      const d = m.rank === 1 ? 0.24 : 0.2;
      s.addShape(pres.shapes.OVAL, {
        x: X(m.date) - d / 2, y: yc - d / 2, w: d, h: d, objectName: `mark-${l.key}-${m.rank}`,
        fill: { color: m.rank === 1 ? l.color : C.background1 }, line: { color: l.color, width: m.rank === 1 ? 1 : 1.5 },
      });
    }
    // date label beside the filled dot, on whichever side is clear of the peak tick and the rings
    const bx = X(best.date);
    const taken = [X(l.peak), ...l.marks.filter((m) => m.rank !== 1).map((m) => X(m.date))];
    const clear = (a, b) => a >= x0 - 0.01 && b <= MX + CW + 0.01 && taken.every((o) => o < a - 0.14 || o > b + 0.14);
    let lx, align;
    if (clear(bx + 0.18, bx + 0.18 + dateW)) [lx, align] = [bx + 0.18, 'left'];
    else if (clear(bx - 0.18 - dateW, bx - 0.18)) [lx, align] = [bx - 0.18 - dateW, 'right'];
    check(lx !== undefined, `room for the date label on lane ${l.key}`);
    text(s, Dv(`timeline:${l.key}`, best.date, 'date'), lx, yc - 0.15, dateW, 0.3, { fontSize: 12, align, valign: 'middle' });
    MAN.diagrams.push({ slide: SN, kind: 'timeline_lane', key: l.key, peak: l.peak, marks: l.marks });
  });
}

// ---------------------------------------------------------------- 23. index windows table
{
  const s = newSlide('DVA_CONTENT');
  const f = (I, k, fld) => fv('index_fits', { index: I, rank: k }, fld);
  check(['IXIC', 'NDX'].every((I) => f(I, 1, 'weeks_to_dotcom_peak') > 0 && f(I, 1, 'next_26w_pct') > 0 && f(I, 1, 'next_52w_pct') > 0), 'Nasdaq windows sit before the top and were followed by gains');
  check(f('SOX', 1, 'weeks_to_dotcom_peak') < 0 && f('SOX', 1, 'next_26w_pct') < 0, 'SOX window after the top, followed by a fall');
  header(s, {
    kicker: '04 · The market in dotcom time',
    title: 'What followed each matched window',
    sub: 'The three closest 1990s windows for each index, and the index’s return after each window’s last week.',
    source: 'Yahoo Finance weekly closes (^IXIC, ^NDX, ^GSPC, ^SOX). “To 2002 low”: from the window’s last week to the index’s lowest close through 2002.',
    notes: `For the Nasdaq and the Nasdaq-100 the closest windows sit before the 2000 top and were followed by gains. For the chip index the closest window sits after the top and was followed by a ${IF('SOX', 1, 'next_26w_pct', 'fall')} fall in 26 weeks. The S&P 500’s three windows fit almost equally well (${IF('GSPC', 1, 'rmse', 'rmse')}, ${IF('GSPC', 2, 'rmse', 'rmse')}, ${IF('GSPC', 3, 'rmse', 'rmse')}), so it says little about timing.`,
  });
  const body = [], fills = [];
  for (const I of ['IXIC', 'NDX', 'GSPC', 'SOX']) for (const k of [1, 2, 3]) {
    const wk = f(I, k, 'weeks_to_dotcom_peak');
    body.push([
      { text: k === 1 ? (I === 'SOX' ? 'Chip index (SOX)' : fv('index_now', { index: I }, 'name')) : '', options: { bold: true } }, String(k), IF(I, k, 'window_end', 'date'), IF(I, k, 'rmse', 'rmse'),
      `${IF(I, k, 'weeks_to_dotcom_peak', 'weeks')} wks ${wk > 0 ? 'before' : 'after'}`, IF(I, k, 'next_26w_pct', 'pct'), IF(I, k, 'next_52w_pct', 'pct'), IF(I, k, 'to_2002_low_pct', 'pct'),
    ]);
    fills.push(k === 1 ? HEX.lt2 : null);
  }
  table(s, MX, CT - 0.05, [2.9, 0.8, 1.65, 0.9, 1.75, 1.35, 1.35, 1.4], ['Index', 'Rank', 'Window ends', 'Fit', 'vs the 2000 top', 'Next 26 wks', 'Next 52 wks', 'To 2002 low'], body,
    { fontSize: 13, rowH: 0.34, rowFill: fills, align: ['left', 'center', 'left', 'right', 'left', 'right', 'right', 'right'] });
}

// ---------------------------------------------------------------- 24. drawdowns
{
  const s = newSlide('DVA_CONTENT');
  const e = (I, f) => fv('episodes', { index: I }, f);
  check(e('SOX', 'now_drawdown_pct') < e('SOX', 'y1998_drawdown_pct') && e('SOX', 'now_max_drawdown_pct') < e('SOX', 'y2000_first_2m_drawdown_pct'), 'SOX deeper than 1998 and than the first 2 months of 2000');
  check(e('IXIC', 'now_max_drawdown_pct') > e('IXIC', 'y1998_drawdown_pct') && e('GSPC', 'now_max_drawdown_pct') > e('GSPC', 'y1998_drawdown_pct'), 'Nasdaq and S&P dips shallower than 1998');
  for (const I of ['IXIC', 'GSPC', 'SOX']) check(e(I, 'now_drawdown_pct') === fv('index_now', { index: I }, 'drawdown_pct') && e(I, 'now_peak') === fv('index_now', { index: I }, 'peak_date'), `${I} episode and index now agree`);
  header(s, {
    kicker: '04 · The market in dotcom time',
    title: 'Chips have fallen more than in 1998',
    sub: `Declines from a peak close. Today: from each index’s 2026 peak to ${asOf()}. The Nasdaq and the S&P 500 have fallen less than in the 1998 dip.`,
    source: `1998 dip: Nasdaq ${EP('IXIC', 'y1998_peak', 'date')} to ${EP('IXIC', 'y1998_trough', 'date')}; S&P 500 ${EP('GSPC', 'y1998_peak', 'date')} to ${EP('GSPC', 'y1998_trough', 'date')}; SOX ${EP('SOX', 'y1998_peak', 'date')} to ${EP('SOX', 'y1998_trough', 'date')}. Daily closes.`,
    notes: `The Nasdaq’s worst fall from its 2026 peak (${EP('IXIC', 'now_max_drawdown_pct', 'fall')}) and the S&P 500’s (${EP('GSPC', 'now_max_drawdown_pct', 'fall')}) are milder than their 1998 dips (${EP('IXIC', 'y1998_drawdown_pct', 'fall')} and ${EP('GSPC', 'y1998_drawdown_pct', 'fall')}). The chip index has fallen ${EP('SOX', 'now_max_drawdown_pct', 'fall')} at worst: more than its ${EP('SOX', 'y1998_drawdown_pct', 'fall')} in 1998, and more than in the first two months after the 2000 top (${EP('SOX', 'y2000_first_2m_drawdown_pct', 'fall')}).`,
  });
  const cats = [['y1998_drawdown_pct', '1998 dip'], ['y2000_first_2m_drawdown_pct', '2000 top: first 2 months'], ['y2000_to_2002_low_pct', '2000 top to 2002 low'], ['now_max_drawdown_pct', 'Since 2026 peak: worst'], ['now_drawdown_pct', 'Since 2026 peak: now']];
  const pw = (CW - 2 * 0.25) / 3;
  ['IXIC', 'GSPC', 'SOX'].forEach((I, k) => {
    const x = MX + k * (pw + 0.25);
    const name = I === 'SOX' ? 'Chip index (SOX)' : fv('episodes', { index: I }, 'name');
    text(s, [{ text: name, options: { bold: true, fontSize: 15, breakLine: true } }, { text: `2026 peak: ${EP(I, 'now_peak', 'date')}`, options: { fontSize: 12, color: C.accent6 } }], x, CT - 0.05, pw, 0.6);
    const rev = [...cats].reverse();
    barChart(s, { x: x - 0.05, y: CT + 0.6, w: pw + 0.05, h: CB - CT - 0.6 }, `${name} drawdowns`, rev.map((c) => c[1]), rev.map((c) => e(I, c[0])),
      rev.map((c) => (c[0].startsWith('now') ? INK : LIGHT_BAR)), { min: -120, max: 0, hideAxis: true, labelFmt: '0.0"%";"−"0.0"%"', gap: 40 },
      { kind: 'episodes_bar', index: I, fields: rev.map((c) => c[0]) });
  });
}

// ---------------------------------------------------------------- 25. section 05
section('05 Valuations and the Fed');
{
  const s = newSlide('DVA_SECTION');
  header(s, {
    num: '05',
    title: 'Valuations and the Fed',
    sub: 'What is different from 2000, and what rhymes with it.',
    notes: 'Valuations then and now, and the Fed.',
  });
}

// ---------------------------------------------------------------- 26. valuations then vs now
{
  const s = newSlide('DVA_CONTENT');
  header(s, {
    kicker: '05 · Valuations and the Fed',
    title: 'Valuations are far below 2000’s',
    sub: 'Price-to-earnings multiples at the dotcom peak and now.',
    source: `Then: ${CQ('leader_pe', 'dotcom_source', 'Marketwise (Alan Gula), Sep 2025')}. Now: Yahoo Finance (Nvidia); FactSet Earnings Insight (S&P 500); ${CQ('nasdaq_pe', 'now_source', 'Reuters, LSEG data (via KELO), Nov 30, 2026')} (Nasdaq).`,
    notes: `The leader then, Cisco, traded at ${CX('leader_pe', 'then_value', 'mult', 0)} forward earnings; the leader now, Nvidia, at ${CX('leader_pe', 'now_value', 'mult', 1)}. The S&P 500 trades at ${CX('spx_fwd_pe', 'now_value', 'mult', 1)} forward earnings, against about ${CX('spx_fwd_pe', 'then_value', 'mult', 0)} then. The Nasdaq pair is not like for like: the Nasdaq-100’s trailing P/E then, the Composite’s forward P/E now.`,
  });
  CQ('leader_pe', 'measure', 'forward P/E');
  CQ('spx_fwd_pe', 'measure', 'forward P/E');
  CQ('nasdaq_pe', 'note', 'Not like for like');
  const ids = ['leader_pe', 'spx_fwd_pe', 'nasdaq_pe'];
  const labs = { leader_pe: 'Leader (forward): Cisco then, Nvidia now', spx_fwd_pe: 'S&P 500 (forward)', nasdaq_pe: 'Nasdaq (see note)' };
  const rev = [...ids].reverse();
  check(Math.max(...ids.map((i) => fv('context', { id: i }, 'then_value'))) < 150, 'P/Es fit the axis');
  addChart(s, pres.charts.BAR, [
    { name: `Now, ${FMT.month(AS_OF)}`, labels: rev.map((i) => labs[i]), values: rev.map((i) => fv('context', { id: i }, 'now_value')) },
    { name: 'Dotcom peak, 2000', labels: rev.map((i) => labs[i]), values: rev.map((i) => fv('context', { id: i }, 'then_value')) },
  ], {
    x: MX - 0.05, y: CT - 0.1, w: 7.9, h: CB - CT + 0.1, barDir: 'bar', barGapWidthPct: 60, barOverlapPct: 0,
    chartColors: [INK, SPX_GREY], showValue: true, dataLabelPosition: 'outEnd', dataLabelFormatCode: 'General"×"',
    valAxisMinVal: 0, valAxisMaxVal: 150, valAxisMajorUnit: 50, valAxisLabelFormatCode: '0"×"', valGridLine: { color: GRID, size: 1 }, catGridLine: { style: 'none' },
    catAxisLineShow: false, valAxisLineShow: false, catAxisMajorTickMark: 'none', valAxisMajorTickMark: 'none', showLegend: true, legendPos: 't', ...chartText(),
  }, { spec: { kind: 'context_pairs', ids: rev, fields: ['now_value', 'then_value'] } });
  const x = MX + 8.2, w = CW - 8.2;
  const items = [
    ['Leader', `${CQ('leader_pe', 'dotcom', 'Cisco 137x (Mar 24, 2000)', 'Cisco 137× (Mar 24, 2000)')}; ${CQ('leader_pe', 'now', 'Nvidia 7.9x (Dec 8, 2026)', 'Nvidia 7.9× (Dec 8, 2026)')}. Both forward.`],
    ['S&P 500', `${CQ('spx_fwd_pe', 'dotcom', 'About 26x at the dot-com peak', 'About 26× at the dotcom peak')}; ${CQ('spx_fwd_pe', 'now', '17.5x (early Dec 2026)', '17.5× (early Dec 2026)')}, against a ${CQ('spx_fwd_pe', 'now', '5-year average')} of ${CQ('spx_fwd_pe', 'now', '19.7x', '19.7×')}.`],
    ['Nasdaq', `Not like for like: ${CQ('nasdaq_pe', 'dotcom', 'Nasdaq-100 trailing P/E near 100x (2000)', 'Nasdaq-100 trailing P/E near 100× (2000)')}, against ${CQ('nasdaq_pe', 'now', 'Nasdaq Composite forward P/E 19.55x', 'Nasdaq Composite forward P/E 19.55×')} now, the ${CQ('nasdaq_pe', 'now', 'cheapest since Mar 2020')}.`],
  ];
  items.forEach(([h, b], i) => {
    const y = CT + i * 1.5;
    card(s, x, y, w, 1.35, `valuation-note-${i + 1}`);
    text(s, h, x + 0.2, y + 0.12, w - 0.4, 0.3, { fontSize: 14, bold: true });
    text(s, b, x + 0.2, y + 0.45, w - 0.4, 0.85, { fontSize: 12 });
  });
}

// ---------------------------------------------------------------- 27. the Fed
{
  const s = newSlide('DVA_CONTENT');
  const sox = fv('index_now', { index: 'SOX' }, 'best_fit_end');
  check(sox > '2000-05-31', 'the chip index match comes after the last hike month (May 2000)');
  header(s, {
    kicker: '05 · Valuations and the Fed',
    title: 'The Fed is set to hike, as it did into 2000',
    sub: 'Fed funds target around the two 1990s windows the Nasdaq and the chip index match, and today.',
    source: `${CQ('fed', 'dotcom_source', 'Federal Reserve, open market operations archive')}; ${CQ('fed', 'now_source', 'Forbes, Nov 30, 2026')}.`,
    notes: `The two analogs sit in opposite policy settings. In late 1998, where the Nasdaq’s path matches, the Fed had just cut three times. From ${CQ('fed', 'dotcom', 'Jun 1999 to May 2000')} it raised rates six times, through the March 2000 top; mid-2000, where the chip index matches, came just after the last hike. Today the Fed is expected to raise rates on ${CQ('fed', 'now', 'Dec 9')}.`,
  });
  const t0 = '1998-07-01', t1 = '2000-10-01';
  const x0 = MX + 0.2, x1 = MX + CW - 0.2;
  const X = (d) => x0 + ((x1 - x0) * (fy(d) - fy(t0))) / (fy(t1) - fy(t0));
  const yAxis = CT + 1.6;
  hline(s, x0, yAxis, x1 - x0, AXIS, 1.25, 'fed-axis');
  for (const y of ['1999-01-01', '2000-01-01']) {
    vline(s, X(y), yAxis - 0.08, 0.16, AXIS, 1.25, `fed-year-${y.slice(0, 4)}`);
    text(s, y.slice(0, 4), X(y) - 0.25, yAxis + 0.12, 0.5, 0.28, { fontSize: 12, color: C.accent6, align: 'center' });
  }
  const band = (a, b, col, name) => s.addShape(pres.shapes.RECTANGLE, { x: X(a), y: yAxis - 0.55, w: X(b) - X(a), h: 0.45, fill: { color: col }, line: { type: 'none' }, objectName: name });
  band('1998-09-29', '1998-11-17', '8A97AD', 'fed-cuts');
  band('1999-06-01', '2000-06-01', '3B4A66', 'fed-hikes');
  text(s, [
    { text: CQ('fed', 'dotcom', 'cut three times', 'Cut three times'), options: { bold: true, breakLine: true } },
    { text: `${CQ('fed', 'dotcom', 'Sep 29 to Nov 17')}, ${CQ('fed', 'dotcom', '1998')}: ${CQ('fed', 'dotcom', '5.50% to 4.75%', '5.50% → 4.75%')}` },
  ], X('1998-09-29') - 0.02, yAxis - 1.15, 4.0, 0.55, { fontSize: 13 });
  text(s, [
    { text: CQ('fed', 'dotcom', 'raised six times', 'Raised six times'), options: { bold: true, breakLine: true } },
    { text: `${CQ('fed', 'dotcom', 'Jun 1999 to May 2000')}: ${CQ('fed', 'dotcom', '4.75% to 6.50%', '4.75% → 6.50%')}` },
  ], X('1999-06-01'), yAxis - 1.15, 4.6, 0.55, { fontSize: 13 });
  const marks = [
    ['IXIC', fv('index_now', { index: 'IXIC' }, 'best_fit_end'), ['Nasdaq’s match', IN('IXIC', 'best_fit_end', 'date')], 'center'],
    ['TOP', fv('index_now', { index: 'IXIC' }, 'dotcom_peak_date'), ['Nasdaq top', IN('IXIC', 'dotcom_peak_date', 'date')], 'right'],
    ['SOX', sox, ['Chip index’s match', IN('SOX', 'best_fit_end', 'date')], 'left'],
  ];
  marks.forEach(([k, d, lab, align]) => {
    const x = X(d);
    vline(s, x, yAxis, 0.75, '191919', 1.25, `fed-mark-${k}`, k === 'TOP' ? 'sysDash' : null);
    dot(s, x - 0.09, yAxis - 0.09, 0.18, k === 'TOP' ? C.background1 : C.text1, `fed-dot-${k}`, k === 'TOP' ? '191919' : null);
    const lw = 2.0;
    const lx = align === 'center' ? x - lw / 2 : align === 'right' ? x - lw - 0.08 : x + 0.08;
    text(s, [{ text: lab[0], options: { breakLine: true } }, { text: lab[1], options: { bold: true } }], lx, yAxis + 0.78, lw, 0.55, { fontSize: 12, align });
  });
  MAN.diagrams.push({ slide: SN, kind: 'fed_timeline', bands: [['1998-09-29', '1998-11-17'], ['1999-06', '2000-05']], marks: marks.map((m) => m[1]) });
  const y = CT + 3.15;
  card(s, MX, y, CW, 1.15, 'fed-now');
  text(s, 'Now', MX + 0.25, y + 0.12, 1.2, 0.35, { fontSize: 16, bold: true });
  text(s, `Fed funds ${CQ('fed', 'now', '3.75-4.00%', '3.75–4.00%')}, with a ${CQ('fed', 'now', '25 bp hike')} to ${CQ('fed', 'now', '4.00-4.25%', '4.00–4.25%')} ${CQ('fed', 'now', 'expected on Dec 9, 2026')}. Late 1998, the Nasdaq’s match, came right after cuts; mid-2000, the chip index’s match, came after six hikes.`,
    MX + 0.25, y + 0.47, CW - 0.5, 0.65, { fontSize: 14 });
}

// ---------------------------------------------------------------- 28. valuation snapshot, focus names
{
  const s = newSlide('DVA_CONTENT');
  const us = ['NVDA', 'MU', 'SNDK', 'WDC', 'STX'];
  check(Math.max(...us.map((t) => fv('valuation_now', { ticker: t }, 'pe_fwd'))) < 8, 'Nvidia and US memory below 8x forward');
  const memGrowth = DS.valuation_now.filter((r) => DS.ai_names.some((a) => a.ticker === r.ticker && a.bucket === 'Memory/Storage')).map((r) => r.revenue_growth_pct);
  check(memGrowth.length === 7 && memGrowth.every((v) => v !== null), 'all seven memory names have revenue growth');
  header(s, {
    kicker: '05 · Valuations and the Fed',
    title: 'Nvidia and US memory trade below 8× forward',
    sub: `Forward P/E from Yahoo Finance on ${Dv('valuation_date', VAL_AT[0].slice(0, 10), 'date')}. The seven memory names’ revenue grew ${Dv('mem_rev_growth_min', Math.min(...memGrowth), 'up', 0)} to ${Dv('mem_rev_growth_max', Math.max(...memGrowth), 'up', 0)} from a year earlier.`,
    source: 'Yahoo Finance via yfinance: forwardPE, trailingPE, priceToSalesTrailing12Months, revenueGrowth (latest quarter, year on year). Yahoo has no forward P/E for Kioxia; for SK Hynix and Samsung its figure mixes units, so it is left out.',
    notes: `Nvidia and the US memory names trade at single-digit forward earnings multiples because forecast earnings have risen so fast: Micron’s revenue rose ${VN('MU', 'revenue_growth_pct', 'up', 0)} from a year earlier. Low forward multiples rest on those forecasts holding.`,
  });
  check(DS.valuation_now.every((r) => ['CSCO', 'QCOM'].includes(r.ticker) || DS.ai_names.some((a) => a.ticker === r.ticker)), 'valuation names are AI names, plus Cisco and Qualcomm');
  const withPe = DS.valuation_now.filter((r) => r.pe_fwd !== null).sort((a, b) => b.pe_fwd - a.pe_fwd || b.ticker.localeCompare(a.ticker));
  const lab = (r) => (r.ticker === 'CSCO' ? 'Cisco (today)' : r.ticker === 'QCOM' ? 'Qualcomm (today)' : N(r.ticker));
  barChart(s, { x: MX - 0.05, y: CT - 0.1, w: 6.3, h: CB - CT + 0.1 }, 'Forward P/E', withPe.map(lab), withPe.map((r) => r.pe_fwd),
    withPe.map((r) => (FOCUS.includes(r.ticker) ? INK : OTHER_BAR)), { min: 0, max: 80, unit: 20, labelFmt: '0.0"×"', axisFmt: '0"×"', gap: 35 },
    { kind: 'fwd_pe', tickers: withPe.map((r) => r.ticker) });
  const x = MX + 6.55, w = CW - 6.55;
  const cell = (t, f, k, d) => (f === 'pe_fwd' && FWD_LEFT_OUT.includes(t) ? 'left out' : one('valuation_now', { ticker: t })[f] === null ? 'n/a' : VN(t, f, k, d));
  table(s, x, CT, [1.95, 0.9, 1.0, 0.7, 1.03], ['Name', 'Fwd P/E', 'Trail. P/E', 'P/S', 'Rev. growth'],
    FOCUS.map((t) => [{ text: N(t), options: { bold: true } }, cell(t, 'pe_fwd', 'mult', 1), cell(t, 'pe_ttm', 'mult', 1), cell(t, 'ps_ttm', 'mult', 1), cell(t, 'revenue_growth_pct', 'pct', 0)]),
    { fontSize: 13, headSize: 12, rowH: 0.42 });
  text(s, 'n/a: not reported by Yahoo Finance. Left out: not credible (see below). Black bars: Nvidia and the memory names.', x, CT + 3.95, w, 0.5, { fontSize: 12, color: C.accent6 });
}

// ---------------------------------------------------------------- 29. verdict
section('Verdict');
{
  const s = newSlide('DVA_DARK');
  check(fv('index_now', { index: 'IXIC' }, 'weeks_to_dotcom_peak') > 52, 'the Nasdaq match left more than a year to the top');
  check(fv('index_fits', { index: 'IXIC', rank: 1 }, 'to_2002_low_pct') < 0, 'Nasdaq ended lower at the 2002 low');
  header(s, {
    kicker: 'Verdict',
    title: 'Two clocks, one warning',
    sub: 'The Nasdaq traces late 1998. The chip index and most memory names trace mid-2000, after the chip top. Valuations differ; the Fed rhymes.',
    source: 'A pattern match on prices, not a forecast. The dotcom leaders were picked because they won.',
    notes: 'The Nasdaq’s path looks like late 1998, when the dotcom run had more than a year left. The chip index and most memory names look like mid-2000, after the semiconductor top, when their twins fell hard. Valuations are far lower than in 2000; the Fed is expected to hike, as it did into the top.',
  });
  const cw = (CW - 0.4) / 2;
  const cols = [
    {
      head: 'The Nasdaq ≈ late 1998',
      big: IN('IXIC', 'best_fit_end', 'month'),
      lines: [
        `The Nasdaq and the Nasdaq-100 both fit best to ${IN('NDX', 'best_fit_end', 'date')}, ${IN('IXIC', 'weeks_to_dotcom_peak', 'weeks')} and ${IN('NDX', 'weeks_to_dotcom_peak', 'weeks')} weeks before their 2000 tops.`,
        `From that week the Nasdaq rose ${IF('IXIC', 1, 'next_52w_pct', 'up')} in 52 weeks, yet its 2002 low was ${IF('IXIC', 1, 'to_2002_low_pct', 'fall')} below it.`,
        `Nvidia’s twin, JDSU, is matched to ${AN('NVDA', 'you_are_here', 'date')}: also before its peak.`,
      ],
    },
    {
      head: 'The chip index and most memory ≈ mid-2000',
      big: IN('SOX', 'best_fit_end', 'month'),
      lines: [
        `The SOX fits best to ${IN('SOX', 'best_fit_end', 'date')}, ${IN('SOX', 'weeks_to_dotcom_peak', 'weeks')} weeks after its 2000 top; it then fell ${IF('SOX', 1, 'next_26w_pct', 'fall')} in 26 weeks.`,
        `Micron, Western Digital and Seagate trace Sun to ${AN('MU', 'you_are_here', 'date')}; Sun then fell ${AN('MU', 'analog_next_52w_pct', 'fall')} in 52 weeks.`,
        `The chip index is already ${EP('SOX', 'now_drawdown_pct', 'fall')} below its ${EP('SOX', 'now_peak', 'date')} peak.`,
      ],
    },
  ];
  cols.forEach((c, i) => {
    const x = MX + i * (cw + 0.4);
    card(s, x, CT, cw, 3.25, `verdict-${i + 1}`, CARD_DARK);
    text(s, c.head, x + 0.3, CT + 0.2, cw - 0.6, 0.4, { fontSize: 18, bold: true, color: C.background1 });
    text(s, c.big, x + 0.3, CT + 0.62, cw - 0.6, 0.7, { fontSize: 36, bold: true, color: C.background1, fontFace: THEME.headFontFace });
    s.addText(bullets(c.lines, { space: 5 }), TB({ x: x + 0.3, y: CT + 1.4, w: cw - 0.6, h: 1.8, fontSize: 14, color: C.background1 }));
  });
  const y = CT + 3.5;
  card(s, MX, y, CW, 1.05, 'verdict-diff', CARD_DARK);
  text(s, [
    { text: 'What differs: ', options: { bold: true } },
    { text: `Nvidia trades at ${VN('NVDA', 'pe_fwd', 'mult', 1)} forward earnings, where Cisco traded at ${CX('leader_pe', 'then_value', 'mult', 0)}; the S&P 500 at ${CX('spx_fwd_pe', 'now_value', 'mult', 1)}, against about ${CX('spx_fwd_pe', 'then_value', 'mult', 0)}.`, options: { breakLine: true } },
    { text: 'What rhymes: ', options: { bold: true } },
    { text: `the Fed is expected to hike on ${CQ('fed', 'now', 'Dec 9, 2026')}, as it hiked into the 2000 top.` },
  ], MX + 0.3, y + 0.15, CW - 0.6, 0.8, { fontSize: 14, color: C.background1, valign: 'middle' });
}

// ---------------------------------------------------------------- 30. if history rhymes
{
  const s = newSlide('DVA_CONTENT');
  const grp = [['NVDA'], ['MU', 'WDC', 'STX'], ['000660.KS'], ['005930.KS'], ['SNDK'], ['285A.T']];
  const lows = [...['IXIC', 'NDX', 'GSPC', 'SOX'].map((I) => fv('index_fits', { index: I, rank: 1 }, 'to_2002_low_pct')), ...grp.map((ts) => fv('ai_names', { ticker: ts[0] }, 'analog_to_low_pct'))];
  check(['IXIC', 'NDX'].every((I) => fv('index_fits', { index: I, rank: 1 }, 'next_52w_pct') > 0), 'the Nasdaq analogs rose for a year');
  check([fv('index_fits', { index: 'SOX', rank: 1 }, 'next_26w_pct'), ...['MU', '000660.KS'].map((t) => fv('ai_names', { ticker: t }, 'analog_next_26w_pct'))].every((v) => v < 0), 'the SOX and Sun analogs fell within 26 weeks');
  check(fv('ai_names', { ticker: 'NVDA' }, 'analog_next_52w_pct') > 0, 'JDSU rose first');
  header(s, {
    kicker: 'Verdict',
    title: 'If history rhymes: what came next',
    sub: 'What each 1990s counterpart did after its matched window ended: a range of outcomes, not a forecast.',
    source: '“To the low” for indices: to the lowest close through 2002. For stock twins: to the twin’s lowest close through 2003.',
    notes: `The Nasdaq analogs rose for a year before the bust. The chip index and Sun analogs fell within 26 weeks. Nvidia’s twin, JDSU, rose ${AN('NVDA', 'analog_next_52w_pct', 'up')} in a year first. Every analog fell at least ${Dv('min_fall_to_low', Math.max(...lows), 'fall')} from the matched week to its low.`,
  });
  const rowsI = [['Nasdaq Composite', 'IXIC'], ['Nasdaq-100', 'NDX'], ['S&P 500', 'GSPC'], ['Chip index (SOX)', 'SOX']].map(([lab, I]) => [
    { text: lab, options: { bold: true } }, 'own 1990s path', IF(I, 1, 'window_end', 'date'), IF(I, 1, 'rmse', 'rmse'),
    IF(I, 1, 'next_26w_pct', 'pct'), IF(I, 1, 'next_52w_pct', 'pct'), IF(I, 1, 'to_2002_low_pct', 'pct'),
  ]);
  const rowsS = grp.map((ts) => {
    const t = ts[0], J = fv('ai_names', { ticker: t }, 'best_analog');
    for (const u of ts) for (const f of ['best_analog', 'you_are_here', 'analog_next_26w_pct', 'analog_next_52w_pct', 'analog_to_low_pct']) check(fv('ai_names', { ticker: u }, f) === fv('ai_names', { ticker: t }, f), `${u} shares ${f} with ${t}`);
    const fitTxt = ts.map((u) => AN(u, 'fit_rmse', 'rmse')).join(' / ');
    return [{ text: ts.map((u) => SHORT[u]).join(', '), options: { bold: true } }, { text: swatch(J, TWIN[J].short) }, AN(t, 'you_are_here', 'date'), fitTxt,
      AN(t, 'analog_next_26w_pct', 'pct'), AN(t, 'analog_next_52w_pct', 'pct'), AN(t, 'analog_to_low_pct', 'pct')];
  });
  table(s, MX, CT - 0.05, [2.75, 1.6, 1.65, 1.95, 1.35, 1.35, 1.45], ['Path', 'Matched to', 'Window ends', 'Fit', 'Next 26 wks', 'Next 52 wks', 'To the low'], [...rowsI, ...rowsS],
    { fontSize: 13, rowH: 0.38, align: ['left', 'left', 'left', 'right', 'right', 'right', 'right'], rowFill: [null, null, null, null, HEX.lt2, HEX.lt2, HEX.lt2, HEX.lt2, HEX.lt2, HEX.lt2] });
}

// ---------------------------------------------------------------- 31. caveats and watch list
{
  const s = newSlide('DVA_CONTENT');
  const NETSCAPE_IPO = '1995-08-09', CHATGPT = '2022-11-30';
  const utc = (iso) => Date.UTC(...iso.split('-').map((v, i) => (i === 1 ? Number(v) - 1 : Number(v))));
  const anchor = new Date(utc(NETSCAPE_IPO) + (utc(AS_OF) - utc(CHATGPT))).toISOString().slice(0, 10);
  const memFwd = ['MU', 'SNDK', 'WDC', 'STX'].map((t) => fv('valuation_now', { ticker: t }, 'pe_fwd'));
  check(Math.min(...memFwd) === fv('valuation_now', { ticker: 'SNDK' }, 'pe_fwd') && Math.max(...memFwd) === fv('valuation_now', { ticker: 'STX' }, 'pe_fwd'), 'SanDisk lowest, Seagate highest US memory forward P/E');
  check(pathOf('ai_paths', { ticker: 'SNDK' }).length < 104 && pathOf('ai_paths', { ticker: '285A.T' }).length < 104, 'SanDisk and Kioxia have under two years of weekly prices');
  check(fv('index_fits', { index: 'IXIC', rank: 2 }, 'weeks_to_dotcom_peak') > 0, 'the Nasdaq’s second window is before the top');
  header(s, {
    kicker: 'Verdict',
    title: 'Caveats, and what to watch',
    sub: 'How much weight the matching can bear, and the signals that would confirm or break it.',
    source: `Fed date: ${CQ('fed', 'now_source', 'Forbes, Nov 30, 2026')}. Anchors: Netscape’s IPO and ChatGPT’s public launch.`,
    notes: `The match is on prices alone, the dotcom names won by construction, and the alignment depends on the anchor: lining up Netscape’s IPO with ChatGPT’s launch puts today at ${Dv('netscape_anchor', anchor, 'date')}, not December 1998.`,
  });
  const cav = [
    'Not a forecast: a pattern match on weekly prices alone, with no earnings or rates in it.',
    'Hindsight: the five leaders were picked because they won; names that soared and then went under are not in the match.',
    'Short histories match loosely: SanDisk and Kioxia have under two years of weekly prices.',
    `Anchors matter: lining up Netscape’s IPO (${Dv('netscape_ipo', NETSCAPE_IPO, 'date')}) with ChatGPT’s launch (${Dv('chatgpt_launch', CHATGPT, 'date')}) puts today at ${Dv('netscape_anchor', anchor, 'date')}, not December 1998.`,
  ];
  const watch = [
    `The Fed on ${CQ('fed', 'now', 'Dec 9')}: a hike fits the 1999–2000 pattern, not 1998’s.`,
    `The Nasdaq’s fit: its second-closest window already ends ${IF('IXIC', 2, 'window_end', 'date')}, ${IF('IXIC', 2, 'weeks_to_dotcom_peak', 'weeks')} weeks before the 2000 top.`,
    `The chip index against its ${EP('SOX', 'now_peak', 'date')} peak: after its matched window in 2000 it fell ${IF('SOX', 1, 'next_26w_pct', 'fall')} in 26 weeks.`,
    `Memory earnings: forward P/Es of ${VN('SNDK', 'pe_fwd', 'mult', 1)} (SanDisk) to ${VN('STX', 'pe_fwd', 'mult', 1)} (Seagate) rest on analysts’ forecasts holding.`,
  ];
  const cw = (CW - 0.4) / 2;
  [['Caveats', cav], ['What to watch', watch]].forEach(([h, list], k) => {
    const x = MX + k * (cw + 0.4);
    text(s, h, x, CT - 0.05, cw, 0.36, { fontSize: 18, bold: true });
    list.forEach((b, i) => {
      const y = CT + 0.45 + i * 1.05;
      numCircle(s, x, y + 0.02, 0.4, String(i + 1), `${k ? 'watch' : 'caveat'}-${i + 1}`);
      text(s, b, x + 0.6, y, cw - 0.6, 0.95, { fontSize: 14 });
    });
  });
}

// ---------------------------------------------------------------- 32. sources
{
  const s = newSlide('DVA_CONTENT');
  header(s, {
    kicker: 'Sources',
    title: 'Sources and method notes',
    sub: 'Every number in this deck is read from the study’s datasets (dotcom_vs_ai/report/datasets), built by the scripts in dotcom_vs_ai/.',
    notes: 'Where the data comes from, and how to rebuild it.',
  });
  const link = (label, url) => ({ text: label, options: { hyperlink: { url }, color: C.accent1 } });
  const ctx = (id) => one('context', { id });
  check(DS.context.every((r) => /^https:\/\//.test(r.dotcom_url) && /^https:\/\//.test(r.now_url)), 'context sources have https links');
  const items = [
    [{ text: 'Prices: ', options: { bold: true } }, { text: 'Yahoo Finance daily closes via yfinance (split-adjusted, no dividends; non-US names converted to US dollars), and the CMU stock archive (Andy Pavlo) for Yahoo!, Sun, EMC, Nortel, Lucent, Broadcom (1998–2003) and Juniper, split-adjusted from a checked split table.' }],
    [{ text: 'Valuations now: ', options: { bold: true } }, { text: `Yahoo Finance via yfinance, ${Dv('valuation_date', VAL_AT[0].slice(0, 10), 'date')}. ` }, link('Nvidia key statistics', ctx('leader_pe').now_url)],
    [{ text: 'Valuations in 2000: ', options: { bold: true } }, link(CQ('leader_pe', 'dotcom_source', 'Marketwise (Alan Gula), Sep 2025'), ctx('leader_pe').dotcom_url)],
    [{ text: 'S&P 500 forward P/E now: ', options: { bold: true } }, link(CQ('spx_fwd_pe', 'now_source', 'FactSet Earnings Insight'), ctx('spx_fwd_pe').now_url)],
    [{ text: 'Nasdaq forward P/E now: ', options: { bold: true } }, link(CQ('nasdaq_pe', 'now_source', 'Reuters, LSEG data (via KELO), Nov 30, 2026'), ctx('nasdaq_pe').now_url)],
    [{ text: 'Fed funds, 1998–2000: ', options: { bold: true } }, link(CQ('fed', 'dotcom_source', 'Federal Reserve, open market operations archive'), ctx('fed').dotcom_url)],
    [{ text: 'Fed funds now: ', options: { bold: true } }, link(CQ('fed', 'now_source', 'Forbes, Nov 30, 2026'), ctx('fed').now_url)],
    [{ text: 'Method: ', options: { bold: true } }, { text: `weekly closes (the last close of each week to Friday); each path is a multiple of its first weekly close (the end-1994 or end-2022 close; for a later start, the close at the end of its first week). Fit: the root-mean-square gap between log paths. Prices to ${asOf()}.` }],
    [{ text: 'Left out: ', options: { bold: true } }, { text: `${PS_LEFT_OUT.TSM} ${FWD_NOTE}` }],
  ];
  const runs = items.flatMap((it, i) => it.map((r, k) => ({ text: r.text, options: { ...r.options, ...(k === it.length - 1 && i < items.length - 1 ? { breakLine: true } : {}) } })));
  s.addText(runs, TB({ x: MX, y: CT - 0.05, w: CW, h: 4.6, fontSize: 14, color: C.text1, paraSpaceAfter: 8 }));
}

// ---------------------------------------------------------------- appendix
section('Appendix');
{
  const s = newSlide('DVA_SECTION');
  header(s, {
    num: 'A',
    title: 'Appendix',
    sub: `The full tables: all ${Dv('n_dotcom_winners', DS.dotcom_winners.length, 'int')} dotcom winners, all ${Dv('n_ai_names', DS.ai_names.length, 'int')} AI names with their twins, each focus name’s fit to every leader, and the valuation snapshot.`,
    notes: 'Reference tables.',
  });
}
{
  const all = [...DS.dotcom_winners].sort((a, b) => b.peak_multiple - a.peak_multiple);
  [all.slice(0, 18), all.slice(18)].forEach((part, k) => {
    const s = newSlide('DVA_CONTENT');
    const a = k * 18 + 1, b = k * 18 + part.length;
    header(s, {
      kicker: 'Appendix',
      title: `All dotcom winners, ranks ${Dv(`rank_first:${k}`, a, 'int')}–${Dv(`rank_last:${k}`, b, 'int')}`,
      sub: 'Start to peak (the highest close before 2002), the benchmarks over that window, the fall after the peak, and end-2003.',
      source: 'Yahoo Finance; CMU stock archive for Yahoo!, Sun, EMC, Nortel, Lucent, Broadcom (1998–2003) and Juniper. Bold: the five leaders.',
      notes: 'Gain runs from the last close of 1994 (or the first close on record, if later) to the highest close before 2002. The Nasdaq and S&P 500 columns are the indices’ gains over the same dates; vs Nasdaq divides the stock’s gain by the Nasdaq’s. To trough is the fall from the peak to the lowest close after it, through 2003. End-2003 is the last close of 2003 as a multiple of the start.',
    });
    table(s, MX, CT - 0.12, [0.5, 2.3, 0.75, 1.35, 1.35, 0.95, 0.95, 0.9, 1.05, 1.05, 0.98],
      ['#', 'Company', 'Ticker', 'Start', 'Peak', 'Gain', 'Nasdaq', 'S&P 500', 'vs Nasdaq', 'To trough', 'End-2003'],
      part.map((r, i) => {
        const bo = { options: { bold: r.focus } };
        return [{ text: Dv(`winner_rank:${r.ticker}`, k * 18 + i + 1, 'int'), ...bo }, { text: r.company, ...bo }, { text: r.ticker, ...bo }, { text: W(r.ticker, 'start', 'date'), ...bo }, { text: W(r.ticker, 'peak_date', 'date'), ...bo },
          { text: W(r.ticker, 'peak_multiple', 'mult'), ...bo }, { text: W(r.ticker, 'nasdaq_multiple', 'mult', 2), ...bo }, { text: W(r.ticker, 'spx_multiple', 'mult', 2), ...bo },
          { text: W(r.ticker, 'vs_nasdaq', 'mult', 1), ...bo }, { text: W(r.ticker, 'peak_to_trough_pct', 'pct'), ...bo }, { text: W(r.ticker, 'end2003_multiple', 'mult', 2), ...bo }];
      }), { fontSize: 11, headSize: 11, rowH: 0.245, align: ['right', 'left', 'left', 'left', 'left', 'right', 'right', 'right', 'right', 'right', 'right'] });
  });
}
{
  const all = [...DS.ai_names].sort((a, b) => b.multiple_now - a.multiple_now || a.ticker.localeCompare(b.ticker));
  [all.slice(0, 18), all.slice(18, 36), all.slice(36)].forEach((part, k) => {
    const s = newSlide('DVA_CONTENT');
    const a = k * 18 + 1, b = k * 18 + part.length;
    header(s, {
      kicker: 'Appendix',
      title: `All AI names by gain, ${Dv(`ai_rank_first:${k}`, a, 'int')}–${Dv(`ai_rank_last:${k}`, b, 'int')} of ${Dv('n_ai_names', all.length, 'int')}`,
      sub: `End-2022 close (or a later start) to ${asOf()}, in US dollars, with each name’s twin. “From peak”: from its highest close.`,
      source: 'Yahoo Finance via yfinance. Twin’s clock: weeks from the end of the matched window to the twin’s peak. Bold: Nvidia and the memory names.',
      notes: 'Since start: the latest close against the end-2022 close, or, for a later start, its first regular-way close (SanDisk and GE Vernova traded when-issued before that), in US dollars. From peak: against the highest close since the start. vs Nasdaq: the gain divided by the Nasdaq’s over the same dates. Twin: the dotcom leader whose weekly path through 2003 comes closest to the name’s whole path (a later start begins its weekly path at the end of its first week); Fit is the root-mean-square gap between the log paths (lower is closer), Corr. their correlation. Window ends: the dotcom-era week matched to today. Twin’s clock: weeks from there to the twin’s peak.',
    });
    table(s, MX, CT - 0.12, [2.05, 1.6, 0.95, 1.05, 1.05, 1.1, 0.75, 0.7, 1.35, 1.48],
      ['Name', 'Group', 'Since start', 'From peak', 'vs Nasdaq', 'Twin', 'Fit', 'Corr.', 'Window ends', 'Twin’s clock'],
      part.map((r) => {
        const f = { options: { bold: FOCUS.includes(r.ticker) } };
        const wk = r.weeks_to_analog_peak;
        return [{ text: r.name, ...f }, { text: AN(r.ticker, 'bucket', 'text'), ...f }, { text: AN(r.ticker, 'multiple_now', 'mult', 2), ...f }, { text: AN(r.ticker, 'drawdown_pct', 'pct'), ...f },
          { text: AN(r.ticker, 'vs_nasdaq', 'mult', 2), ...f }, { text: TWIN[r.best_analog].short, ...f }, { text: AN(r.ticker, 'fit_rmse', 'rmse'), ...f }, { text: AN(r.ticker, 'fit_corr', 'num', 2), ...f },
          { text: AN(r.ticker, 'you_are_here', 'date'), ...f }, { text: `${AN(r.ticker, 'weeks_to_analog_peak', 'weeks')} wks ${wk > 0 ? 'before' : 'after'}`, ...f }];
      }), { fontSize: 11, headSize: 11, rowH: 0.245, align: ['left', 'left', 'right', 'right', 'right', 'left', 'right', 'right', 'left', 'left'] });
  });
}
{
  const s = newSlide('DVA_CONTENT');
  header(s, {
    kicker: 'Appendix',
    title: 'Fit of each focus name to every leader',
    sub: 'Root-mean-square gap between log paths over each name’s closest window with each leader (lower is closer). Bold: the closest twin.',
    source: 'Same matching as the rest of the deck: each name’s whole weekly path, slid along each leader’s 1995–2003 path.',
    notes: 'Each cell is the closest fit of the name’s whole path anywhere on that leader’s path. The lowest in each row is the name’s twin, used throughout the deck.',
  });
  const tw = Object.keys(TWIN);
  for (const t of FOCUS) {
    const fits = tw.map((J) => fv('ai_names', { ticker: t }, `fit_${J.toLowerCase()}`));
    check(Math.min(...fits) === fv('ai_names', { ticker: t }, 'fit_rmse'), `${t} best fit is the smallest`);
  }
  table(s, MX, CT, [2.6, ...tw.map(() => 1.55), 1.7], ['Name', ...tw.map((J) => CO(J)), 'Closest'],
    FOCUS.map((t) => {
      const best = fv('ai_names', { ticker: t }, 'best_analog');
      return [{ text: N(t), options: { bold: true } }, ...tw.map((J) => ({ text: AN(t, `fit_${J.toLowerCase()}`, 'rmse'), options: { bold: J === best } })), { text: swatch(best, TWIN[best].short) }];
    }), { fontSize: 13, rowH: 0.45 });
}
{
  const s = newSlide('DVA_CONTENT');
  header(s, {
    kicker: 'Appendix',
    title: 'Valuation snapshot',
    sub: `Yahoo Finance on ${Dv('valuation_date', VAL_AT[0].slice(0, 10), 'date')}. Revenue growth: latest quarter against a year earlier. Cisco and Qualcomm are today’s companies.`,
    source: `Yahoo Finance via yfinance. n/a: not reported. ${PS_LEFT_OUT.TSM} ${FWD_NOTE}`,
    notes: `A one-day snapshot, not history. Forward P/E: price over analysts’ forecast earnings. Trailing P/E: price over the last twelve months’ earnings. P/S: market value over the last twelve months’ sales. Cisco and Qualcomm are today’s valuations, shown for scale. ${PS_LEFT_OUT.TSM} ${FWD_NOTE}`,
  });
  const v = DS.valuation_now;
  const half = Math.ceil(v.length / 2);
  const cell = (r, f, k, d) => ((f === 'ps_ttm' && PS_LEFT_OUT[r.ticker]) || (f === 'pe_fwd' && FWD_LEFT_OUT.includes(r.ticker)) ? 'left out' : r[f] === null ? 'n/a' : VN(r.ticker, f, k, d));
  [v.slice(0, half), v.slice(half)].forEach((part, k) => {
    table(s, MX + k * (CW / 2 + 0.15), CT - 0.1, [2.1, 0.9, 0.95, 0.75, 1.15], ['Name', 'Fwd P/E', 'Trail. P/E', 'P/S', 'Rev. growth'],
      part.map((r) => [{ text: r.ticker === 'CSCO' ? 'Cisco' : r.ticker === 'QCOM' ? 'Qualcomm' : N(r.ticker), options: { bold: FOCUS.includes(r.ticker) } },
        cell(r, 'pe_fwd', 'mult', 1), cell(r, 'pe_ttm', 'mult', 1), cell(r, 'ps_ttm', 'mult', 1), cell(r, 'revenue_growth_pct', 'pct', 0)]),
      { fontSize: 12, rowH: 0.36 });
  });
}

// ================================================================ write, then mend what pptxgenjs cannot write
const esc = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
function runXml(t, color, size, bold) {
  return `<a:r><a:rPr lang="en-US" sz="${Math.round(size * 100)}" b="${bold ? 1 : 0}"><a:solidFill><a:srgbClr val="${color}"/></a:solidFill><a:latin typeface="+mn-lt"/></a:rPr><a:t>${esc(t)}</a:t></a:r>`;
}
function serName(ser) {
  const m = ser.match(/<c:tx>[\s\S]*?<c:v>([\s\S]*?)<\/c:v>/);
  return m ? m[1] : null;
}
/** The entry of `map` (keyed by raw series names) for the series whose XML-escaped name is `xmlName`. */
const byName = (map, xmlName) => Object.entries(map || {}).find(([k]) => esc(k) === xmlName)?.[1];
function postChart(xml, ch) {
  const P = ch.post;
  // blanks: pptxgenjs writes a null as an empty <c:v>, which is not a number; leave the point out instead
  xml = xml.replace(/<c:pt idx="\d+"><c:v><\/c:v><\/c:pt>/g, '');
  check(!/<c:v><\/c:v>/.test(xml), 'no empty values left');
  // scatter x axis: its own number format, not the y axis's
  if (P.xFmt) {
    const before = xml;
    xml = xml.replace(/(<c:valAx>\s*<c:axId val="\d+"\/>[\s\S]*?<c:axPos val="b"\/>[\s\S]*?)<c:numFmt formatCode="[^"]*" sourceLinked="1"\/>/, `$1<c:numFmt formatCode="${P.xFmt}" sourceLinked="0"/>`);
    check(before !== xml, 'x axis format set');
  }
  if (P.yTickLblPos) {
    const before = xml;
    xml = xml.replace(/(<c:valAx>\s*<c:axId val="\d+"\/>[\s\S]*?<c:axPos val="l"\/>[\s\S]*?)<c:tickLblPos val="nextTo"\/>/, `$1<c:tickLblPos val="${P.yTickLblPos}"/>`);
    check(before !== xml, 'y tick labels moved');
  }
  const seen = new Set();
  xml = xml.replace(/<c:ser>[\s\S]*?<\/c:ser>/g, (ser) => {
    const name = serName(ser);
    seen.add(name);
    // bar series: the schema puts data points (dPt) before data labels (dLbls); pptxgenjs writes them the other way round
    if (ch.type === pres.charts.BAR && ser.includes('<c:dPt>') && ser.indexOf('<c:dPt>') > ser.indexOf('<c:dLbls>')) {
      const dps = ser.match(/<c:dPt>[\s\S]*?<\/c:dPt>/g);
      ser = ser.replace(/\s*<c:dPt>[\s\S]*?<\/c:dPt>/g, '');
      ser = ser.replace('<c:dLbls>', dps.join('') + '<c:dLbls>');
    }
    const dash = byName(P.dash, name);
    if (dash) {
      check(ser.includes('<a:prstDash val="solid"/>'), `${name} has a line to dash`);
      ser = ser.replace('<a:prstDash val="solid"/>', `<a:prstDash val="${dash}"/>`);
    }
    const lc = byName(P.serLabelColor, name);
    if (lc) {
      const before = ser;
      ser = ser.replace(/(<c:dLbls>[\s\S]*?<c:txPr>[\s\S]*?<a:solidFill>)<a:srgbClr val="[0-9A-Fa-f]{6}"\/>/, `$1<a:srgbClr val="${lc}"/>`);
      check(before !== ser || lc === '191919', `${name} label colour set`);
    }
    const dpts = (P.dpts || []).filter((d) => esc(d.series) === name).sort((a, b) => a.idx - b.idx);
    const labs = (P.labels || []).filter((l) => esc(l.series) === name).sort((a, b) => a.idx - b.idx);
    let add = '';
    for (const d of dpts) {
      add += `<c:dPt><c:idx val="${d.idx}"/><c:marker><c:symbol val="circle"/><c:size val="${d.size || 9}"/><c:spPr><a:solidFill><a:srgbClr val="${d.color}"/></a:solidFill><a:ln w="19050"><a:solidFill><a:srgbClr val="${d.ring || 'FFFFFF'}"/></a:solidFill></a:ln></c:spPr></c:marker><c:bubble3D val="0"/></c:dPt>`;
    }
    if (labs.length) {
      const color = P.labelColor || '191919';
      add += '<c:dLbls>';
      for (const l of labs) {
        // one paragraph per line; a halo (a box in the chart's background colour) keeps a line behind the text from running through it
        const paras = l.text.split('\n').map((line) => `<a:p><a:pPr><a:defRPr sz="1100" b="1"/></a:pPr>${runXml(line, color, 11, true)}</a:p>`).join('');
        const fill = l.halo ? `<a:solidFill><a:srgbClr val="${P.haloColor}"/></a:solidFill>` : '<a:noFill/>';
        add += `<c:dLbl><c:idx val="${l.idx}"/><c:tx><c:rich><a:bodyPr wrap="none"/><a:lstStyle/>${paras}</c:rich></c:tx><c:spPr>${fill}<a:ln><a:noFill/></a:ln></c:spPr><c:dLblPos val="${l.pos}"/><c:showLegendKey val="0"/><c:showVal val="1"/><c:showCatName val="0"/><c:showSerName val="0"/><c:showPercent val="0"/><c:showBubbleSize val="0"/></c:dLbl>`;
      }
      add += '<c:showLegendKey val="0"/><c:showVal val="0"/><c:showCatName val="0"/><c:showSerName val="0"/><c:showPercent val="0"/><c:showBubbleSize val="0"/></c:dLbls>';
    }
    if (add) {
      check(ser.includes('</c:marker>'), `${name} has a marker element to follow`);
      check(!/<c:dLbls>/.test(ser.split('</c:marker>')[1].split('<c:xVal>')[0]), `${name} has no labels yet`);
      ser = ser.replace('</c:marker>', '</c:marker>' + add);
    }
    return ser;
  });
  for (const n of [...Object.keys(P.dash || {}), ...Object.keys(P.serLabelColor || {}), ...(P.dpts || []).map((d) => d.series), ...(P.labels || []).map((l) => l.series)]) check(seen.has(esc(n)), `series ${n} found in its chart`);
  return xml;
}
function themeXml(xml) {
  const SLOTS = ['dk1', 'lt1', 'dk2', 'lt2', 'accent1', 'accent2', 'accent3', 'accent4', 'accent5', 'accent6', 'hlink', 'folHlink'];
  const scheme = `<a:clrScheme name="${esc(THEME.name)}">` + SLOTS.map((k) => `<a:${k}><a:srgbClr val="${HEX[k]}"/></a:${k}>`).join('') + '</a:clrScheme>';
  const out = xml.replace(/<a:clrScheme\b[\s\S]*?<\/a:clrScheme>/, () => scheme).replace(/(<a:(?:theme|fontScheme)\b[^>]*?\bname=")[^"]*"/g, (_, h) => `${h}${esc(THEME.name)}"`);
  check(out.includes(scheme), 'theme colours written');
  return out;
}

async function main() {
  await pres.writeFile({ fileName: OUT });
  const zip = await JSZip.loadAsync(fs.readFileSync(OUT));
  const charts = Object.keys(zip.files).filter((n) => /^ppt\/charts\/chart\d+\.xml$/.test(n)).sort((a, b) => Number(a.match(/\d+/)[0]) - Number(b.match(/\d+/)[0]));
  check(charts.length === CHARTS.length, `${charts.length} chart parts for ${CHARTS.length} charts`);
  for (let i = 0; i < charts.length; i++) {
    let xml = await zip.file(charts[i]).async('string');
    const names = [...xml.matchAll(/<c:ser>[\s\S]*?<\/c:ser>/g)].map((m) => serName(m[0]));
    check(JSON.stringify(names) === JSON.stringify(CHARTS[i].names.map(esc)), `${charts[i]} holds the series it should (${names.join(' | ')})`);
    xml = postChart(xml, CHARTS[i]);
    zip.file(charts[i], xml);
    MAN.charts.push({ part: charts[i], type: CHARTS[i].type, ...CHARTS[i].spec, series_names: CHARTS[i].names, labels: (CHARTS[i].post.labels || []).map((l) => ({ series: l.series, idx: l.idx, text: l.text, pos: l.pos, halo: !!l.halo })) });
  }
  zip.file('ppt/theme/theme1.xml', themeXml(await zip.file('ppt/theme/theme1.xml').async('string')));
  for (const name of Object.keys(zip.files)) {
    if (!name.endsWith('.xml')) continue;
    const xml = await zip.file(name).async('string');
    const bad = xml.match(/<a:srgbClr val="((?![0-9A-Fa-f]{6}")[^"]*)"/);
    check(!bad, `${name}: colour ${bad && bad[1]} is six hex digits`);
    if (xml.includes('<c:crossesAt val="autoZero"/>')) zip.file(name, xml.replaceAll('<c:crossesAt val="autoZero"/>', '<c:crosses val="autoZero"/>'));
  }
  for (const name of Object.keys(zip.files)) if (zip.files[name].dir) delete zip.files[name];
  fs.writeFileSync(OUT, await zip.generateAsync({ type: 'nodebuffer', compression: 'DEFLATE' }));
  MAN.slide_count = SN;
  MAN.as_of = AS_OF;
  fs.writeFileSync(MANIFEST, JSON.stringify(MAN, null, 1) + '\n');
  console.log(`wrote ${path.relative(process.cwd(), OUT)}: ${SN} slides, ${CHARTS.length} charts, ${MAN.values.length} recorded values`);
}
main().catch((e) => {
  console.error(e);
  process.exit(1);
});
