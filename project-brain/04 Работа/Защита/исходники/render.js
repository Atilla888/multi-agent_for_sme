// usage: node render.js <dir>
const { chromium } = require('playwright');
const path = require('path');
(async () => {
  const dir = process.argv[2];
  const b = await chromium.launch();
  const p = await b.newPage({ deviceScaleFactor: 2.5, viewport: { width: 1600, height: 1000 } });
  for (const lang of ['en', 'ru']) {
    await p.goto('file://' + path.resolve(dir, `diagrams_${lang}.html`));
    for (const el of await p.$$('.diagram')) {
      const id = await el.getAttribute('id');
      await el.screenshot({ path: path.resolve(dir, `${id}_${lang}.png`) });
    }
  }
  await b.close();
})();
