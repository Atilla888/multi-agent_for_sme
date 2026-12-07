// Build the explanatory note (.docx) from content/*.md (simple DSL) according to GOST 7.32-2017.
// usage: node build.js <out.docx> [toc.json] [counts.json]
const fs = require('fs');
const path = require('path');
const sizeOf = (f) => { const b = fs.readFileSync(f); return { w: b.readUInt32BE(16), h: b.readUInt32BE(20) }; };
const D = require('docx');
const {
  Document, Packer, Paragraph, TextRun, ImageRun, Table, TableRow, TableCell, WidthType, AlignmentType,
  HeadingLevel, PageBreak, Footer, PageNumber, TabStopType, BorderStyle, ShadingType, VerticalAlign, LineRuleType,
} = D;
const REFS = require('./refs.js');

const OUT = process.argv[2];
const TOC = process.argv[3] && fs.existsSync(process.argv[3]) ? JSON.parse(fs.readFileSync(process.argv[3])) : {};
const COUNTS = process.argv[4] && fs.existsSync(process.argv[4]) ? JSON.parse(fs.readFileSync(process.argv[4])) : {};
const REPO = '/home/user/multi-agent_for_sme';
const IMG = {
  uml: REPO + '/docs/uml/png/', diag: '/home/user/work/diag/', shot: REPO + '/docs/screenshots/ui-channels/', eq: '/home/user/work/eq/',
};
const FONT = 'Times New Roman';
const PT = 28; // 14 pt in half-points
const TEXTW = 9638; // DXA: 210 - 30 - 10 mm
const INDENT = 709; // 1.25 cm

// ---------- parse ----------
const files = fs.readdirSync('content').filter((f) => f.endsWith('.md')).sort();
const lines = files.flatMap((f) => fs.readFileSync(path.join('content', f), 'utf8').split('\n'));
const blocks = [];
for (let i = 0; i < lines.length; i++) {
  let l = lines[i];
  if (!l.trim()) continue;
  if (l.startsWith('#* ')) blocks.push({ t: 'struct', text: l.slice(3).trim() });
  else if (l.startsWith('#A ')) { const [a, b, c] = l.slice(3).split('|'); blocks.push({ t: 'app', label: a.trim(), kind: b.trim(), text: c.trim() }); }
  else if (l.startsWith('### ')) blocks.push({ t: 'h3', text: l.slice(4).trim() });
  else if (l.startsWith('## ')) blocks.push({ t: 'h2', text: l.slice(3).trim() });
  else if (l.startsWith('# ')) blocks.push({ t: 'h1', text: l.slice(2).trim() });
  else if (l.startsWith('!pagebreak')) blocks.push({ t: 'pb' });
  else if (l.startsWith('!fig ')) { const [f, w, cap, id] = l.slice(5).split('|'); blocks.push({ t: 'fig', f, w: +w, cap, id }); }
  else if (l.startsWith('!eq ')) { const [f, id] = l.slice(4).split('|'); blocks.push({ t: 'eq', f, id }); }
  else if (l.startsWith('!code')) { const code = []; i++; while (!lines[i].startsWith('!endcode')) code.push(lines[i++]); blocks.push({ t: 'code', code }); }
  else if (l.startsWith('!table ')) {
    const [id, cap, style, widths] = l.slice(7).split('|');
    const rows = [];
    while (i + 1 < lines.length && lines[i + 1].startsWith('|')) { i++; rows.push(lines[i].trim().replace(/^\||\|$/g, '').split('|').map((c) => c.trim())); }
    blocks.push({ t: 'table', id, cap, style, widths: widths.split(',').map(Number), rows });
  } else if (/^- /.test(l)) blocks.push({ t: 'li', text: l.slice(2) });
  else if (/^\d+\. /.test(l)) { const m = l.match(/^(\d+)\. (.*)$/); blocks.push({ t: 'oli', n: m[1], text: m[2] }); }
  else blocks.push({ t: 'p', text: l.trim() });
}

// ---------- numbering ----------
let ch = 0, sec = 0, sub = 0, fig = 0, tab = 0, eq = 0, app = null;
const refs = {}; const counts = { figs: 0, tabs: 0, eqs: 0, apps: 0 };
const cites = []; const citeNo = {};
for (const b of blocks) {
  if (b.t === 'h1') { ch++; sec = 0; fig = tab = eq = 0; b.num = `${ch}`; app = null; }
  else if (b.t === 'h2') { sec++; sub = 0; b.num = `${ch}.${sec}`; }
  else if (b.t === 'h3') { sub++; b.num = `${ch}.${sec}.${sub}`; }
  else if (b.t === 'app') { app = b.label.split(' ').pop(); fig = tab = eq = 0; counts.apps++; }
  else if (b.t === 'struct') { app = null; }
  const pre = app || `${ch}`;
  if (b.t === 'fig') { b.num = `${pre}.${++fig}`; refs['fig:' + b.id] = b.num; counts.figs++; }
  if (b.t === 'table' && b.cap) { b.num = `${pre}.${++tab}`; refs['tab:' + b.id] = b.num; counts.tabs++; }
  if (b.t === 'eq') { b.num = `${pre}.${++eq}`; refs['eq:' + b.id] = `(${b.num})`; counts.eqs++; }
}
const allText = blocks.map((b) => [b.text, b.cap, ...(b.rows || []).flat()].join(' ')).join(' ');
for (const m of allText.matchAll(/\[(@[^\]]+)\]/g)) for (const k of m[1].split(';').map((s) => s.trim().slice(1))) {
  if (!(k in citeNo)) { if (!REFS[k]) throw new Error('missing ref ' + k); citeNo[k] = cites.length + 1; cites.push(k); }
}
counts.refs = cites.length;

// ---------- inline ----------
function runs(text, o = {}) {
  const size = o.size || PT;
  const out = [];
  text = text.replace(/\\\*/g, '\u0001').replace(/\{\{(\w+)\}\}/g, (_, k) => {
    const v = { PAGES: COUNTS.pages || '??', FIGS: counts.figs, TABS: counts.tabs, EQS: counts.eqs, REFS: counts.refs, APPS: counts.apps }[k];
    return v === undefined ? `{{${k}}}` : String(v);
  });
  const re = /(\*\*[^*]+\*\*|\*[^*\s][^*]*\*|`[^`]+`|\[@[^\]]+\]|\{(?:fig|tab|eq):[\w]+\}|\[\[PH:[^\]]*\]\])/g;
  let last = 0; let m;
  const push = (t, extra = {}) => { if (t) out.push(new TextRun({ text: t.replace(/\u0001/g, '*'), font: FONT, size, bold: o.bold, ...extra })); };
  while ((m = re.exec(text))) {
    push(text.slice(last, m.index));
    const s = m[0];
    if (s.startsWith('**')) push(s.slice(2, -2), { bold: true });
    else if (s.startsWith('[[PH:')) push('[' + s.slice(5, -2).trim() + ']', { highlight: 'yellow' });
    else if (s.startsWith('*')) push(s.slice(1, -1), { italics: true });
    else if (s.startsWith('`')) push(s.slice(1, -1), { font: 'Courier New', size: size - 2 });
    else if (s.startsWith('[@')) {
      const ns = s.slice(1, -1).split(';').map((x) => citeNo[x.trim().slice(1)]).sort((a, b) => a - b);
      push('[' + ns.join('; ') + ']');
    } else { const k = s.slice(1, -1); if (!refs[k]) throw new Error('bad ref ' + k); push(refs[k]); }
    last = m.index + s.length;
  }
  push(text.slice(last));
  return out;
}
const P = (children, o = {}) => new Paragraph({
  children, alignment: o.align || AlignmentType.JUSTIFIED,
  indent: o.noIndent ? undefined : { firstLine: o.first ?? INDENT, left: o.left },
  spacing: { line: o.line || 264, lineRule: LineRuleType.AUTO, before: o.before || 0, after: o.after || 0 },
  keepNext: o.keepNext, keepLines: o.keepLines, heading: o.heading, pageBreakBefore: o.pb, tabStops: o.tabs,
});
const T = (text, o = {}) => P(runs(text, o), o);

// ---------- title & assignment ----------
const center = (text, o = {}) => P([new TextRun({ text, font: FONT, size: PT, bold: o.bold !== false, highlight: o.hl })], { align: AlignmentType.CENTER, noIndent: true, before: o.before, after: o.after, line: 276 });
const TITLE = "Development of an Intelligent Adaptive Multi-Agent Platform for Customer Interaction Automation and Business Analytics in SMEs";
const titlePage = [
  center('MINISTRY OF SCIENCE AND HIGHER EDUCATION OF THE REPUBLIC OF KAZAKHSTAN', { before: 600 }),
  center('INTERNATIONAL INFORMATION TECHNOLOGY UNIVERSITY', { before: 240 }),
  center('FACULTY OF DIGITAL TECHNOLOGIES, CREATIVE INDUSTRIES AND BUSINESS', { before: 240 }),
  center('Omirzak Erbarak', { before: 1700 }), center('Kenebay Atilla'), center('Aralbayev Bexultan'),
  center(TITLE, { before: 1100 }),
  center('DIPLOMA PROJECT', { before: 1000 }),
  center('Educational program: 6B06110 – Software Engineering', { before: 900 }),
  center('Almaty 2026', { before: 3200 }),
];
const kv = (k, v) => new TableRow({ children: [
  new TableCell({ width: { size: 3400, type: WidthType.DXA }, borders: noB, children: [P(runs(k, { size: 26, bold: true }), { noIndent: true, line: 276, after: 100, align: AlignmentType.LEFT })] }),
  new TableCell({ width: { size: 5954, type: WidthType.DXA }, borders: noB, children: [P(runs(v, { size: 26 }), { noIndent: true, line: 276, after: 100, align: AlignmentType.LEFT })] }),
] });
const nb = { style: BorderStyle.NONE, size: 0, color: 'FFFFFF' };
const noB = { top: nb, bottom: nb, left: nb, right: nb };
const border = { style: BorderStyle.SINGLE, size: 4, color: '000000' };
const borders = { top: border, bottom: border, left: border, right: border };
const L = (text, o = {}) => P(runs(text, { size: o.size || PT, bold: o.bold }), { noIndent: true, line: o.line || 276, align: o.align || AlignmentType.LEFT, before: o.before, after: o.after, left: o.left });
const sigRow = (who, extra) => [
  L(who, { before: 120 }), ...(extra ? [L(extra)] : []),
  P([new TextRun({ text: '«____» ______________ 2026', font: FONT, size: 26 }), new TextRun({ text: '\t____________ (signature)', font: FONT, size: 22 })], { noIndent: true, line: 276, align: AlignmentType.LEFT, tabs: [{ type: TabStopType.RIGHT, position: TEXTW }] }),
];
const grid2 = (rows, widths, opts = {}) => new Table({ width: { size: TEXTW, type: WidthType.DXA }, columnWidths: widths, rows: rows.map((r, ri) => new TableRow({ children: r.map((c, ci) => new TableCell({
  width: { size: widths[ci], type: WidthType.DXA }, borders: opts.noBorders ? noB : borders, margins: { top: 40, bottom: 40, left: 80, right: 80 },
  children: [P(runs(c, { size: 24, bold: opts.head && ri === 0 }), { noIndent: true, line: 240, align: AlignmentType.LEFT })] })) })) });
const ADV = 'Duzbayev Nurzhan Tokkuzhaevich';
const assignment = [
  // second title page
  new Paragraph({ children: [new PageBreak()] }),
  center('MINISTRY OF SCIENCE AND HIGHER EDUCATION OF THE REPUBLIC OF KAZAKHSTAN', { before: 200 }),
  center('INTERNATIONAL INFORMATION TECHNOLOGY UNIVERSITY', { before: 240 }),
  center('DEPARTMENT OF COMPUTER ENGINEERING', { before: 240 }),
  L('**Approved**', { left: 5200, before: 600 }), L('Acting Head of Department,', { left: 5200 }), L('PhD, Associate Professor', { left: 5200 }),
  L('Chinibayeva T. T. ______________', { left: 5200 }), L('«____» ______________ 2026', { left: 5200 }),
  center('DIPLOMA PROJECT', { before: 700 }),
  center(TITLE, { before: 200 }),
  center('Educational program: 6B06110 – Software Engineering', { bold: false, before: 200, after: 300 }),
  L('**Done by:**'), ...sigRow('Omirzak E.'), ...sigRow('Kenebay A.'), ...sigRow('Aralbayev B.'),
  L('**Research advisor:**', { before: 200 }), ...sigRow(ADV, 'PhD, Associate Professor'),
  L('**Reviewer:**', { before: 200 }), ...sigRow('______________________'),
  center('Almaty 2026', { before: 500 }),
  // assignment
  new Paragraph({ children: [new PageBreak()] }),
  center('International Information Technology University'),
  center('Faculty of Digital Technologies, Creative Industries and Business'),
  center('Department of Computer Engineering'),
  center('Educational program: 6B06110 – Software Engineering', { after: 240 }),
  center('Diploma Project Assignment', { after: 240 }),
  L('**Students:** Omirzak Erbarak, Kenebay Atilla, Aralbayev Bexultan'),
  L(`**Diploma project topic:** ${TITLE}`),
  L('Approved by IITU order No. ______ dated «____» ______________ 2026'),
  L('Diploma project submission date: «____» ______________ 2026'),
  L('**Diploma project initial data:** scientific literature on LLM agents, multi-agent orchestration, intent classification, named entity recognition, parameter-efficient fine-tuning and demand forecasting (2015–2026); benchmarks τ-bench, ECom-Bench and CRMArena; open datasets Bitext, MASSIVE, CLINC150, KazNERD, NEREL; SME business workflow specifications; documentation of Python, FastAPI, PostgreSQL, pgvector, Keycloak, PyTorch, Hugging Face PEFT, Qwen3.5 and XGBoost.'),
  L('**Details of computations and explanations (list of issues due to be addressed):**'),
  ...['Analysis of the current state and challenges of customer interaction automation and business analytics in Small and Medium-sized Enterprises (SMEs);',
      'Critical literature review of LLM agents and multi-agent systems, request routing and calibration, tool calling and sales forecasting, and identification of the research gap;',
      'Formulation of the research methodology, independent, dependent and controlled variables, hypotheses, dataset design and the size of the evaluation set;',
      'Design of the platform architecture, the router and the Consultant, Support, Analytics and SMM agents, Business Brain, own models (router, named entity recogniser, LoRA adapter of Qwen3.5-4B, sales forecasting model), technology stack justification, functional requirements and UML diagrams;',
      'Implementation of the platform and experimental evaluation of the trained router, of adaptive routing and of agent specialisation.'].map((x, i) => P(runs(`${i + 1}. ${x}`), { first: 0, left: 360, line: 276 })),
  L('**CD containing the digital version of diploma paper and attachments:** explanatory note in PDF/DOCX format, source code of the platform, database migrations, dataset and evaluation scenarios, training notebooks of the models, UML diagrams and the defence presentation.'),
  // consultations
  new Paragraph({ children: [new PageBreak()] }),
  center('Consultations on Diploma Project (with related Project Chapters named)', { after: 240 }),
  grid2([['Consultant', 'Name', 'Assignment given (signature, date)', 'Assignment received (signature, date)'],
         ['Consultant on Economic effectiveness of the project', '', '', ''], ['English Language Consultant', '', '', ''], ['Compliance Monitor', '', '', '']],
        [3000, 2354, 2000, 2000], { head: true }),
  L('Date «____» ______________ 2026', { before: 360 }),
  L(`Research advisor: ${ADV} ______________`, { before: 120 }),
  L('Assignment received by ______________ ______________ ______________', { before: 120 }),
  // schedule
  new Paragraph({ children: [new PageBreak()] }),
  center('Diploma Project Writing Schedule'),
  center('Omirzak Erbarak, Kenebay Atilla, Aralbayev Bexultan', { bold: false }),
  P(runs(`Title: ${TITLE}`), { noIndent: true, align: AlignmentType.CENTER, after: 240, line: 276 }),
  grid2([['No.', 'Assignment', 'Submission date'],
    ['1.', 'Creation of the Diploma Work/Project writing schedule', 'November 1'],
    ['2.', 'Collection, study, processing, analyzing, and generalizing data', 'November – December'],
    ['3.', 'Drafting and submission to the Research Supervisor (Introduction, Chapter 1, Chapter 2, Chapter 3, Chapter 4, Conclusion)', 'January – February'],
    ['4.', 'Submission of the Chapter «Economic Effectiveness of the Diploma Work/Project» to the Consultant', 'March 30'],
    ['5.', 'Revision of the Diploma Work/Project with due consideration of the Research Supervisor’s comments', 'March – April'],
    ['6.', 'Submission of the completed Diploma Work/Project to the Research Supervisor', 'April 15'],
    ['7.', 'Pre-defence', 'April'],
    ['8.', 'Submission of the completed Diploma Work/Project to the English Language Consultant', 'April 20 – April 30'],
    ['9.', 'Submission of the Diploma Work/Project to the Compliance Monitor', 'May 1 – May 18'],
    ['10.', 'Submission of the Diploma Work/Project for the plagiarism check-up', 'May 20 – June 1'],
    ['11.', 'Submission to the Reviewer for approval', 'May 20 – June 1'],
    ['12.', 'Diploma Work/Project defense', 'June 2 – June 14']], [800, 6154, 2400], { head: true }),
  L('Student: Omirzak E. ______________ (signature)', { before: 300 }), L('Student: Kenebay A. ______________ (signature)'), L('Student: Aralbayev B. ______________ (signature)'),
  L(`Research advisor: ${ADV} ______________ (signature)`), L('Date «____» ______________ 2026'),
];

// ---------- body ----------
const body = [];
const tocEntries = [];
const cellP = (text, o = {}) => P(runs(text, { size: 24, bold: o.bold }), { noIndent: true, line: 240, align: o.center ? AlignmentType.CENTER : AlignmentType.LEFT });
let pendingPB = false;
for (const b of blocks) {
  const pb = pendingPB; pendingPB = false;
  if (b.t === 'pb') { pendingPB = true; continue; }
  if (b.t === 'struct') {
    if (!['ABSTRACT', 'АННОТАЦИЯ', 'АҢДАТПА'].includes(b.text)) tocEntries.push({ text: b.text, level: 0 });
    const hp = P([new TextRun({ text: b.text, font: FONT, size: PT, bold: true })], { align: AlignmentType.CENTER, noIndent: true, after: 240, keepNext: true, pb, heading: HeadingLevel.HEADING_1 });
    if (b.text === 'NORMATIVE REFERENCES' || b.text.startsWith('LIST OF ABBREVIATIONS')) hp.__isNorm = true;
    body.push(hp);
  } else if (b.t === 'app') {
    tocEntries.push({ text: `${b.label}. ${b.text}`, level: 0, find: b.label });
    body.push(P([new TextRun({ text: b.label, font: FONT, size: PT, bold: true })], { align: AlignmentType.CENTER, noIndent: true, keepNext: true, pb, heading: HeadingLevel.HEADING_1 }));
    body.push(center(b.kind, { bold: false }));
    body.push(P([new TextRun({ text: b.text, font: FONT, size: PT, bold: true })], { align: AlignmentType.CENTER, noIndent: true, after: 240, keepNext: true }));
  } else if (b.t === 'h1' || b.t === 'h2' || b.t === 'h3') {
    const lvl = { h1: 0, h2: 1, h3: 2 }[b.t]; if (lvl === 0) b.text = b.text.toUpperCase();
    if (lvl < 3) tocEntries.push({ text: `${b.num} ${b.text}`, level: lvl });
    body.push(P([new TextRun({ text: `${b.num} ${b.text}`, font: FONT, size: PT, bold: true })], {
      align: AlignmentType.LEFT, before: lvl === 0 ? 0 : 240, after: 240, keepNext: true, pb,
      heading: [HeadingLevel.HEADING_1, HeadingLevel.HEADING_2, HeadingLevel.HEADING_3][lvl],
    }));
  } else if (b.t === 'p') { const x = T(b.text, { pb }); if (b.text === '{{REFERENCES}}') x.__isRefs = true; body.push(x); }
  else if (b.t === 'li') body.push(P([new TextRun({ text: '•  ', font: FONT, size: PT }), ...runs(b.text)], {}));
  else if (b.t === 'oli') body.push(P([new TextRun({ text: `${b.n}) `, font: FONT, size: PT }), ...runs(b.text)], {}));
  else if (b.t === 'code') {
    for (const c of b.code) body.push(P([new TextRun({ text: c || ' ', font: 'Courier New', size: 20 })], { noIndent: true, left: INDENT, line: 240, align: AlignmentType.LEFT, keepLines: true, keepNext: true }));
  } else if (b.t === 'fig') {
    const [pfx, name] = b.f.split(':');
    const file = IMG[pfx] + name;
    const { w, h } = sizeOf(file);
    let wpx = (b.w / 2.54) * 96; let hpx = (wpx * h) / w;
    const maxH = (21 / 2.54) * 96; if (hpx > maxH) { hpx = maxH; wpx = (hpx * w) / h; }
    body.push(P([new ImageRun({ type: 'png', data: fs.readFileSync(file), transformation: { width: Math.round(wpx), height: Math.round(hpx) } })], { align: AlignmentType.CENTER, noIndent: true, before: 120, keepNext: true, line: 240 }));
    body.push(P(runs(`Figure ${b.num} – ${b.cap}`), { align: AlignmentType.CENTER, noIndent: true, before: 120, after: 240 }));
  } else if (b.t === 'eq') {
    const file = IMG.eq + b.f + '.png'; const { w, h } = sizeOf(file);
    body.push(P([new TextRun({ text: '\t', font: FONT, size: PT }), new ImageRun({ type: 'png', data: fs.readFileSync(file), transformation: { width: Math.round((w / 300) * 96 * 1.2), height: Math.round((h / 300) * 96 * 1.2) } }), new TextRun({ text: `\t(${b.num})`, font: FONT, size: PT })],
      { noIndent: true, align: AlignmentType.LEFT, before: 120, after: 120, tabs: [{ type: TabStopType.CENTER, position: TEXTW / 2 }, { type: TabStopType.RIGHT, position: TEXTW }] }));
  } else if (b.t === 'table') {
    const tot = b.widths.reduce((a, c) => a + c, 0);
    const cw = b.widths.map((x) => Math.floor((x / tot) * TEXTW)); cw[cw.length - 1] += TEXTW - cw.reduce((a, c) => a + c, 0);
    if (b.cap) body.push(P(runs(`Table ${b.num} – ${b.cap}`), { align: AlignmentType.LEFT, noIndent: true, before: 120, keepNext: true, pb }));
    const grid = b.style !== 'none';
    body.push(new Table({ width: { size: TEXTW, type: WidthType.DXA }, columnWidths: cw, rows: b.rows.map((r, ri) => new TableRow({
      tableHeader: grid && ri === 0, cantSplit: true,
      children: r.map((c, ci) => new TableCell({ width: { size: cw[ci], type: WidthType.DXA }, borders: grid ? borders : noB,
        margins: { top: 40, bottom: 40, left: 80, right: 80 }, verticalAlign: VerticalAlign.CENTER,
        children: [cellP(c, { bold: grid && ri === 0, center: grid && ri === 0 })] })),
    })) }));
    body.push(P([], { noIndent: true, line: 240 }));
  }
}

// ---------- references ----------
const refParas = cites.map((k, i) => P([new TextRun({ text: `${i + 1}. `, font: FONT, size: PT }), new TextRun({ text: REFS[k], font: FONT, size: PT })], {}));
// ---------- contents ----------
const tocParas = [P([new TextRun({ text: 'CONTENT', font: FONT, size: PT, bold: true })], { align: AlignmentType.CENTER, noIndent: true, after: 240, pb: true })];
for (const e of tocEntries) {
  const pg = TOC[e.text] || '';
  tocParas.push(new Paragraph({
    children: [new TextRun({ text: e.text, font: FONT, size: PT }), new TextRun({ text: `\t${pg}`, font: FONT, size: PT })],
    tabStops: [{ type: TabStopType.RIGHT, position: TEXTW, leader: 'dot' }],
    indent: { left: e.level * 425, hanging: 0 }, spacing: { line: 264 },
  }));
}

fs.writeFileSync('toc_entries.json', JSON.stringify(tocEntries.map((e) => ({ text: e.text, find: e.find || e.text })), null, 1));
fs.writeFileSync('counts_static.json', JSON.stringify(counts));

const doc = new Document({
  creator: 'Omirzak E., Kenebay A., Aralbayev B.', title: TITLE,
  styles: {
    default: { document: { run: { font: FONT, size: PT } } },
    paragraphStyles: [
      { id: 'Heading1', name: 'Heading 1', basedOn: 'Normal', next: 'Normal', run: { font: FONT, size: PT, bold: true, color: '000000' }, paragraph: { spacing: { before: 0, after: 240 }, keepNext: true, outlineLevel: 0 } },
      { id: 'Heading2', name: 'Heading 2', basedOn: 'Normal', next: 'Normal', run: { font: FONT, size: PT, bold: true, color: '000000' }, paragraph: { spacing: { before: 240, after: 240 }, keepNext: true, outlineLevel: 1 } },
      { id: 'Heading3', name: 'Heading 3', basedOn: 'Normal', next: 'Normal', run: { font: FONT, size: PT, bold: true, color: '000000' }, paragraph: { spacing: { before: 240, after: 240 }, keepNext: true, outlineLevel: 2 } },
    ],
  },
  sections: [{
    properties: { page: { size: { width: 11906, height: 16838 }, margin: { top: 1134, bottom: 1134, left: 1701, right: 567, footer: 567 } }, titlePage: true },
    footers: {
      first: new Footer({ children: [new Paragraph('')] }),
      default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER, children: [new TextRun({ children: [PageNumber.CURRENT], font: FONT, size: PT })] })] }),
    },
    children: [...titlePage, ...assignment, ...BODY()],
  }],
});
function BODY() {
  // front matter (before CONTENTS): ABSTRACT, АННОТАЦИЯ, АҢДАТПА; then contents; then the rest
  const out = []; let tocDone = false;
  for (const p of body) {
    if (!tocDone && p.__isNorm) { out.push(...tocParas); tocDone = true; }
    if (p.__isRefs) { out.push(...refParas); continue; }
    out.push(p);
  }
  return out;
}
Packer.toBuffer(doc).then((buf) => { fs.writeFileSync(OUT, buf); console.log('written', OUT, counts); });
