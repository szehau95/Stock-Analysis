// build_deck.js: builds deck/Semis_bottom_study_<DDMonYYYY>.pptx (as-of date from the data) from deck/deck_data.json.
// Every figure on the slides comes from deck_data.json (written by scripts/11_deck_data.py); this file only lays them out.
// Run: NODE_PATH=<folder with pptxgenjs, react, react-dom, react-icons, sharp> node deck/build_deck.js
const fs = require("fs");
const path = require("path");
const pptxgen = require("pptxgenjs");
const React = require("react");
const ReactDOMServer = require("react-dom/server");
const sharp = require("sharp");
const fa = require("react-icons/fa");

const SKILL = process.env.PPTX_SKILL_DIR || "/root/.claude/skills/synced/111e75c2-ad5c-4ba6-90b0-f625074bdfd1_143c9d05-75e7-46d8-bc37-d9020c37c464/pptx";
const { applyTheme } = require(path.join(SKILL, "scripts", "apply_theme.js"));
const d = JSON.parse(fs.readFileSync(path.join(__dirname, "deck_data.json"), "utf8"));
const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const [dd_, mm_, yy_] = d.asof.split("/");
const OUT = path.join(__dirname, `Semis_bottom_study_${dd_}${MON[parseInt(mm_, 10) - 1]}${yy_}.pptx`);

// ------------------------------------------------------------------ theme and neutral inks
const THEME = {
  name: "Semis Study Light",
  headFontFace: "Calibri",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "191919", lt1: "FFFFFF", dk2: "1B2A41", lt2: "F2F4F7",
    accent1: "257DE0", accent2: "F47230", accent3: "00B894",
    accent4: "0AAC23", accent5: "DC3C3D", accent6: "FBB315",
    hlink: "257DE0", folHlink: "5B6675",
  },
};
const TH = THEME.colors;
const INK2 = "3D4652", MUTED = "5B6675", RULE = "D9DDE3", GRID = "E7E7E7";
const NOWTINT = "EAF2FC", GROUPTINT = "E8EDF4", YESTINT = "E3F5E6", SHADE = "E9EDF2";

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE";                      // 13.333 x 7.5 in
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.title = "Semis: is this the bottom? SOXX and SMH bottom study";
pres.subject = `Audit of the 20/11/2026 deck and update to the ${d.asof} close`;
pres.author = "Semis study";
const C = pres.SchemeColor;
const K = d.k, F = d.facts, B = d.base, BK = d.breakout, R20 = d.rally20, NOWD = d.asof_short;

// ------------------------------------------------------------------ layouts
const FOOT = `SOXX and SMH bottom study · closes to ${d.asof} · not investment advice`;
pres.defineSlideMaster({
  title: "COVER",
  background: { color: "FFFFFF" },
  objects: [
    { placeholder: { options: { name: "kicker", type: "body", x: 0.5, y: 0.6, w: 12.33, h: 0.36, fontSize: 14, bold: true, color: MUTED, margin: 0, valign: "top" }, text: "" } },
    { placeholder: { options: { name: "title", type: "title", x: 0.5, y: 1.2, w: 12.33, h: 1.55, fontSize: 44, bold: true, color: C.text2, margin: 0, valign: "top", align: "left" }, text: "" } },
    { placeholder: { options: { name: "lede", type: "body", x: 0.5, y: 2.85, w: 11.6, h: 1.0, fontSize: 20, color: INK2, margin: 0, valign: "top" }, text: "" } },
    { text: { text: "Sources: Yahoo Finance (PHLX Semiconductor index, SOXX, SMH, VIX, VIX3M, NVDA, QQQ, 29 chip stocks), FRED (Baa − 10-year Treasury), IBKR (SOXX price cross-check). For discussion only; not investment advice.", options: { x: 0.5, y: 6.7, w: 12.33, h: 0.5, fontSize: 10, color: MUTED, margin: 0, valign: "top" } } },
  ],
});
pres.defineSlideMaster({
  title: "CONTENT",
  background: { color: "FFFFFF" },
  objects: [
    { placeholder: { options: { name: "kicker", type: "body", x: 0.5, y: 0.3, w: 12.33, h: 0.3, fontSize: 12, bold: true, color: MUTED, margin: 0, valign: "top" }, text: "" } },
    { placeholder: { options: { name: "title", type: "title", x: 0.5, y: 0.6, w: 12.33, h: 0.58, fontSize: 28, bold: true, color: C.text2, margin: 0, valign: "top", align: "left" }, text: "" } },
    { placeholder: { options: { name: "lede", type: "body", x: 0.5, y: 1.2, w: 12.33, h: 0.5, fontSize: 14, color: INK2, margin: 0, valign: "top" }, text: "" } },
    { placeholder: { options: { name: "note", type: "body", x: 0.5, y: 6.68, w: 12.33, h: 0.4, fontSize: 10, color: MUTED, margin: 0, valign: "top" }, text: "" } },
    { text: { text: FOOT, options: { x: 0.5, y: 7.12, w: 9.5, h: 0.24, fontSize: 10, color: MUTED, margin: 0, valign: "top" } } },
  ],
  slideNumber: { x: 12.33, y: 7.12, w: 0.5, h: 0.24, fontSize: 10, color: MUTED, align: "right" },
});

// ------------------------------------------------------------------ helpers
const SECTIONS = ["Summary", "Audit", "History", "Now", "Odds", "Plan", "Method"];
const declared = new Set();
function newSlide(section, kicker, title, lede, note) {
  if (!declared.has(section)) { pres.addSection({ title: section }); declared.add(section); }
  const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: section });
  s.addText(kicker.toUpperCase(), { placeholder: "kicker" });
  s.addText(title, { placeholder: "title" });
  if (lede) s.addText(lede, { placeholder: "lede" });
  if (note) s.addText(note, { placeholder: "note" });
  return s;
}
const iconCache = {};
async function icon(name, bg, fg) {
  const key = `${name}-${bg}-${fg}`;
  if (iconCache[key]) return iconCache[key];
  const glyph = ReactDOMServer.renderToStaticMarkup(React.createElement(fa[name], { color: "#" + fg, size: 136 }));
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256"><circle cx="128" cy="128" r="128" fill="#${bg}"/>${glyph.replace("<svg", '<svg x="60" y="60"')}</svg>`;
  const buf = await sharp(Buffer.from(svg)).png().toBuffer();
  iconCache[key] = "image/png;base64," + buf.toString("base64");
  return iconCache[key];
}
const ICON = {
  good: () => icon("FaCheck", TH.accent4, "FFFFFF"),
  warn: () => icon("FaExclamation", TH.accent6, "191919"),
  crit: () => icon("FaTimes", TH.accent5, "FFFFFF"),
  info: () => icon("FaChartBar", TH.accent1, "FFFFFF"),
  flag: () => icon("FaFlag", TH.dk2, "FFFFFF"),
  dot: () => icon("FaCircle", "8A94A3", "8A94A3"),
};
function rule3() { return [{ type: "none" }, { type: "none" }, { pt: 0.75, color: RULE }, { type: "none" }]; }
function table(s, o) {
  const fsz = o.fontSize || 11;
  const head = o.header.map((t, j) => ({ text: t, options: { bold: true, color: C.background1, fill: { color: C.text2 }, align: (o.align && o.align[j]) || "left", valign: "bottom", fontSize: o.headerFontSize || fsz, border: rule3() } }));
  const rows = o.rows.map((r, i) => {
    if (r[0] === "H") return [{ text: r[1], options: { colspan: o.header.length, bold: true, color: C.text2, fill: { color: GROUPTINT }, fontSize: fsz, valign: "middle", border: rule3() } }];
    return r.map((t, j) => {
      const opt = { align: (o.align && o.align[j]) || "left", valign: "middle", fontSize: fsz, color: C.text1, border: rule3(), bold: o.bold ? !!o.bold(i, r, j) : false };
      const f = o.fill ? o.fill(i, r, j) : null; if (f) opt.fill = { color: f };
      return { text: String(t), options: opt };
    });
  });
  const rowH = [o.headerH || 0.36, ...o.rows.map((r, i) => (Array.isArray(o.rowH) ? o.rowH[i] : (o.rowH || 0.26)))];
  s.addTable([head, ...rows], { x: o.x, y: o.y, w: o.w, colW: o.colW, rowH, margin: [0.02, 0.06, 0.02, 0.06], autoPage: false, objectName: o.name });
}
function runs(items, o = {}) {           // bullets: string or [[text, bold], ...]
  const out = [];
  items.forEach((it, i) => {
    const segs = typeof it === "string" ? [[it, false]] : it;
    segs.forEach((sg, k) => {
      const r = { bold: !!sg[1] };
      if (k === 0) { r.bullet = o.bullet === false ? false : { indent: 13 }; r.paraSpaceAfter = o.space ?? 6; }
      if (k === segs.length - 1 && i < items.length - 1) r.breakLine = true;
      out.push({ text: sg[0], options: r });
    });
  });
  return out;
}
function card(s, x, y, w, h, name) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, fill: { color: C.background2 }, line: { type: "none" }, rectRadius: 0.06, objectName: name });
}
async function cardHead(s, x, y, w, ic, text) {
  s.addImage({ data: await ic(), x, y: y + 0.02, w: 0.3, h: 0.3, altText: text });
  s.addText(text, { x: x + 0.4, y, w: w - 0.4, h: 0.34, fontSize: 16, bold: true, color: C.text2, margin: 0, valign: "middle", isTextBox: true });
}
const AX = { catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt", dataLabelFontFace: "+mn-lt", legendFontFace: "+mn-lt", titleFontFace: "+mn-lt",
  catAxisTitleFontFace: "+mn-lt", valAxisTitleFontFace: "+mn-lt",
  catAxisLabelColor: "3D4652", valAxisLabelColor: MUTED, catAxisLabelFontSize: 11, valAxisLabelFontSize: 10, legendFontSize: 11, legendColor: "191919",
  valGridLine: { color: GRID, size: 0.75 }, catGridLine: { style: "none" }, catAxisLineColor: "C2C2C2", valAxisLineShow: false };
function ax(extra) { return Object.assign({}, JSON.parse(JSON.stringify(AX)), extra); }
const unsign = (t) => String(t).replace(/^[−+-]/, "");
const ord = (n) => n + ((n % 100 >= 11 && n % 100 <= 13) ? "th" : ({ 1: "st", 2: "nd", 3: "rd" }[n % 10] || "th"));
const N_LOWS = parseInt(d.readings[0][4].split(" of ")[1], 10);      // past house-list lows of 20%+ falls
const N_BIG = d.rsi_chart.labels.length;                              // bears of 30%+
const i04 = d.rsi_chart.labels.indexOf("2004");

const YR = d.asof.split("/")[2];
const NHD = K.new_high_date;                                          // SOXX higher-high date (dd/mm)
const BUST_FAILS = (BK.n - BK.held) - (BK.n_xb - BK.held_xb);         // breakout failures inside 2000-02
const trig = (v) => Number(v).toFixed(2);

// "Now" tag on the scatter: one custom data label on the series' only non-empty point (labels draw above all markers)
function nowLabel(ser) {
  const yv = ser.match(/<c:yVal>[\s\S]*?<\/c:yVal>/)[0];
  const pts = [...yv.matchAll(/<c:pt idx="(\d+)"><c:v>([^<]+)<\/c:v><\/c:pt>/g)];
  if (pts.length !== 1) throw new Error(`Now series: expected 1 point, found ${pts.length}`);
  const run = `<a:solidFill><a:srgbClr val="${TH.dk2}"/></a:solidFill><a:latin typeface="+mn-lt"/>`;
  const flags = (v) => `<c:showLegendKey val="0"/><c:showVal val="${v}"/><c:showCatName val="0"/><c:showSerName val="0"/><c:showPercent val="0"/><c:showBubbleSize val="0"/>`;
  return `<c:dLbls><c:dLbl><c:idx val="${pts[0][1]}"/><c:layout/><c:tx><c:rich><a:bodyPr/><a:lstStyle/><a:p><a:pPr><a:defRPr sz="1100" b="1">${run}</a:defRPr></a:pPr>` +
    `<a:r><a:rPr lang="en-US" sz="1100" b="1">${run}</a:rPr><a:t>Now</a:t></a:r></a:p></c:rich></c:tx>` +
    `<c:spPr><a:solidFill><a:srgbClr val="FFFFFF"/></a:solidFill><a:ln w="9525"><a:solidFill><a:srgbClr val="${TH.dk2}"/></a:solidFill></a:ln></c:spPr>` +
    `<c:dLblPos val="l"/>${flags(1)}</c:dLbl>${flags(0)}</c:dLbls>`;
}

// ------------------------------------------------------------------ post-processing of the written file
// (1) pptxgenjs 4.0.1 repeats <a:pPr> inside multi-run paragraphs (schema-invalid): keep only the first per paragraph.
// (2) the "Now" point on the odds scatter: a larger dark-outlined diamond so it reads apart from the past cases.
async function postProcess(file) {
  const JSZip = require("jszip");
  const zip = await JSZip.loadAsync(fs.readFileSync(file));
  const PPR = /<a:pPr\b[^>]*?(?:\/>|>[\s\S]*?<\/a:pPr>)/g;
  let fixed = 0, marked = 0;
  for (const name of Object.keys(zip.files)) {
    if (/^ppt\/slides\/slide\d+\.xml$/.test(name)) {
      const xml = await zip.file(name).async("string");
      const out = xml.replace(/<a:p>([\s\S]*?)<\/a:p>/g, (m, inner) => {
        let seen = false;
        const body = inner.replace(PPR, (p, off) => {
          if (!seen && inner.slice(0, off).trim() === "") { seen = true; return p; }
          fixed++; return "";
        });
        return `<a:p>${body}</a:p>`;
      });
      if (out !== xml) zip.file(name, out, { createFolders: false });
    }
    if (/^ppt\/charts\/chart\d+\.xml$/.test(name)) {
      const xml = await zip.file(name).async("string");
      if (!xml.includes("<c:scatterChart>") || !xml.includes("Now: ")) continue;
      const out = xml.replace(/<c:ser>[\s\S]*?<\/c:ser>/g, (ser) => {
        if (!ser.includes("Now: ")) return ser;
        marked++;
        return ser.replace(/<c:marker>[\s\S]*?<\/c:marker>/, (mk) => mk
          .replace(/<c:symbol val="[a-z]+"\/>/, '<c:symbol val="diamond"/>')
          .replace(/<c:size val="\d+"\/>/, '<c:size val="14"/>')
          .replace(/(<a:ln\b[^>]*?)w="\d+"/, '$1w="19050"')
          .replace(/(<a:ln\b[\s\S]*?<a:srgbClr val=")[0-9A-Fa-f]{6}(")/, `$1${TH.dk2}$2`))
          .replace(/<c:dLbls>[\s\S]*?<\/c:dLbls>/, "")
          .replace(/<c:xVal>/, nowLabel(ser) + "<c:xVal>");
      });
      zip.file(name, out, { createFolders: false });
    }
  }
  for (const name of Object.keys(zip.files)) {
    if (!/^ppt\/charts\/chart\d+\.xml$/.test(name)) continue;
    const xml = await zip.file(name).async("string");
    const out = xml.replace(/<c:pt idx="\d+"><c:v><\/c:v><\/c:pt>/g, "");
    if (out !== xml) zip.file(name, out, { createFolders: false });
  }
  if (marked !== 1) throw new Error(`scatter Now marker: expected 1 series, styled ${marked}`);
  fs.writeFileSync(file, await zip.generateAsync({ type: "nodebuffer", compression: "DEFLATE" }));
  console.log(`post-process: removed ${fixed} repeated a:pPr, styled ${marked} Now marker`);
}

(async () => {
  // ================================================================ 1. cover
  pres.addSection({ title: "Summary" }); declared.add("Summary");
  {
    const s = pres.addSlide({ masterName: "COVER", sectionTitle: "Summary" });
    s.addText(`SEMIS STUDY · DATA TO THE ${d.asof} CLOSE`, { placeholder: "kicker" });
    s.addText("Semis: is this the bottom?", { placeholder: "title" });
    s.addText("SOXX and SMH against every drawdown since 1995, the signals that marked past lows, and an audit of the 20/11/2026 deck", { placeholder: "lede" });
    const stats = [
      [K.depth, `SOXX, 22/06 high to the 20/11 closing low (${K.low})`],
      [K.from_low, `Off the low at the ${NOWD} close (${K.close}); a higher high on ${NHD}`],
      [`${BK.held} of ${BK.n}`, `Past lows that held after a higher high like ${NHD}’s; ${BK.held_u200} of ${BK.n_u200} when still below the 200-day`],
      [`${d.audit_counts.Right} of ${d.audit_total}`, `Audit checks confirmed; ${d.audit_counts.Wrong} claim wrong, ${d.audit_counts.Method} method issues`],
    ];
    const w = 2.86, gap = 0.3;
    stats.forEach(([big, lab], i) => {
      const x = 0.5 + i * (w + gap);
      card(s, x, 4.35, w, 1.75, `stat-${i + 1}`);
      s.addText(big, { x: x + 0.2, y: 4.5, w: w - 0.4, h: 0.75, fontSize: 36, bold: true, color: C.text2, margin: 0, valign: "middle", isTextBox: true });
      s.addText(lab, { x: x + 0.2, y: 5.25, w: w - 0.4, h: 0.75, fontSize: 12, color: INK2, margin: 0, valign: "top", isTextBox: true });
    });
  }

  // ================================================================ 2. verdict
  {
    const s = newSlide("Summary", `Verdict · ${d.asof} close`, "Bottoming: the higher high is in, the trend turn is not",
      `A higher low on 15/12 (${K.higher_low}), then a higher high on ${NHD} (${K.new_high} > ${K.rally_high}). Past lows then held ${BK.held} times in ${BK.n} (${BK.pct}%), vs ${B.held} in ${B.n} (${B.pct}%) before it.`,
      `Odds: ${B.n} past cases inside semis bears since 1995 with a 15%+ bounce within 25 sessions of the low, a 10%+ pullback and a 5% rebound; ${BK.n} then closed above the first rally high before breaking the low. Held = no lower close within 12 months of the rebound (before) or of the breakout (after).`);
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 0.5, y: 1.72, w: 4.75, h: 0.5, fill: { color: TH.accent6 }, line: { type: "none" }, rectRadius: 0.08, objectName: "status" });
    s.addImage({ data: await icon("FaExclamation", "191919", "FBB315"), x: 0.62, y: 1.82, w: 0.3, h: 0.3, altText: "Caution" });
    s.addText("STATUS: BOTTOMING, FIRST CONFIRMATION MET", { x: 1.02, y: 1.72, w: 4.15, h: 0.5, fontSize: 14, bold: true, color: "191919", margin: 0, valign: "middle", isTextBox: true });
    s.addText([{ text: "Confirmation: ", options: { bold: true } }, { text: `${K.rally_high} cleared on ${NHD} (done) → a close above the 200-day, ${K.sma200} → a month-end close ≥ ${K.dec_line} on 31/12` }],
      { x: 5.5, y: 1.72, w: 7.33, h: 0.5, fontSize: 14, color: C.text1, margin: 0, valign: "middle", isTextBox: true });
    const cw = 3.93, cg = 0.27, cy = 2.42, ch = 3.05;
    const cols = [
      [ICON.good, "Fired: washout and reversal", [
        [["Washout 20/11: ", true], [`VIX ${K.vix_peak}, SOXX volume ${F.volx_2011}×, ${K.br50_low} of chip stocks above their 50-day`]],
        [["Thrust: ", true], [`SOX ${F.sox_2311} on 23/11, its ${ord(F.sox_2311_rank)}-best day since 1994`]],
        [["Higher low, higher high: ", true], [`${K.higher_low} on 15/12, ${K.new_high} on ${NHD} (SOX ${F.sox_hh})`]],
        [["Marker: ", true], [`re-fired ${NHD}; credit calm (Baa spread ${K.baa_now} on ${F.baa_date})`]]]],
      [ICON.warn, "Missing: extreme and trend", [
        [["Momentum: ", true], [`weekly RSI bottomed at ${K.wrsi_low}; ${K.wrsi_below_n} of ${N_BIG} big-bear lows went lower`]],
        [["Stretch: ", true], [`only ${unsign(K.gap200_low)} below the 200-day at the low (big bears: median ${unsign(K.gap200_med30)})`]],
        [["Trend: ", true], [`${unsign(K.gap200)} under the 200-day (${K.sma200}); 50-day (${K.sma50}) not yet reclaimed`]],
        [["Bear switch: ", true], [`needs a 31/12 close ≥ ${K.dec_line} (${K.to_dec_line})`]]]],
      [ICON.info, "History: better than even", [
        [["After a higher high: ", true], [`low held ${BK.held} of ${BK.n} (${BK.pct}%); ${BK.held_xb} of ${BK.n_xb} outside 2000–02`]],
        [["Below the 200-day, as now: ", true], [`${BK.held_u200} of ${BK.n_u200} held; above it, ${BK.held_a200} of ${BK.n_a200}`]],
        [["20% off a low, below the 200-day: ", true], [`held ${R20.held} of ${R20.n} (${R20.pct}%)`]],
        [["Failures: ", true], [`${BK.n_fail} after a higher high, a median ${unsign(BK.fail_med)} under the low (${BUST_FAILS} in 2000–02)`]]]],
    ];
    for (let i = 0; i < 3; i++) {
      const x = 0.5 + i * (cw + cg);
      card(s, x, cy, cw, ch, `verdict-card-${i + 1}`);
      await cardHead(s, x + 0.2, cy + 0.16, cw - 0.4, cols[i][0], cols[i][1]);
      s.addText(runs(cols[i][2]), { x: x + 0.2, y: cy + 0.62, w: cw - 0.4, h: ch - 0.74, fontSize: 14, color: C.text1, margin: 0, valign: "top", isTextBox: true });
    }
    card(s, 0.5, 5.62, 12.33, 0.98, "positioning");
    s.addText([
      { text: "What we do: ", options: { bold: true, color: C.text2 } },
      { text: `the 3x switch stays in cash until a month-end close ≥ ${K.dec_line}. Semis in thirds: the first is on (the ${NHD} close of ${K.new_high} cleared ${K.rally_high}); the second on a close above the 200-day (${trig(d.checklist_trig.sma200)} on ${d.next_session}); the last on a month-end close ≥ ${K.dec_line}. A close below ${K.higher_low} is the warning; below ${K.low} the call is void.` },
    ], { x: 0.7, y: 5.68, w: 11.93, h: 0.86, fontSize: 14, color: C.text1, margin: 0, valign: "middle", isTextBox: true });
  }

  // ================================================================ 3. audit scorecard
  {
    const A = d.audit_counts;
    const s = newSlide("Audit", "Audit of the 20/11 deck", `Audit: ${A.Right} of ${d.audit_total} checks confirmed, one claim wrong`,
      `All figures in the 18-page deck recomputed (Yahoo Finance, FRED, IBKR). SOXX closes match IBKR to the cent on ${F.ibkr_match} sessions (${F.ibkr_window}).`,
      "Not checked: news attributions (Huang resignation, SEC probe, Broadcom results day), which lie outside price data. Rounding rule: half away from zero. Full list: data/audit.csv.");
    const tiles = [["Right", A.Right, ICON.good], ["Rounding", A.Rounding, ICON.dot], ["Updated data", A.Updated, ICON.dot], ["Method", A.Method, ICON.warn], ["Wrong", A.Wrong, ICON.crit], ["Not reproduced", A["Not reproduced"], ICON.dot]];
    const tw = 1.9, tg = 0.186;
    for (let i = 0; i < tiles.length; i++) {
      const x = 0.5 + i * (tw + tg);
      card(s, x, 1.68, tw, 0.78, `tile-${i + 1}`);
      s.addImage({ data: await tiles[i][2](), x: x + 0.15, y: 1.8, w: 0.26, h: 0.26, altText: tiles[i][0] });
      s.addText(String(tiles[i][1]), { x: x + 0.5, y: 1.74, w: tw - 0.6, h: 0.38, fontSize: 22, bold: true, color: C.text2, margin: 0, valign: "middle", isTextBox: true });
      s.addText(tiles[i][0], { x: x + 0.15, y: 2.12, w: tw - 0.25, h: 0.28, fontSize: 12, color: INK2, margin: 0, valign: "top", isTextBox: true });
    }
    const rows = d.audit_rows;
    const rh = rows.map(r => (r[2].length > 62 || r[3].length > 84 ? 0.44 : 0.3));
    table(s, { x: 0.5, y: 2.62, w: 12.33, colW: [1.25, 0.72, 4.5, 5.86], header: ["Verdict", "Deck p.", "The deck says", "Recomputed"], rows, fontSize: 11, rowH: rh, headerH: 0.3,
      bold: (i, r, j) => j === 0, fill: (i, r) => (r[0] === "Wrong" ? "FBE4E4" : (r[0] === "Method" ? "FEF4DC" : null)), name: "audit-corrections" });
  }

  // ================================================================ 4. weekly RSI correction chart
  {
    const R = d.rsi_chart, F9 = d.rsi_9798;
    const s = newSlide("Audit", "Audit · the key correction", `Weekly RSI at the final lows: median ${R.median_at_low}, as high as ${R.max_at_low}`,
      `The ${N_BIG} semis bears of 30%+ since 1995: the lowest weekly RSI anywhere in the bear, and the lowest within two weeks of the final low. The deck quoted the first as if it were the second.`,
      "Weekly RSI: Wilder, 14 weeks, Friday closes; PHLX Semiconductor index before 13/07/2001, SOXX with dividends after. Index values cross-checked on TradingView (1995–96 30.52, 1997–98 31.47 and 36.31).");
    const labels = R.labels;
    s.addChart([
      { type: pres.charts.BAR, data: [{ name: "Lowest weekly RSI in the bear", labels, values: R.bear_min }, { name: "Lowest within 2 weeks of the final low", labels, values: R.at_low }],
        options: { barDir: "col", barGapWidthPct: 60, chartColors: [TH.accent1, TH.accent2], showValue: true, dataLabelPosition: "outEnd", dataLabelFontSize: 10, dataLabelColor: "191919", dataLabelFormatCode: "0.0" } },
      { type: pres.charts.LINE, data: [{ name: `20/11/2026 low: SOXX ${K.wrsi_low} (SMH ${K.smh_wrsi_low})`, labels, values: labels.map(() => R.now) }],
        options: { chartColors: [MUTED], lineSize: 1.5, lineDash: "dash", lineDataSymbol: "none", showValue: false } },
    ], ax({ x: 0.5, y: 1.85, w: 8.1, h: 4.7, valAxisMinVal: 0, valAxisMaxVal: 45, valAxisMajorUnit: 5, showLegend: true, legendPos: "t" }));
    card(s, 8.85, 1.85, 3.98, 4.7, "rsi-facts");
    await cardHead(s, 9.05, 2.0, 3.6, ICON.info, "What the record shows");
    s.addText(runs([
      [[`${R.below_now} of ${N_BIG} `, true], [`final lows came below the 20/11 reading of ${K.wrsi_low}; median ${R.median_at_low}`]],
      [["1997–98: ", true], [`${F9.bear_min} on ${F9.bear_min_date}, then ${F9.at_low} at the ${F9.low} final low`]],
      [["2004: ", true], [`${R.bear_min[i04].toFixed(1)} in the bear, ${R.at_low[i04].toFixed(1)} at the low`]],
      [["SMH ", true], [`reached ${K.smh_wrsi_low} on 20/11; SOXX stopped at ${K.wrsi_low}`]],
      [["Read: ", true], ["a sub-35 weekly RSI is typical at lows, not required"]],
    ]), { x: 9.05, y: 2.5, w: 3.6, h: 3.9, fontSize: 14, color: C.text1, margin: 0, valign: "top", isTextBox: true });
  }

  // ================================================================ 5. catalogue
  {
    const cs = d.cat_stats;
    const s = newSlide("History", "History · every semis sell-off since 1995", `${cs.n} sell-offs: median ${cs.median_fall} over ${cs.median_sessions} sessions; this one ${K.depth}`,
      null,
      `House list: falls of 20%+ on daily closes, plus March 2026. Semis = PHLX Semiconductor index to 12/07/2001, SOXX with dividends after; 2026 rows on SOXX closes (${F.depth_adj} with dividends). VIX peak: peak to 10 sessions after the low. Weekly RSI: lowest in the bear and lowest within 2 weeks of the low. SMH from 06/2000 (n/a before). Shaded: falls of 30%+.`);
    const rows = d.catalogue.map(r => r.slice(0, 10));
    table(s, { x: 0.5, y: 1.3, w: 12.33, colW: [2.6, 2.2, 0.78, 0.78, 0.82, 0.8, 0.88, 0.95, 0.85, 1.67],
      header: ["Sell-off", "Peak → low", "Fall", "SMH", "Sessions", "VIX peak", "W-RSI min", "W-RSI at low", "vs 200-day", "Back at the peak"],
      align: ["left", "left", "right", "right", "right", "right", "right", "right", "right", "left"], rows, fontSize: 10.5, rowH: 0.25, headerH: 0.4,
      fill: (i) => (d.catalogue[i][10] === "now" ? NOWTINT : (d.catalogue[i][10] === true ? SHADE : null)),
      bold: (i) => d.catalogue[i][10] === "now", name: "catalogue" });
  }

  // ================================================================ 6. declines and depth
  {
    const D = d.declines;
    const s = newSlide("History", "History · depth of every 10%+ decline", `${D.share_under20}% of 10%+ declines stopped short of −20%`,
      `Every completed 10% swing on daily closes: semis 1995–2026 (${D.n_semis}) and SMH 2000–2026 (${D.n_smh}). Right: how much further each bear of 30%+ fell beyond this bear’s ${K.depth}.`,
      `Median length: ${D.labels.slice(0, 5).map(l => `${D.median_ses[l]} sessions (${l})`).join(", ")}. A 10% rebound ends a swing, so long bears count as several legs. Further fall: from a ${K.depth} fall; SOXX equal applies it to ${K.low}. Five cases: a guide, not odds.`);
    s.addChart(pres.charts.BAR, [
      { name: `Semis, 1995–2026 (${D.n_semis})`, labels: D.labels, values: D.semis },
      { name: `SMH, 2000–2026 (${D.n_smh})`, labels: D.labels, values: D.smh },
    ], ax({ x: 0.5, y: 1.95, w: 6.2, h: 4.6, barDir: "col", barGapWidthPct: 55, chartColors: [TH.accent1, TH.accent2], showValue: true, dataLabelPosition: "outEnd",
      dataLabelFontSize: 11, dataLabelColor: "191919", valAxisMinVal: 0, valAxisMaxVal: 70, valAxisMajorUnit: 10, showLegend: true, legendPos: "t",
      showCatAxisTitle: true, catAxisTitle: "Decline from the swing high", catAxisTitleFontSize: 11, catAxisTitleColor: MUTED }));
    table(s, { x: 7.0, y: 1.95, w: 5.83, colW: [2.55, 0.95, 1.33, 1.0], header: ["Bear (30%+)", "Final fall", `Further from ${K.depth}`, "SOXX equal"],
      align: ["left", "right", "right", "right"], rows: d.depth_odds, fontSize: 11, rowH: 0.36, headerH: 0.5,
      fill: (i, r) => (r[2] !== "Stopped short" ? SHADE : null), name: "depth-odds" });
  }

  // ================================================================ 7. indicator ranking
  {
    const RK = d.ranking;
    const short = { "Breadth: ≤10% of chip stocks above 200-day": "Breadth ≤10% above 200-day", "Breadth thrust (≤15% → 75%+ above 50-day)": "Breadth thrust (15% → 75%)",
      "Capitulation volume (ETF 2×, down day)": "Capitulation volume, ETF", "Capitulation volume (chip stocks 2×)": "Capitulation volume, chip stocks",
      "Breadth: 50%+ at 52-week lows": "Breadth: 50%+ at 52-week lows", "Follow-through day (+2.5%)": "Follow-through day", "VIX fading from a 30+ peak": "VIX fading from a 30+ peak" };
    const labels = RK.labels.map(l => short[l] || l);
    const T = Object.fromEntries(d.scoreboard.map(r => [r[0].replace(" *", ""), r]));
    const s = newSlide("History", "History · what marked past bottoms", "Breadth and weekly RSI flagged lows best; none works alone",
      `${RK.n} completed semis bears since 1995 with a break of the 200-day: in how many did each signal first fire within 10% of the final low?`,
      "First fire after the 200-day break; near = first-fire close no more than 10% above the final closing low. Breadth: 29-stock chip basket (survivorship-biased). Details on the next page.");
    s.addChart(pres.charts.BAR, [
      { name: "First fire within 10% of the low", labels, values: RK.near },
      { name: "First fire further from the low", labels, values: RK.away },
    ], ax({ x: 0.5, y: 1.85, w: 7.9, h: 4.75, barDir: "bar", barGrouping: "stacked", barGapWidthPct: 45, chartColors: [TH.accent1, TH.accent2],
      catAxisOrientation: "maxMin", valAxisMinVal: 0, valAxisMaxVal: 20, valAxisMajorUnit: 5, catAxisLabelFontSize: 11,
      showValue: true, dataLabelPosition: "ctr", dataLabelFontSize: 10, dataLabelColor: "191919", dataLabelFormatCode: "0;;;", showLegend: true, legendPos: "t" }));
    const w35 = T["Weekly RSI < 35"], w30 = T["Weekly RSI < 30"], mk = T["Checklist bottom marker"], r50 = T["Reclaim the 50-day"], bt = T["Breadth thrust (≤15% → 75%+ above 50-day)"], br = T["Breadth: ≤10% of chip stocks above 200-day"];
    card(s, 8.65, 1.85, 4.18, 4.75, "ranking-notes");
    await cardHead(s, 8.85, 2.0, 3.8, ICON.info, "How to use them");
    s.addText(runs([
      [["Breadth ≤10%: ", true], [`near the low in ${br[2]} of ${RK.n}; fired in ${br[1]}`]],
      [["Weekly RSI < 35: ", true], [`${w35[2]} of ${RK.n}; a median ${w35[3].replace("−", "")} sessions early, ${w35[4]} above the low`]],
      [["Weekly RSI < 30: ", true], [`rare (${w30[1]} bears) but ${w30[2]} of ${w30[1]} came near the low`]],
      [["Marker: ", true], [`${mk[2]} of ${RK.n} near the low; median further fall ${mk[5].replace("−", "")}`]],
      [["Trend signals confirm, not time: ", true], [`first 50-day reclaims came a median ${r50[3].replace("−", "")} sessions before the low; breadth thrusts ${bt[3]} after`]],
    ]), { x: 8.85, y: 2.5, w: 3.8, h: 4.0, fontSize: 14, color: C.text1, margin: 0, valign: "top", isTextBox: true });
  }

  // ================================================================ 8. scoreboard table
  {
    const s = newSlide("History", "History · signal scoreboard", `Scoreboard: each signal’s first fire after the 200-day break`,
      null,
      "* Added in this study. Sessions: from the final low to the first fire (negative = before). Above the low: first-fire close vs the final low. Further fall: lowest close after the first fire vs its close. 12-month return from the first fire. SMH on its own prices from 06/2000. Shaded: near the low in 5+ bears.");
    table(s, { x: 0.5, y: 1.28, w: 12.33, colW: [3.75, 0.95, 1.0, 1.1, 1.05, 1.05, 1.05, 1.1, 1.28],
      header: [`Signal (semis, ${d.ranking.n} bears)`, "Fired", "Near the low", "Sessions vs low", "Above the low", "Further fall", "Worst fall", "12-month return", `SMH (${d.smh_stats.n_break}): fired / near`],
      align: ["left", "right", "right", "right", "right", "right", "right", "right", "right"], rows: d.scoreboard, fontSize: 11, rowH: 0.25, headerH: 0.42,
      fill: (i, r) => (parseInt(r[2], 10) >= 5 ? SHADE : null), name: "scoreboard" });
  }

  // ================================================================ 9. SMH
  {
    const SM = d.smh_stats, SW = d.smh_washout, SD = d.smh_signal_dates;
    const s = newSlide("History", "History · SMH", `SMH tells the same story, and its weekly RSI did reach ${K.smh_wrsi_low}`,
      null,
      "SMH rule bears: 20% swings on closes with dividends, legs joined while rallies stay below the 200-day. Weekly RSI: lowest within 2 weeks of the low. n/a: SMH data start 05/06/2000 (200-day from 03/2001). Shaded: falls of 30%+.");
    const rows = d.smh_bears.map(r => r.slice(0, 7));
    table(s, { x: 0.5, y: 1.28, w: 7.65, colW: [2.35, 0.8, 0.85, 1.0, 1.0, 0.8, 0.85], header: ["Peak → low", "Fall", "Sessions", "W-RSI at low", "vs 200-day", "VIX peak", "200-day break"],
      align: ["left", "right", "right", "right", "right", "right", "left"], rows, fontSize: 10.5, rowH: 0.24, headerH: 0.4,
      fill: (i, r) => (d.smh_bears[i][6] === "Open" ? NOWTINT : (d.smh_bears[i][7] ? SHADE : null)), bold: (i) => d.smh_bears[i][6] === "Open", name: "smh-bears" });
    card(s, 8.4, 1.28, 4.43, 5.25, "smh-now");
    await cardHead(s, 8.6, 1.42, 4.0, ICON.flag, `SMH at the 20/11 low: ${d.smh_washout_n} of 5`);
    const lab = { wrsi35: "Weekly RSI < 35", gap25: "25% below the 200-day", vix35: "VIX 35+", capvol: "Capitulation volume (2×)", rsidiv: "Bullish RSI divergence" };
    const items = Object.keys(lab).map(k => [[(SW[k][0] ? "Yes · " : "No · "), true], [`${lab[k]}: ${SW[k][1]}`]]);
    items.push([["Higher high: ", true], [`${F.smh_hh_date}, above the ${F.smh_rally_high_date} close of ${F.smh_rally_high} (${NHD}: ${F.smh_1712}, just short)`]]);
    items.push([["Marker: ", true], [`fired ${SD.marker} (SOXX: ${K.marker_dates})`]]);
    items.push([[`${SM.n_break} SMH bears `, true], [`with a 200-day break since 2001: median ${SM.med_fall}, ${SM.med_ses} sessions; ${SM.n30} fell 30%+`]]);
    items.push([["Now: ", true], [`${K.smh_close}, ${unsign(K.smh_from_low)} off the ${K.smh_low} low, ${unsign(K.smh_gap200)} below its 200-day`]]);
    s.addText(runs(items, { space: 5 }), { x: 8.6, y: 1.9, w: 4.03, h: 4.55, fontSize: 14, color: C.text1, margin: 0, valign: "top", isTextBox: true });
  }

  // ================================================================ 10. now snapshot
  {
    const s = newSlide("Now", `Where we are · ${d.asof} close`, `SOXX is ${K.from_low.replace("+", "")} off its low but ${K.gap200.replace("−", "")} under its 200-day`,
      "Price and trend for SOXX and SMH (left), and the gauges that marked past lows (right).",
      `Plain closes (split-adjusted). Weekly RSI: Wilder, 14 weeks, Friday closes. Bear-switch line: 9-month average of month-end closes. Chip-stock breadth: 29-stock basket. VIX/VIX3M above 1.00 = inverted term structure. Credit spread from FRED, last on ${F.baa_date}.`);
    table(s, { x: 0.5, y: 1.85, w: 6.9, colW: [2.9, 2.0, 2.0], header: ["", "SOXX", "SMH"], align: ["left", "right", "right"], rows: d.snapshot, fontSize: 12, rowH: 0.42, headerH: 0.38, name: "snapshot-etf" });
    table(s, { x: 7.65, y: 1.85, w: 5.18, colW: [2.2, 2.98], header: ["Market gauge", `${NOWD} (context)`], rows: d.snapshot2, fontSize: 12, rowH: 0.52, headerH: 0.38, name: "snapshot-market" });
  }

  // ================================================================ 11. path chart
  {
    const P = d.path;
    const serial = (lab) => { const [dd, mm] = lab.split("/").map(Number); return String((Date.UTC(+YR, mm - 1, dd) - Date.UTC(1899, 11, 30)) / 86400000); };
    const PL = P.labels.map(serial);
    const s = newSlide("Now", "Where we are · 2026 path", `A higher low on 15/12 and a higher high on ${NHD}`,
      null,
      `SOXX closes. 20/11 volume ${F.vol_2011_m}M shares, ${F.volx_2011}× its 50-day average. SOX days of −8% or worse since the 20/11 low: ${F.sox_down8_since_low}. 24/11: SOX ${F.sox_2411}, SOXX ${F.soxx_2411}. ${d.asof_short}: SOXX ${F.soxx_now}, SOX ${F.sox_now}.`);
    s.addChart(pres.charts.LINE, [
      { name: "SOXX close", labels: PL, values: P.close },
      { name: "50-day average", labels: PL, values: P.sma50 },
      { name: "200-day average", labels: PL, values: P.sma200 },
    ], ax({ x: 0.5, y: 1.3, w: 7.6, h: 5.25, chartColors: [TH.accent1, TH.accent2, TH.accent3], lineSize: 2, lineDataSymbol: "none",
      valAxisMinVal: 80, valAxisMaxVal: 230, valAxisMajorUnit: 30, catLabelFormatCode: "mmm", catAxisBaseTimeUnit: "days", catAxisMajorTimeUnit: "months", catAxisMajorUnit: 1,
      catAxisLabelFontSize: 10, catAxisMajorTickMark: "none", showLegend: true, legendPos: "t" }));
    const hot = new Set(["20/11/" + YR, "15/12/" + YR, `${NHD}/${YR}`]);
    table(s, { x: 8.35, y: 1.3, w: 4.48, colW: [1.12, 0.78, 2.58], header: ["Date", "SOXX", "What happened"], align: ["left", "right", "left"],
      rows: d.path_events, fontSize: 10.5, rowH: 0.44, headerH: 0.32, fill: (i, r) => (hot.has(r[0]) ? NOWTINT : null), name: "path-events" });
  }

  // ================================================================ 12. checklist
  {
    const s = newSlide("Now", "Where we are · bottoming checklist", `${d.checklist_n[0]} of ${d.checklist_n[1]} bottoming signs have fired; ${d.checklist_orig_n[0]} of the deck’s ${d.checklist_orig_n[1]}`,
      null,
      `Next trigger: the SOXX close (or VIX) that would fire a missing sign; levels on plain closes, signals on the dividend-adjusted series. Past: bears in which the first fire came within 10% of the final low / bears in which it fired (of ${d.ranking.n}); the bear switch is a trend rule. Marker armed to ${F.marker_armed_to}; breadth-thrust window to ${F.thrust_window_to}.`);
    table(s, { x: 0.5, y: 1.28, w: 12.33, colW: [3.3, 0.62, 2.8, 2.05, 2.26, 1.3], header: ["Sign", "Fired", "When (since 05/10)", `Now (${NOWD})`, "Next trigger", "Past"],
      align: ["left", "left", "left", "left", "left", "right"], rows: d.checklist, fontSize: 10.5, rowH: 0.24, headerH: 0.3,
      fill: (i, r, j) => (j === 1 ? (r[1] === "Yes" ? YESTINT : SHADE) : null), bold: (i, r, j) => j === 1, name: "checklist" });
  }

  // ================================================================ 13. readings vs past lows
  {
    const s = newSlide("Now", `Where we are · the 20/11 low against ${N_LOWS} past lows`, "The 20/11 low was a volume washout, not a momentum extreme",
      "Readings on the day of each past low (or the extreme within two weeks), against the 20/11 close.",
      `Past lows: the ${N_LOWS} house-list lows of 20%+ falls; 30%+ bears: the ${N_BIG} deepest. More extreme: past lows with a lower (RSI, gap, breadth, depth) or higher (VIX, volume, spread, 52-week lows) reading. Shaded: unusual readings (3 in 4 past lows more extreme, or 3 in 4 less). Depth ${F.depth_adj} with dividends, as for all history (${K.depth} on closes).`);
    table(s, { x: 0.5, y: 1.85, w: 12.33, colW: [2.75, 0.9, 2.2, 1.05, 1.15, 1.15, 3.13], header: ["Gauge", "20/11", `${N_LOWS} past lows: median (range)`, "30%+ bears", `More extreme: all ${N_LOWS}`, `30%+ bears (${N_BIG})`, "Read"],
      align: ["left", "right", "left", "right", "right", "right", "left"], rows: d.readings, fontSize: 11.5, rowH: 0.46, headerH: 0.5,
      fill: (i, r) => (parseInt(r[4], 10) >= N_LOWS * 0.75 || parseInt(r[4], 10) <= N_LOWS * 0.25 ? SHADE : null), name: "readings" });
  }

  // ================================================================ 14. base rates: before and after the breakout
  {
    const SC = d.scatter;
    const s = newSlide("Odds", "The odds · after a higher low and a higher high", `After a higher high, past lows held ${BK.held} times in ${BK.n}`,
      `${B.n} past cases inside semis bears: a 15%+ bounce within 25 sessions of the low, a 10%+ pullback, then a 5% rebound with the low intact. ${BK.n} then closed above the first rally high before breaking the low, as SOXX did on ${NHD}; of the other ${BK.n_nobo}, ${BK.n_broke_first} broke the low first.`,
      `Variants (bounce 12/15/18%, pullback 8/10/12%, rebound 3/5%, window 25/40 sessions; ${B.n_var}): ${B.var_lo}–${B.var_hi}% held before a breakout. Breakout: first close above the rally-high close before any close below the low. Now on the dividend-adjusted series, like the history (${F.retest_plain} on closes). Bust: 10/03/2000–09/10/2002.`);
    const pts = [...SC.held.map(p => [p[0], p[1], "h"]), ...SC.broke.map(p => [p[0], p[1], "b"]), ...SC.now.map(p => [p[0], p[1], "n"])];
    s.addChart(pres.charts.SCATTER, [
      { name: "Rally", values: pts.map(p => p[0]) },
      { name: `Held (${SC.held.length})`, values: pts.map(p => (p[2] === "h" ? p[1] : null)) },
      { name: `Broke (${SC.broke.length})`, values: pts.map(p => (p[2] === "b" ? p[1] : null)) },
      { name: `Now: ${B.now_rally} rally, low ${B.now_pull} above`, values: pts.map(p => (p[2] === "n" ? p[1] : null)) },
    ], ax({ x: 0.5, y: 1.95, w: 7.2, h: 4.65, chartColors: [TH.accent1, TH.accent2, TH.accent3], lineSize: 0, lineDataSymbol: "circle", lineDataSymbolSize: 8,
      lineDataSymbolLineColor: "FFFFFF", lineDataSymbolLineSize: 1, catAxisMinVal: 0, catAxisMaxVal: 130, catAxisMajorUnit: 10, valAxisMinVal: 0, valAxisMaxVal: 100, valAxisMajorUnit: 20,
      showLegend: true, legendPos: "t", showValAxisTitle: true, valAxisTitle: "Pullback low vs the bear low (%)", valAxisTitleFontSize: 11, valAxisTitleColor: MUTED,
      showCatAxisTitle: true, catAxisTitle: "Bounce from the bear low to the rally high (%)", catAxisTitleFontSize: 11, catAxisTitleColor: MUTED, catGridLine: { style: "none" },
      catAxisLabelFontSize: 10 }));
    const rows = [
      ["H", "Before a breakout: held 12 months from the rebound"],
      ["All cases", `${B.held} of ${B.n}`, `${B.pct}%`],
      ["Outside 2000–02", `${B.held_xb} of ${B.n_xb}`, `${B.pct_xb}%`],
      ["Pullback within 8% of the low", `${B.held_near} of ${B.n_near}`, `${B.pct_near}%`],
      ["H", `After a higher high (SOXX on ${NHD}): held 12 months`],
      ["All breakouts", `${BK.held} of ${BK.n}`, `${BK.pct}%`],
      ["Outside 2000–02", `${BK.held_xb} of ${BK.n_xb}`, `${BK.pct_xb}%`],
      ["Still below the 200-day (as now)", `${BK.held_u200} of ${BK.n_u200}`, `${BK.pct_u200}%`],
      ["Below the 200-day, outside 2000–02", `${BK.held_u200_xb} of ${BK.n_u200_xb}`, `${BK.pct_u200_xb}%`],
      ["Above the 200-day", `${BK.held_a200} of ${BK.n_a200}`, `${BK.pct_a200}%`],
      [`Within 10 sessions of the rebound (now ${BK.now_ses})`, `${BK.held_fast} of ${BK.n_fast}`, `${BK.pct_fast}%`],
      ["Pullback within 8% of the low (as now)", `${BK.held_near} of ${BK.n_near}`, `${BK.pct_near}%`],
    ];
    table(s, { x: 7.95, y: 1.95, w: 4.88, colW: [3.23, 0.95, 0.7], header: ["Past cases", "Held", "Rate"], align: ["left", "right", "right"],
      rows, fontSize: 11, rowH: 0.29, headerH: 0.3, fill: (i, r) => (/as now|now \d/.test(r[0]) ? NOWTINT : null), name: "base-rates" });
    s.addText(runs([
      [["When the low broke: ", true], [`a median ${unsign(B.undercut_med)} undercut before a breakout, ${unsign(BK.fail_med)} after one (${BK.n_fail} cases, ${BUST_FAILS} in 2000–02)`]],
    ], { space: 0 }), { x: 7.95, y: 5.9, w: 4.88, h: 0.7, fontSize: 14, color: C.text1, margin: 0, valign: "top", isTextBox: true });
  }

  // ================================================================ 15. first pullbacks
  {
    const s = newSlide("Odds", "The odds · the first pullback after past lows", `Deep first retests held ${d.deep_retest.held} times in ${d.deep_retest.n}; ${d.deep_retest.broke_years} broke`,
      null,
      `House-list lows; first 10% pullback from the rally high after each low. Retracement: share of the rally given back; shaded at 70%+. Now on the dividend-adjusted series (on closes: ${F.retest_plain}, ${F.retrace_plain}). Lows are known only in hindsight.`);
    const rows = [...d.first_pullback, d.first_pullback_now];
    const isNow = (r) => r[5].startsWith("Open");
    table(s, { x: 0.5, y: 1.28, w: 12.33, colW: [3.3, 1.5, 1.85, 2.0, 1.45, 2.23], header: ["Sell-off", "Low", "Rally to first high", "Pullback low vs the low", "Retracement", "Next 12 months"],
      align: ["left", "left", "right", "right", "right", "left"], rows, fontSize: 11, rowH: 0.29, headerH: 0.34,
      fill: (i, r) => (isNow(r) ? NOWTINT : (parseInt(r[4], 10) >= 70 ? SHADE : null)), bold: (i, r, j) => isNow(r) || (j === 5 && r[5].startsWith("Broke")), name: "first-pullback" });
  }

  // ================================================================ 16. marker outcomes
  {
    const MS = d.marker_stats, ML = d.marker_levels;
    const s = newSlide("Odds", "The odds · after past checklist markers", `After past markers, ${MS.held} of ${MS.n} lows held; ${MS.material} broke materially`,
      null,
      "Marker: 3+ of weekly RSI < 35, 25% below the 200-day, VIX 35+, capitulation volume and RSI divergence within 30 sessions, then a close above the prior 10-day closing high. First marker in each rule-based bear with a 200-day break.");
    const rows = d.markers.map(r => r.slice(0, 7));
    table(s, { x: 0.5, y: 1.28, w: 8.1, colW: [1.75, 1.15, 1.15, 1.05, 0.95, 1.05, 1.0], header: ["Bear", "Marker", "Low before", "Marker vs low", "Low held", "New low", "Sessions to final"],
      align: ["left", "left", "left", "right", "left", "right", "right"], rows, fontSize: 11, rowH: 0.3, headerH: 0.5,
      fill: (i) => (d.markers[i][7] === "now" ? NOWTINT : (d.markers[i][7] === "broke" ? SHADE : null)), bold: (i) => d.markers[i][7] === "now", name: "markers" });
    card(s, 8.85, 1.28, 3.98, 5.25, "marker-outcomes");
    await cardHead(s, 9.05, 1.42, 3.6, ICON.info, "Applied to the 20/11 low");
    s.addText(runs([
      [[`Held: ${MS.held} of ${MS.n}`, true]],
      [[`Double bottom: ${MS.double}`, true], [` (${d.marker_doubles}): zone ${ML.double}`]],
      [[`Material break: ${MS.material}`, true], [`, ${MS.mat_lo} to ${MS.mat_hi} (median ${MS.mat_med}): ${ML.mat_lo}, ${ML.mat_med}, ${ML.mat_hi}`]],
      [["Timing: ", true], [`the ${MS.n_brk} lows that gave way hit their final low a median ${MS.brk_med_ses} sessions after the marker`]],
      [["Now: ", true], [`marker ${K.marker_dates}; low ${K.low} intact at ${K.close}`]],
    ], { space: 8 }), { x: 9.05, y: 1.92, w: 3.6, h: 4.5, fontSize: 14, color: C.text1, margin: 0, valign: "top", isTextBox: true });
  }

  // ================================================================ 17. scenarios and levels
  {
    const MS = d.marker_stats, ML = d.marker_levels;
    const s = newSlide("Plan", "Plan · scenarios and levels", `${K.higher_low} warns, ${K.low} decides; the 200-day is next`,
      null,
      `Levels on SOXX closes; 50-day and 200-day triggers for the ${d.next_session} close. Deeper-bear analogues apply each bear’s final fall to the ${K.depth} already done (page 6).`);
    const sc = [
      [ICON.good, "The low holds", `After a higher high, ${BK.held} of ${BK.n} past lows held; ${BK.held_u200} of ${BK.n_u200} when it came below the 200-day, as now. Next: the 50-day (${K.sma50}, ${K.to_sma50}), then the 200-day (${K.sma200}, ${K.to_sma200}).`],
      [ICON.warn, "Retest or double bottom", `A pullback that holds above ${K.higher_low} (${K.to_higher_low}) keeps the higher low. Past double bottoms undercut by under 2%: zone ${ML.double}; intraday low ${K.intraday_low}.`],
      [ICON.crit, "Another leg down", `${BK.n_fail} of ${BK.n} lows broke after a higher high, by a median ${unsign(BK.fail_med)}. Past marker breaks: ${ML.mat_lo}, ${ML.mat_med}, ${ML.mat_hi}; a 1997–98 depth ends at ${F.eq_9798}.`],
    ];
    for (let i = 0; i < 3; i++) {
      const y = 1.28 + i * 1.78;
      card(s, 0.5, y, 6.0, 1.6, `scenario-${i + 1}`);
      await cardHead(s, 0.7, y + 0.14, 5.6, sc[i][0], sc[i][1]);
      s.addText(sc[i][2], { x: 0.7, y: y + 0.55, w: 5.6, h: 0.98, fontSize: 14, color: C.text1, margin: 0, valign: "top", isTextBox: true });
    }
    const rows = [["H", "Above"], ...d.levels_above.slice().reverse(), ["H", `Close ${K.close} (${NOWD})`], ["H", "Below"], ...d.levels_below];
    const key = new Set([K.low, K.higher_low, K.sma200]);
    table(s, { x: 6.75, y: 1.28, w: 6.08, colW: [0.95, 5.13], header: ["SOXX", "Why it matters"], align: ["right", "left"], rows, fontSize: 11, rowH: 0.3, headerH: 0.3,
      fill: (i, r) => (key.has(r[0]) ? NOWTINT : null), bold: (i, r, j) => j === 0, name: "levels" });
  }

  // ================================================================ 18. positions
  {
    const s = newSlide("Plan", "Plan · what it means for our positions", "Switch in cash; first third in, more on the 200-day",
      null,
      `Switch rule from the 20/11 deck: hold the 3x fund while the month-end close is at or above the 9-month average of month-end closes; otherwise SGOV. ACEL odds from the 20/11 deck were not reproduced (page 3).`);
    const cw = 3.93, cg = 0.27, cy = 1.28, ch = 3.72;
    const cols = [
      [ICON.flag, "3x switch (rule)", [
        [["Semis half: ", true], [`cash (SGOV). November close ${F.nov_close} vs line ${K.nov_line}`]],
        [["December line ", true], [`${K.dec_line}: SOXX needs ${K.to_dec_line} by the 31/12 close`]],
        [["Nasdaq half: ", true], [`QQQ’s November close ${F.qqq_nov_close} < line ${F.qqq_nov_line}, so SGOV from 01/12`]],
        [["QQQ now ", true], [`${F.qqq_close}, ${F.qqq_gap_dec} vs its December line ${F.qqq_dec_line}`]]]],
      [ICON.good, "Adding semis outside the rule", [
        [["First third: on. ", true], [`The ${NHD} close (${K.new_high}) cleared the ${K.rally_high} rally high`]],
        [["Second third: ", true], [`a close above the 200-day (${trig(d.checklist_trig.sma200)} on ${d.next_session})`]],
        [["Last third: ", true], [`a month-end close ≥ the bear line (${K.dec_line})`]],
        [["Risk: ", true], [`a close below ${K.higher_low} is the warning; below ${K.low}, stand aside. Size to survive ${d.marker_levels.mat_hi}, the worst break after a past marker`]]]],
      [ICON.info, "Tranche ACEL", [
        [["Strike and knock-in: ", true], [`80% of the 25/11 close (${F.acel_fix}) = ${F.acel_strike}`]],
        [["Distance: ", true], [`${F.acel_vs_close} from the ${NOWD} close; ${F.acel_vs_march} vs the 30/03 low (${K.march_low})`]],
        [["Stress: ", true], [`the median break after past markers (${d.marker_levels.mat_med}) ends above the strike; so does a 1997–98 depth (${F.eq_9798}), barely; a 2007–09 depth (${K.eq_0709}) ends below it`]]]],
    ];
    for (let i = 0; i < 3; i++) {
      const x = 0.5 + i * (cw + cg);
      card(s, x, cy, cw, ch, `position-card-${i + 1}`);
      await cardHead(s, x + 0.2, cy + 0.16, cw - 0.4, cols[i][0], cols[i][1]);
      s.addText(runs(cols[i][2], { space: 8 }), { x: x + 0.2, y: cy + 0.65, w: cw - 0.4, h: ch - 0.8, fontSize: 14, color: C.text1, margin: 0, valign: "top", isTextBox: true });
    }
    card(s, 0.5, 5.25, 12.33, 1.08, "bottom-line");
    s.addText([
      { text: "Bottom line: ", options: { bold: true, color: C.text2 } },
      { text: `after a higher high, past lows held ${BK.pct}% of the time (${B.pct}% before one); with the breakout still below the 200-day, as now, ${BK.held_u200} of ${BK.n_u200} (${BK.held_u200_xb} of ${BK.n_u200_xb} outside 2000–02). The rule keeps the 3x fund in cash until a month-end close ≥ ${K.dec_line}; outside it, hold the first third and add the second on a close above the 200-day.` },
    ], { x: 0.7, y: 5.32, w: 11.93, h: 0.94, fontSize: 14, color: C.text1, margin: 0, valign: "middle", isTextBox: true });
  }

  // ================================================================ 19. method
  {
    const s = newSlide("Method", "Method", "Method, data and definitions", null,
      `Scripts and data: semis_bottom_study/ (01–11 Python, build_deck.js). All figures as of the ${d.asof} close.`);
    const left = [
      [["Data. ", true], [`Yahoo Finance daily prices to the ${d.asof} close: PHLX Semiconductor index (spliced into SOXX before 13/07/2001), SOXX and SMH with dividends, VIX, VIX3M, NVDA, QQQ and 29 chip stocks; FRED Baa − 10-year spread. SOXX closes match IBKR on ${F.ibkr_match} sessions.`]],
      [["Last session. ", true], [`Yahoo’s ${F.fills_date} bars had no close for ETFs and stocks: ${F.fills_n} closes came from its post-close quotes (SOXX ${K.close}, equal to IBKR). FRED refused the refresh: credit data end ${F.baa_date}.`]],
      [["Levels and history. ", true], [`Price levels are plain SOXX closes; history uses the dividend-adjusted series (ex-dividend 15/12: $${F.div_1512}; 15/09: $${F.div_1509}), about 0.1% apart.`]],
      [["Sell-offs. ", true], [`House list: falls of 20%+ plus March 2026 (${d.cat_stats.n}); rule-based bears (20% swings joined while rallies stay below the 200-day; ${d.ranking.n} completed with a 200-day break); every 10% swing.`]],
      [["Limits. ", true], ["The breadth basket is today’s survivors. Cases overlap, and there are about ten independent big bears: rates are guides, not odds. Lows are known only in hindsight. Not investment advice."]],
    ];
    s.addText(runs(left, { bullet: false, space: 10 }), { x: 0.5, y: 1.3, w: 5.15, h: 5.25, fontSize: 14, color: C.text1, margin: 0, valign: "top", isTextBox: true });
    const defs = [
      ["Weekly RSI < 35 / < 30", "Wilder RSI, 14 weeks, on Friday closes"],
      ["Daily RSI < 25", "Wilder RSI, 14 sessions"],
      ["25% below the 200-day", "Close vs its 200-day average"],
      ["40%+ off the 52-week high", "Close vs the highest close of the last 252 sessions"],
      ["VIX 35+ (40+); VIX fading", "VIX close; fading: 25%+ below its highest close of 30 sessions, with that high at 30+"],
      ["Capitulation volume", "Down day 20%+ below the 52-week high, volume 2× its 50-day average or more (SOXX shares; chip stocks: $ volume)"],
      ["Bullish RSI divergence", "New 20-day closing low, below the low of 5–40 sessions earlier, which had daily RSI < 30; RSI now higher"],
      ["Follow-through day", "+2.5% on day 4–10 after the lowest close of 25 sessions, with that low below the 200-day"],
      ["Breadth; breadth thrust", "Share of 29 chip stocks above their 50-/200-day or at 52-week lows; thrust: ≤15% above the 50-day within 15 sessions, then 75%+"],
      ["Checklist bottom marker", "3+ of weekly RSI < 35, 25% below the 200-day, VIX 35+, SOXX capitulation volume and RSI divergence within 30 sessions, then a close above the prior 10-day closing high"],
      ["Bounce and pullback", "15%+ bounce within 25 sessions of a bear low, 10%+ pullback, 5% rebound; held: no lower close within 12 months"],
      ["Higher high (breakout)", "First close above the rally-high close before any close below the low; held: no lower close in the 12 months after it"],
      ["20% off a low", "First close 20% above the low of a 20% swing, while below the 200-day; held: no lower close within 12 months"],
    ];
    const dh = defs.map(r => 0.09 + 0.165 * Math.ceil(r[1].length / 68));
    table(s, { x: 5.95, y: 1.3, w: 6.88, colW: [1.95, 4.93], header: ["Signal", "Definition (semis series unless noted)"], rows: defs, fontSize: 10.5, rowH: dh, headerH: 0.3,
      bold: (i, r, j) => j === 0, name: "definitions" });
  }

  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  await postProcess(OUT);
  console.log("wrote", OUT);
})().catch(e => { console.error(e); process.exit(1); });
