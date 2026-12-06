// Render a guide to an A4 PDF with every action log opened.
// Usage: node render_pdf.js [out.pdf]        -> ../index.html (the full guide)
//        node render_pdf.js --v3 [out.pdf]   -> ../v3-only/index.html (v3 against QQQ, QLD and TQQQ)
const path = require('path');
const { chromium } = require('playwright');

const GUIDES = {
  full: {
    html: path.join(__dirname, '..', 'index.html'),
    pdf: path.join(__dirname, '..', 'Leveraged-ETF-Strategy-Guide.pdf'),
    header: 'The leveraged ETF strategy: when to switch, and why',
    footer: 'Plain-English edition of “20/30/50 across 26 years” (16 Nov 2026)',
  },
  v3: {
    html: path.join(__dirname, '..', 'v3-only', 'index.html'),
    pdf: path.join(__dirname, '..', 'v3-only', 'V3-Strategy-vs-QQQ-QLD-TQQQ.pdf'),
    header: 'The v3 strategy against QQQ, QLD and TQQQ',
    footer: 'v3-only edition of “20/30/50 across 26 years” (16 Nov 2026)',
  },
};

(async () => {
  const args = process.argv.slice(2);
  const g = GUIDES[args[0] === '--v3' ? (args.shift(), 'v3') : 'full'];
  const out = path.resolve(args[0] || g.pdf);
  const browser = await chromium.launch();
  const page = await browser.newPage();
  await page.emulateMedia({ media: 'print', colorScheme: 'light' });
  await page.goto('file://' + path.resolve(g.html), { waitUntil: 'networkidle' });
  await page.evaluate(async () => {
    document.querySelectorAll('details').forEach(d => { d.open = true; });
    await document.fonts.ready;
  });
  const small = 'font-family:Inter,Arial,sans-serif;font-size:7.5px;color:#777;width:100%;padding:0 12mm;display:flex;justify-content:space-between';
  await page.pdf({
    path: out,
    format: 'A4',
    printBackground: true,
    displayHeaderFooter: true,
    headerTemplate: `<div style="${small}"><span>${g.header}</span><span>Backtest 2000–2026</span></div>`,
    footerTemplate: `<div style="${small}"><span>${g.footer}</span><span><span class="pageNumber"></span> / <span class="totalPages"></span></span></div>`,
    margin: { top: '15mm', bottom: '16mm', left: '12mm', right: '12mm' },
  });
  await browser.close();
  console.log('wrote', out);
})();
