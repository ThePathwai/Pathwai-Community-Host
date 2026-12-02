import { WINDOW_DAYS, addDays, buildTimeline, byMonth, monthTicks, timelineItem } from "./timeline";

const TODAY = "2026-12-02";
const r = (id, extra = {}) => ({ id, name: id, type: "grant", status: "rolling", deadline: { kind: "rolling" }, mine: "", ...extra });
const fixed = (id, date, extra = {}) => r(id, { status: "open", deadline: { kind: "fixed", date }, ...extra });

describe("timelineItem", () => {
  test("a posted deadline becomes a bar that starts three weeks before it closes", () => {
    const it = timelineItem(fixed("a", "2027-01-15"), 0, TODAY, "steady");
    expect(it.kind).toBe("deadline");
    expect(it.endDay).toBe(44);
    expect(it.startDay).toBe(23);
    expect(it.startDate).toBe(addDays(TODAY, 23));
  });
  test("a deadline inside three weeks starts today and is urgent only inside two", () => {
    expect(timelineItem(fixed("a", "2026-12-15"), 0, TODAY, "steady")).toMatchObject({ startDay: 0, endDay: 13, urgent: true });
    expect(timelineItem(fixed("a", "2026-12-20"), 0, TODAY, "steady")).toMatchObject({ startDay: 0, endDay: 18, urgent: false });
  });
  test("a deadline past the window is listed as later, not drawn", () => {
    expect(timelineItem(fixed("a", "2027-09-01"), 0, TODAY, "steady").kind).toBe("later");
  });
  test("a deadline that has passed, or a closed or paused program, is closed", () => {
    expect(timelineItem(fixed("a", "2026-11-01"), 0, TODAY, "steady").kind).toBe("closed");
    expect(timelineItem(r("a", { status: "closed" }), 0, TODAY, "steady").kind).toBe("closed");
    expect(timelineItem(r("a", { status: "paused" }), 0, TODAY, "steady").kind).toBe("closed");
  });
  test("rolling programs get slots one after another at the founder's pace; unchecked ones are marked", () => {
    expect(timelineItem(r("a"), 0, TODAY, "steady")).toMatchObject({ kind: "anytime", startDay: 0, endDay: 14 });
    expect(timelineItem(r("a"), 2, TODAY, "steady")).toMatchObject({ startDay: 28, endDay: 42 });
    expect(timelineItem(r("a"), 1, TODAY, "fast")).toMatchObject({ startDay: 7, endDay: 14 });
    expect(timelineItem(r("a"), 1, TODAY, "relaxed")).toMatchObject({ startDay: 21, endDay: 42 });
    expect(timelineItem(r("a", { status: "check" }), 0, TODAY, "steady").kind).toBe("undated");
  });
  test("what the founder already did carries through", () => {
    expect(timelineItem(r("a", { mine: "done" }), 0, TODAY, "steady").state).toBe("done");
  });
});

describe("buildTimeline", () => {
  const steps = [
    { need: "funding", label: "funding", title: "To get funding", more: 3, resources: [r("roll1"), fixed("dated", "2027-01-15"), r("roll2")] },
    { need: "mentorship", label: "mentors", title: "To get mentors", resources: [] },
    { need: "rd", label: "R&D funding", title: "To get R&D funding", resources: [r("closed1", { status: "closed" }), r("check1", { status: "check" })] },
  ];
  test("one row per goal that has resources; rows are ordered by when to start", () => {
    const tl = buildTimeline(steps, TODAY, "steady");
    expect(tl.lanes.map((l) => l.need)).toEqual(["funding", "rd"]);
    expect(tl.lanes[0].items.map((i) => i.id)).toEqual(["roll1", "roll2", "dated"]);
    const funding = tl.lanes[0].items;
    expect(funding[0].startDay).toBe(0);
    expect(funding.find((i) => i.id === "roll2").startDay).toBe(14);   // slots count only the undated ones: the dated one does not take a slot
    expect(funding.find((i) => i.id === "dated").endDay).toBe(44);
    expect(tl.lanes[0].more).toBe(3);
  });
  test("closed ones sort last in their row", () => {
    const rd = buildTimeline(steps, TODAY, "steady").lanes[1].items;
    expect(rd.map((i) => i.kind)).toEqual(["undated", "closed"]);
  });
  test("no resources at all is empty", () => {
    expect(buildTimeline([{ need: "x", label: "x", title: "x", resources: [] }], TODAY).empty).toBe(true);
    expect(buildTimeline(undefined, TODAY).empty).toBe(true);
  });
});

describe("monthTicks", () => {
  test("starts with this month at zero and fills the window", () => {
    const m = monthTicks(TODAY);
    expect(m[0]).toMatchObject({ iso: "2026-12-01", day: 0 });
    expect(m[1]).toMatchObject({ iso: "2027-01-01", day: 30 });
    expect(m.reduce((n, t) => n + t.span, 0)).toBe(WINDOW_DAYS);
  });
});

describe("byMonth", () => {
  test("groups the phone list by month with closed ones last", () => {
    const tl = buildTimeline([{ need: "f", label: "funding", title: "t", resources: [fixed("feb", "2027-02-20"), r("now"), r("closed1", { status: "closed" })] }], TODAY, "steady");
    const g = byMonth(tl);
    expect(g.map((x) => x.key)).toEqual(["2026-12", "2027-01", "closed"]);
    expect(g[g.length - 1].key).toBe("closed");
    expect(g[0].items[0].lane).toBe("funding");
  });
});
