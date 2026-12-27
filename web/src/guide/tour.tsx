/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */
/** The guide as a person clicks through it: one step at a time beside the screen it explains, with that part
 *  of the screen lit. The screen shows, it does not act: its buttons are at rest until the guide is closed. */
import { useEffect, useLayoutEffect, useRef, useState } from "preact/hooks";
import { getLang, setLang, t, type Lang } from "../i18n";
import { keep } from "../api";
import { Button, Busy, Dialog, Icon, Mark, Problem } from "../ui";
import { openExample } from "../views/example";
import { Explained } from "./explained";
import { Drawing } from "./drawings";
import { CHAPTERS, STOPS } from "./plan";
import { begin, chapterAt, finish, isNew, prepare, skip, step, useTour } from "./state";

/** Greets a person the first time the app is opened in this browser. Whoever knows the app skips it with one press. */
export function Welcome({ redraw }: { redraw: () => void }) {
  useTour();
  if (!isNew()) return null;
  const other: Lang = getLang() === "en" ? "fr" : "en";
  return (
    <Dialog title={t("tour.hello")} onClose={skip} a="welcome">
      <div class="welcome">
        <Mark size={110} />
        <p>{t("tour.hello_text", { n: STOPS.length })}</p>
        <p>{t("tour.hello_safe")}</p>
        <div class="actions"><Button g="tour.begin" kind="main" data-autofocus onClick={() => begin()}>{t("tour.begin")} <Icon name="right" /></Button>
          <Button g="tour.skip" kind="quiet" onClick={skip}>{t("tour.skip")}</Button></div>
        <p class="hint">{t("tour.hello_later")} <button type="button" class="linklike" data-g="top.lang" lang={other} onClick={() => { setLang(other); keep("lang", other); redraw(); }}>{other === "fr" ? "Lire en français" : "Read in English"}</button></p>
      </div>
    </Dialog>
  );
}

/** The part of the screen that a step speaks of. It may take a moment to appear. */
const find = (name?: string) => name ? [...document.querySelectorAll<HTMLElement>(`#app [data-a~="${name}"]`)] : [];
const SETTLE = 1500;

export function Tour() {
  const s = useTour(), stop = STOPS[s.at];
  const card = useRef<HTMLDivElement>(null), head = useRef<HTMLHeadingElement>(null), spot = useRef<HTMLDivElement>(null);
  const [found, setFound] = useState<boolean | undefined>(undefined);
  const [more, setMore] = useState(false);
  const waits = !!stop.place && stop.place !== "start" && !s.example;

  useLayoutEffect(() => { head.current?.focus({ preventScroll: true }); card.current?.scrollTo?.(0, 0); }, [s.at]);

  // The screen behind is only shown. A press on it does nothing, and the keyboard stays with the guide.
  useEffect(() => {
    const outside = (e: Event) => !(e.target as Element)?.closest?.(".tour");
    const still = (e: Event) => { if (outside(e)) { e.preventDefault(); e.stopPropagation(); } };
    const key = (e: KeyboardEvent) => {
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); finish(); return; }
      if (e.key === "ArrowRight" || e.key === "ArrowLeft") { e.preventDefault(); e.stopPropagation(); card.current?.querySelector<HTMLButtonElement>(e.key === "ArrowRight" ? "[data-next]" : "[data-back]")?.click(); return; }
      if (e.key === "Tab") {
        const all = [...card.current!.querySelectorAll<HTMLElement>("button:not([disabled])")], a = document.activeElement as HTMLElement, i = all.indexOf(a);
        e.preventDefault(); e.stopPropagation();
        all[(i < 0 ? (e.shiftKey ? all.length - 1 : 0) : i + (e.shiftKey ? -1 : 1) + all.length) % all.length]?.focus();
        return;
      }
      if (outside(e)) { e.preventDefault(); }
      e.stopPropagation();
    };
    const kinds = ["click", "submit", "drop", "dragover", "input", "change"];
    kinds.forEach(k => document.addEventListener(k, still, true));
    document.addEventListener("keydown", key, true);
    return () => { kinds.forEach(k => document.removeEventListener(k, still, true)); document.removeEventListener("keydown", key, true); };
  }, []);

  // Find the part, bring it into view, and keep the light on it while the screen fills or moves.
  useEffect(() => {
    setFound(undefined);
    const box = spot.current!; box.hidden = true;
    if (!stop.at || waits) return;
    const t0 = Date.now(); let seen = 0, last = "";
    const place = () => {
      const all = find(stop.at), rects = all.map(e => e.getBoundingClientRect()).filter(r => r.width && r.height);
      if (!all.length) { box.hidden = true; if (Date.now() - t0 > 12_000) setFound(false); return; }
      if (!seen) { seen = Date.now(); setFound(true); }
      if (!rects.length) return;
      const x = Math.min(...rects.map(r => r.left)), y = Math.min(...rects.map(r => r.top)), w = Math.max(...rects.map(r => r.right)) - x, h = Math.max(...rects.map(r => r.bottom)) - y;
      const now = [x, y, w, h].map(Math.round).join();
      if (now !== last && Date.now() - seen < SETTLE) {                       // still arriving: what came in above may have pushed it away
        const room = document.getElementById("app")!.clientHeight;
        all[0].scrollIntoView?.({ block: h > room * 0.6 ? "start" : "center", inline: "nearest" });
        last = [x, y, w, h].map(Math.round).join();
        const r = all[0].getBoundingClientRect(); if (Math.round(r.top) !== Math.round(y)) return void requestAnimationFrame(place);
      }
      last = now; box.hidden = false;
      Object.assign(box.style, { left: x - 6 + "px", top: y - 6 + "px", width: w + 12 + "px", height: h + 12 + "px" });
    };
    place();
    const timer = setInterval(place, 150);
    addEventListener("scroll", place, true); addEventListener("resize", place);
    return () => { clearInterval(timer); removeEventListener("scroll", place, true); removeEventListener("resize", place); };
  }, [s.at, waits]);

  // A card longer than the window says so. Nothing marks it otherwise where scroll bars hide themselves.
  useEffect(() => {
    const c = card.current!, look = () => setMore(c.scrollHeight - c.clientHeight - c.scrollTop > 12);
    look();
    const watch = typeof ResizeObserver === "function" ? new ResizeObserver(look) : undefined;
    [c, ...c.children].forEach(x => watch?.observe(x));
    c.addEventListener("scroll", look); addEventListener("resize", look);
    return () => { watch?.disconnect(); c.removeEventListener("scroll", look); removeEventListener("resize", look); };
  }, [s.at, waits, found]);

  const c = chapterAt(s.at), chapter = CHAPTERS[c], whole = s.first === 0 && s.last === STOPS.length - 1, end = s.at === s.last;
  const n = s.at - s.first + 1, of = s.last - s.first + 1, id = `tour.${stop.chapter}.${stop.id}`;
  return (
    <div class="tour" data-stop={`${stop.chapter}.${stop.id}`} data-found={!stop.at ? "none" : found === undefined ? "wait" : found ? "yes" : "no"}>
      <div class="spot" ref={spot} hidden aria-hidden="true" />
      <div class="tourcard" role="dialog" aria-modal="true" aria-labelledby="tour-title" ref={card}>
        <div class="tourhead"><p>{t("tour.count", { n, of })}<b>{t("chap." + chapter.id)}</b></p>
          <button type="button" class="close" data-g="tour.leave" aria-label={t("tour.leave")} title={t("tour.leave")} onClick={() => finish()}><Icon name="x" /></button></div>
        <progress max={of} value={n} aria-hidden="true" />
        <h2 id="tour-title" ref={head} tabIndex={-1}>{t(id + "_t")}</h2>
        {waits ? (s.error ? <Problem error={s.error}><Button g="retry" kind="quiet" onClick={prepare}>{t("act.retry")}</Button></Problem> : <Busy text={t("tour.preparing")} />) : <>
          {stop.picture && <Drawing name={stop.picture} />}
          <p class="say">{t(id)}</p>
          <Explained keys={stop.keys} />
          {found === false && <p class="hint">{t("tour.not_found")}</p>}</>}
        {end && whole && <div class="actions"><Button g="start.demo" kind="main" onClick={() => { finish({ section: "start" }); openExample().catch(() => {}); }}>{t("tour.try")} <Icon name="right" /></Button></div>}
        <div class="tourfoot">
          {more && <p class="tourmore" aria-hidden="true"><span>{t("tour.more")} <Icon name="down" /></span></p>}
          <Button g="tour.back" data-back disabled={s.at === s.first} onClick={() => step(s.at - 1)}><Icon name="left" /> {t("tour.back")}</Button>
          {!end ? <Button g="tour.next" kind="main" data-next onClick={() => step(s.at + 1)}>{t("tour.next")} <Icon name="right" /></Button> :
            <Button g="tour.leave" kind={whole ? "plain" : "main"} data-next onClick={() => finish()}>{t("tour.leave")}</Button>}
        </div>
      </div>
    </div>
  );
}
