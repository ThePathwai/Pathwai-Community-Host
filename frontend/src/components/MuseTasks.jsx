import React, { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { api, errMsg } from "../lib/api";
import { Spinner, cx } from "./ui";

// Muse prepares a founder's applications and asks before it does anything. Everything here is a card the founder reads, edits and approves
// (GET /agent/state, POST /agent/tasks ...). v1 never submits or sends for them: approving hands over the finished answers and the program's page.

const Label = ({ children }) => <p className="text-[11px] font-semibold uppercase text-muted" style={{ letterSpacing: "0.12em" }}>{children}</p>;
const heading = { textTransform: "none", letterSpacing: "-0.01em", fontWeight: 700 };
const btn = "rounded-full border border-line px-3 py-1.5 text-[13px] font-semibold hover:border-ink/40 disabled:opacity-50";
const primary = "rounded-full bg-ink px-4 py-2 text-[13px] font-semibold text-surface disabled:opacity-50";
const field = "mt-1 w-full rounded-xl border border-line bg-transparent p-2.5 text-sm";

const STATUS = { needs_info: "Needs your answers", to_draft: "Ready to draft", ready: "Ready to approve", executed: "Approved", waiting: "Waiting to hear back", done: "Finished" };
const OUTCOME = [["accepted", "I got in"], ["not_selected", "Not selected"], ["no_news", "No news yet"], ["withdrew", "I withdrew"], ["not_applied", "I have not applied yet"]];

export const packText = (task) => (task.draft?.sections || []).filter((s) => !s.gap).map((s) => `${s.title}\n${s.text}`).join("\n\n");

export function MuseConsent({ state, onChange }) {
  const [busy, setBusy] = useState(false);
  const on = !!state?.consent?.on;
  const flip = async () => {
    setBusy(true);
    try { const r = await api.put("/agent/consent", { on: !on }); onChange(r.data); toast.success(on ? "Muse is off. Nothing more will be drafted." : "Muse is on."); } catch (e) { toast.error(errMsg(e, "Could not change that")); } finally { setBusy(false); }
  };
  return (
    <div data-testid="muse-consent" className="rounded-2xl border border-line p-4">
      <p className="text-sm font-semibold">{on ? "Muse is on for your account" : "Let Muse prepare your applications"}</p>
      <p className="mt-1 text-[13px] leading-snug text-muted">
        Muse writes first drafts of application answers from your profile: your business name, what it does, your pitch and your progress. Those details are sent to {state?.provider || "our AI provider"} so the words can be written. You read, edit and approve everything, and nothing is submitted or sent for you. You can switch this off any time.
      </p>
      <button type="button" onClick={flip} disabled={busy} className={cx(on ? btn : primary, "mt-3")} data-testid="muse-consent-toggle">{on ? "Switch Muse off" : "Switch Muse on"}</button>
    </div>
  );
}

function Missing({ task, onSaved }) {
  const [v, setV] = useState({});
  const [busy, setBusy] = useState(false);
  const save = async () => {
    setBusy(true);
    try { const r = await api.post(`/agent/tasks/${task.id}/answers`, { answers: v }); setV({}); onSaved(r.data.task); } catch (e) { toast.error(errMsg(e, "Could not save")); } finally { setBusy(false); }
  };
  return (
    <div className="mt-3 space-y-3" data-testid="muse-missing">
      <p className="text-[13px] text-muted">Muse only writes what you have told it. These answers also go into your profile, so you will not be asked again.</p>
      {task.missing.map((m) => (
        <label key={m.key} className="block text-sm font-medium">{m.question}
          <textarea rows={2} className={field} value={v[m.key] || ""} onChange={(e) => setV({ ...v, [m.key]: e.target.value })} data-testid={`muse-answer-${m.key}`} />
        </label>
      ))}
      <button type="button" onClick={save} disabled={busy || !Object.values(v).some((x) => x.trim())} className={primary}>Save my answers</button>
    </div>
  );
}

function Draft({ task, onTask }) {
  const [edits, setEdits] = useState({});
  const [busy, setBusy] = useState("");
  const secs = task.draft?.sections || [];
  const run = async (key, fn) => { setBusy(key); try { await fn(); } catch (e) { toast.error(errMsg(e, "That did not work")); } finally { setBusy(""); } };
  const saveEdits = () => run("save", async () => { const r = await api.put(`/agent/tasks/${task.id}/draft`, { texts: edits }); setEdits({}); onTask(r.data.task); });
  const approve = () => run("go", async () => { const r = await api.post(`/agent/tasks/${task.id}/execute`); onTask(r.data.task); });
  return (
    <div className="mt-3 space-y-3" data-testid="muse-draft">
      {secs.map((s, i) => (
        <div key={i}>
          <p className="text-sm font-semibold">{s.title}{s.gap && <span className="ml-2 rounded-full bg-amber-100 px-2 py-0.5 text-[11px] font-semibold text-amber-900">Needs you</span>}</p>
          <textarea rows={s.gap ? 2 : 4} className={field} value={edits[i] ?? s.text} placeholder={s.gap ? "Muse did not have this from your profile. Write it in your own words." : ""}
            onChange={(e) => setEdits({ ...edits, [i]: e.target.value })} data-testid={`muse-section-${i}`} />
          {!s.gap && s.source?.length > 0 && <p className="mt-0.5 text-[11px] text-muted">From your profile: {s.source.join(", ")}</p>}
        </div>
      ))}
      <div className="flex flex-wrap gap-2">
        {Object.keys(edits).length > 0 && <button type="button" onClick={saveEdits} disabled={!!busy} className={btn} data-testid="muse-save-edits">Save my changes</button>}
        <button type="button" onClick={approve} disabled={!!busy || task.status !== "ready" || Object.keys(edits).length > 0} className={primary} data-testid="muse-execute"
          title={task.status !== "ready" ? "Fill in what is marked first" : "Approve these answers"}>Approve and get my pack</button>
      </div>
      <p className="text-[11px] text-muted">This is a draft. Check every line is true before you use it.</p>
    </div>
  );
}

function Card({ task, onTask, onGone }) {
  const [busy, setBusy] = useState("");
  const run = async (key, fn) => { setBusy(key); try { await fn(); } catch (e) { toast.error(errMsg(e, "That did not work")); } finally { setBusy(""); } };
  const draft = () => run("draft", async () => { const r = await api.post(`/agent/tasks/${task.id}/draft`); onTask(r.data.task); });
  const applied = () => run("applied", async () => { const r = await api.post(`/agent/tasks/${task.id}/applied`); onTask(r.data.task); });
  const cancel = () => run("cancel", async () => { await api.delete(`/agent/tasks/${task.id}`); onGone(task.id); });
  const copy = async () => { try { await navigator.clipboard.writeText(packText(task)); toast.success("Copied"); } catch { toast.error("Copy did not work here. Select the text and copy it."); } };
  return (
    <li className="rounded-2xl border border-line p-4" data-testid={`muse-task-${task.id}`}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div><p className="text-sm font-semibold">{task.program.name}</p><p className="text-xs text-muted">{task.program.org}</p></div>
        <span className="rounded-full bg-black/5 px-2.5 py-1 text-[11px] font-semibold">{STATUS[task.status] || task.status}</span>
      </div>
      {task.status === "needs_info" && task.missing.length > 0 && <Missing task={task} onSaved={onTask} />}
      {task.status === "to_draft" && <button type="button" onClick={draft} disabled={!!busy} className={cx(primary, "mt-3")} data-testid="muse-draft-btn">{busy === "draft" ? <Spinner /> : "Draft my answers"}</button>}
      {["needs_info", "ready"].includes(task.status) && task.draft && <Draft task={task} onTask={onTask} />}
      {task.status === "executed" && (
        <div className="mt-3 space-y-3" data-testid="muse-pack">
          <pre className="whitespace-pre-wrap rounded-xl bg-black/5 p-3 text-[13px] leading-snug">{packText(task)}</pre>
          <div className="flex flex-wrap gap-2">
            <button type="button" onClick={copy} className={btn}>Copy answers</button>
            {task.program.url && <a href={task.program.url} target="_blank" rel="noopener noreferrer" className={btn}>Open the program page</a>}
            <button type="button" onClick={applied} disabled={!!busy} className={primary} data-testid="muse-applied">I submitted it</button>
          </div>
        </div>
      )}
      {task.status === "waiting" && <p className="mt-3 text-[13px] text-muted">Marked as applied. We will ask how it went around {String(task.check_in?.due || "").slice(0, 10)}.</p>}
      {task.status === "done" && <p className="mt-3 text-[13px] text-muted">{(OUTCOME.find((o) => o[0] === task.check_in?.outcome) || [0, "Finished"])[1]}.</p>}
      {task.status !== "done" && <button type="button" onClick={cancel} disabled={!!busy} className="mt-3 text-xs text-muted underline hover:text-ink">Remove this task</button>}
    </li>
  );
}

function CheckIn({ task, onTask }) {
  const [busy, setBusy] = useState(false);
  const answer = async (outcome) => {
    setBusy(true);
    try { const r = await api.post(`/agent/tasks/${task.id}/check-in`, { outcome }); onTask(r.data.task); toast.success("Thanks. Your plan is updated."); } catch (e) { toast.error(errMsg(e, "Could not save")); } finally { setBusy(false); }
  };
  return (
    <div className="mb-4 rounded-2xl border border-line bg-black/[0.03] p-4" data-testid="muse-checkin">
      <p className="text-sm font-semibold">Did you hear back from {task.program.name}?</p>
      <div className="mt-2 flex flex-wrap gap-2">{OUTCOME.map(([k, l]) => <button key={k} type="button" disabled={busy} onClick={() => answer(k)} className={btn}>{l}</button>)}</div>
    </div>
  );
}

export default function MuseTasks({ programs = [] }) {
  const [state, setState] = useState(null);
  const [pick, setPick] = useState("");
  const load = useCallback(() => api.get("/agent/state").then((r) => setState(r.data)).catch(() => setState(false)), []);
  useEffect(() => { load(); }, [load]);
  if (state === null) return null;
  if (state === false) return null;
  const setTask = (t) => setState((s) => ({ ...s, tasks: s.tasks.map((x) => (x.id === t.id ? t : x)), check_in: s.check_in && s.check_in.id === t.id ? null : s.check_in }));
  const gone = (id) => setState((s) => ({ ...s, tasks: s.tasks.filter((x) => x.id !== id) }));
  const start = async () => {
    try { await api.post("/agent/tasks", { kind: "application", program_id: pick }); setPick(""); await load(); } catch (e) { toast.error(errMsg(e, "Could not start that")); }
  };
  const taken = new Set(state.tasks.filter((t) => t.status !== "done").map((t) => t.program.id));
  const options = programs.filter((p) => !taken.has(p.id));
  return (
    <section className="mt-6 rounded-3xl border border-line bg-surface p-5" data-testid="muse-section">
      <Label>Muse</Label>
      <h3 className="mt-1 text-lg" style={heading}>Applications, prepared for you</h3>
      <p className="mb-4 mt-1 text-sm text-muted">Muse drafts your answers from your profile and asks for anything it is missing. You check and approve each one.</p>
      {!state.consent.on ? <MuseConsent state={state} onChange={(s) => setState(s)} /> : (
        <>
          {state.check_in && <CheckIn task={state.check_in} onTask={(t) => { setTask(t); load(); }} />}
          {!state.available && <p className="mb-3 text-[13px] text-muted">Muse cannot draft on this site just yet. You can still start a task and answer its questions.</p>}
          <div className="mb-4 flex flex-wrap items-center gap-2">
            <select value={pick} onChange={(e) => setPick(e.target.value)} className="rounded-xl border border-line bg-transparent p-2 text-sm" aria-label="Choose a program" data-testid="muse-pick">
              <option value="">Choose a program from your plan</option>
              {options.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
            <button type="button" onClick={start} disabled={!pick} className={primary} data-testid="muse-start">Prepare my application</button>
            <span className="text-xs text-muted">{state.allowance.used} of {state.allowance.limit} drafts used this week</span>
          </div>
          {state.tasks.length > 0 && <ul className="space-y-3">{state.tasks.map((t) => <Card key={t.id} task={t} onTask={setTask} onGone={gone} />)}</ul>}
          <div className="mt-4"><MuseConsent state={state} onChange={(s) => setState(s)} /></div>
        </>
      )}
    </section>
  );
}
