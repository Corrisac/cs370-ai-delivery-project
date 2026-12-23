// Builds the semester-project presentation: report/CS370_Semester_Project_Slides.pptx
// Run from the repository root:  node report/build_deck.js            full deck, 23 slides: title, 7 per member, closing picture
//                                node report/build_deck.js --short    3-5 minute technical walkthrough, 7 slides
// Look: the dashboard's dark control-room palette. Motif: our own city map (report/deck/city.png,
// made by make_deck_art.py) pans and zooms between slides with PowerPoint's Morph transition,
// and a lime "van" marker drives along the bottom as the talk progresses.
const fs = require("fs");
const path = require("path");
const pptxgen = require("pptxgenjs");
const JSZip = require(require.resolve("jszip", { paths: [require.resolve("pptxgenjs")] }));

const ROOT = path.resolve(__dirname, "..");
const R = (p) => path.join(ROOT, p);
const SHORT = process.argv.includes("--short");
const PICK = SHORT ? [1, 2, 6, 8, 11, 14, 15] : [1, 2, 3, 3.5, 4, 5, 5.5, 6, 7, 7.5, 8, 9, 10, 11, 11.5, 12, 13, 13.5, 14, 15, 16, 17, 18];
const TOTAL = PICK.length;
const OUT = R(SHORT ? "report/CS370_Walkthrough_Slides.pptx" : "report/CS370_Semester_Project_Slides.pptx");
const STAMP = "Syed Muhammad Ali Jawwad (510557) | Muhammad Aashir Aslam (506616) | Ameer Usman (509042)";

// dashboard palette (ui/style.css)
const K = {
  bg: "0B0C0E", panel: "15171B", line: "2E323A", ink: "ECE9E2", ink2: "A19D94", ink3: "8A867E",
  lime: "D4FF3A", red: "DC3C3D", amber: "FBB315", white: "FFFFFF",
};
const HEAD = "Arial", BODY = "Calibri";
const W = 13.333, H = 7.5, M = 0.6;

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE";
pres.title = "Smart City Delivery Control Tower";
pres.author = "Syed Muhammad Ali Jawwad, Muhammad Aashir Aslam, Ameer Usman";
pres.subject = "CS-370 Artificial Intelligence, Semester Project";
pres.theme = { headFontFace: HEAD, bodyFontFace: BODY };

// ---------- layouts ----------
const footer = [
  { text: { text: STAMP, options: { x: M, y: 7.02, w: 7.6, h: 0.3, fontFace: BODY, fontSize: 10, color: K.ink3, margin: 0, valign: "middle" } } },
];
const slideNum = { x: 12.25, y: 7.02, w: 0.5, h: 0.3, fontFace: BODY, fontSize: 10, color: K.ink3, align: "right", margin: 0 };
pres.defineSlideMaster({
  title: "Title", background: { color: K.bg }, objects: footer, slideNumber: undefined,
});
pres.defineSlideMaster({
  title: "Section", background: { color: K.bg }, objects: footer, slideNumber: slideNum,
});
pres.defineSlideMaster({
  title: "Content", background: { color: K.bg }, slideNumber: slideNum,
  objects: [
    ...footer,
    { placeholder: { options: { name: "kicker", type: "body", x: M, y: 0.32, w: 9, h: 0.32, fontFace: BODY, fontSize: 13,
      bold: true, color: K.lime, charSpacing: 2, margin: 0, valign: "middle", align: "left" }, text: "" } },
    { placeholder: { options: { name: "title", type: "title", x: M, y: 0.66, w: W - 2 * M, h: 0.78, fontFace: HEAD, fontSize: 30,
      bold: true, color: K.ink, margin: 0, valign: "top", align: "left" }, text: "" } },
  ],
});

// ---------- helpers ----------
const pngSize = (f) => { const b = fs.readFileSync(f); return { w: b.readUInt32BE(16), h: b.readUInt32BE(20) }; };
const T = (slide, text, o) => slide.addText(text, { isTextBox: true, margin: 0, fontFace: BODY, color: K.ink, valign: "top", ...o });
let progress = 0;
const seen = new Set();
function addSlide(masterName, sectionTitle) {
  if (!seen.has(sectionTitle)) { seen.add(sectionTitle); pres.addSection({ title: sectionTitle }); }
  return pres.addSlide({ masterName, sectionTitle });
}
let s;
function slide(n, make) { if (PICK.includes(n)) make(); }
// walkthrough notes (--short): about 35 seconds a slide, 4 minutes in all
const SHORT_NOTES = {
  1: "(10 s) After the live demo: how it works inside, in six slides.",
  2: "(35 s) One planner from the OEL, A* with our own heuristic, is reused by all four tasks through plan(start, goals) and cost(a, b). Name each technique and who built it.",
  6: "(40 s) Zero-sum game, van is MAX, rival is MIN, 5 plies, our own seven-feature evaluation. Minimax and Alpha-Beta agree on all 160 searches; pruning saves 63% of nodes, 70% with move ordering. Losses fall from 60% to 20%, but wins do not rise: saved games become draws.",
  8: "(40 s) Each parcel is a (van, slot) variable, each van has a charging variable. MRV plus forward checking needs no backtracking on normal days. On the stress day early mistakes doom a subtree, so min-conflicts wins.",
  11: "(40 s) Structure is ours, tables are counted from 10,000 simulator runs. Exact inference with pgmpy, plus our own rejection sampling. Explaining away: a jam explains the delay, so the van is cleared.",
  14: "(40 s) The control tower combines everything over 40 paired days. CSP scheduling is the big gain. Risk-aware costs change nothing significantly, because the depot sits in the riskiest zone. We report that as it is.",
  15: "(40 s) Four tools, and every argument is checked before a tool runs. The LLM always chose the right tool, but prompt v1 filled in two conditions nobody mentioned and understated the risk by 42%. One added rule fixed it. Then questions.",
};
function shortNotes(n) { if (SHORT && SHORT_NOTES[n]) return SHORT_NOTES[n]; return null; }
function frame(slide, cityPos) {
  // morphing background: same image, same name on every slide, so PowerPoint pans and zooms it
  const [x, y, s, tr] = cityPos;
  slide.addImage({ path: R("report/deck/city.png"), x, y, w: s, h: s, transparency: tr, objectName: "!!city" });
}
function van(slide, x, y, s = 0.2) {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w: s, h: s, rectRadius: 0.04, fill: { color: K.lime }, line: { color: K.lime, width: 0 }, objectName: "!!van" });
}
function progressVan(slide) { progress += 1; van(slide, 8.6 + (progress / TOTAL) * 3.3, 7.085, 0.16); }
function card(slide, x, y, w, h, name, fill = K.panel) {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.1, fill: { color: fill, transparency: fill === K.panel ? 6 : 0 },
    line: { color: fill === K.panel ? K.line : fill, width: 0.75 }, objectName: name });
}
function figure(slide, file, x, y, w, caption, name) {
  const { w: pw, h: ph } = pngSize(R(file));
  const pad = 0.12, iw = w - 2 * pad, ih = iw * ph / pw;
  card(slide, x, y, w, ih + 2 * pad, name + " card", K.white);
  slide.addImage({ path: R(file), x: x + pad, y: y + pad, w: iw, h: ih, objectName: name, altText: caption });
  if (caption) T(slide, caption, { x, y: y + ih + 2 * pad + 0.1, w, h: 0.5, fontSize: 12, color: K.ink2, objectName: name + " caption" });
  return y + ih + 2 * pad;
}
function stat(slide, x, y, w, big, label, name, bigSize = 40) {
  T(slide, big, { x, y, w, h: bigSize / 60, fontFace: HEAD, fontSize: bigSize, bold: true, color: K.lime, objectName: name + " value" });
  T(slide, label, { x, y: y + bigSize / 60 + 0.05, w, h: 0.62, fontSize: 15, color: K.ink2, objectName: name + " label" });
}
function content(sectionTitle, kicker, title, cityPos) {
  const s = addSlide("Content", sectionTitle);
  frame(s, cityPos);
  s.addText(kicker.toUpperCase(), { placeholder: "kicker" });
  s.addText(title, { placeholder: "title" });
  progressVan(s);
  return s;
}
function section(sectionTitle, num, title, sub, cityPos) {
  const s = addSlide("Section", sectionTitle);
  frame(s, cityPos);
  T(s, num, { x: M, y: 1.35, w: 4, h: 1.9, fontFace: HEAD, fontSize: 120, bold: true, color: K.lime, objectName: "!!num" });
  T(s, title, { x: M, y: 3.45, w: 6.2, h: 1.0, fontFace: HEAD, fontSize: 40, bold: true, objectName: "section title" });
  T(s, sub, { x: M, y: 4.55, w: 5.6, h: 1.2, fontSize: 18, color: K.ink2, objectName: "section sub" });
  progress += 1; van(s, cityPos[0] + (11.5 / 22) * cityPos[2] - 0.15, cityPos[1] + (10.5 / 22) * cityPos[2] - 0.15, 0.3);
  return s;
}
const tableOpts = (x, y, w, colW) => ({
  x, y, w, colW, fontFace: BODY, fontSize: 14, color: K.ink, margin: [0.06, 0.1, 0.06, 0.1], valign: "middle",
  border: { type: "solid", pt: 0.75, color: K.line }, fill: { color: K.panel },
});
const th = (t, align = "left") => ({ text: t, options: { bold: true, color: K.lime, fill: { color: "1B1E23" }, align } });
const td = (t, o = {}) => ({ text: String(t), options: o });
const chartText = { catAxisLabelColor: K.ink2, valAxisLabelColor: K.ink2, catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt",
  catAxisLabelFontSize: 13, valAxisLabelFontSize: 12, dataLabelFontFace: "+mn-lt", legendFontFace: "+mn-lt",
  valGridLine: { color: "2E323A", size: 0.5 }, catGridLine: { style: "none" }, catAxisLineShow: false, valAxisLineShow: false };

// ---------- 1. title ----------
slide(1, () => {
s = addSlide("Title", "Opening");
frame(s, [6.9, 0.25, 6.9, 0]);
van(s, 6.9 + (11.5 / 22) * 6.9 - 0.15, 0.25 + (10.5 / 22) * 6.9 - 0.15, 0.3);
T(s, "CS-370 ARTIFICIAL INTELLIGENCE  ·  SEMESTER PROJECT", { x: M, y: 1.0, w: 6, h: 0.35, fontSize: 13, bold: true, color: K.lime, charSpacing: 2 });
T(s, "Smart City Delivery Control Tower", { x: M, y: 1.5, w: 6.0, h: 2.0, fontFace: HEAD, fontSize: 44, bold: true, objectName: "deck title" });
T(s, "Adversarial search, constraint scheduling, Bayesian delay risk and an LLM dispatcher, all on one city",
  { x: M, y: 3.55, w: 5.8, h: 1.0, fontSize: 18, color: K.ink2 });
T(s, [
  { text: "Syed Muhammad Ali Jawwad", options: { bold: true, breakLine: false } }, { text: "   510557", options: { color: K.lime, breakLine: true } },
  { text: "Muhammad Aashir Aslam", options: { bold: true } }, { text: "   506616", options: { color: K.lime, breakLine: true } },
  { text: "Ameer Usman", options: { bold: true } }, { text: "   509042", options: { color: K.lime } },
], { x: M, y: 4.95, w: 5.8, h: 1.2, fontSize: 16, paraSpaceAfter: 6, objectName: "names" });
s.addNotes(shortNotes(1) || "Introduce the team and the idea: one generated city, four AI techniques, one control tower that combines them. The lime square on the map is our depot; the rings are the three delivery stops.");
});

// ---------- 2. overview ----------
slide(2, () => {
s = content("Opening", "Overview", "One city, four AI problems, one control tower", [-1.5, -5.2, 16.5, 90]);
const tasks = [
  ["01", "Rival agent", "Minimax and Alpha-Beta, depth 5, own evaluation function", "60% → 20%", "games lost to the interceptor"],
  ["02", "Fleet scheduling", "CSP: backtracking with MRV and forward checking; min-conflicts", "10 / 10", "stress days solved by min-conflicts"],
  ["03", "Delay risk", "Bayesian network learned from 10,000 simulated trips", "0.42 → 0.20", "belief the van is worn, explained away"],
  ["04", "Control tower", "Day simulation, risk-aware costs, LLM dispatcher with tool checks", "+8.3 pts", "on-time rate from CSP scheduling"],
];
tasks.forEach(([n, name, how, big, lbl], i) => {
  const x = M + i * 3.07, y = 1.75, w = 2.85;
  card(s, x, y, w, 4.85, `task ${n} card`);
  T(s, n, { x: x + 0.3, y: y + 0.3, w: 1.2, h: 0.5, fontFace: HEAD, fontSize: 24, bold: true, color: K.lime });
  T(s, name, { x: x + 0.3, y: y + 0.9, w: w - 0.6, h: 0.45, fontFace: HEAD, fontSize: 20, bold: true });
  T(s, how, { x: x + 0.3, y: y + 1.45, w: w - 0.6, h: 1.3, fontSize: 15, color: K.ink2 });
  T(s, big, { x: x + 0.3, y: y + 3.05, w: w - 0.6, h: 0.6, fontFace: HEAD, fontSize: 28, bold: true, color: K.lime });
  T(s, lbl, { x: x + 0.3, y: y + 3.7, w: w - 0.6, h: 0.8, fontSize: 14, color: K.ink2 });
});
s.addNotes(shortNotes(2) || "Each task reuses the OEL planner (A* with our PTM heuristic). Task 1 is a game against an interceptor, Task 2 schedules the fleet as a CSP, Task 3 learns a delay-risk network, Task 4 runs whole days in a control tower and adds an LLM dispatcher. The numbers are the headline result of each task; we come back to each one.");
});

// ---------- 3. city ----------
slide(3, () => {
s = content("Opening", "The instance", "Our city: 22 × 22 cells, generated from our CMS IDs", [7.05, 1.65, 5.2, 0]);
const facts = [["53", "parcels a day (128 on the stress day)"], ["5 vans", "10 time slots, 1 charging bay"], ["3 stops", "for the van in the rival game"], ["2 tunnels", "shut for maintenance in slots 0, 3, 6, 9"]];
facts.forEach(([b, l], i) => {
  const x = M + (i % 2) * 3.2, y = 1.75 + Math.floor(i / 2) * 1.45;
  stat(s, x, y, 3.0, b, l, `fact ${i}`, 34);
});
card(s, M, 4.75, 6.2, 1.85, "twist card");
T(s, [
  { text: "Our twist: melting ice cream", options: { bold: true, color: K.ink, fontSize: 17, breakLine: true } },
  { text: "Stop 3 is an ice-cream drop. Every move with the ice cream on board adds a melt penalty, so the planner must decide when to deliver it, not only which way to drive.", options: { color: K.ink2, fontSize: 15 } },
], { x: M + 0.3, y: 4.95, w: 5.6, h: 1.5, paraSpaceAfter: 4 });
s.addNotes(shortNotes(3) || "The generator gave three stops; the brief asks for four to six. We kept the generated three and say so in the report, and all code works for any number of stops. The instructor approved the melting ice-cream twist. At our penalty of 1 it adds 51 to the cost; from a penalty of 2 the best plan delivers the ice cream first. Terrain: road 2, grass 5, mud 6, ford 7; tunnel jumps cost 3.");
});

// ---------- 3.5 the OEL planner ----------
slide(3.5, () => {
s = content("Opening", "From the OEL", "The planner every task reuses: A* with our own heuristic", [-6, -7, 20, 90]);
s.addChart(pres.charts.BAR, [{ name: "Nodes expanded", labels: ["UCS (no heuristic)", "Best baseline (Manhattan, tunnel-aware)", "PTM (ours)"], values: [9636, 6337, 3763] }], {
  x: M, y: 1.7, w: 6.6, h: 4.6, barDir: "col", chartColors: ["6A6F79", "6A6F79", K.lime], barGapWidthPct: 55,
  showTitle: true, title: "Mean nodes expanded over 21 cities", titleColor: K.ink, titleFontSize: 15, titleFontFace: "+mn-lt", valAxisMinVal: 0, valAxisMaxVal: 11000,
  showValue: true, dataLabelPosition: "outEnd", dataLabelColor: K.ink, dataLabelFontSize: 14, dataLabelFormatCode: "#,##0",
  showLegend: false, valAxisHidden: true, ...chartText, valGridLine: { style: "none" }, objectName: "heuristics chart" });
T(s, "Best baseline: among the heuristics that never overestimate.", { x: M, y: 6.35, w: 6.6, h: 0.3, fontSize: 12, color: K.ink3 });
card(s, 7.6, 1.75, 5.13, 2.5, "ptm card");
T(s, [
  { text: "PTM: portal tour plus melt", options: { bold: true, color: K.ink, fontSize: 17, breakLine: true } },
  { text: "Solves an easier city exactly: no walls and every cell at the cheapest cost, but with the tunnels, the stop order and the melt penalty kept. It never overestimates, so A* stays optimal.", options: { color: K.ink2, fontSize: 15 } },
], { x: 7.9, y: 1.95, w: 4.55, h: 2.2, paraSpaceAfter: 6 });
stat(s, 7.6, 4.65, 2.5, "−61%", "nodes expanded against UCS", "ucs", 34);
stat(s, 10.3, 4.65, 2.45, "21 / 21", "cities solved at the optimal cost", "opt", 34);
s.addNotes("The OEL gave us BFS, UCS, DLS, IDS, greedy search and A* from scratch. We kept A* with PTM as the planner: the project calls it as plan(start, goals) and cost(a, b). We checked on all 3,056 states that PTM is admissible and consistent. Be honest about time: fewer nodes, but each heuristic call costs more, so its runtime is about the same as UCS (46 against 47 ms); memory falls by about 60%. Plain Manhattan distance overestimates because it does not know the tunnels, and it missed the optimum in 5 of 21 cities.");
});

// ---------- 4. section 01 ----------
slide(4, () => {
s = section("Task 1: Rival agent", "01", "The rival game", "Can our van finish its deliveries while an interceptor hunts it?", [6.4, -1.2, 10, 0]);
s.addNotes(shortNotes(4) || "Task 1 turns delivery into a two-player zero-sum game.");
});

// ---------- 5. game model ----------
slide(5, () => {
s = content("Task 1: Rival agent", "Task 1 · Model", "Van against interceptor: a zero-sum game on the whole city", [-4.5, -9.5, 20, 90]);
card(s, M, 1.75, 5.7, 4.85, "game card");
const rows = [["Players", "our van (MAX) and the rival (MIN), taking turns"], ["Van moves", "N, S, E, W, tunnel jump, wait"], ["Outcome", "win: all 3 stops; loss: caught; draw: fuel or rounds run out"], ["Slips", "with p = 0.27 the van lands on another neighbour and replans"]];
rows.forEach(([a, b], i) => {
  T(s, a, { x: M + 0.3, y: 2.0 + i * 1.1, w: 1.5, h: 0.4, fontSize: 15, bold: true, color: K.lime });
  T(s, b, { x: M + 1.9, y: 2.0 + i * 1.1, w: 3.5, h: 0.9, fontSize: 15 });
});
T(s, "Evaluation function: weighted sum of table lookups", { x: 6.75, y: 1.75, w: 6.0, h: 0.4, fontFace: HEAD, fontSize: 17, bold: true });
s.addTable([
  [th("Feature"), th("Meaning"), th("Weight", "right")],
  [td("delivered"), td("parcels delivered"), td("60", { align: "right" })],
  [td("togo"), td("− cheapest cost of the remaining stops"), td("1.0", { align: "right" })],
  [td("rival"), td("rival’s steps to the van, capped at 6"), td("8", { align: "right" })],
  [td("fuel"), td("fuel left − togo, capped at ±50"), td("0.5", { align: "right" })],
  [td("race"), td("rival’s steps to the van’s next stop − van’s steps"), td("4", { align: "right" })],
  [td("mobility"), td("van moves that are not next to the rival"), td("3", { align: "right" })],
  [td("slip_risk", { bold: true }), td("0.27 × share of neighbours within 2 rival steps"), td("−200", { align: "right", bold: true, color: K.red })],
], { ...tableOpts(6.75, 2.3, 5.98, [1.2, 3.88, 0.9]), rowH: 0.4 });
T(s, "slip_risk was added after every lost game turned out to have a slip in the van’s last two moves.", { x: 6.75, y: 5.85, w: 5.98, h: 0.7, fontSize: 14, color: K.ink2 });
s.addNotes(shortNotes(5) || "We search the whole city so the tunnels and all stops stay in play. Terminal values are +100,000 + fuel − plies for a win and −100,000 + plies for a loss. Weights were tuned by coordinate search on 30 separate tuning games; only one change survived.");
});

// ---------- 5.5 pruning ----------
slide(5.5, () => {
s = content("Task 1: Rival agent", "Task 1 · Alpha-Beta", "Same move as Minimax, for a fraction of the work", [-1, -9, 20, 90]);
const depths = ["1", "2", "3", "4", "5", "6", "7", "8"];
s.addChart(pres.charts.LINE, [
  { name: "Minimax", labels: depths, values: [5.45, 16.75, 65.45, 142.4, 476.15, 1357.45, 5181.25, 11267.9] },
  { name: "Alpha-Beta", labels: depths, values: [5.45, 13.3, 37.5, 66.1, 176.45, 333.05, 816.6, 1405.25] },
  { name: "Alpha-Beta + move ordering", labels: depths, values: [5.45, 11.85, 34.15, 56.4, 145.1, 246.15, 611.9, 994.4] },
], { x: M, y: 1.7, w: 7.8, h: 4.75, chartColors: [K.red, K.amber, K.lime], lineSize: 2.5, lineDataSymbolSize: 7,
  valAxisLogScaleBase: 10, valAxisMinVal: 1, valAxisMaxVal: 100000, valAxisLabelFormatCode: "#,##0",
  showCatAxisTitle: true, catAxisTitle: "Search depth (plies)", catAxisTitleColor: K.ink2, catAxisTitleFontSize: 13, catAxisTitleFontFace: "+mn-lt",
  showValAxisTitle: true, valAxisTitle: "Nodes per move (log scale)", valAxisTitleColor: K.ink2, valAxisTitleFontSize: 13, valAxisTitleFontFace: "+mn-lt",
  showLegend: true, legendPos: "t", legendColor: K.ink2, legendFontSize: 13, ...chartText, objectName: "pruning chart" });
T(s, "Mean over 20 mid-game positions.", { x: M, y: 6.5, w: 7.8, h: 0.3, fontSize: 12, color: K.ink3 });
stat(s, 8.95, 1.85, 3.8, "160 / 160", "searches with the same value and the same move as Minimax", "same");
stat(s, 8.95, 3.45, 3.8, "70%", "of nodes pruned at depth 5, the depth we play, with move ordering", "p5");
stat(s, 8.95, 5.05, 3.8, "91%", "pruned at depth 8: pruning grows with depth", "p8");
s.addNotes("Alpha-Beta skips branches that cannot change the answer, so it must return exactly what Minimax returns; we checked that in 8 depths times 20 positions. Move ordering means trying the best-looking move first, which gives tighter bounds earlier. At depth 5 it goes from 476 nodes to 145. The tree is small because the rival is forced to wait on half of its turns.");
});

// ---------- 6. results ----------
slide(6, () => {
s = content("Task 1: Rival agent", "Task 1 · Results", "Looking ahead cuts the van’s losses to a third", [-7.5, -4.5, 20, 90]);
const pol = ["OEL route, ignores rival", "Alpha-Beta depth 1", "Alpha-Beta depth 3", "Alpha-Beta depth 5", "Depth 5 vs searching rival"];
s.addChart(pres.charts.BAR, [
  { name: "Win", labels: pol, values: [35, 7, 23, 45, 25] },
  { name: "Draw", labels: pol, values: [5, 48, 47, 35, 60] },
  { name: "Loss", labels: pol, values: [60, 45, 30, 20, 15] },
], { x: M, y: 1.7, w: 7.7, h: 4.95, barDir: "bar", barGrouping: "percentStacked", barGapWidthPct: 45,
  chartColors: [K.lime, "9A9FA8", K.red], catAxisOrientation: "maxMin", valAxisHidden: true,
  showValue: true, dataLabelPosition: "ctr", dataLabelColor: K.bg, dataLabelFontSize: 12, dataLabelFormatCode: '0"%"',
  showLegend: true, legendPos: "t", legendColor: K.ink2, legendFontSize: 13, ...chartText,
  valGridLine: { style: "none" }, objectName: "games chart" });
T(s, "60 test games per policy; 95% Wilson intervals in the report.", { x: M, y: 6.62, w: 7.7, h: 0.3, fontSize: 11, color: K.ink3 });
stat(s, 8.85, 1.85, 3.9, "60% → 20%", "games lost: plain OEL route vs depth-5 Alpha-Beta", "loss");
if (SHORT) {
  stat(s, 8.85, 3.45, 3.9, "70%", "of Minimax nodes pruned at depth 5 with move ordering", "pruned");
  stat(s, 8.85, 5.05, 3.9, "160 / 160", "searches where Minimax and Alpha-Beta chose the same move", "agree");
} else {
  stat(s, 8.85, 3.45, 3.9, "5% → 35%", "games drawn: most saved games end as draws", "draws");
  stat(s, 8.85, 5.05, 3.9, "35% → 45%", "games won: not a significant rise", "wins");
}
s.addNotes(shortNotes(6) || "Depth 1 wins only 7% and still loses 45%. Depth 5 loses 20% against 60% for the OEL route, and those two intervals do not overlap. Wins do not rise significantly (45% against 35%): most saved games end as draws, because dodging burns fuel. The depth-5 bar uses the first weights; the tuned weights win 33% and lose 22%. Against a rival that also searches, most games become draws. At depth 8 pruning reaches 91%. The van replanned about 19 times a game after slips.");
});

// ---------- 7. section 02 ----------
slide(7, () => {
s = section("Task 2: Fleet scheduling", "02", "Scheduling the fleet", "Which van carries which parcel, in which slot, without breaking a rule?", [6.4, -3.2, 11, 0]);
s.addNotes(shortNotes(7) || "Task 2 is a constraint satisfaction problem.");
});

// ---------- 7.5 CSP model ----------
slide(7.5, () => {
s = content("Task 2: Fleet scheduling", "Task 2 · Model", "The day as a constraint satisfaction problem", [-3, -4, 18, 90]);
card(s, M, 1.75, 4.6, 4.85, "variables card");
T(s, "Variables", { x: M + 0.3, y: 1.95, w: 4.0, h: 0.4, fontFace: HEAD, fontSize: 18, bold: true });
stat(s, M + 0.3, 2.55, 4.0, "53", "parcels: which van and slot? 5 × 10 = 50 values each", "parcel vars", 34);
stat(s, M + 0.3, 3.9, 4.0, "5", "vans: which slot to charge in? 10 values each", "van vars", 34);
stat(s, M + 0.3, 5.25, 4.0, "58", "variables on a daily day, 133 on the stress day", "all vars", 34);
s.addTable([
  [th("Constraint"), th("Rule")],
  [td("Time window", { bold: true }), td("the slot lies in the parcel’s 3-slot window")],
  [td("Capability", { bold: true }), td("cold-chain: vans 2 and 4; hazmat: vans 3 and 4")],
  [td("Capacity", { bold: true }), td("at most 7 parcels in one trip")],
  [td("Travel time", { bold: true }), td("tour ≤ 200 a trip; ≤ 500 on each battery charge")],
  [td("Depot", { bold: true }), td("one charging bay; no trip while charging")],
  [td("Tunnels (our twist)", { bold: true, color: K.lime }), td("shut in slots 0, 3, 6 and 9, so tours can cost more")],
], { ...tableOpts(5.55, 1.75, 7.18, [2.2, 4.98]), rowH: 0.58 });
T(s, "Tour costs come from the OEL planner. Trips have at most 7 stops, so each tour is solved exactly.", { x: 5.55, y: 6.0, w: 7.18, h: 0.6, fontSize: 14, color: K.ink2 });
s.addNotes("One variable per parcel whose value is a pair (van, slot), and one charging variable per van. The first two constraints are unary, so they shrink the domains before the search starts. Capacity and travel time only get worse when a parcel is added, which is what makes forward checking sound. Every tour is solved exactly with Held-Karp on costs from A*. Budgets of 200 and 500 are our settings: any single parcel fits in any slot, and the stress day is neither trivial nor impossible.");
});

// ---------- 8. CSP results ----------
slide(8, () => {
s = content("Task 2: Fleet scheduling", "Task 2 · CSP", "Two kinds of day, two winning solvers", [-9, -1.5, 18, 90]);
T(s, !SHORT ? "Every method gets the same ten days. Backtracking tries the van and slot that add the least cost first; min-conflicts starts from a greedy plan and repairs one broken variable at a time." : "Variables: each parcel → (van, slot); each van → a charging slot.  Constraints: time window, capability, capacity ≤ 7, trip ≤ 200, battery ≤ 500, one charger, tunnels shut in maintenance slots.",
  { x: M, y: 1.62, w: 12.1, h: 0.62, fontSize: 15, color: K.ink2 });
s.addTable([
  [th("Method"), th("Daily: assignments", "right"), th("Daily: route cost", "right"), th("Stress: days solved", "right"), th("Stress: time (s)", "right")],
  [td("Backtracking"), td("250", { align: "right" }), td("3,189", { align: "right" }), td("0 / 10", { align: "right" }), td("limit", { align: "right", color: K.ink3 })],
  [td("+ MRV"), td("112", { align: "right" }), td("2,374", { align: "right" }), td("0 / 10", { align: "right" }), td("limit", { align: "right", color: K.ink3 })],
  [td("+ forward checking"), td("58", { align: "right" }), td("2,543", { align: "right" }), td("0 / 10", { align: "right" }), td("15.6", { align: "right" })],
  [td("+ MRV + forward checking", { bold: true }), td("58", { align: "right", bold: true, color: K.lime }), td("2,284", { align: "right", bold: true, color: K.lime }), td("1 / 10", { align: "right" }), td("11.1", { align: "right" })],
  [td("Min-conflicts", { bold: true }), td("18", { align: "right" }), td("3,328", { align: "right" }), td("10 / 10", { align: "right", bold: true, color: K.lime }), td("4.4", { align: "right", bold: true, color: K.lime })],
], { ...tableOpts(M, 2.45, 8.1, [2.7, 1.35, 1.35, 1.35, 1.35]), rowH: 0.55 });
T(s, "Daily: 53 parcels, 58 variables. Stress: 128 parcels. Mean over 10 days; limit = 20,000 assignments.", { x: M, y: 5.88, w: 8.1, h: 0.5, fontSize: 12, color: K.ink3 });
stat(s, 9.2, 2.45, 3.5, "58 for 58", "assignments for 58 variables: no backtracking at all", "nobt");
stat(s, 9.2, 4.2, 3.5, "10 / 10", "stress days solved by min-conflicts; backtracking manages 1", "mc");
s.addNotes(shortNotes(8) || "On a daily day MRV with forward checking never backs up: 58 assignments for 58 variables, and it also finds cheaper schedules because value ordering tries the cheapest tour first. On the stress day an early bad choice dooms a whole subtree, so backtracking runs out of budget; min-conflicts repairs any variable at any time and solves every day in about 4 seconds, at a higher cost. Every schedule is re-checked by an independent checker.");
});

// ---------- 9. schedule figures ----------
slide(9, () => {
s = content("Task 2: Fleet scheduling", "Task 2 · Schedules", "A solved day, and how min-conflicts gets there", [-2, -8, 18, 90]);
figure(s, "results/project/T2_schedule_daily.png", M, 1.75, 7.4, "Day 0: parcels and tour cost per trip, charging slots, and the maintenance slots (*) without tunnels.", "schedule fig");
figure(s, "results/project/T2_min_conflicts.png", 8.35, 1.75, 4.38, "Conflicted variables per step: about 25 steps on a daily day, about 1,900 on the stress day.", "mc fig");
s.addNotes(shortNotes(9) || "Left: the backtracking schedule for day 0. Each van makes one trip per slot; van 2 carries cold-chain parcels and van 3 hazmat. Right: min-conflicts on the same day. The stress line climbs out of several plateaus before it reaches zero.");
});

// ---------- 10. section 03 ----------
slide(10, () => {
s = section("Task 3: Delay risk", "03", "Predicting delays", "How likely is a late delivery, and should it change the route?", [6.4, -0.4, 9, 0]);
s.addNotes(shortNotes(10) || "Task 3 builds a Bayesian network for delivery delay.");
});

// ---------- 11. network ----------
slide(11, () => {
s = content("Task 3: Delay risk", "Task 3 · Bayesian network", "A network learned from the simulator, which explains away", [-6, -10, 20, 90]);
const yEnd = figure(s, "results/project/T3_network.png", M, 1.75, 6.2, "", "network fig");
T(s, "7 nodes, 8 edges; orange: our two extra causes. Tables learned by counting 10,000 simulated trips with add-one smoothing.", { x: M, y: yEnd + 0.1, w: 6.2, h: 0.6, fontSize: 12, color: K.ink2 });
T(s, "Is the van worn?  (Q4)", { x: 7.3, y: 1.75, w: 5.4, h: 0.4, fontFace: HEAD, fontSize: 17, bold: true });
const steps = [["0.205", "prior: no evidence"], ["0.418", "after seeing a delay"], ["0.203", "… and congestion was high"]];
steps.forEach(([v, l], i) => {
  const y = 2.35 + i * 1.3;
  card(s, 7.3, y, 5.4, 1.0, `q4 step ${i}`);
  T(s, v, { x: 7.6, y: y + 0.18, w: 1.7, h: 0.65, fontFace: HEAD, fontSize: 30, bold: true, color: i === 1 ? K.amber : K.lime, valign: "middle" });
  T(s, l, { x: 9.4, y: y + 0.18, w: 3.1, h: 0.65, fontSize: 15, color: K.ink2, valign: "middle" });
});
T(s, "A jammed road already explains the delay, so the belief that the van is worn falls back to its prior.", { x: 7.3, y: 6.25, w: 5.4, h: 0.6, fontSize: 14, color: K.ink2 });
s.addNotes(shortNotes(11) || "The simulator draws congestion from a numeric traffic score and lateness from travel time; the network never sees those formulas, it learns them. Vehicle condition and congestion are independent parents of delay: the v-structure that produces explaining away. A dispatcher should not send a van to the workshop for being late on a jammed day.");
});

// ---------- 11.5 inference ----------
slide(11.5, () => {
s = content("Task 3: Delay risk", "Task 3 · Inference", "Our own sampling agrees with exact inference", [-8, -7.5, 20, 90]);
const R1 = { align: "right" };
s.addTable([
  [th("Question to the network"), th("Exact", "right"), th("Error, 1,000", "right"), th("Error, 100,000", "right"), th("Kept", "right")],
  [td("Late, given rain and rush hour?"), td("0.468", R1), td("0.035", R1), td("0.002", R1), td("9%", R1)],
  [td("Late, given an event in the centre?"), td("0.718", R1), td("0.041", R1), td("0.005", R1), td("7%", R1)],
  [td("Event, given a jam outside rush hour?"), td("0.917", R1), td("0.030", R1), td("0.005", R1), td("3%", R1)],
  [td("Worn van, given a late delivery?"), td("0.418", R1), td("0.025", R1), td("0.001", R1), td("25%", R1)],
  [td("Worn van, given late and a jam?"), td("0.203", R1), td("0.035", R1), td("0.003", R1), td("10%", R1)],
  [td("Late, given the worst case?"), td("0.980", R1), td("0.020", R1), td("0.007", R1), td("0.2%", { align: "right", bold: true, color: K.red })],
], { ...tableOpts(M, 1.75, 8.3, [3.7, 0.95, 1.3, 1.45, 0.9]), rowH: 0.56 });
T(s, "Error: mean absolute difference from exact, for 1,000 and 100,000 samples. Kept: samples that match the evidence. Worst case: storm, rush hour, centre, worn van.", { x: M, y: 5.95, w: 8.3, h: 0.6, fontSize: 12, color: K.ink3 });
stat(s, 9.4, 1.85, 3.35, "0.014", "largest error in any run at 100,000 samples", "maxerr");
stat(s, 9.4, 3.45, 3.35, "100× → 10×", "100 times the samples, about a tenth of the error", "rate", 34);
stat(s, 9.4, 4.95, 3.35, "0.2%", "of samples kept for the rarest evidence: the method’s weak spot", "rare");
s.addNotes("Exact answers use variable elimination from pgmpy, as the brief allows; rejection sampling is our own code. It draws full samples from the network and throws away those that disagree with the evidence. What sets the error is how many samples survive. In the worst case 1,000 samples keep fewer than 2, so its small error there is luck: the true answer is close to 1. Likelihood weighting would suit rare evidence better.");
});

// ---------- 12. route change ----------
slide(12, () => {
s = content("Task 3: Delay risk", "Task 3 · Risk-aware routing", "Risk changes the route only where zones differ", [-10.5, -6, 20, 90]);
figure(s, "results/project/T3_route_change.png", M, 1.62, 4.95, "", "route fig");
T(s, "Trip (0, 7) → (20, 8) under rush hour with an event in the centre. Each cell’s cost becomes c · (1 + 1.2 · P(delay)).", { x: 5.85, y: 1.75, w: 6.9, h: 0.7, fontSize: 15, color: K.ink2 });
[["Plain route", "15", "107", "17.6", K.red], ["Risk-aware route", "0", "111", "9.1", K.lime]].forEach(([n, cells, cost, del, col], i) => {
  const x = 5.85 + i * 3.5;
  card(s, x, 2.65, 3.3, 2.4, `${n} card`);
  T(s, n, { x: x + 0.25, y: 2.8, w: 2.8, h: 0.4, fontFace: HEAD, fontSize: 17, bold: true, color: col });
  T(s, [
    { text: cells, options: { bold: true, fontSize: 20, breakLine: false } }, { text: "  centre cells", options: { color: K.ink2, breakLine: true } },
    { text: cost, options: { bold: true, fontSize: 20 } }, { text: "  route cost", options: { color: K.ink2, breakLine: true } },
    { text: del, options: { bold: true, fontSize: 20 } }, { text: "  expected delayed cells", options: { color: K.ink2 } },
  ], { x: x + 0.25, y: 3.3, w: 2.9, h: 1.6, fontSize: 15, paraSpaceAfter: 4 });
});
stat(s, 5.85, 5.3, 3.3, "+3.7%", "route cost", "cost up", 32);
stat(s, 9.35, 5.3, 3.3, "−48%", "expected delayed cells", "delay down", 32);
s.addNotes(shortNotes(12) || "Under a storm with a worn van every cell scales by the same factor, so no route moves. With rush hour and a centre event, 192 of 520 cross-town legs change. Rejection sampling matches exact inference to within 0.014 in every repeat at 100,000 samples; error is set by how many samples are accepted, so rare evidence needs likelihood weighting.");
});

// ---------- 13. section 04 ----------
slide(13, () => {
s = section("Task 4: Control tower", "04", "The control tower", "Run whole days with every part together, and let a person ask in plain words", [6.5, 0.2, 8, 0]);
s.addNotes(shortNotes(13) || "Task 4 joins everything: the planner, the CSP and the risk network, in a simulated day with disruptions.");
});

// ---------- 13.5 how a day runs ----------
slide(13.5, () => {
s = content("Task 4: Control tower", "Task 4 · Simulation", "One simulated day, from schedule to street", [-7, -8, 20, 90]);
const day = [["Schedule", "Give 53 parcels to 5 vans and 10 slots."],
  ["Drive", "Vans move cell by cell. A slip (27%) sends the van to another neighbour and it replans."],
  ["Get chased", "Rivals hunt the nearest van at half speed and hold a caught van."],
  ["Get disrupted", "Slot 2: rival swarm. Slot 4: van 1 breaks down. Slot 7: rush parcel."],
  ["Reschedule", "After each disruption the CSP solves again for every undelivered parcel."]];
day.forEach(([h, b], i) => {
  const y = 1.75 + i * 0.98;
  T(s, String(i + 1), { x: M, y, w: 0.6, h: 0.55, fontFace: HEAD, fontSize: 26, bold: true, color: K.lime });
  T(s, h, { x: M + 0.75, y, w: 5.6, h: 0.35, fontFace: HEAD, fontSize: 17, bold: true });
  T(s, b, { x: M + 0.75, y: y + 0.37, w: 5.7, h: 0.55, fontSize: 14, color: K.ink2 });
});
const dash = pngSize(R("report/deck/dashboard.png")), dw = 5.35;
s.addImage({ path: R("report/deck/dashboard.png"), x: 7.38, y: 1.65, w: dw, h: dw * dash.h / dash.w, objectName: "dashboard", altText: "Dashboard replaying day 0, slot 3" });
T(s, "Our dashboard replaying day 0, slot 3: red diamonds are rivals.", { x: 7.38, y: 1.65 + dw * dash.h / dash.w + 0.06, w: dw, h: 0.3, fontSize: 12, color: K.ink2 });
s.addNotes("This is where the live demo fits. Three configurations run on exactly the same days: C0 is the OEL planner with greedy packing, C1 adds the CSP, C2 adds risk-aware costs. Weather, events, delays and slips come from the day number, so differences come from the planning, not from luck. On time means the window first promised to the customer, so rescheduling cannot hide a late parcel. In 40 days, 316 of 320 schedules were solved; in the other 4 the tower used the best attempt.");
});

// ---------- 14. configurations ----------
slide(14, () => {
s = content("Task 4: Control tower", "Task 4 · Configurations", "Scheduling with the CSP is the large gain", [-3, -11, 20, 90]);
const cfg = ["C0 greedy", "C1 + CSP", "C2 + risk"];
const small = (title, values, fmt, x, max) => s.addChart(pres.charts.BAR, [{ name: title, labels: cfg, values }], {
  x, y: 1.75, w: 3.9, h: 4.3, barDir: "col", chartColors: ["4A4E57", K.lime, K.lime], invertedColors: undefined, barGapWidthPct: 55,
  showTitle: true, title, titleColor: K.ink, titleFontSize: 15, titleFontFace: "+mn-lt", valAxisMinVal: 0, valAxisMaxVal: max,
  showValue: true, dataLabelPosition: "outEnd", dataLabelColor: K.ink, dataLabelFontSize: 14, dataLabelFormatCode: fmt,
  showLegend: false, valAxisHidden: true, ...chartText, valGridLine: { style: "none" }, objectName: title + " chart",
});
small("On-time rate", [0.589, 0.672, 0.659], "0.0%", M, 0.9);
small("Total route cost", [6450, 4310, 4351], "#,##0", 4.7, 7800);
T(s, "Mean of 40 days. 95% intervals: on-time about ±4 points, cost ±160 to ±190.", { x: M, y: 6.15, w: 8.0, h: 0.4, fontSize: 12, color: K.ink3 });
card(s, 8.95, 1.75, 3.78, 4.75, "diff card");
T(s, "Paired over the same 40 days", { x: 9.2, y: 1.95, w: 3.3, h: 0.4, fontFace: HEAD, fontSize: 15, bold: true });
stat(s, 9.2, 2.5, 3.3, "+8.3 pts", "on-time, C1 − C0 (p < 0.001)", "d1", 30);
stat(s, 9.2, 3.75, 3.3, "−2,140", "route cost, C1 − C0 (p < 0.001)", "d2", 30);
stat(s, 9.2, 5.0, 3.3, "n.s.", "C2 − C1 on every metric and in every zone", "d3", 30);
s.addNotes(shortNotes(14) || "C0 packs vans without checking trip length or battery, so trips wait for a charge 15 times a day and 7 parcels go undelivered. C1 schedules with the CSP: 3.5 waits, 3.7 undelivered, a third less driving; only the number of late parcels does not change significantly. C2 adds risk-aware costs: every interval against C1 includes zero. Our depot sits in the riskiest zone, so every trip starts and ends there and risk rarely changes short routes.");
});

// ---------- 15. dispatcher ----------
slide(15, () => {
s = content("Task 4: Control tower", "Task 4 · LLM dispatcher", "Right tool every time, but once it filled in what nobody said", [-12, -3.5, 20, 90]);
s.addTable([
  [th("Dispatcher"), th("Correct", "right"), th("Invented", "right"), th("Assumed", "right"), th("Blocked", "right")],
  [td("Keyword rules (no LLM)"), td("10 / 10", { align: "right" }), td("0", { align: "right" }), td("0", { align: "right" }), td("2", { align: "right" })],
  [td("LLM, prompt v1"), td("10 / 10", { align: "right" }), td("0", { align: "right" }), td("1", { align: "right", bold: true, color: K.red }), td("0", { align: "right" })],
  [td("LLM, prompt v2", { bold: true }), td("10 / 10", { align: "right", bold: true, color: K.lime }), td("0", { align: "right" }), td("0", { align: "right", bold: true, color: K.lime }), td("0", { align: "right" })],
], { ...tableOpts(M, 1.75, 7.2, [2.8, 1.1, 1.1, 1.1, 1.1]), rowH: 0.55 });
T(s, "Groq gpt-oss-120b calls four tools: plan_route, simulate, reschedule, query_risk. Every call is checked for unknown or missing arguments, types and allowed values before it runs.",
  { x: M, y: 4.2, w: 7.2, h: 1.0, fontSize: 15, color: K.ink2 });
T(s, "Prompt v2 rule: leave out any optional value the user did not mention, so the model averages over it.", { x: M, y: 5.35, w: 7.2, h: 0.8, fontSize: 15, color: K.ink });
card(s, 8.3, 1.75, 4.43, 4.75, "failure card");
T(s, "42%", { x: 8.6, y: 1.95, w: 3.8, h: 1.3, fontFace: HEAD, fontSize: 72, bold: true, color: K.red });
T(s, "risk understated in test 3 with prompt v1", { x: 8.6, y: 3.3, w: 3.8, h: 0.7, fontSize: 16, bold: true });
T(s, "It set public_event = false and vehicle_worn = false, which the user never said. P(delay) fell from 0.391 to 0.225. The values were legal, so only our test judge caught it.",
  { x: 8.6, y: 4.05, w: 3.85, h: 2.3, fontSize: 14, color: K.ink2 });
s.addNotes(shortNotes(15) || "Ten test requests: plain routes, 'east corridor' mapped to a zone, a breakdown to reschedule, impossible requests (van 7, stop 5) which must be refused. Invented means a value with no basis; assumed means a legal value for something the user did not mention. The v1 slip happened in all three runs that left the rule to the prompt; in a fourth run the tool descriptions also carried the rule, and v1 did not slip. v2 never did. The rule dispatcher is a fallback when no API key is available.");
});

// ---------- 16. ethics ----------
slide(16, () => {
s = addSlide("Content", "Closing");
frame(s, [1, -12.5, 20, 90]);
s.addText("ETHICS", { placeholder: "kicker" });
s.addText("Who is affected when the system is wrong", { placeholder: "title" });
progressVan(s);
[["If the risk model delays neighbourhoods", "Residents and shops in “risky” zones get later, costlier deliveries; drivers are sent on longer detours. A learned risk map can feed on itself.",
  ["Risk only multiplies cost: no zone or parcel is ever refused", "On-time is judged on the window promised to the customer", "On-time rate reported per zone; λ is a visible setting"]],
 ["If the dispatcher is confidently wrong", "The dispatcher acts on a fluent answer and customers bear the result. Our v1 prompt reported 42% lower risk with no warning.",
  ["Every tool call is checked before it runs", "The dashboard shows the exact tool, arguments and any assumption", "The model refuses impossible requests; a person decides"]]].forEach(([head, who, safe], i) => {
  const x = M + i * 6.15, w = 5.95;
  card(s, x, 1.75, w, 4.85, `ethics ${i}`);
  T(s, head, { x: x + 0.3, y: 1.95, w: w - 0.6, h: 0.45, fontFace: HEAD, fontSize: 18, bold: true, color: i ? K.red : K.amber });
  T(s, who, { x: x + 0.3, y: 2.5, w: w - 0.6, h: 1.25, fontSize: 15, color: K.ink2 });
  T(s, "Our safeguards", { x: x + 0.3, y: 3.85, w: w - 0.6, h: 0.35, fontSize: 14, bold: true, color: K.lime });
  T(s, safe.map((t, j) => ({ text: t, options: { bullet: true, breakLine: j < safe.length - 1 } })), { x: x + 0.3, y: 4.25, w: w - 0.6, h: 2.2, fontSize: 15, paraSpaceAfter: 6 });
});
s.addNotes(shortNotes(16) || "In our city the riskiest zone is the centre. A real system would learn risk from history, and zones with heavy traffic or past delays are often dense or poorer areas. We found no on-time benefit from C2 in any zone, which argues against deploying risk routing that moves burden without a measured gain. For the dispatcher, the tools only compute and report; without a key the rule dispatcher takes over rather than failing silently. Requests go to a third-party API, which is fine for a synthetic city but not for real customer addresses.");
});

// ---------- 17. takeaways ----------
slide(17, () => {
s = content("Closing", "Conclusion", "What we learned, and what we would change", [-5, -2, 20, 90]);
const take = [["Lookahead pays", "Depth-5 search cut losses from 60% to 20%, mostly by turning them into draws."],
  ["Pick the solver for the day", "MRV + forward checking for normal days, min-conflicts under stress."],
  ["Learn the tables from data", "The network recovered the simulator and showed explaining away."],
  ["Test the LLM, not just the tools", "Its one real failure was a confident assumption, caught only by our tests."]];
take.forEach(([h, b], i) => {
  const y = 1.75 + i * 1.2;
  T(s, String(i + 1), { x: M, y, w: 0.6, h: 0.6, fontFace: HEAD, fontSize: 28, bold: true, color: K.lime });
  T(s, h, { x: M + 0.75, y, w: 6.3, h: 0.4, fontFace: HEAD, fontSize: 18, bold: true });
  T(s, b, { x: M + 0.75, y: y + 0.42, w: 6.3, h: 0.7, fontSize: 15, color: K.ink2 });
});
card(s, 8.0, 1.75, 4.73, 4.85, "limits card");
T(s, "Limitations", { x: 8.3, y: 1.95, w: 4.1, h: 0.4, fontFace: HEAD, fontSize: 18, bold: true });
const lim = ["Slips are in the evaluation, not the tree (expectiminimax would cost ~4×)", "30 tuning games cannot separate close weights", "Min-conflicts finds a schedule, not a cheap one", "One generated city and 40 simulated days"];
T(s, lim.map((t, j) => ({ text: t, options: { bullet: true, breakLine: j < lim.length - 1 } })), { x: 8.3, y: 2.5, w: 4.15, h: 3.9, fontSize: 15, color: K.ink2, paraSpaceAfter: 8 });
s.addNotes(shortNotes(17) || "Close the argument: one reused planner carried four very different techniques. Mention the limitations honestly; they are also in the report.");
});

// ---------- 18. closing picture ----------
slide(18, () => {
s = addSlide("Title", "Closing");
frame(s, [-4, -6, 20, 90]);
const nap = pngSize(R("report/deck/napoleon.png")), nw = H * nap.w / nap.h;
s.addImage({ path: R("report/deck/napoleon.png"), x: W - nw, y: 0, w: nw, h: H, objectName: "napoleon", altText: "Painting of Napoleon on a rearing horse, crossing the Alps" });
T(s, "THANK YOU", { x: M, y: 2.3, w: 6, h: 0.35, fontSize: 13, bold: true, color: K.lime, charSpacing: 2 });
T(s, "Questions?", { x: M, y: 2.8, w: 6.0, h: 1.2, fontFace: HEAD, fontSize: 54, bold: true, objectName: "deck title" });
van(s, M, 4.4, 0.3);
s.addNotes("Painting: Jacques-Louis David, Napoleon Crossing the Alps. If asked to change a parameter at the viva, put it in OVERRIDES in settings.py and rerun; all four tasks and the dashboard pick it up. Changed runs go to results_viva/.");
});

// ---------- write, then add Morph transitions ----------
const MORPH = '<mc:AlternateContent xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006">' +
  '<mc:Choice xmlns:p159="http://schemas.microsoft.com/office/powerpoint/2015/09/main" Requires="p159">' +
  '<p:transition spd="slow" xmlns:p14="http://schemas.microsoft.com/office/powerpoint/2010/main" p14:dur="1400"><p159:morph option="byObject"/></p:transition>' +
  '</mc:Choice><mc:Fallback><p:transition spd="slow"><p:fade/></p:transition></mc:Fallback></mc:AlternateContent>';
(async () => {
  await pres.writeFile({ fileName: OUT });
  const zip = await JSZip.loadAsync(fs.readFileSync(OUT));
  const slides = Object.keys(zip.files).filter((f) => /^ppt\/slides\/slide\d+\.xml$/.test(f));
  for (const f of slides) {
    let xml = await zip.file(f).async("string");
    if (xml.includes("<p:transition")) continue;
    xml = xml.includes("</p:clrMapOvr>") ? xml.replace("</p:clrMapOvr>", "</p:clrMapOvr>" + MORPH) : xml.replace("</p:sld>", MORPH + "</p:sld>");
    zip.file(f, xml);
  }
  // copy into a fresh zip without folder entries (cloud co-editing has refused files that have them)
  const clean = new JSZip();
  for (const [name, entry] of Object.entries(zip.files)) if (!entry.dir) clean.file(name, await entry.async("nodebuffer"), { createFolders: false });
  fs.writeFileSync(OUT, await clean.generateAsync({ type: "nodebuffer", compression: "DEFLATE" }));
  console.log(`wrote ${OUT} (${slides.length} slides, Morph on each)`);
})();
