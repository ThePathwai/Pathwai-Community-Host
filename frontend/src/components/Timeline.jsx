import React, { useState } from "react";
import { Check } from "./icons";
import { PACES, WINDOW_DAYS, addDays, buildTimeline, byMonth } from "../lib/timeline";
import { todayIso } from "../lib/navigator";
import { tint, typeMeta } from "../lib/programStyle";
import { cx } from "./ui";

// Your plan on a calendar: one row per goal, the next six months across (desktop), or a list by month (phone).
// Read from the plan itself: a posted closing date makes a bar that starts three weeks before it, programs with no closing date are given
// slots one after another so the plan is spread out, closed ones say so. Nothing here asks the founder to type a date (see lib/timeline.js).

const fmt = (iso, opts = { month: "short", day: "numeric" }) => new Date(iso + "T12:00:00").toLocaleDateString(undefined, opts);
const pct = (day) => `${Math.max(0, Math.min(100, (day / WINDOW_DAYS) * 100))}%`;
const readPace = () => { try { const v = window.localStorage.getItem("pathwai.pace"); return PACES.some(([k]) => k === v) ? v : "steady"; } catch { return "steady"; } };

function whenText(it) {
  if (it.kind === "deadline") return `Start by ${fmt(it.startDate)}, closes ${fmt(it.deadlineDate)}`;
  if (it.kind === "later") return `Closes ${fmt(it.deadlineDate, { month: "short", day: "numeric", year: "numeric" })}, after these six months`;
  if (it.kind === "anytime") return `Apply any time. Try starting around ${fmt(it.startDate)}`;
  if (it.kind === "undated") return `No dates posted. Try starting around ${fmt(it.startDate)}, and check the page first`;
  return "Closed. The next intake is not posted";
}
const shortWhen = (it) => (it.kind === "deadline" ? `closes ${fmt(it.deadlineDate)}` : it.kind === "anytime" ? "apply any time" : it.kind === "undated" ? "dates not posted" : "");

function AppliedMark({ it, onTrack }) {
  if (it.state === "done") return <span className="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-white" style={{ background: "var(--accent)" }} title="You marked this as done" data-testid={`tl-done-${it.id}`}><Check className="h-3 w-3" aria-hidden /></span>;
  if (!onTrack) return null;
  return <button type="button" onClick={() => onTrack(it.r, "done")} aria-label={`Mark ${it.name} as applied`} title="Mark as applied" className="h-5 w-5 shrink-0 rounded-full border border-line hover:border-ink/50" data-testid={`tl-mark-${it.id}`} />;
}

function Bar({ it, onOpen }) {
  const { color } = typeMeta(it.type);
  const done = it.state === "done";
  const left = (it.startDay / WINDOW_DAYS) * 100;
  const width = Math.max(((it.endDay - it.startDay) / WINDOW_DAYS) * 100, 3);
  const dashed = it.kind !== "deadline";
  return (
    <>
      <button type="button" onClick={() => onOpen(it.r)} aria-label={`${it.name}. ${whenText(it)}`} title={`${it.name}: ${whenText(it)}`} data-testid={`tl-bar-${it.id}`} data-kind={it.kind}
        className="absolute top-1.5 h-6 rounded-md transition hover:brightness-110"
        style={{ left: `${left}%`, width: `${width}%`, background: done ? color : tint(color, dashed ? 0.12 : 0.35), border: `${it.state === "in" ? 2 : 1}px ${dashed ? "dashed" : "solid"} ${color}`, opacity: it.kind === "undated" ? 0.8 : 1 }} />
      {it.kind === "deadline" && <span aria-hidden className="pointer-events-none absolute top-[9px] h-3 w-3 rotate-45" style={{ left: `calc(${pct(it.endDay)} - 6px)`, background: color }} />}
    </>
  );
}

function Row({ it, onOpen, onTrack }) {
  const left = (it.startDay / WINDOW_DAYS) * 100;
  const right = (it.endDay / WINDOW_DAYS) * 100;
  const labelRight = right < 58;   // the name goes after the bar when there is room, before it when the bar is near the end
  return (
    <div className="relative h-9" data-testid={`tl-row-${it.id}`}>
      <Bar it={it} onOpen={onOpen} />
      <div className="absolute top-1.5 flex h-6 max-w-[46%] items-center gap-1.5" style={labelRight ? { left: `calc(${right}% + 10px)` } : { right: `calc(${100 - left}% + 10px)` }}>
        <button type="button" onClick={() => onOpen(it.r)} className="min-w-0 truncate text-left text-[13px] font-semibold hover:underline">{it.name}</button>
        <span className="hidden shrink-0 text-xs text-muted lg:inline">{shortWhen(it)}</span>
        <AppliedMark it={it} onTrack={onTrack} />
      </div>
    </div>
  );
}

function Quiet({ it, onOpen }) {
  return <p className="mt-1.5 text-xs text-muted"><button type="button" onClick={() => onOpen(it.r)} className="font-semibold underline hover:text-ink">{it.name}</button>. {whenText(it)}.</p>;
}

function Desktop({ tl, onOpen, onTrack }) {
  return (
    <div className="hidden sm:block" data-testid="tl-desktop">
      <div className="relative">
        <div className="pointer-events-none absolute inset-0" aria-hidden>
          {tl.months.filter((m) => m.day > 0).map((m) => <span key={m.iso} className="absolute inset-y-0 border-l border-line/40" style={{ left: pct(m.day) }} />)}
        </div>
        <div className="relative flex border-b border-line pb-1.5 text-[11px] font-semibold uppercase text-muted" style={{ letterSpacing: "0.1em" }}>
          {tl.months.map((m, i) => <span key={m.iso} className="truncate" style={{ width: `${(m.span / WINDOW_DAYS) * 100}%` }}>{fmt(m.iso, { month: "short" })}{i === 0 ? " · today" : ""}</span>)}
        </div>
        {tl.lanes.map((lane) => {
          const drawn = lane.items.filter((i) => i.kind !== "closed" && i.kind !== "later");
          const quiet = lane.items.filter((i) => i.kind === "closed" || i.kind === "later");
          return (
            <div key={lane.need} className="relative pt-4" data-testid={`tl-lane-${lane.need}`}>
              <p className="text-sm font-bold">{lane.title}</p>
              <div className="mt-1">{drawn.map((it) => <Row key={it.id} it={it} onOpen={onOpen} onTrack={onTrack} />)}</div>
              {quiet.map((it) => <Quiet key={it.id} it={it} onOpen={onOpen} />)}
            </div>
          );
        })}
      </div>
    </div>
  );
}

function Phone({ tl, onOpen, onTrack }) {
  const groups = byMonth(tl);
  const thisYear = new Date().getFullYear();
  return (
    <div className="sm:hidden" data-testid="tl-phone">
      {groups.map((g) => (
        <div key={g.key} className="mt-4 first:mt-0">
          <p className="text-[11px] font-semibold uppercase text-muted" style={{ letterSpacing: "0.12em" }}>
            {g.key === "closed" ? "Closed for now" : fmt(g.key + "-01", { month: "long", ...(+g.key.slice(0, 4) !== thisYear ? { year: "numeric" } : {}) })}
          </p>
          <ul className="mt-1.5 divide-y divide-line rounded-2xl border border-line">
            {g.items.map((it) => {
              const { color } = typeMeta(it.type);
              return (
                <li key={it.id} className="flex items-start gap-3 p-3" data-testid={`tl-item-${it.id}`}>
                  <span className="mt-1 h-3 w-3 shrink-0 rounded-sm" style={{ background: it.state === "done" ? color : tint(color, 0.4), border: `1px ${it.kind === "deadline" ? "solid" : "dashed"} ${color}` }} aria-hidden />
                  <div className="min-w-0 flex-1">
                    <button type="button" onClick={() => onOpen(it.r)} className="block text-left text-sm font-semibold">{it.name}</button>
                    <p className="mt-0.5 text-xs text-muted">{it.lane} · {whenText(it)}</p>
                  </div>
                  {it.kind !== "closed" && <AppliedMark it={it} onTrack={onTrack} />}
                </li>
              );
            })}
          </ul>
        </div>
      ))}
    </div>
  );
}

export default function Timeline({ steps, onOpen, onTrack, today }) {
  const [pace, setPace] = useState(readPace);
  const tl = buildTimeline(steps, today || todayIso(), pace);
  if (tl.empty) return null;
  const choose = (k) => { setPace(k); try { window.localStorage.setItem("pathwai.pace", k); } catch { /* optional */ } };
  return (
    <section className="mb-4 rounded-3xl border border-line bg-surface p-5 sm:p-6" data-testid="path-timeline" aria-label="Your plan over the next six months">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-[11px] font-semibold uppercase text-muted" style={{ letterSpacing: "0.12em" }}>Your next six months</p>
          <h2 className="mt-1 text-lg" style={{ textTransform: "none", letterSpacing: "-0.01em", fontWeight: 700 }}>When to do what</h2>
        </div>
        <div className="flex items-center gap-1.5" role="group" aria-label="How fast do you want to go?" data-testid="tl-pace">
          <span className="mr-1 text-xs text-muted">Pace</span>
          {PACES.map(([k, label]) => <button key={k} type="button" onClick={() => choose(k)} aria-pressed={pace === k} className={cx("rounded-full border px-3 py-1 text-xs font-semibold", pace === k ? "border-transparent" : "border-line text-muted hover:text-ink")} style={pace === k ? { background: "var(--accent)", color: "var(--on-accent)" } : undefined}>{label}</button>)}
        </div>
      </div>
      <p className="mt-2 max-w-2xl text-sm text-muted">Resources with a closing date show when to start and when it closes. The rest are spread out so you are not doing everything at once. Tap one to open it, and tap the circle when you have applied.</p>
      <div className="mt-4">
        <Desktop tl={tl} onOpen={onOpen} onTrack={onTrack} />
        <Phone tl={tl} onOpen={onOpen} onTrack={onTrack} />
      </div>
    </section>
  );
}
