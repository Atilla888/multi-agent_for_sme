const { chromium } = require('playwright');
(async () => { const b = await chromium.launch(); const p = await b.newPage({ deviceScaleFactor: 2.5 });
await p.goto('file:///home/user/work/uc/uc_customer.html'); await (await p.$('svg')).screenshot({ path: '/home/user/work/diag/uc_customer_en.png' }); await b.close(); })();
