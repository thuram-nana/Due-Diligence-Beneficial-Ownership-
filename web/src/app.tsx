/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */
import { useEffect, useState } from "preact/hooks";
import { get, getReviewer, keep, kept, mode, setNameAsker, setReviewer } from "./api";
import { chapterOf } from "./guide/plan";
import { touring, useDemo, useTour } from "./guide/state";
import { Tour, Welcome } from "./guide/tour";
import { getLang, setLang, t, type Lang } from "./i18n";
import { go, usePlace } from "./router";
import { Button, Busy, Dialog, Field, Icon, Mark, Problem, useLoad } from "./ui";
import { Book } from "./views/book";
import { Checks } from "./views/checks";
import { History } from "./views/history";
import { OwnershipMap } from "./views/map";
import { Report } from "./views/report";
import { Matches } from "./views/matches";
import { Sources } from "./views/sources";
import { RoomNote } from "./views/room";
import { Overview, Start } from "./views/start";

const LANGS: Record<Lang, string> = { en: "English", fr: "Français" };
const NAV = ["overview", "sources", "matches", "map", "checks", "report", "history", "guide"];

declare const PAGE_VERSION: string;          // when this copy of the page was made; set by the page's build

/** Both buttons named "Guide" do the same: they open it at the part for the screen that is open. */
const toGuide = (p: { caseId?: string; section: string; item?: string }) => { if (p.section !== "guide") go({ caseId: p.caseId, section: "guide", item: chapterOf(p.section, p.item) }); };

export function App({ newer }: { newer?: boolean } = {}) {
  const place = usePlace();
  const [, redraw] = useState(0);
  const [who, setWho] = useState(getReviewer());
  const [asking, ask] = useState<null | ((ok: boolean) => void)>(null);
  const tour = useTour(), demo = useDemo("reviewer");
  useEffect(() => { setNameAsker(() => new Promise(ok => ask(() => ok))); }, []);
  const answer = (n?: string) => { if (n) { setReviewer(n); setWho(n); } const done = asking; ask(null); done?.(!!n); };
  const [theme, setTheme] = useState(document.documentElement.dataset.theme ?? "");
  const lang = (l: Lang) => { setLang(l); keep("lang", l); redraw(n => n + 1); };
  const dark = theme === "dark" || (!theme && !!window.matchMedia?.("(prefers-color-scheme: dark)").matches);
  const flip = () => { const x = dark ? "light" : "dark"; document.documentElement.dataset.theme = x; keep("theme", x); setTheme(x); };
  return (
    <>
      <a class="skip" href="#main" data-g="top.skip" onClick={e => { e.preventDefault(); document.getElementById("main")?.focus(); }}>{t("app.skip")}</a>
      <header class="top" data-a="top">
        <button type="button" class="brand" data-g="top.brand" onClick={() => go({ section: "start" })}><Mark size={38} /><span>{t("app.name")}<small>{t("app.preview")}</small></span></button>
        <span class="grow" />
        <button type="button" class="tool" data-g="top.guide" aria-current={place.section === "guide" ? "page" : undefined} onClick={() => toGuide(place)}>{t("nav.guide")}</button>
        {who && <button type="button" class="who" data-g="top.who" onClick={() => ask(() => () => {})} aria-label={`${t("reviewer.change")}: ${who}`} title={t("reviewer.change")}><Icon name="person" /><span>{who}</span></button>}
        <div class="langs" role="group" aria-label="Language / Langue">{(["en", "fr"] as Lang[]).map(l =>
          <button key={l} type="button" data-g="top.lang" lang={l} aria-pressed={l === getLang()} aria-label={LANGS[l]} onClick={() => lang(l)}><span class="full">{LANGS[l]}</span><span class="short" aria-hidden="true">{l.toUpperCase()}</span></button>)}</div>
        {mode() !== "page" && <button type="button" class="tool theme" data-g="top.theme" onClick={flip}>{t(dark ? "theme.light" : "theme.dark")}</button>}
      </header>
      <RoomNote caseId={place.caseId} />
      {place.caseId ? <Case key={place.caseId} id={place.caseId} section={place.section} item={place.item} /> : <main id="main" tabIndex={-1}>{place.section === "guide" ? <Book chapter={place.item} /> : <Start />}</main>}
      {(asking || demo) && <Reviewer name={who} first={!who || demo} onClose={() => answer()} onDone={answer} />}
      <footer class={"foot" + (place.caseId ? " inside" : "")}>{t("app.by")} · {mode() !== "page" && t("app.offline_note")}{mode() !== "server" && <span class="copy"> {t(mode() === "file" ? "app.file_of" : "app.copy_of", { v: PAGE_VERSION })}{newer && <b> {t("app.newer")}</b>}</span>}</footer>
      {tour.on ? <Tour /> : <Welcome redraw={() => redraw(n => n + 1)} />}
    </>
  );
}

function Case({ id, section, item }: { id: string; section: string; item?: string }) {
  const { data, error, reload } = useLoad(() => get(`/cases/${id}`), [id]);
  useEffect(() => { document.title = data ? `${data.case.title} · ${t("app.name")}` : t("app.name"); return () => { document.title = t("app.name"); }; }, [data?.case.title, getLang()]);
  useEffect(() => {
    document.getElementById("main")?.scrollTo?.(0, 0);
  }, [section, !!data]);
  useEffect(() => { if (data?.guide && !touring()) go({ section: "start" }, "instead"); }, [data?.guide]);          // the guide's own example is seen in the guide only
  const [menu, setMenu] = useState(false);             // on a phone the sections are a menu, so that no name is cut off
  const to = (s: string) => { if (menu) { setMenu(false); document.getElementById("main")?.focus(); } if (s === "guide") toGuide({ caseId: id, section, item }); else go({ caseId: id, section: s }); };
  const badge: Record<string, number> = data ? { sources: data.sources.length, matches: data.counts.to_review ?? 0 } : {};
  return (
    <div class="case">
      <nav class={"side" + (menu ? " open" : "")} data-a="side" aria-label={t("app.menu")} onKeyDown={e => { if (e.key === "Escape" && menu) { setMenu(false); document.getElementById("sections")?.focus(); } }}>
        <button type="button" class="all" data-g="side.all" onClick={() => go({ section: "start" })}>{t("nav.all")}</button>
        <button type="button" class="now" data-g="side.menu" id="sections" aria-expanded={menu} aria-controls="sectionlist" onClick={() => setMenu(!menu)}><span class="sr">{t("app.menu")}: </span><b>{t("nav." + section)}</b> <Icon name={menu ? "up" : "down"} /></button>
        <ul id="sectionlist">{NAV.map(s => <li key={s}><button type="button" data-g={"side." + s} aria-current={s === section ? "page" : undefined} onClick={() => to(s)}>{t("nav." + s)}{!!badge[s] && <span class="badge">{badge[s]}</span>}</button></li>)}</ul>
      </nav>
      <main id="main" tabIndex={-1}>
        {error ? <div class="page"><Problem error={error}><Button g="retry" kind="quiet" onClick={reload}>{t("act.retry")}</Button></Problem></div> : !data ? <Busy /> :
          section === "sources" ? <Sources key={item ?? "list"} data={data} reload={reload} item={item} /> :
          section === "matches" ? <Matches data={data} reload={reload} item={item} /> :
          section === "map" ? <OwnershipMap key={item ?? "start"} data={data} item={item} /> :
          section === "checks" ? <Checks data={data} /> :
          section === "report" ? <Report data={data} reload={reload} /> :
          section === "guide" ? <Book caseId={id} chapter={item} /> :
          section === "history" ? <History data={data} reload={reload} /> :
          <Overview data={data} reload={reload} />}
      </main>
    </div>
  );
}

function Reviewer({ name, first, onDone, onClose }: { name: string; first: boolean; onDone: (n: string) => void; onClose: () => void }) {
  const [v, set] = useState(name || kept("reviewer"));
  return (
    <Dialog a="reviewer" title={t("reviewer.title")} onClose={onClose}>
      <form class="form" onSubmit={e => { e.preventDefault(); if (v.trim().length > 1) onDone(v); }}>
        <Field g="reviewer.name" label={t("reviewer.name")} hint={t("reviewer.why")}>{(i, h) => <input id={i} aria-describedby={h} value={v} maxLength={80} autocomplete="name" onInput={e => set(e.currentTarget.value)} />}</Field>
        <div class="dfoot"><Button g="cancel" onClick={onClose}>{t("act.cancel")}</Button><Button g={first ? "reviewer.start" : "save"} kind="main" type="submit" disabled={v.trim().length < 2}>{t(first ? "reviewer.start" : "act.save")}</Button></div>
      </form>
    </Dialog>
  );
}
