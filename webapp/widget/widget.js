// iPhone widget of the VM monitor: submissions per cut-off, next run, submitted price curve. Dark in both modes.
// Data: widget.json of the GitHub Pages site (webapp/build_data.py); the full data.js is the backup.
const SITE = "https://tejachilakala.github.io/A-Real-Time-Day-Ahead-Electricity-Price-Forecasting-Challenge/";
const settingsOf = ctx => ctx.settings ?? Object.fromEntries(Object.entries(widget.settings).map(([key, s]) => [key, s.default]));
const MODEL = { Ensemble: "ensemble", SQRA: "sqra", NN: "nn" };
const FULL = { maxWidth: "infinity", maxHeight: "infinity" }, LEFT = { maxWidth: "infinity", frameAlign: "leading" };
const INK = "#FFFFFF", GRAY = "#EBEBF5B3", MUTED = "#EBEBF58F", BLUE = "#0A84FF", WELL = "#2C2C2E", GROUND = "#1C1C1E";
const ROOT = { containerBackground: { linear: [GROUND, GROUND] }, tint: BLUE, color: INK, lineGap: 3, padding: 4, align: "leading", spacing: 0, ...FULL };
// state -> color and icon, as in the web app (green, yellow, red, blue, gray)
const LOOK = { ok: ["#30D158", "check-circle"], warn: ["#FF9F0A", "warning"], bad: ["#FF6961", "x-circle"], run: ["#64B5FF", "play"], open: ["#EBEBF58F", "circle"] };
const WORD = { ok: "fertig", warn: "Hinweis", bad: "Fehler", run: "läuft", open: "offen" };
const t = (s, font, weight = "regular", o = {}) => Text(String(s), { font, weight, color: INK, lineLimit: 1, ...o });
const second = (s, font = 15, o = {}) => t(s, font, "regular", { color: GRAY, ...o });

// ---- time (Berlin clock, as the VM schedule) ----
const clock = ms => { const p = {}; for (const { type, value } of new Intl.DateTimeFormat("en-US", { timeZone: "Europe/Berlin", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23" }).formatToParts(new Date(ms))) p[type] = value;
  return { day: p.year + "-" + p.month + "-" + p.day, min: +p.hour * 60 + +p.minute }; };
const mins = hm => +hm.slice(0, 2) * 60 + +hm.slice(3, 5);
const dayBefore = day => new Date(Date.parse(day + "T12:00:00Z") - 86400000).toISOString().slice(0, 10);
const dm = day => day.slice(8, 10) + "." + day.slice(5, 7) + ".";
const name = cut => cut.replace("_", " ");
const GRACE = 20;   // minutes after a deadline until missing data counts as a problem (site build and reload)

// ---- status, same rules as the dashboard of the web app ----
function cutState(d, cut, day, now) {
  const all = d.runs.filter(r => r.cutoff === cut && r.day === day), runs = all.filter(r => r.kind === "forecast");
  const n = new Set(runs.flatMap(r => r.submitted || [])).size, exp = runs.length ? Math.min(...runs.map(r => r.expected || 6)) : 6;
  const plan = d.schedule.filter(x => x[1] === cut && x[2] === "Abgabe").pop(), limit = mins(d.deadlines[cut] || "12:00");
  const over = now.day > day || now.min >= limit, seen = clock(Date.parse(d.generated)), known = seen.day > day || (seen.day === day && seen.min >= limit);
  const last = runs.filter(r => (r.submitted || []).length).pop();
  const is = (state, word) => ({ cut, state, word, n, exp, done: n >= exp });
  if (n >= exp) { const noted = all.some(r => r.status === "bad" || r.status === "warn"); return is(noted ? "warn" : "ok", noted && runs.some(r => r.fallback) ? "Rückfall" : last.time); }
  if (over && (known || runs.length)) return is("bad", n ? n + "/" + exp : "verpasst");
  if (over && (now.day > day || now.min >= limit + GRACE)) return { ...is("bad", "k. Daten"), blind: true };
  if (runs.some(r => r.status === "run")) return is("run", "läuft");
  if (n) return is("warn", n + "/" + exp);
  if (runs.length) return runs.every(r => r.waiting) ? is("warn", "wartet") : is("bad", "Fehler");
  return is("open", plan ? plan[0] : "offen");
}
function board(d, ms) {
  const now = clock(ms), before = dayBefore(now.day), first = Math.min(...Object.values(d.deadlines).map(mins));
  // until the first submission of the day the board shows the day before
  const night = now.min < first && !d.runs.some(r => r.day === now.day && r.kind === "forecast") && d.runs.some(r => r.day === before && r.kind === "forecast");
  const day = night ? before : now.day, cuts = d.cutoffs.split(",").map(c => cutState(d, c, day, now)), done = cuts.filter(c => c.done).length;
  const training = d.runs.filter(r => r.day === now.day && r.kind === "train" && r.status === "bad").length;
  const bad = cuts.filter(c => c.state === "bad"), part = cuts.filter(c => !c.done && c.state === "warn"), noted = cuts.filter(c => c.done && c.state === "warn"), open = cuts.filter(c => c.state === "open" || c.state === "run");
  const verdict = bad.some(c => c.blind) ? ["bad", "Keine Daten"] : bad.length > 1 ? ["bad", bad.length + " mit Fehler"] : bad.length ? ["bad", bad[0].cut.replace("D-1_", "") + " " + bad[0].word]
    : part.length ? ["warn", part[0].cut.replace("D-1_", "") + " " + part[0].word] : training ? ["warn", "Training fehlt"] : open.length ? [open.length === cuts.length ? "open" : "run", open.length + " noch offen"]
    : noted.length ? ["warn", noted.length + " mit Hinweis"] : ["ok", "Vollständig"];
  return { cuts, done, total: cuts.length, verdict, label: night ? "Abgaben gestern" : "Abgaben heute", next: upcoming(d, now, cuts, night) };
}
// next runs: retries only for a cut-off that still misses payloads; of 2 "Abgabe" rows the first one only prepares and is left out
function upcoming(d, now, cuts, night) {
  const rows = d.schedule.map(([time, cut, kind], i) => ({ time, cut, kind: kind.replace(" (R0)", ""), prepares: kind === "Abgabe" && d.schedule.some((x, j) => j > i && x[1] === cut && x[2] === "Abgabe"), away: (mins(time) - now.min + 1440) % 1440 || 1440 }));
  return rows.filter(r => !r.prepares && (r.kind !== "Wiederholung" || (!night && r.away < 1440 - now.min && cuts.some(c => c.cut === r.cut && !c.done && c.state !== "open")))).sort((a, b) => a.away - b.away);
}

// ---- data ----
// Backup: cut the few needed parts out of the 2 MB data.js instead of parsing all of it.
function slim(js) {
  const part = (from, to) => { const a = js.indexOf(from), b = js.indexOf(to, a + from.length); if (a < 0 || b < 0) throw new Error("data.js has another form"); return js.slice(a + from.length, b); };
  const all = JSON.parse(part('"runs":', ',"forecasts":{')), days = [...new Set(all.map(r => r.day))].sort().slice(-2);
  const runs = all.filter(r => days.includes(r.day) && r.kind !== "test").map(({ cutoff, kind, role, day, time, target, status, submitted, expected, fallback, waiting }) => ({ cutoff, kind, role, day, time, target, status, submitted, expected, fallback, waiting }));
  const tail = JSON.parse('{"schedule":' + part(',"schedule":', ',"actuals":') + "}");
  const last = runs.filter(r => r.cutoff.startsWith("D-1") && (r.submitted || []).length).sort((a, b) => (a.target + a.cutoff < b.target + b.cutoff ? 1 : -1))[0];
  let forecast = null;
  if (last) {
    const a = js.indexOf('"' + last.target + '":{', js.indexOf(',"forecasts":{')), b = js.slice(a + 14).search(/,"20\d\d-\d\d-\d\d":\{|\},"schedule":/), pl = JSON.parse(js.slice(a + 13, a + 14 + b))[last.cutoff];
    forecast = { target: last.target, cutoff: last.cutoff, point: Object.fromEntries(Object.values(MODEL).filter(m => pl?.[m + "_point"]?.sent).map(m => [m, pl[m + "_point"].values])) };
  }
  return { generated: part('"generated":"', '"'), ...tail, runs, forecast };
}

// ---- parts ----
const mark = (state, font, o = {}) => Icon(LOOK[state][1], { font, style: state === "open" ? "bold" : "fill", color: LOOK[state][0], label: WORD[state], ...o });
const verdictLine = (b, font) => HStack({ spacing: 4, height: font + 5 }, t(b.verdict[1], font, "semibold", { minScale: 0.8, color: b.verdict[0] === "open" ? GRAY : LOOK[b.verdict[0]][0] }), mark(b.verdict[0], font));
const hero = (b, font) => VStack({ align: "leading", spacing: 2, ...LEFT }, second(b.label), t(b.done + " von " + b.total, font, "bold", { contentTransition: "numericText", accentable: true }), verdictLine(b, 15));
const key = (c, w, h, wide) => VStack({ align: "leading", spacing: 4, width: w, height: h, frameAlign: "center", background: WELL, cornerRadius: 12 },
  wide ? VStack({ align: "leading", spacing: 4, padding: { horizontal: 6 }, ...LEFT }, t(name(c.cut), 13, "semibold"), HStack({ spacing: 4 }, t(c.word, 13, "regular", { color: c.state === "open" || c.state === "ok" ? GRAY : LOOK[c.state][0], monospacedDigit: true }), c.state === "ok" ? mark("ok", 13) : null))
    : VStack({ align: "center", spacing: 4, maxWidth: "infinity" }, t(c.cut.replace("D-1_", ""), 13, "semibold"), mark(c.state, 24)));
const keys = (b, w, h, wide) => { const kw = (w - 24) / 4, kh = (h - 8) / 2, row = l => HStack({ spacing: 8 }, l.map(c => key(c, kw, kh, wide))); return Link(SITE, VStack({ spacing: 8, width: w, height: h }, row(b.cuts.slice(0, 4)), row(b.cuts.slice(4, 8)))); };
// one arc per cut-off in the color of its state, the count in the middle
const ring = (b, size) => ZStack({ width: size, height: size, label: b.done + " von " + b.total + " eingereicht" }, b.cuts.map((c, i) => Circle({ stroke: c.done ? LOOK[c.state][0] : c.state === "open" ? "#FFFFFF33" : LOOK[c.state][0], lineWidth: 7, trim: [i / b.total + 0.018, (i + 1) / b.total - 0.018], rotation: -90, width: size - 8, height: size - 8 })), t(b.done + "/" + b.total, 20, "bold", { accentable: true }));
const nextRun = n => VStack({ align: "leading", spacing: 2, ...LEFT }, second("Nächster Lauf"), t(n.time, 28, "bold"), second(n.cut.replace("_", " ") + " " + n.kind, 15, { height: 20 }));
const runRows = (b, n, h) => VStack({ align: "leading", spacing: 0, ...LEFT }, b.next.slice(1, n + 1).map(r => HStack({ spacing: 12, height: h, ...LEFT }, t(r.time, 15, "semibold", { width: 48, frameAlign: "leading", monospacedDigit: true }), t(name(r.cut), 15, "regular", LEFT), second(r.kind))));
const refresh = () => Button({ action: "refresh" }, Icon("arrow-clockwise", { label: "Aktualisieren", font: 17, style: "bold", color: GRAY, width: 32, height: 32, frameAlign: "topTrailing" }));
// Submitted point forecast, one value per quarter hour of the delivery day.
function curve(ctx, h) {
  const f = ctx.state.data.forecast, pick = settingsOf(ctx).option, model = f?.point?.[MODEL[pick]] ? pick : "Ensemble", v = f?.point?.[MODEL[model]];
  if (!v?.length) return VStack({ height: h, ...LEFT }, second("Noch keine Prognose"));
  const avg = v.reduce((a, b) => a + b, 0) / v.length, hi = Math.max(...v), n = x => String(Math.round(x));
  return Link(SITE, VStack({ align: "leading", spacing: 4, height: h, ...LEFT },
    HStack({ height: 20, spacing: 8, maxWidth: "infinity" }, t("Prognose " + dm(f.target), 15, "semibold", LEFT), second("Ø " + n(avg) + ", max. " + n(hi) + " €/MWh", 13, { fixedSize: true })),
    Chart({ type: "line", data: v, color: BLUE, lineWidth: 2.5, fill: { from: 0.3, to: 0 }, mark: { at: v.indexOf(hi), dot: 8 }, xAxis: false, yAxis: false, height: h - 44, maxWidth: "infinity", label: "Preisprognose über den Tag" }),
    HStack({ height: 16, maxWidth: "infinity" }, t("0 Uhr", 13, "regular", { color: MUTED }), Spacer(), t(model + ", " + name(f.cutoff), 13, "regular", { color: MUTED }), Spacer(), t("24 Uhr", 13, "regular", { color: MUTED }))));
}

widget = {
  layout: 2,
  initialState: { data: null }, refreshMinutes: 30,
  settings: { option: { title: "Modell der Preiskurve", type: "list", choices: ["Ensemble", "SQRA", "NN"], default: "Ensemble" } },
  async load(ctx) {
    let d = null;
    try { const r = await fetch(SITE + "widget.json"); if (r.ok) d = await r.json(); } catch (e) { console.log(String(e)); }
    if (!d?.runs) { const r = await fetch(SITE + "data.js"); if (!r.ok) throw new Error("HTTP " + r.status + " for data.js"); d = slim(await r.text()); }
    if (!d.runs || !d.schedule || !d.deadlines || !d.cutoffs) throw new Error("data has another form");
    ctx.state.data = { ...d, cutoffs: d.cutoffs.join(",") };
  },
  // the next moments at which the picture changes: a run starts, a deadline passes, midnight
  timeline(ctx) {
    const d = ctx.state.data; if (!d) return [];
    const now = clock(ctx.now), base = Math.floor(ctx.now / 60000) * 60000, at = [0, ...d.schedule.map(x => mins(x[0])), ...Object.values(d.deadlines).flatMap(x => [mins(x), mins(x) + GRACE])];
    return [...new Set(at.map(m => (m - now.min + 1440) % 1440 || 1440))].sort((a, b) => a - b).slice(0, 8).map(m => ({ at: base + m * 60000 + 1000, state: {} }));
  },
  leftOut: { small: ["refresh"], medium: ["refresh"] },
  actions: { async refresh(ctx) { await widget.load(ctx); } },
  render(ctx) {
    const d = ctx.state.data, f = ctx.family, W = ctx.width - 40, H = ctx.height - 40;
    if (!d) return VStack({ ...ROOT, align: "center", spacing: 8 }, Icon("chart-line", { font: 34, color: BLUE, label: "Prognose" }), t("Abgaben", 17, "semibold"), second(ctx.loadError ? "Keine Daten" : "Lädt", 13));
    const b = board(d, ctx.now), n = b.next[0];
    if (f === "small") return VStack(ROOT, hero(b, 28), Spacer({ minLength: 0 }), HStack({ spacing: 0, maxWidth: "infinity" }, b.cuts.flatMap((c, i) => [i ? Spacer({ minLength: 0 }) : null, mark(c.state, 11, { label: name(c.cut) + " " + WORD[c.state] })])), Spacer({ minLength: 0 }), second("Lauf " + n.time + " " + name(n.cut), 13));
    if (f === "medium") return HStack({ ...ROOT, align: "top", spacing: 12 }, VStack({ align: "leading", spacing: 0, maxHeight: "infinity", ...LEFT }, second(b.label, 13), Spacer({ minLength: 0 }), ring(b, 72), Spacer({ minLength: 0 }), HStack({ spacing: 4 }, Icon("clock", { font: 13, color: GRAY, label: "Nächster Lauf" }), second(n.time + " " + name(n.cut), 13))), keys(b, 184, H));
    const top = HStack({ align: "top", spacing: 8, height: 78, maxWidth: "infinity" }, hero(b, 28), nextRun(n), f === "extraWide" ? null : refresh());
    if (f === "large") return VStack({ ...ROOT, spacing: 16 }, top, curve(ctx, H - 78 - 32 - 100), keys(b, W, 100, true));
    const more = (count, h) => VStack({ align: "leading", spacing: 4, ...LEFT }, t("Danach", 15, "semibold", { height: 20 }), runRows(b, count, h));
    if (f === "extraWide") { const cw = (W - 32) / 2; return HStack({ ...ROOT, align: "top", spacing: 32 }, VStack({ align: "leading", spacing: 16, width: cw, height: H }, top, curve(ctx, H - 94)), VStack({ align: "leading", spacing: 16, width: cw, height: H }, HStack({ height: 32, maxWidth: "infinity" }, t("Cut-offs", 17, "semibold", LEFT), refresh()), keys(b, cw, 100, true), more(4, 32))); }
    return VStack({ ...ROOT, spacing: 16 }, top, curve(ctx, H - 78 - 48 - 108 - 120), keys(b, W, 108, true), more(3, 32));
  },
  extraWide: ctx => widget.render(ctx),
  lockScreen: {
    circular: ctx => { const b = ctx.state.data && board(ctx.state.data, ctx.now); return Gauge({ value: b ? b.done : 0, max: b ? b.total : 8, valueLabel: b ? String(b.done) : "–", label: "Abgaben", style: "circularCapacity" }); },
    rectangular: ctx => { const b = ctx.state.data && board(ctx.state.data, ctx.now); return VStack({ align: "leading", spacing: 0, ...LEFT }, Text(b ? b.label : "Abgaben", { font: 15, weight: "semibold", lineLimit: 1 }), Text(b ? b.done + "/" + b.total + " " + b.verdict[1] : "Lädt", { font: 15, lineLimit: 1, minScale: 0.6 }), Text(b ? "Lauf " + b.next[0].time + " " + name(b.next[0].cut) : " ", { font: 15, lineLimit: 1, minScale: 0.6, color: "secondary" })); },
    inline: ctx => { const b = ctx.state.data && board(ctx.state.data, ctx.now); return Text(b ? "Abgaben " + b.done + " von " + b.total : "Abgaben"); },
  },
};
