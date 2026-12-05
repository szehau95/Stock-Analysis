// Render ../index.html to an A4 PDF with every action log opened.
// Usage: node render_pdf.js [out.pdf]
const path = require('path');
const { chromium } = require('playwright');

(async () => {
  const html = path.resolve(__dirname, '..', 'index.html');
  const out = path.resolve(process.argv[2] || path.join(__dirname, '..', 'Leveraged-ETF-Strategy-Guide.pdf'));
  const browser = await chromium.launch();
  const page = await browser.newPage();
  await page.emulateMedia({ media: 'print', colorScheme: 'light' });
  await page.goto('file://' + html, { waitUntil: 'networkidle' });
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
    headerTemplate: `<div style="${small}"><span>The leveraged ETF strategy: when to switch, and why</span><span>Backtest 2000–2026</span></div>`,
    footerTemplate: `<div style="${small}"><span>Plain-English edition of “20/30/50 across 26 years” (16 Nov 2026)</span><span><span class="pageNumber"></span> / <span class="totalPages"></span></span></div>`,
    margin: { top: '15mm', bottom: '16mm', left: '12mm', right: '12mm' },
  });
  await browser.close();
  console.log('wrote', out);
})();
