const { chromium } = require('playwright');
(async () => { const b = await chromium.launch(); const p = await b.newPage({ deviceScaleFactor: 2.5 });
for (const [h,o] of [['uc_customer','uc_customer_en'],['uc_staff','uc_staff_en']]) { await p.goto('file:///home/user/work/uc/'+h+'.html'); await (await p.$('svg')).screenshot({ path: '/home/user/work/diag/'+o+'.png' }); }
await b.close(); })();
