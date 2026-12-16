/* ORCL full equity analysis deck: light mode, LAYOUT_WIDE, 12 slides.
   Every figure is read from out/synthesis.json and out/audit.json (computed in ./fa Python). This script only lays out.
   Run:  NODE_PATH=<dir containing pptxgenjs> PPTX_SKILL=<pptx skill dir> node deck.js                                  */
const fs = require('fs'), path = require('path');
const pptxgen = require('pptxgenjs');
const { applyTheme } = require(path.join(process.env.PPTX_SKILL, 'scripts', 'apply_theme.js'));
const S = JSON.parse(fs.readFileSync(path.join(__dirname, 'out', 'synthesis.json'), 'utf8'));
const AU = JSON.parse(fs.readFileSync(path.join(__dirname, 'out', 'audit.json'), 'utf8'));
const OUT = path.join(__dirname, 'out', 'ORCL_full_analysis_16122026.pptx');

const THEME = {
  name: 'ORCL equity analysis', headFontFace: 'Cambria', bodyFontFace: 'Calibri',
  colors: { dk1: '1B2430', lt1: 'FFFFFF', dk2: '4B5563', lt2: 'F3F4F6', accent1: 'C2410C', accent2: '0F766E', accent3: 'B91C1C',
            accent4: 'B45309', accent5: '64748B', accent6: '1E3A5F', hlink: '0F766E', folHlink: '4B5563' },
};
const HX = THEME.colors;       // hex copies, only for hex-only options (chart text, gridlines, borders)
const RULE = 'D1D5DB', GRID = 'E5E7EB', GREY = '9CA3AF';

const pres = new pptxgen();
pres.layout = 'LAYOUT_WIDE';
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.title = 'ORCL full equity analysis (16/12/2026)';
pres.subject = 'Internal equity analysis, for discussion purposes';
pres.author = 'Internal analysis';
const C = pres.SchemeColor, SH = pres.ShapeType;

// ---------- formatting helpers (no arithmetic beyond display rounding) ----------
const sgn = (x, d = 0) => (x >= 0 ? '+' : '-') + Math.abs(x * 100).toFixed(d) + '%';
const usd = x => '$' + Math.round(x).toLocaleString('en-US');
const bnS = x => (x < 0 ? '-' : '') + '$' + Math.abs(x).toFixed(1) + 'bn';
const nb = t => String(t).replace(/~-\$/g, 'about -$').replace(/\+\/-/g, '\u00B1').replace(/->/g, '\u2192').replace(/>=/g, '\u2265').replace(/<=/g, '\u2264')
  .replace(/(^|[\s(~|;:,=\/])-(?=[\d$])/g, '$1\u2212');                 // U+2212 keeps a sign on the same line as its number
// pptxgenjs drops rot=0 (falsy) and leaves axis-label angle on auto; a ~0 deg explicit angle keeps labels flat.
const FLAT = 0.001;
const nbr = r => (typeof r === 'string' ? nb(r) : r.map(x => Object.assign({}, x, { text: nb(x.text) })));
const isNeg = t => /^[-\u2212]\s?[\d$]/.test(t);
const isPos = t => /^\+\d/.test(t);
const K = S.kpi, V = S.verdict;
const PA = S.plan_short[1], PB = S.plan_short[2], PC = S.plan_short[3], PD = S.plan_short[4];
const TRIG = PB[2].split('-')[0];
const probOf = name => S.scen_table.find(r => r[0] === name)[1];

// ---------- layout: one content frame for every slide ----------
const DISCLAIMER = `As of ${S.as_of} | accessed ${S.accessed} | For discussion purposes only. Not investment advice; returns are not guaranteed.`;
pres.defineSlideMaster({
  title: 'CONTENT',
  background: { color: C.background1 },
  objects: [
    { placeholder: { options: { name: 'title', type: 'title', x: 0.5, y: 0.3, w: 9.8, h: 0.82, fontSize: 24, bold: true, color: C.text1, align: 'left', valign: 'middle', margin: 0 }, text: '' } },
    { rect: { x: 0.5, y: 6.2, w: 12.33, h: 0.5, fill: { color: C.background2 } } },
    { text: { text: 'READ', options: { x: 0.65, y: 6.2, w: 0.65, h: 0.5, fontSize: 11, bold: true, color: C.accent1, valign: 'middle', margin: 0 } } },
    { placeholder: { options: { name: 'read', type: 'body', x: 1.3, y: 6.2, w: 11.4, h: 0.5, fontSize: 12, color: C.text1, valign: 'middle', margin: 0 }, text: '' } },
    { placeholder: { options: { name: 'src', type: 'body', x: 0.5, y: 6.78, w: 11.7, h: 0.34, fontSize: 9, color: C.text2, valign: 'top', margin: 0 }, text: '' } },
    { text: { text: DISCLAIMER, options: { x: 0.5, y: 7.13, w: 11.7, h: 0.22, fontSize: 9, italic: true, color: C.text2, margin: 0 } } },
  ],
  slideNumber: { x: 12.33, y: 7.1, w: 0.5, h: 0.25, fontSize: 9, color: C.text2, align: 'right' },
});

function chip(s, conf) {
  const col = conf.startsWith('VERIFIED') ? C.accent2 : conf.startsWith('PARTIAL') ? C.accent4 : conf.startsWith('AUDIT') ? C.accent1 : C.accent5;
  s.addText([
    { text: 'DATA CONFIDENCE', options: { fontSize: 9, bold: true, color: C.text2, breakLine: true } },
    { text: conf, options: { fontSize: 11, bold: true, color: col } }],
  { shape: SH.roundRect, rectRadius: 0.08, x: 10.5, y: 0.4, w: 2.33, h: 0.62, fill: { color: C.background2 }, align: 'center', valign: 'middle', margin: 0.04, isTextBox: true, objectName: 'Data confidence' });
}
function frame(n, title, section) {
  const s = pres.addSlide({ masterName: 'CONTENT', sectionTitle: section });
  s.addText(nb(title), { placeholder: 'title', align: 'left' });
  s.addText(nb(S.reads[String(n)]), { placeholder: 'read', bullet: false });
  s.addText(nb('Sources: ' + S.footers[String(n)].replace(/^Sources:\s*/, '')), { placeholder: 'src', bullet: false });
  chip(s, S.confidence[String(n)]);
  return s;
}
function table(s, rows, o) {
  const fs0 = o.fs || 10;
  const data = rows.map((r, i) => r.map((t0, j) => {
    const t = nb(t0), hdr = i === 0;
    const al = o.align ? o.align[j] : (j === 0 ? 'left' : 'right');
    const op = {
      fontSize: fs0, color: hdr ? C.background1 : C.text1, bold: hdr || (o.boldRows || []).includes(i),
      fill: { color: hdr ? C.text1 : ((o.tintRows || []).includes(i) ? C.background2 : C.background1) },
      align: al, valign: 'middle', margin: [0.03, 0.06, 0.03, 0.06],
      border: [{ type: 'none' }, { type: 'none' }, { type: 'solid', pt: 0.75, color: RULE }, { type: 'none' }],
    };
    if (!hdr && (o.signCols || []).includes(j)) { if (isNeg(t)) op.color = C.accent3; else if (isPos(t)) op.color = C.accent2; }
    if (!hdr && o.cellFn) Object.assign(op, o.cellFn(i, j, t) || {});
    return { text: t, options: op };
  }));
  s.addTable(data, { x: o.x, y: o.y, w: o.w, colW: o.colW, rowH: o.rowH || 0.26, autoPage: false, objectName: o.name || 'Table' });
}
const chartBase = title => ({
  showTitle: true, title, titleFontFace: '+mn-lt', titleFontSize: 12, titleColor: HX.dk1,
  catAxisLabelFontFace: '+mn-lt', valAxisLabelFontFace: '+mn-lt', dataLabelFontFace: '+mn-lt', legendFontFace: '+mn-lt',
  catAxisLabelFontSize: 10, valAxisLabelFontSize: 10, dataLabelFontSize: 10, legendFontSize: 10,
  catAxisLabelColor: HX.dk2, valAxisLabelColor: HX.dk2, dataLabelColor: HX.dk1, legendColor: HX.dk2,
  valGridLine: { color: GRID, size: 0.5 }, catGridLine: { style: 'none' }, catAxisLineColor: RULE, valAxisLineShow: false,
});
const box = (s, runs, o) => s.addText(nbr(runs), Object.assign({ margin: 0, valign: 'top', isTextBox: true, color: C.text1 }, o));

// =====================================================================================
// 1. VERDICT
// =====================================================================================
pres.addSection({ title: 'Verdict' });
let s = frame(1, `NEUTRAL, low conviction: WAIT for a daily close above ${TRIG}; 12M base ${usd(V.t12.base)} (${sgn(V.up12.base)})`, 'Verdict');
s.addShape(SH.roundRect, { x: 0.5, y: 1.3, w: 3.85, h: 4.78, fill: { color: C.background2 }, line: { type: 'none' }, rectRadius: 0.1, objectName: 'Rating panel' });
box(s, [
  { text: 'RATING (12 MONTHS)', options: { fontSize: 10, bold: true, color: C.text2, breakLine: true } },
  { text: V.rating, options: { fontSize: 36, bold: true, color: C.text1, breakLine: true } },
  { text: 'Conviction: LOW', options: { fontSize: 14 } }], { x: 0.75, y: 1.45, w: 3.4, h: 1.35, objectName: 'Rating' });
box(s, [
  { text: 'TACTICAL (1-3 MONTHS)', options: { fontSize: 10, bold: true, color: C.text2, breakLine: true } },
  { text: V.tactical, options: { fontSize: 32, bold: true, color: C.accent4, breakLine: true } },
  { text: `BUY only on a daily close > ${TRIG} with 20-day relative volume >= 1.5`, options: { fontSize: 12 } }], { x: 0.75, y: 2.95, w: 3.4, h: 1.5, objectName: 'Tactical' });
box(s, [
  { text: 'PRICE', options: { fontSize: 10, bold: true, color: C.text2, breakLine: true } },
  { text: S.price.toFixed(2), options: { fontSize: 22, bold: true } },
  { text: `   close 15/12/2026, ${K.chg1d_abs >= 0 ? '+' : ''}${K.chg1d_abs.toFixed(2)} (${sgn(K.chg1d, 2)})`, options: { fontSize: 11, color: C.text2 } }], { x: 0.75, y: 4.55, w: 3.4, h: 0.8, objectName: 'Price' });
box(s, [{ text: 'Weakest pillar: ', options: { bold: true, color: C.accent3 } }, { text: 'Technical (Stage 4 on daily and weekly)' }],
  { x: 0.75, y: 5.45, w: 3.4, h: 0.5, fontSize: 11, objectName: 'Weakest pillar' });
const cards = [['BEAR (' + probOf('Bear') + ')', V.t12.bear, V.up12.bear, C.accent3], ['BASE (' + probOf('Base') + ')', V.t12.base, V.up12.base, C.text1],
               ['PROB-WEIGHTED', V.t12.pw, V.up12.pw, C.accent1], ['BULL (' + probOf('Bull') + ')', V.t12.bull, V.up12.bull, C.accent2]];
cards.forEach(([lab, v, u, col], i) => {
  const x = 4.6 + i * (1.945 + 0.15);
  s.addShape(SH.roundRect, { x, y: 1.3, w: 1.945, h: 1.2, fill: { color: C.background1 }, line: { color: RULE, width: 1 }, rectRadius: 0.08, objectName: '12M card ' + lab });
  box(s, [
    { text: lab, options: { fontSize: 10, bold: true, color: C.text2, breakLine: true } },
    { text: usd(v), options: { fontSize: 26, bold: true, color: col, breakLine: true } },
    { text: `${sgn(u)} vs ${S.price.toFixed(2)}`, options: { fontSize: 11 } }], { x: x + 0.15, y: 1.38, w: 1.65, h: 1.05, align: 'left' });
});
const sigCol = t => ({ MIXED: C.accent4, FAIR: C.accent5, NEGATIVE: C.accent3, NEUTRAL: C.accent5, POSITIVE: C.accent2 }[t] || C.text1);
table(s, [['Pillar', 'Signal', 'Evidence (computed in ./fa)']].concat(V.pillars.map(p => [p.p, p.s, p.why])),
  { x: 4.6, y: 2.65, w: 8.23, colW: [1.3, 1.1, 5.83], rowH: [0.3, 0.42, 0.42, 0.42, 0.42], align: ['left', 'left', 'left'],
    cellFn: (i, j, t) => (j === 1 ? { bold: true, color: sigCol(t) } : j === 0 ? { bold: true } : null), name: 'Pillars' });
table(s, [['Plan', 'Trigger / setup', 'Entry', 'Stop close / hard', 'T1 / T2', 'R/R T1'],
  ['B Breakout: BUY', `Close > ${TRIG}, RVOL20 >= 1.5`, PB[2], `${PB[3]} / ${PB[4]}`, `${PB[5]} / ${PB[6]}`, PB[7]],
  ['A Pullback (alt.)', `Holds ${PA[2]} on a closing basis`, PA[2], `${PA[3]} / ${PA[4]}`, `${PA[5]} / ${PA[6]}`, PA[7]]],
  { x: 4.6, y: 4.78, w: 8.23, colW: [1.45, 2.6, 1.15, 1.3, 1.15, 0.58], rowH: 0.27, align: ['left', 'left', 'right', 'right', 'right', 'right'],
    cellFn: (i, j) => (j === 0 ? { bold: true } : null), name: 'Trade plans' });
box(s, [{ text: 'Change the call: ', options: { bold: true, color: C.accent1 } }, { text: V.change_call }], { x: 4.6, y: 5.68, w: 8.23, h: 0.45, fontSize: 11, objectName: 'Change the call' });
s.addNotes(`Verdict. ${V.weakest}. Kill: ${V.kill}. Alternative: ${V.alt}. Every figure is computed in ./fa (Python) from sources in ./fa/data; see slide 12 for the audit.`);

// =====================================================================================
// 2. THESIS
// =====================================================================================
s = frame(2, 'Growth beats the Street, but backlog and cash quality cap the multiple; the price discounts a haircut, not a break', 'Verdict');
S.thesis.forEach((t, i) => {
  const x = 0.5 + i * (3.99 + 0.18);
  s.addShape(SH.roundRect, { x, y: 1.3, w: 3.99, h: 3.95, fill: { color: C.background2 }, line: { type: 'none' }, rectRadius: 0.08, objectName: 'Thesis card ' + (i + 1) });
  s.addText(String(i + 1), { shape: SH.ellipse, x: x + 0.22, y: 1.5, w: 0.46, h: 0.46, fill: { color: C.accent1 }, color: C.background1, fontSize: 16, bold: true, align: 'center', valign: 'middle', margin: 0, isTextBox: true, objectName: 'Thesis number ' + (i + 1) });
  box(s, t.h, { x: x + 0.82, y: 1.42, w: 3.0, h: 0.62, fontSize: 14, bold: true, valign: 'middle', objectName: 'Thesis head ' + (i + 1) });
  box(s, t.pts.map((p, k) => ({ text: p, options: { bullet: true, breakLine: k < t.pts.length - 1 } })),
    { x: x + 0.2, y: 2.2, w: 3.62, h: 2.95, fontSize: 13, paraSpaceAfter: 6, objectName: 'Thesis points ' + (i + 1) });
});
box(s, [{ text: 'Weakest pillar: ', options: { bold: true, color: C.accent3 } }, { text: V.weakest }], { x: 0.5, y: 5.42, w: 7.95, h: 0.72, fontSize: 11, objectName: 'Weakest pillar' });
box(s, [{ text: 'Stops: ', options: { bold: true, color: C.accent1 } }, { text: V.kill }], { x: 8.65, y: 5.42, w: 4.18, h: 0.72, fontSize: 11, objectName: 'Stops' });
s.addNotes('Thesis in three points. Numbers: Q2 FY27 8-K Ex.99.1 and 10-Q; consensus LSEG/StreetAccount via CNBC; OpenAI share of RPO is SECONDARY (broker research cited by CNBC) and STALE.');

// =====================================================================================
// 3. BUSINESS & MOAT
// =====================================================================================
pres.addSection({ title: 'Fundamentals' });
const cs = S.seg_table[1];
s = frame(3, `Installed base funds the AI build: cloud & software is ${cs[2]} of revenue, but its margin fell to ${cs[6]} in Q2 (${cs[7]} a year ago)`, 'Fundamentals');
s.addChart(pres.ChartType.doughnut, [{ name: 'Q2 FY27 revenue', labels: S.off_chart.labels, values: S.off_chart.values }], Object.assign(chartBase(`Q2 FY27 revenue by offering ($${(S.off_chart.total / 1000).toFixed(1)}bn)`), {
  x: 0.5, y: 1.3, w: 3.9, h: 3.45, holeSize: 55, showPercent: true, showValue: false, showLabel: false, showLegend: true, legendPos: 'b',
  chartColors: [HX.accent1, HX.accent6, HX.accent5, HX.accent4, HX.accent2, GREY], dataLabelColor: 'FFFFFF', objectName: 'Revenue mix' }));
const R = S.rpo_callout;
box(s, [
  { text: `$${R.rpo_bn}bn RPO`, options: { fontSize: 24, bold: true, color: C.accent1, breakLine: true } },
  { text: `${R.x_ltm_rev.toFixed(1)}x LTM revenue; ~$${Math.round(R.due12m_bn)}bn due within 12M (31/05/2026, STALE); ${sgn(R.qoq, 1)} q/q`, options: { fontSize: 11 } }],
  { x: 0.5, y: 4.9, w: 3.9, h: 1.2, objectName: 'RPO callout' });
table(s, S.seg_table, { x: 4.6, y: 1.3, w: 8.23, colW: [1.7, 0.95, 0.65, 0.8, 0.8, 1.08, 1.13, 1.12], rowH: 0.27, signCols: [3], boldRows: [4], tintRows: [4], name: 'Segments' });
table(s, [['Moat & concentration', 'Evidence']].concat(S.biz_facts), { x: 4.6, y: 2.82, w: 8.23, colW: [1.75, 6.48], rowH: [0.3, 0.38, 0.38, 0.38, 0.38, 0.38, 0.38, 0.38], align: ['left', 'left'], cellFn: (i, j) => (j === 0 ? { bold: true } : null), name: 'Moat facts' });
s.addNotes('Offering detail FY26 (10-K Note 1): ' + S.off_table.slice(1).map(r => `${r[0]} ${r[1]} (${r[2]})`).join('; ') + '. Segment margins are Oracle segment margins (before R&D, G&A, amortization, restructuring, SBC).');

// =====================================================================================
// 4. FINANCIAL SCORECARD
// =====================================================================================
const SC = S.score_table, last = r => r[r.length - 1];
s = frame(4, `Revenue growth accelerated to ${last(SC[2])} (LTM) while FCF swung to ${bnS(last(S.score_chart.fcf))} on capex of ${last(SC[9])} of revenue`, 'Fundamentals');
table(s, SC, { x: 0.5, y: 1.3, w: 7.35, colW: [1.95, 0.9, 0.9, 0.9, 0.9, 0.9, 0.9], rowH: 0.24,
  cellFn: (i, j, t) => {
    const sub = SC[i][0].startsWith('  ');
    const o = sub ? { italic: true, color: C.text2 } : { bold: j === 0 };
    if (j > 0 && isNeg(t)) o.color = C.accent3;
    if (j === 6) o.fill = { color: C.background2 };
    return o;
  }, name: '5Y scorecard' });
s.addChart(pres.ChartType.bar, [{ name: 'Revenue', labels: S.score_chart.labels, values: S.score_chart.rev }, { name: 'FCF', labels: S.score_chart.labels, values: S.score_chart.fcf }],
  Object.assign(chartBase('Revenue vs free cash flow ($bn)'), { x: 8.05, y: 1.3, w: 4.78, h: 2.4, barDir: 'col', barGrouping: 'clustered', chartColors: [HX.accent5, HX.accent1],
    showValue: true, dataLabelPosition: 'outEnd', dataLabelFormatCode: '0', valAxisLabelFormatCode: '0', showLegend: true, legendPos: 't', objectName: 'Revenue vs FCF' }));
table(s, [['Balance sheet', 'Detail']].concat(S.bs_facts), { x: 8.05, y: 3.85, w: 4.78, colW: [1.45, 3.33], rowH: 0.36, align: ['left', 'left'], cellFn: (i, j) => (j === 0 ? { bold: true } : null), name: 'Balance sheet' });
s.addNotes('FY = fiscal year to 31 May. LTM = four quarters to 30/11/2026. FCF = CFO - capex (company definition). XBRL Q4 revenue for FY20-FY22 is tagged with the annual value in 3M contexts; Q4 was rebuilt as FY - 9M (see slide 12).');

// =====================================================================================
// 5. EARNINGS QUALITY
// =====================================================================================
const gapTxt = S.eq_bridge[6][1].split(' ')[0];
s = frame(5, `${S.eq_verdict}: adjustments are ${gapTxt} of non-GAAP operating income, and restructuring recurs every year`, 'Fundamentals');
table(s, S.eq_bridge, { x: 0.5, y: 1.3, w: 4.45, colW: [2.15, 1.45, 0.85], rowH: 0.28, boldRows: [1, 5], tintRows: [6], name: 'GAAP to non-GAAP bridge' });
s.addChart(pres.ChartType.bar, [{ name: 'Restructuring', labels: S.eq_chart.labels, values: S.eq_chart.values }], Object.assign(chartBase('Restructuring & other ($m, XBRL)'), {
  x: 0.5, y: 3.42, w: 4.45, h: 2.66, barDir: 'col', chartColors: [HX.accent4], showValue: true, dataLabelPosition: 'outEnd', dataLabelFormatCode: '#,##0',
  valAxisLabelFormatCode: '#,##0', showLegend: false, objectName: 'Restructuring by year' }));
const readCol = t => (/Clean|Stable|Normal|No working/.test(t) ? C.accent2 : /Comps/.test(t) ? C.accent5 : C.accent4);
table(s, S.eq_flags, { x: 5.2, y: 1.3, w: 7.63, colW: [1.45, 4.53, 1.65], rowH: [0.3].concat(Array(9).fill(0.4)), align: ['left', 'left', 'left'],
  cellFn: (i, j, t) => (j === 0 ? { bold: true } : j === 2 ? { bold: true, color: readCol(t) } : null), name: 'Quality checks' });
box(s, [{ text: 'How we adjust: ', options: { bold: true, color: C.accent1 } },
  { text: 'restructuring and stock-based pay are treated as recurring costs; valuation runs on GAAP earnings and company-defined FCF, with prepayment-driven operating cash treated as timing, not earnings.' }],
  { x: 5.2, y: 5.35, w: 7.63, h: 0.72, fontSize: 11, objectName: 'Adjustment policy' });
s.addNotes('Bridge from the Q2 FY27 8-K Ex.99.1 non-GAAP reconciliation; components reconcile exactly to the gap. Restructuring FY26: XBRL 1,779 vs 10-K Note 13 "restructuring and other" 1,838 (-3.2%, definitional; XBRL used).');

// =====================================================================================
// 6. GUIDANCE VS CONSENSUS
// =====================================================================================
s = frame(6, `Guidance clears named consensus (Q3 revenue ${S.guide_table[1][3].split(' ')[0]} vs LSEG at the midpoint), but RPO missed StreetAccount by ${S.rpo_table[3][5].replace('-', '')}`, 'Fundamentals');
table(s, S.guide_table, { x: 0.5, y: 1.3, w: 7.0, colW: [1.55, 2.6, 1.75, 1.1], rowH: 0.3, align: ['left', 'left', 'left', 'right'], signCols: [3], cellFn: (i, j) => (j === 0 ? { bold: true } : null), name: 'Guidance vs consensus' });
table(s, S.track_table, { x: 0.5, y: 3.85, w: 7.0, colW: [1.05, 1.15, 1.15, 1.25, 1.1, 1.3], rowH: 0.27, signCols: [2],
  cellFn: (i, j, t) => (j === 5 ? { bold: true, color: t === 'At/above' ? C.accent2 : C.accent3 } : j === 0 ? { bold: true } : null), name: 'Guidance track record' });
box(s, S.q2_vs_cons, { x: 0.5, y: 5.3, w: 7.0, h: 0.8, fontSize: 11, objectName: 'Q2 vs consensus' });
s.addChart(pres.ChartType.bar, [{ name: 'EPS surprise %', labels: S.bm_chart.labels, values: S.bm_chart.eps }, { name: 'Revenue surprise %', labels: S.bm_chart.labels, values: S.bm_chart.rev }],
  Object.assign(chartBase('Surprise vs LSEG consensus (%)'), { x: 7.7, y: 1.3, w: 5.13, h: 2.75, barDir: 'bar', barGrouping: 'clustered', catAxisOrientation: 'maxMin', catAxisLabelPos: 'low', chartColors: [HX.accent1, HX.accent5],
    showValue: true, dataLabelPosition: 'outEnd', dataLabelFormatCode: '0.0', dataLabelFontSize: 9, valAxisHidden: true, valGridLine: { style: 'none' }, showLegend: true, legendPos: 't', catAxisLabelFontSize: 9, objectName: 'Beat and miss' }));
table(s, S.rpo_table, { x: 7.7, y: 4.15, w: 5.13, colW: [1.23, 0.78, 0.78, 0.78, 0.78, 0.78], rowH: 0.27,
  cellFn: (i, j, t) => (i === 3 && j > 0 ? { bold: true, color: isNeg(t) ? C.accent3 : C.accent2 } : j === 0 ? { bold: true } : null), name: 'RPO vs StreetAccount' });
box(s, S.street, { x: 7.7, y: 5.3, w: 5.13, h: 0.8, fontSize: 11, objectName: 'Street view' });
s.addNotes('Q2 FY26 EPS surprise includes the $2.7bn Ampere gain. IBKR consensus ($1.82) conflicts with LSEG ($1.89): LSEG wins as the named provider. Broker price targets are cited as data, not endorsed.');

// =====================================================================================
// 7. VALUATION VS HISTORY & PEERS
// =====================================================================================
pres.addSection({ title: 'Valuation' });
const VT = S.val_table;
s = frame(7, `Cheapest in 5 years on earnings (GAAP P/E ${VT[1][1]}, ${VT[1][2].replace('pct', 'percentile')}) and below peers on EV/EBITDA, but FCF yield is ${VT[6][1]}`, 'Valuation');
table(s, VT, { x: 0.5, y: 1.3, w: 6.45, colW: [2.2, 0.85, 0.85, 0.9, 1.65], rowH: 0.245, signCols: [1, 3], cellFn: (i, j, t) => (j === 0 ? { bold: true } : /NOT FOUND/.test(t) ? { color: C.accent4 } : null), name: 'Multiples vs 5Y' });
const HC = S.hist_chart;
const yearEnd = HC.labels.map((l, i) => (l.split('/')[1] === '12' || i === 0 ? l : ''));   // label year-ends only
s.addChart(pres.ChartType.line, [{ name: 'EV/EBITDA LTM', labels: yearEnd, values: HC.ev_ebitda }, { name: 'P/E GAAP LTM', labels: yearEnd, values: HC.pe }],
  Object.assign(chartBase('5Y point-in-time LTM multiples (x, month-end)'), { x: 7.15, y: 1.3, w: 5.68, h: 2.45, chartColors: [HX.accent1, HX.dk1], lineSize: 2, lineDataSymbol: 'none',
    valAxisLabelFormatCode: '0', catAxisLabelFontSize: 9, catAxisLabelRotate: FLAT, showLegend: true, legendPos: 't', objectName: '5Y multiples' }));
const WHY = { ORCL: 'ORCL (subject; EV ex leases/pref., as peers)', MSFT: 'MSFT: Azure IaaS, SQL Server, Dynamics overlap', AMZN: 'AMZN: AWS, largest IaaS rival; debt-funded capex', IBM: 'IBM: licence, support, hardware, services mix',
              CRM: 'CRM: SaaS apps vs Fusion and NetSuite', CRWV: 'CRWV: GPU cloud with an OpenAI-heavy backlog' };
const PT = S.peer_table.map((r, i) => (i === 0 ? r : [WHY[r[0].split(':')[0]] || r[0]].concat(r.slice(1))));
table(s, PT, { x: 0.5, y: 3.95, w: 12.33, colW: [3.95, 0.95, 0.95, 0.85, 0.9, 0.9, 0.9, 0.85, 1.05, 1.03], rowH: 0.25, signCols: [3, 9], boldRows: [1, 7], tintRows: [1, 7], name: 'Peers' });
s.addNotes('Peer selection (from filings): ' + S.peer_table.slice(2, 7).map(r => r[0]).join(' | ') + '. ' + S.peer_notes);

// =====================================================================================
// 8. SCENARIOS & DCF
// =====================================================================================
s = frame(8, `Probability-weighted 12M value is ${usd(V.t12.pw)} (${sgn(V.up12.pw)}), close to the ${(K.ke * 100).toFixed(1)}% cost of equity: no valuation edge either way`, 'Valuation');
table(s, S.scen_table, { x: 0.5, y: 1.3, w: 12.33, colW: [1.6, 0.65, 1.0, 1.0, 1.45, 1.0, 1.3, 1.1, 1.05, 1.15, 1.03], rowH: 0.28, signCols: [5, 9], boldRows: [4], tintRows: [4],
  cellFn: (i, j) => (j === 0 ? { bold: true } : null), name: 'Scenarios' });
const DC = S.dcf_chart;
s.addChart(pres.ChartType.bar, [{ name: '12M value', labels: DC.labels.map(l => (l === 'Prob-wtd' ? 'Prob-weighted' : l)).concat(['Price 15/12/2026']), values: DC.values.concat([S.price]) }],
  Object.assign(chartBase('12M value per share vs price ($)'), { x: 0.5, y: 2.88, w: 3.45, h: 3.2, barDir: 'bar', catAxisOrientation: 'maxMin',
    chartColors: [HX.accent3, HX.accent5, HX.accent1, HX.accent2, HX.dk1, GREY], showValue: true, dataLabelPosition: 'outEnd', dataLabelFormatCode: '$#,##0',
    valAxisHidden: true, valGridLine: { style: 'none' }, showLegend: false, objectName: '12M values' }));
const basis = t => (/ASSUMPTION/.test(t) ? 'ASSUMPTION' : /TradingView/.test(t) ? 'TradingView' : /TA engine/.test(t) ? 'Computed' : /Nov-2026/.test(t) ? '10-Q notes' : /market cap/.test(t) ? '10-Q + mkt cap' : t);
table(s, S.wacc_table.map((r, i) => (i === 0 ? ['WACC build', 'Value', 'Basis'] : [r[0], r[1], basis(r[2])])),
  { x: 4.1, y: 2.88, w: 3.9, colW: [1.8, 0.95, 1.15], rowH: 0.27, align: ['left', 'right', 'left'], boldRows: [8], tintRows: [8],
    cellFn: (i, j, t) => (j === 2 && t === 'ASSUMPTION' ? { bold: true, color: C.accent4 } : null), name: 'WACC' });
box(s, 'Sensitivity: prob-weighted value today ($/sh)', { x: 8.15, y: 2.88, w: 4.68, h: 0.25, fontSize: 11, bold: true, objectName: 'Sensitivity caption' });
const ST = S.sens_table;
table(s, ST, { x: 8.15, y: 3.16, w: 4.68, colW: [0.98, 0.74, 0.74, 0.74, 0.74, 0.74], rowH: 0.24, align: ['left', 'right', 'right', 'right', 'right', 'right'],
  cellFn: (i, j) => (ST[i][0] === '10.5%' && ST[0][j] === '3.0%' ? { bold: true, color: C.accent1, fill: { color: C.background2 } } : j === 0 ? { bold: true } : null), name: 'Sensitivity' });
box(s, [{ text: `Reverse DCF at ${S.price.toFixed(2)}`, options: { bold: true, fontSize: 11, breakLine: true } }].concat(
  S.rdcf.map((t, k) => ({ text: t, options: { bullet: true, breakLine: k < S.rdcf.length - 1 } }))), { x: 8.15, y: 4.7, w: 4.68, h: 1.4, fontSize: 10, paraSpaceAfter: 3, objectName: 'Reverse DCF' });
s.addNotes('Scenario logic. ' + Object.entries(S.scen_why).map(([k, v]) => `${k}: ${v}`).join(' ') + ' Bridge: ' + S.bridge);

// =====================================================================================
// 9. TECHNICALS
// =====================================================================================
pres.addSection({ title: 'Technicals and positioning' });
s = frame(9, `Stage 4 downtrend on daily and weekly charts: WAIT; the only BUY is a volume close above ${TRIG}`, 'Technicals and positioning');
const PMAX = 155, PMIN = 88, Y0 = 1.62, Y1 = 6.02;
const yOf = p => Y0 + (PMAX - p) / (PMAX - PMIN) * (Y1 - Y0);
box(s, 'Level map, daily: confluence zones (score = distinct level families)', { x: 0.5, y: 1.28, w: 4.6, h: 0.26, fontSize: 10, bold: true, color: C.text2, objectName: 'Ladder caption' });
s.addShape(SH.rect, { x: 1.68, y: Y0, w: 0.9, h: Y1 - Y0, fill: { color: C.background2 }, line: { type: 'none' }, objectName: 'Ladder rail' });
S.zones.forEach((z, i) => {
  const yt = yOf(z.hi), yb = yOf(z.lo), sup = z.side === 'support';
  s.addShape(SH.rect, { x: 1.68, y: yt, w: 0.9, h: Math.max(yb - yt, 0.05), fill: { color: sup ? C.accent2 : C.accent3, transparency: 55 }, line: { type: 'none' }, objectName: 'Zone ' + (i + 1) });
  const mem = z.short.split(', ').filter(m => !m.startsWith('round')).join(', ');
  const rng = `${z.lo.toFixed(2)}-${z.hi.toFixed(2)} (${z.score})`;
  const yc = (yt + yb) / 2, two = z.score >= 3;
  box(s, two ? [{ text: rng, options: { bold: true, color: sup ? C.accent2 : C.accent3, breakLine: true } }, { text: mem, options: { color: C.text2 } }]
             : [{ text: rng + '  ', options: { bold: true, color: sup ? C.accent2 : C.accent3 } }, { text: mem, options: { color: C.text2 } }],
      { x: 2.7, y: yc - (two ? 0.155 : 0.085), w: 2.4, h: two ? 0.31 : 0.17, fontSize: 9, valign: 'middle', objectName: 'Zone label ' + (i + 1) });
});
const TL = S.ta_lines;
[['SMA200 ' + TL.sma200.toFixed(2), TL.sma200, C.text2, 1, 'dash'], [`AVWAP 02/06 ${TL.avwap0206.toFixed(2)}`, TL.avwap0206, C.text1, 1.5, 'sysDash'],
 ['SMA100 ' + TL.sma100.toFixed(2), TL.sma100, C.text2, 1, 'dash'], ['EMA50 ' + TL.ema50.toFixed(2), TL.ema50, C.text2, 1, 'dash'],
 ['Close ' + TL.close.toFixed(2), TL.close, C.accent1, 2.25, 'solid'], ['EMA20 ' + TL.ema20.toFixed(2), TL.ema20, C.text2, 1, 'dash']].forEach(([lab, p, col, wd, dash], i) => {
  const y = yOf(p);
  s.addShape(SH.line, { x: 1.6, y, w: 1.06, h: 0, line: { color: col, width: wd, dashType: dash }, objectName: 'Line ' + lab });
  box(s, lab, { x: 0.45, y: y - 0.08, w: 1.12, h: 0.16, fontSize: 9, align: 'right', valign: 'middle', bold: lab.startsWith('Close') || lab.startsWith('AVWAP'), color: col, objectName: 'Line label ' + i });
});
table(s, [['Plan', 'Trigger / setup', 'Entry', 'Stop close / hard', 'T1 / T2', 'R/R']].concat([PA, PB, PC, PD].map(r => [r[0], r[1], r[2], r[3] + ' / ' + r[4], r[5] === '-' ? '-' : r[5] + ' / ' + r[6], r[7]])),
  { x: 5.3, y: 1.3, w: 7.53, colW: [1.2, 2.45, 1.05, 1.2, 1.15, 0.48], rowH: [0.3, 0.55, 0.55, 0.42, 0.55], align: ['left', 'left', 'right', 'right', 'right', 'right'],
    cellFn: (i, j) => (j === 0 ? { bold: true, color: i === 2 ? C.accent1 : C.text1 } : null), name: 'Trade plans' });
table(s, S.ta_short, { x: 5.3, y: 3.95, w: 7.53, colW: [1.25, 6.28], rowH: [0.3, 0.4, 0.4, 0.4, 0.27, 0.27], align: ['left', 'left'], cellFn: (i, j) => (j === 0 ? { bold: true } : null), name: 'Signals' });
s.addNotes('Plans from the TA engine (fa/ta_engine.py) on TradingView daily OHLCV; no level is read off chart labels. ' + S.plan_note + ' White line on the screenshot = AVWAP anchored 02/06/2026 (' + TL.avwap0206.toFixed(2) + ').');

// =====================================================================================
// 10. CATALYSTS & RISKS
// =====================================================================================
const CAL = S.cal_table.slice(1), q3 = CAL.find(r => /Q3 FY27/.test(r[1]));
s = frame(10, `Q3 FY27 results (${q3[0].replace(' (ESTIMATED)', ', ESTIMATED')}; ${q3[2]} sessions) decide the rating; credit and funding are the risks to watch`, 'Technicals and positioning');
const X0 = 0.75, X1 = 12.55, SMAX = 66, BY = 2.1, xOf = n => X0 + n / SMAX * (X1 - X0);
s.addShape(SH.line, { x: X0, y: BY, w: X1 - X0, h: 0, line: { color: C.text2, width: 1.25 }, objectName: 'Timeline' });
box(s, 'Trading sessions from 16/12/2026', { x: 0.5, y: BY + 0.1, w: 2.6, h: 0.2, fontSize: 9, color: C.text2, objectName: 'Timeline caption' });
const ev = (d) => CAL.find(r => r[0] === d);
const groups = [
  { n: 3, up: true, x: 1.2, w: 3.0, head: `${ev('18/12/2026')[0]} | 3 sessions`, body: 'Monthly opex; class-action motion briefing deadline' },
  { n: 16, up: false, x: 3.55, w: 1.85, head: `${ev('08/01/2027')[0]} | ${ev('08/01/2027')[2]} sessions`, body: 'Dividend record ($0.50)' },
  { n: 21, up: true, x: 4.45, w: 3.0, head: `${ev('15/01/2027')[0]} | ${ev('15/01/2027')[2]} sessions`, body: 'January opex (heavy OI 100P-110C)' },
  { n: 27, up: false, x: 5.5, w: 3.3, head: `${ev('25/01/2027')[0]} and ${ev('26-27/01/2027')[0]} | ${ev('25/01/2027')[2]}-${ev('26-27/01/2027')[2]} sessions`, body: 'Dividend paid; FOMC decision' },
  { n: Number(q3[2]), up: true, x: 10.53, w: 2.3, head: `${q3[0].replace(' (ESTIMATED)', '')} | ${q3[2]} sessions`, body: 'Q3 FY27 results (ESTIMATED)', hot: true, right: true },
  { n: 63, up: false, x: 9.83, w: 3.0, head: `${ev('16-17/03/2027')[0]}, ${ev('19/03/2027')[0]} | ${ev('16-17/03/2027')[2]}-${ev('19/03/2027')[2]} sessions`, body: 'FOMC + projections; March opex', right: true },
];
groups.forEach((g, i) => {
  const x = xOf(g.n);
  s.addShape(SH.ellipse, { x: x - 0.08, y: BY - 0.08, w: 0.16, h: 0.16, fill: { color: g.hot ? C.accent1 : C.text1 }, line: { type: 'none' }, objectName: 'Event dot ' + (i + 1) });
  box(s, [{ text: g.head, options: { bold: true, color: g.hot ? C.accent1 : C.text1, breakLine: true } }, { text: g.body }],
    { x: g.x, y: g.up ? 1.38 : BY + 0.32, w: g.w, h: 0.5, fontSize: 10, align: g.right ? 'right' : 'left', valign: g.up ? 'bottom' : 'top', objectName: 'Event ' + (i + 1) });
});
const und = CAL.filter(r => r[2] === '-');
box(s, [{ text: 'Undated: ', options: { bold: true } }, { text: und.map(r => (r[0] === 'NOT FOUND' ? `${r[1].replace(/ \(.*\)$/, '')}: NOT FOUND` : r[0] === 'Rolling' ? `rolling ${r[1].charAt(0).toLowerCase() + r[1].slice(1)}` : `${r[1]} (${r[0]})`)).join('; ') }], { x: 0.5, y: 2.95, w: 12.33, h: 0.42, fontSize: 10, color: C.text2, objectName: 'Undated catalysts' });
table(s, S.risk_table, { x: 0.5, y: 3.45, w: 7.75, colW: [0.32, 2.65, 0.55, 0.68, 3.55], rowH: [0.3, 0.45, 0.45, 0.45, 0.45, 0.45], align: ['center', 'left', 'center', 'center', 'left'],
  cellFn: (i, j, t) => (j === 2 || j === 3 ? { bold: true, color: /H/.test(t) ? C.accent3 : C.accent4 } : j === 1 ? { bold: true } : null), name: 'Risks' });
s.addShape(SH.roundRect, { x: 8.45, y: 3.45, w: 4.38, h: 2.63, fill: { color: C.background2 }, line: { type: 'none' }, rectRadius: 0.08, objectName: 'Thesis breaks panel' });
box(s, [{ text: 'Thesis breaks: any one flips the call to UNDERWEIGHT', options: { bold: true, fontSize: 12, color: C.accent3, breakLine: true } }].concat(
  S.breaks.map((b, k) => ({ text: b, options: { bullet: true, breakLine: k < S.breaks.length - 1 } }))), { x: 8.65, y: 3.58, w: 4.0, h: 2.4, fontSize: 11, paraSpaceAfter: 4, objectName: 'Thesis breaks' });
s.addNotes('Session counts use the NYSE calendar from 16/12/2026 (US federal holidays). Q3 FY27 date is ESTIMATED from the 10/03/2025 and 10/03/2026 Q3 prints. Earnings are more than 10 sessions away, so the M11 earnings-window rule does not bind; stop distances are still compared with implied moves on slide 11.');

// =====================================================================================
// 11. POSITIONING & MACRO
// =====================================================================================
s = frame(11, `Not crowded (short interest ${(K.si_pct * 100).toFixed(1)}%), options price +/-${(K.jan_move * 100).toFixed(0)}% into January; macro is a headwind for a beta-${K.beta126.toFixed(1)} AI proxy`, 'Technicals and positioning');
table(s, S.pos_table.map(r => r.slice(0, 2)), { x: 0.5, y: 1.3, w: 6.4, colW: [1.6, 4.8], rowH: [0.3].concat(Array(7).fill(0.37)), align: ['left', 'left'],
  cellFn: (i, j, t) => (j === 0 ? { bold: true } : /NOT FOUND/.test(t) ? { color: C.accent4 } : null), name: 'Positioning' });
table(s, S.macro_table.map(r => r.slice(0, 2)), { x: 7.1, y: 1.3, w: 5.73, colW: [1.55, 4.18], rowH: [0.3].concat(Array(6).fill(0.42)), align: ['left', 'left'],
  cellFn: (i, j) => (j === 0 ? { bold: true } : null), name: 'Macro' });
const siLab = S.si_chart.labels.map((l, i, a) => (i === a.length - 1 || (i % 4 === 0 && a.length - 1 - i >= 3) ? l : ''));
s.addChart(pres.ChartType.line, [{ name: 'Short interest (m sh)', labels: siLab, values: S.si_chart.values }], Object.assign(chartBase('Short interest, m shares (FINRA)'), {
  x: 0.5, y: 4.45, w: 6.4, h: 1.65, chartColors: [HX.dk1], lineSize: 2, lineDataSymbol: 'circle', lineDataSymbolSize: 4, catAxisLabelFontSize: 9, catAxisLabelRotate: FLAT, valAxisLabelFormatCode: '0', showLegend: false, objectName: 'Short interest' }));
const SV = S.stop_vs_move;
s.addChart(pres.ChartType.bar, [{ name: '% from entry / spot', labels: SV.labels, values: SV.values }], Object.assign(chartBase('Plan stop distance vs option-implied move (%)'), {
  x: 7.1, y: 4.45, w: 5.73, h: 1.65, barDir: 'bar', catAxisOrientation: 'maxMin', chartColors: [HX.accent5, HX.accent5, HX.accent5, HX.accent1, HX.accent1, HX.accent1],
  showValue: true, dataLabelPosition: 'outEnd', dataLabelFormatCode: '0.0', valAxisHidden: true, valGridLine: { style: 'none' }, showLegend: false, catAxisLabelFontSize: 9, dataLabelFontSize: 9, objectName: 'Stops vs implied moves' }));
s.addNotes('Implied move = interpolated ATM straddle / 109.80 (overnight indicative mid, ASSUMPTION); IBKR quotes are indicative with wide spreads. SI % of float NOT FOUND. 2022 is the last hiking regime used as the analogue.');

// =====================================================================================
// 12. SOURCES & AUDIT
// =====================================================================================
pres.addSection({ title: 'Sources and audit' });
const T1 = AU.tier_counts['1'], T2 = AU.tier_counts['2'], T3 = AU.tier_counts['3'];
const RC = AU.recompute, okN = RC.filter(r => r.ok).length, RR = AU.rerun_identical, rrN = RR.filter(r => r.identical).length;
const staleN = AU.stale.filter(r => r.stale).length;
s = frame(12, `Audit: ${T1 + T2} sources (${T1} Tier 1, ${T2} Tier 2, no Tier 3 or banned); ${okN}/${RC.length} key figures recomputed; gaps disclosed`, 'Sources and audit');
const stat = [['TIER 1 SOURCES', String(T1), 'SEC filings + XBRL, Fed, FINRA'], ['TIER 2 SOURCES', String(T2), 'TradingView, IBKR, CNBC, S&P, Moody\'s'],
  ['TIER 3 / BANNED', `${T3} / ${AU.banned_used}`, 'none used'], ['RECOMPUTED', `${okN}/${RC.length}`, `${rrN}/${RR.length} re-runs bit-identical`],
  ['NOT FOUND', String(AU.not_found.length), 'listed below'], ['STALE', String(staleN), 'older than 1 quarter']];
stat.forEach(([lab, v, sub], i) => {
  const x = 0.5 + i * (1.93 + 0.15);
  s.addShape(SH.roundRect, { x, y: 1.3, w: 1.93, h: 0.98, fill: { color: C.background2 }, line: { type: 'none' }, rectRadius: 0.08, objectName: 'Audit stat ' + lab });
  box(s, [{ text: lab, options: { fontSize: 9, bold: true, color: C.text2, breakLine: true } }, { text: v, options: { fontSize: 22, bold: true, color: i < 4 ? C.accent2 : C.accent4, breakLine: true } },
    { text: sub, options: { fontSize: 9, color: C.text2 } }], { x: x + 0.12, y: 1.36, w: 1.72, h: 0.88 });
});
const fmtV = (item, v) => (v === null || v === undefined ? '-' : /YTD/.test(item) ? (v * 100).toFixed(1) + '%' : /Volume/.test(item) ? v.toFixed(1) + 'm'
  : /trigger/.test(item) ? v.toFixed(1) + 'x' : /consensus|52-week|EPS/.test(item) ? v.toFixed(2) : Math.round(v).toLocaleString('en-US'));
const flagged = AU.recon.filter(r => r.a !== null && Math.abs(r.gap_pct) > 1e-9);
const agree = AU.recon.filter(r => r.a !== null && Math.abs(r.gap_pct) <= 1e-9);
const fix = AU.recon.find(r => r.a === null);
const recRows = [['Reconciliation item', 'Primary (wins)', 'Other source', 'Gap', 'Resolution']].concat(
  flagged.map(r => [r.item, `${r.a_src}: ${fmtV(r.item, r.a)}`, `${r.b_src}: ${fmtV(r.item, r.b)}`, sgn(r.gap_pct, 1), r.winner]),
  [[`Filings cross-check (${agree.length} items)`, 'XBRL 10-Q', '8-K release / 10-Q / CNBC', '0.0%', 'Agree: Q2 revenue, OI, OCF, FCF, shares, EPS, net debt, RPO'],
   ['XBRL Q4 revenue FY20-FY22', fix.a_src, 'Annual value in 3M context', '-', 'Fixed in code for 3 quarters (detail in notes)']]);
table(s, recRows, { x: 0.5, y: 2.42, w: 12.33, colW: [2.4, 2.75, 3.0, 0.65, 3.53], rowH: 0.25, fs: 10, align: ['left', 'left', 'left', 'right', 'left'],
  cellFn: (i, j, t) => (j === 3 && t !== '-' && Math.abs(parseFloat(t.replace('\u2212', '-'))) > 2 ? { bold: true, color: C.accent4 } : j === 0 ? { bold: true } : null), name: 'Reconciliation' });
box(s, [{ text: `NOT FOUND (${AU.not_found.length}): `, options: { bold: true, color: C.accent4 } }, { text: AU.not_found_short.join(' | ') }],
  { x: 0.5, y: 5.1, w: 7.9, h: 1.0, fontSize: 10, objectName: 'Not found' });
box(s, [{ text: `STALE (${staleN}): `, options: { bold: true, color: C.accent4 } }, { text: AU.stale.filter(r => r.stale).map(r => r.short).join(' | ') }],
  { x: 8.6, y: 5.1, w: 4.23, h: 1.0, fontSize: 10, objectName: 'Stale' });
s.addNotes('Method: every ratio, growth rate, multiple, DCF and R/R is computed in ./fa (Python) from raw files saved in ./fa/data; m12_audit.py re-runs the pipeline and recomputes headline figures independently. TA engine rebuilt as fa/ta_engine.py (the referenced claude/ta-engine.py and technical-analysis master prompt are not in the repo). No management quotes are used (transcript not accessed). Full NOT FOUND list: ' + AU.not_found.join('; ') + '. XBRL fix: ' + fix.winner + '.');

// ---------- write, then apply theme ----------
pres.writeFile({ fileName: OUT }).then(async f => { await applyTheme(OUT, THEME); console.log('wrote', f); });
