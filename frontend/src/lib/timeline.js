import { daysUntil, todayIso } from "./navigator";

// The plan as a timeline: one row per goal, the next six months across. Everything is read from what the plan already holds (a resource's
// closing date and status), so a founder never has to type a date. Three kinds of bar:
//   deadline  has a posted closing date: a bar from "start by" (three weeks before) to the closing day
//   anytime   takes applications without a closing date: a suggested slot, one after another, so the plan is spread out and not a pile
//   undated   no dates posted: also a slot, marked as unchecked
// A closed program is not drawn (it says so quietly), and one that closes beyond the six months is listed at the end of its row.

export const WINDOW_DAYS = 180;
export const LEAD_DAYS = 21;
export const PACE_DAYS = { relaxed: 21, steady: 14, fast: 7 };   // how long each slot is, so how fast the undated ones follow each other
export const PACES = [["relaxed", "Relaxed"], ["steady", "Steady"], ["fast", "Fast"]];

const MS_DAY = 86400000;
export const addDays = (iso, n) => {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso);
  return new Date(Date.UTC(+m[1], +m[2] - 1, +m[3]) + n * MS_DAY).toISOString().slice(0, 10);
};

// One resource as an item on the timeline. `slot` is its place among the undated ones in its row.
export function timelineItem(r, slot, today, pace) {
  const base = { id: r.id, r, name: r.name, type: r.type, state: r.mine || "" };
  const dl = r.deadline || {};
  const status = r.status || "check";
  const closesIn = dl.kind === "fixed" && dl.date ? daysUntil(dl.date, today) : null;
  if (status === "closed" || status === "paused" || (closesIn !== null && closesIn < 0)) return { ...base, kind: "closed", anchorDay: Infinity };
  if (closesIn !== null) {
    if (closesIn > WINDOW_DAYS) return { ...base, kind: "later", deadlineDate: dl.date, anchorDay: closesIn };
    const startDay = Math.max(0, closesIn - LEAD_DAYS);
    return { ...base, kind: "deadline", startDay, endDay: closesIn, startDate: addDays(today, startDay), deadlineDate: dl.date, closesIn, urgent: closesIn <= 14, anchorDay: startDay };
  }
  const len = PACE_DAYS[pace] || PACE_DAYS.steady;
  const startDay = slot * len;
  return { ...base, kind: status === "check" ? "undated" : "anytime", startDay, endDay: startDay + len, startDate: addDays(today, startDay), anchorDay: startDay };
}

// The first of each month inside the window, with its distance from today (the current month starts at 0).
export function monthTicks(today) {
  const m = /^(\d{4})-(\d{2})/.exec(today);
  const out = [];
  for (let i = 0; i <= 6; i++) {
    const first = new Date(Date.UTC(+m[1], +m[2] - 1 + i, 1)).toISOString().slice(0, 10);
    const day = daysUntil(first, today);
    if (day > WINDOW_DAYS) break;
    out.push({ iso: first, day: Math.max(0, day) });
  }
  return out.map((t, i) => ({ ...t, span: (out[i + 1] ? out[i + 1].day : WINDOW_DAYS) - t.day }));
}

export function buildTimeline(steps, today = todayIso(), pace = "steady") {
  const lanes = (steps || []).filter((s) => (s.resources || []).length).map((s) => {
    let slot = 0;
    const items = s.resources.map((r, rank) => {
      const it = timelineItem(r, slot, today, pace);
      if (it.kind === "anytime" || it.kind === "undated") slot += 1;
      return { ...it, rank };
    });
    items.sort((a, b) => (a.anchorDay - b.anchorDay) || (a.rank - b.rank));
    return { need: s.need, label: s.label, title: s.title, more: s.more || 0, items };
  });
  return { today, windowDays: WINDOW_DAYS, months: monthTicks(today), lanes, empty: lanes.length === 0 };
}

// The same items as a list by month, for a phone: the open ones in date order, then the closed ones.
export function byMonth(tl) {
  const groups = new Map();
  const closed = [];
  tl.lanes.forEach((lane) => lane.items.forEach((it) => {
    const item = { ...it, lane: lane.label };
    if (it.kind === "closed") { closed.push(item); return; }
    const key = addDays(tl.today, Math.min(it.anchorDay, 3650)).slice(0, 7);
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(item);
  }));
  const out = [...groups.entries()].sort((a, b) => (a[0] < b[0] ? -1 : 1)).map(([key, items]) => ({ key, items: items.sort((a, b) => a.anchorDay - b.anchorDay) }));
  if (closed.length) out.push({ key: "closed", items: closed });
  return out;
}
