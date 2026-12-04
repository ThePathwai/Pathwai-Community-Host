import React, { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowUp, Compass, ExternalLink, Users } from "./icons";
import { api, errMsg } from "../lib/api";
import { FIT_LABEL, FIT_STYLE, Status } from "./NavBits";
import { cx } from "./ui";
import { isStageLine } from "../lib/navigator";

// The Navigator's guide: ask about programs, deadlines, eligibility and communities. Signed in, it answers from the ONE profile
// on your account (so it already knows where your startup is at); signed out, from whatever the Navigator form holds.
// Answers are built from the program catalog by rules (backend/navigator_guide.py), so a program or date can't be made up.
// Backend: POST /navigator/chat (people with an account only). With an AI key set on the server the answers are reworded by an AI service from
// facts the rules already chose; without one they are plain rule-based answers. Either way nothing is made up.

const START = ["What should I do next?", "What is closing soon?", "Which communities fit me?"];

function Cards({ cards }) {
  if (!cards?.length) return null;
  return (
    <ul className="mt-3 space-y-2">
      {cards.map((c) => (
        <li key={c.id} className="rounded-xl border border-line bg-surface p-3" data-testid={`guide-card-${c.id}`}>
          <p className="text-sm font-semibold">{c.name}</p>
          <div className="mt-1.5 flex flex-wrap items-center gap-2">
            <Status status={c.status} />
            {c.fit && <span className={cx("inline-flex rounded-full px-2.5 py-0.5 text-xs font-semibold", FIT_STYLE[c.fit])}>{FIT_LABEL[c.fit]}</span>}
          </div>
          {c.fit !== "skip" && (c.reasons || []).length > 0 && <p className="mt-1.5 text-xs text-muted">{c.reasons.find((r) => !isStageLine(r)) || c.reasons[0]}</p>}
          {c.apply_url && /^https?:/.test(c.apply_url) && <a href={c.apply_url} target="_blank" rel="noreferrer" className="mt-2 inline-flex items-center gap-1 text-xs font-medium" style={{ color: "var(--accent)" }}>{c.link_label || "Open the page"} <ExternalLink className="h-3 w-3" aria-hidden /></a>}
        </li>
      ))}
    </ul>
  );
}

function Communities({ list }) {
  if (!list?.length) return null;
  return <ul className="mt-3 flex flex-wrap gap-2">{list.map((c) => <li key={c.slug}><Link to={`/c/${c.slug}`} className="chip !px-3 !py-1.5 !text-sm"><Users className="mr-1.5 h-3.5 w-3.5" aria-hidden />{c.name}</Link></li>)}</ul>;
}

// When what you typed states a need, a goal or a problem, the guide offers to write it into your profile, summarised. Nothing is saved until you tap
// "Add to my profile" (POST /navigator/note/apply); the last change can be undone (POST /navigator/note/undo).
function ProfileOffer({ offer, onAdd, onSkip, onUndo }) {
  const p = offer.proposal;
  if (!p) return null;
  const state = offer.state || "idle";
  if (state === "skipped") return null;
  const parts = [
    p.needs && { key: "needs", label: "Needs", body: p.needs.labels.join(", ") },
    p.problem && { key: "problem", label: "Problem", body: p.problem.after, long: true },
    p.goal && { key: "goal", label: "Goal", body: p.goal.after, long: true },
  ].filter(Boolean);
  return (
    <div className="mt-3 rounded-xl border border-line bg-ink/5 p-3" data-testid="guide-offer" data-state={state}>
      {state === "added" || state === "undone" ? (
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <p className="text-sm font-medium">{state === "added" ? "Added to your profile." : "Change undone."}</p>
          {state === "added" && offer.canUndo && <button type="button" onClick={onUndo} className="text-sm font-medium underline" style={{ color: "var(--accent)" }} data-testid="guide-offer-undo">Undo</button>}
          {state === "added" && <Link to="/me" className="text-sm text-muted underline">See profile</Link>}
        </div>
      ) : (
        <>
          <p className="text-sm font-semibold">Add this to your profile?</p>
          <dl className="mt-2 space-y-2">
            {parts.map((x) => (
              <div key={x.key}>
                <dt className="text-xs font-semibold uppercase tracking-wide text-muted">{x.label}</dt>
                <dd className={cx("mt-0.5 text-sm", x.long && "whitespace-pre-line")}>{x.body}</dd>
              </div>
            ))}
          </dl>
          {offer.error && <p className="mt-2 text-sm text-red-500" role="alert">{offer.error}</p>}
          <div className="mt-3 flex flex-wrap gap-2">
            <button type="button" onClick={onAdd} disabled={state === "saving"} className="rounded-full px-4 py-1.5 text-sm font-semibold disabled:opacity-50" style={{ background: "var(--accent)", color: "var(--on-accent)" }} data-testid="guide-offer-add">{state === "saving" ? "Adding…" : "Add to my profile"}</button>
            <button type="button" onClick={onSkip} disabled={state === "saving"} className="rounded-full border border-line px-4 py-1.5 text-sm text-muted transition hover:text-ink" data-testid="guide-offer-skip">Not now</button>
          </div>
        </>
      )}
    </div>
  );
}

export default function GuideChat({ signedIn, hasProfile, formProfile, startupName, className, initialMessage }) {
  const [msgs, setMsgs] = useState(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [focus, setFocus] = useState(null);
  const end = useRef(null);
  const box = useRef(null);
  const sentInitial = useRef(false);

  useEffect(() => {
    setMsgs([{ role: "bot", text: hasProfile
      ? `Hi${startupName ? `, I know ${startupName}` : ""}. I already have your startup profile, so ask me anything: what to apply for, when it closes, whether you qualify.`
      : "Hi, I'm your guide to Canadian innovation programs. Ask me what fits, when it closes or whether you qualify." + (signedIn ? " Add your startup to your profile and I'll remember it." : " Sign in and I'll remember your startup."),
      suggestions: START }]);
  }, [hasProfile, startupName, signedIn]);
  useEffect(() => { if (box.current) box.current.scrollTop = box.current.scrollHeight; }, [msgs, busy]);

  const send = async (q) => {
    const message = (q ?? text).trim();
    if (!signedIn || !message || busy) return;
    setText(""); setBusy(true);
    setMsgs((m) => [...m, { role: "user", text: message }]);
    try {
      const r = (await api.post("/navigator/chat", { message, focus, profile: hasProfile ? undefined : formProfile })).data;
      setFocus(r.focus || null);
      setMsgs((m) => [...m, { role: "bot", text: r.reply, cards: r.cards, communities: r.communities, suggestions: r.suggestions, offer: r.proposal ? { proposal: r.proposal, state: "idle" } : null }]);
    } catch (e) {
      setMsgs((m) => [...m, { role: "bot", text: errMsg(e, "I couldn't answer that just now. Please try again.") }]);
    } finally { setBusy(false); }
  };

  const setOffer = (i, patch) => setMsgs((m) => m.map((x, j) => (j === i && x.offer ? { ...x, offer: { ...x.offer, ...patch } } : x)));
  const addOffer = async (i) => {
    const p = msgs[i]?.offer?.proposal;
    if (!p) return;
    setOffer(i, { state: "saving", error: null });
    try {
      const r = (await api.post("/navigator/note/apply", { needs: p.needs?.add, problem: p.problem?.after, goal: p.goal?.after })).data;
      setOffer(i, { state: "added", canUndo: !!r.can_undo });
    } catch (e) { setOffer(i, { state: "idle", error: errMsg(e, "I couldn't add that just now. Please try again.") }); }
  };
  const undoOffer = async (i) => {
    try { await api.post("/navigator/note/undo"); setOffer(i, { state: "undone" }); }
    catch (e) { setOffer(i, { error: errMsg(e, "I couldn't undo that just now.") }); }
  };

  // Opened with a question already typed (from the Home bar, or a program's "Ask" button): ask it once, right away.
  useEffect(() => { if (msgs && initialMessage && !sentInitial.current) { sentInitial.current = true; send(initialMessage); } }, [msgs]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!signedIn) {
    return (
      <section className={cx("flex min-h-0 flex-col items-center justify-center rounded-2xl border border-line bg-surface p-8 text-center", className)} aria-label="Ask the guide" data-testid="guide-chat" data-state="signed-out">
        <span className="flex h-12 w-12 items-center justify-center rounded-full" style={{ background: "var(--accent)", color: "var(--on-accent)" }}><Compass className="h-6 w-6" aria-hidden /></span>
        <h3 className="mt-4 text-xl font-bold" style={{ letterSpacing: "-0.02em" }}>Sign in to ask the guide</h3>
        <p className="mt-2 max-w-sm text-sm leading-relaxed text-muted">The guide answers from your own startup profile: what to apply for, when it closes, whether you qualify. It is free with your account.</p>
        <Link to="/login?next=navigator" className="btn-ghost mt-5 !px-6 !py-3 text-sm" data-testid="guide-signin">Sign in</Link>
      </section>
    );
  }
  if (!msgs) return null;
  const last = msgs[msgs.length - 1];
  return (
    <section className={cx("flex min-h-0 flex-col rounded-2xl border border-line bg-surface", className)} aria-label="Ask the guide" data-testid="guide-chat" data-ph-mask>
      <div ref={box} className="min-h-0 flex-1 space-y-4 overflow-y-auto p-4" aria-live="polite">
        {msgs.map((m, i) => m.role === "user" ? (
          <div key={i} className="flex justify-end"><p className="max-w-[85%] rounded-2xl rounded-br-md px-4 py-2.5 text-sm" style={{ background: "var(--accent)", color: "var(--on-accent)" }} data-testid="guide-user">{m.text}</p></div>
        ) : (
          <div key={i} className="flex gap-3" data-testid="guide-bot">
            <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-full" style={{ background: "var(--accent)", color: "var(--on-accent)" }}><Compass className="h-4 w-4" aria-hidden /></span>
            <div className="min-w-0 flex-1">
              <p className="text-[15px] leading-relaxed">{m.text}</p>
              <Cards cards={m.cards} /><Communities list={m.communities} />
              {m.offer && <ProfileOffer offer={m.offer} onAdd={() => addOffer(i)} onSkip={() => setOffer(i, { state: "skipped" })} onUndo={() => undoOffer(i)} />}
            </div>
          </div>
        ))}
        {busy && <div className="flex gap-3"><span className="h-8 w-8 shrink-0" /><span className="flex items-center gap-1 pt-2" aria-label="Thinking">{[0, 1, 2].map((d) => <span key={d} className="h-2 w-2 animate-pulse rounded-full bg-ink/40" style={{ animationDelay: `${d * 150}ms` }} />)}</span></div>}
      </div>
      {last?.role === "bot" && last.suggestions?.length > 0 && !busy && (
        <div className="flex flex-wrap gap-2 px-4 pb-3">{last.suggestions.map((s) => <button key={s} type="button" onClick={() => send(s)} className="rounded-full border border-line px-3 py-1.5 text-sm text-muted transition hover:text-ink" data-testid="guide-suggestion">{s}</button>)}</div>
      )}
      <form onSubmit={(e) => { e.preventDefault(); send(); }} className="flex items-center gap-2 border-t border-line p-3">
        <input className="input min-w-0 flex-1" value={text} onChange={(e) => setText(e.target.value)} maxLength={500} placeholder="Ask, or tell me what you need…" aria-label="Ask the guide" data-testid="guide-input" />
        <button type="submit" disabled={busy || !text.trim()} aria-label="Send" data-testid="guide-send" className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full disabled:opacity-40" style={{ background: "var(--accent)", color: "var(--on-accent)" }}><ArrowUp className="h-5 w-5" /></button>
      </form>
    </section>
  );
}
