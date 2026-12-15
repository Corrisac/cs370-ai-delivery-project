// Builds the IEEE-style semester project report as a Word file.
//   node report/build_report.js        (run from the repository root, after python report/make_figures.py)
// Output: report/CS370_Semester_Project_Report.docx
// Every page header carries the group stamp, so every table and figure shows the names and CMS IDs (brief 3.3).
const fs = require("fs");
const path = require("path");
const {
  Document, Packer, Paragraph, TextRun, ImageRun, Table, TableRow, TableCell, Header, Footer, AlignmentType,
  WidthType, BorderStyle, SectionType, PageNumber, HeadingLevel, LevelFormat, VerticalAlign, TableLayoutType,
} = require("docx");
// usage: node report/build_report.js [content file] [output .docx]  (defaults: the semester project report)
const C = require(path.resolve(process.argv[2] || path.join(__dirname, "content.js")));

const ROOT = path.resolve(__dirname, "..");
const FONT = "Times New Roman";
const PAGE_W = 12240, MARGIN_LR = 900, GAP = 360;
const COL_W = (PAGE_W - 2 * MARGIN_LR - GAP) / 2;            // 5040 DXA = 3.5 in
const FULL_W = PAGE_W - 2 * MARGIN_LR;                       // 10440 DXA

// ---------------------------------------------------------------- inline markup: **bold**, *italic*, `code`
function runs(text, base = {}) {
  const out = [];
  const re = /(\*\*[^*]+\*\*|(?<![\w*])\*(?=\S)[^*]+?(?<=\S)\*(?!\w)|`[^`]+`)/g;
  let last = 0, m;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(new TextRun({ text: text.slice(last, m.index), font: FONT, ...base }));
    const t = m[0];
    if (t.startsWith("**")) out.push(new TextRun({ ...base, text: t.slice(2, -2), font: FONT, bold: true }));
    else if (t.startsWith("*")) out.push(new TextRun({ ...base, text: t.slice(1, -1), font: FONT, italics: true }));
    else out.push(new TextRun({ text: t.slice(1, -1), font: "Courier New", ...base, size: (base.size || 20) - 2 }));
    last = m.index + t.length;
  }
  if (last < text.length) out.push(new TextRun({ text: text.slice(last), font: FONT, ...base }));
  return out;
}

const para = (text, opt = {}) => new Paragraph({
  children: runs(text, opt.run || {}),
  alignment: opt.align || AlignmentType.JUSTIFIED,
  indent: opt.noIndent ? undefined : { firstLine: 202 },
  spacing: { before: 0, after: opt.after || 0, line: 240 },
  keepNext: !!opt.keepNext,
});

let tableNo = 0, figNo = 0;
const ROMAN = ["", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII", "XIII", "XIV", "XV",
  "XVI", "XVII", "XVIII", "XIX", "XX"];

function table(t, width = COL_W) {
  tableNo += 1;
  const sz = t.size || 15;                                   // 7.5 pt
  const total = t.cols.reduce((a, b) => a + b, 0);
  const cols = t.cols.map(c => Math.round(c / total * width));
  cols[cols.length - 1] += width - cols.reduce((a, b) => a + b, 0);
  const none = { style: BorderStyle.NONE, size: 0, color: "FFFFFF" };
  const rule = (s) => ({ style: BorderStyle.SINGLE, size: s, color: "000000" });
  const align = (i) => (t.align && t.align[i] === "l") ? AlignmentType.LEFT : AlignmentType.CENTER;
  const mk = (cells, r, isHead) => new TableRow({
    cantSplit: true,
    tableHeader: isHead,
    children: cells.map((txt, i) => new TableCell({
      width: { size: cols[i], type: WidthType.DXA },
      margins: { top: 20, bottom: 20, left: 50, right: 50 },
      verticalAlign: VerticalAlign.CENTER,
      borders: {
        top: isHead ? rule(8) : none,
        bottom: isHead ? rule(4) : (r === t.rows.length - 1 ? rule(8) : none),
        left: none, right: none,
      },
      children: [new Paragraph({
        alignment: align(i), spacing: { before: 0, after: 0 },
        keepNext: !!t.note || r < t.rows.length - 1,
        children: runs(String(txt), isHead ? { size: sz, bold: true } : { size: sz }),
      })],
    })),
  });
  const caption = [
    new Paragraph({ alignment: AlignmentType.CENTER, keepNext: true, spacing: { before: 120, after: 0 },
      children: [new TextRun({ text: `TABLE ${ROMAN[tableNo]}`, font: FONT, size: 16, smallCaps: true })] }),
    new Paragraph({ alignment: AlignmentType.CENTER, keepNext: true, spacing: { before: 0, after: 60 },
      children: runs(t.caption, { size: 16, smallCaps: true }) }),
  ];
  const tbl = new Table({
    width: { size: width, type: WidthType.DXA }, columnWidths: cols, layout: TableLayoutType.FIXED,
    alignment: AlignmentType.CENTER,
    rows: [mk(t.head, -1, true), ...t.rows.map((r, i) => mk(r, i, false))],
  });
  const after = [new Paragraph({ spacing: { before: 0, after: t.note ? 0 : 100 }, children: [] })];
  if (t.note) after.unshift(new Paragraph({ alignment: AlignmentType.LEFT, spacing: { before: 30, after: 100 },
    children: runs(t.note, { size: 15 }) }));
  return [...caption, tbl, ...after];
}

function figure(f) {
  figNo += 1;
  const file = path.join(ROOT, f.file);
  const buf = fs.readFileSync(file);
  const w = buf.readUInt32BE(16), h = buf.readUInt32BE(20);      // PNG IHDR
  const width = f.width || 322;                                  // px at 96 dpi; column = 336 px
  return [
    new Paragraph({ alignment: AlignmentType.CENTER, keepNext: true, spacing: { before: 120, after: 40 },
      children: [new ImageRun({ type: "png", data: buf, transformation: { width, height: Math.round(width * h / w) } })] }),
    new Paragraph({ alignment: AlignmentType.JUSTIFIED, spacing: { before: 0, after: 140 },
      children: [new TextRun({ text: `Fig. ${figNo}. `, font: FONT, size: 16 }), ...runs(f.caption, { size: 16 })] }),
  ];
}

const h1 = (n, text) => new Paragraph({
  heading: HeadingLevel.HEADING_1, alignment: AlignmentType.CENTER, keepNext: true,
  spacing: { before: 200, after: 80 },
  children: [new TextRun({ text: n.trim() ? `${n}. ${text}` : text, font: FONT, size: 20, smallCaps: true })],
});
const h2 = (n, text) => new Paragraph({
  heading: HeadingLevel.HEADING_2, keepNext: true, spacing: { before: 120, after: 40 },
  children: [new TextRun({ text: `${n}. ${text}`, font: FONT, size: 20, italics: true })],
});
const bullet = (text) => new Paragraph({
  numbering: { reference: "dots", level: 0 }, alignment: AlignmentType.JUSTIFIED, spacing: { before: 0, after: 0 },
  children: runs(text),
});
const equation = (text) => new Paragraph({
  alignment: AlignmentType.CENTER, spacing: { before: 60, after: 60 }, children: runs(text, { italics: true }),
});

// ---------------------------------------------------------------- render the content blocks
function render(blocks, width) {
  const out = [];
  let h1n = 0, h2n = 0;
  for (const b of blocks) {
    if (b.h1) { h1n += 1; h2n = 0; out.push(h1(b.num || ROMAN[h1n], b.h1)); }
    else if (b.h2) { h2n += 1; out.push(h2(String.fromCharCode(64 + h2n), b.h2)); }
    else if (b.p) out.push(para(b.p, b));
    else if (b.bullets) b.bullets.forEach(x => out.push(bullet(x)));
    else if (b.eq) out.push(equation(b.eq));
    else if (b.table) out.push(...table(b.table, b.full ? width : COL_W));
    else if (b.fig) out.push(...figure(b.fig));
    else if (b.refs) b.refs.forEach((r, i) => out.push(new Paragraph({
      alignment: AlignmentType.JUSTIFIED, spacing: { before: 0, after: 30 },
      indent: { left: 360, hanging: 360 }, children: runs(`[${i + 1}]\t${r}`, { size: 16 }),
      tabStops: [{ type: "left", position: 360 }],
    })));
  }
  return out;
}

const stampHeader = () => new Header({ children: [new Paragraph({
  alignment: AlignmentType.CENTER, spacing: { after: 0 },
  children: [new TextRun({ text: C.stamp, font: FONT, size: 15, color: "444444" })] })] });
const pageFooter = () => new Footer({ children: [new Paragraph({
  alignment: AlignmentType.CENTER, children: [new TextRun({ children: [PageNumber.CURRENT], font: FONT, size: 16 })] })] });

const page = { size: { width: PAGE_W, height: 15840 },
  margin: { top: 1080, bottom: 1080, left: MARGIN_LR, right: MARGIN_LR, header: 500, footer: 500 } };

// title block
const titleBlock = [
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 0, after: 160 },
    children: [new TextRun({ text: C.title, font: FONT, size: 44 })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 0 },
    children: C.authors.flatMap((a, i) => [
      new TextRun({ text: a[0], font: FONT, size: 22 }),
      new TextRun({ text: ` (${a[1]})`, font: FONT, size: 22 }),
      ...(i < C.authors.length - 1 ? [new TextRun({ text: ",   ", font: FONT, size: 22 })] : []),
    ]) }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 240 },
    children: [new TextRun({ text: C.affiliation, font: FONT, size: 18, italics: true })] }),
];

const abstract = [
  new Paragraph({ alignment: AlignmentType.JUSTIFIED, spacing: { after: 80 }, children: [
    new TextRun({ text: "Abstract", font: FONT, size: 18, bold: true, italics: true }),
    new TextRun({ text: "—", font: FONT, size: 18, bold: true }),
    ...runs(C.abstract, { size: 18, bold: true })] }),
  new Paragraph({ alignment: AlignmentType.JUSTIFIED, spacing: { after: 120 }, children: [
    new TextRun({ text: "Index Terms", font: FONT, size: 18, bold: true, italics: true }),
    new TextRun({ text: "—" + C.keywords, font: FONT, size: 18, bold: true })] }),
];

const doc = new Document({
  creator: C.authors.map(a => a[0]).join(", "),
  title: C.title,
  styles: {
    default: { document: { run: { font: FONT, size: 20 } } },
    paragraphStyles: [
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 20, smallCaps: true }, paragraph: { spacing: { before: 200, after: 80 }, keepNext: true, outlineLevel: 0 } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 20, italics: true }, paragraph: { spacing: { before: 120, after: 40 }, keepNext: true, outlineLevel: 1 } },
    ],
  },
  numbering: { config: [{ reference: "dots", levels: [{ level: 0, format: LevelFormat.BULLET, text: "•",
    alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 300, hanging: 180 } } } }] }] },
  sections: [
    { properties: { page }, headers: { default: stampHeader() }, footers: { default: pageFooter() }, children: titleBlock },
    { properties: { page, type: SectionType.CONTINUOUS, column: { count: 2, space: GAP, equalWidth: true } },
      headers: { default: stampHeader() }, footers: { default: pageFooter() },
      children: [...abstract, ...render(C.body, COL_W)] },
    ...(C.appendix && C.appendix.length ? [{ properties: { page, type: SectionType.CONTINUOUS, column: { count: 1 } },
      headers: { default: stampHeader() }, footers: { default: pageFooter() },
      children: render(C.appendix, FULL_W) }] : []),
    { properties: { page, type: SectionType.CONTINUOUS, column: { count: 2, space: GAP, equalWidth: true } },
      headers: { default: stampHeader() }, footers: { default: pageFooter() },
      children: render(C.references, COL_W) },
    // an empty continuous section after the references makes Word balance their two columns
    { properties: { page, type: SectionType.CONTINUOUS, column: { count: 1 } },
      headers: { default: stampHeader() }, footers: { default: pageFooter() },
      children: [new Paragraph({ children: [] })] },
  ],
});

const out = path.resolve(process.argv[3] || path.join(__dirname, "CS370_Semester_Project_Report.docx"));
Packer.toBuffer(doc).then(b => { fs.writeFileSync(out, b); console.log("wrote", out, `(${tableNo} tables, ${figNo} figures)`); });
