/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */
/** The guide as a place in the app: every chapter to read at any time, and to be shown again on the screens themselves. */
import { useEffect, useRef } from "preact/hooks";
import { mode } from "../api";
import { Drawing } from "../guide/drawings";
import { Explained } from "../guide/explained";
import { CHAPTERS, STOPS, WORDS } from "../guide/plan";
import { begin, leftAt, useTour } from "../guide/state";
import { t } from "../i18n";
import { go } from "../router";
import { Button, Icon } from "../ui";

/** Two chapters have no screen of their own: the words, and how to start the app and keep what is in it. */
const PAGES = [...CHAPTERS.map(c => c.id), "words", "setup"];

export function Book({ caseId, chapter }: { caseId?: string; chapter?: string }) {
  useTour();
  const id = PAGES.includes(chapter ?? "") ? chapter! : PAGES[0], i = PAGES.indexOf(id), c = CHAPTERS.find(x => x.id === id), left = leftAt();
  const head = useRef<HTMLHeadingElement>(null), first = useRef(true);
  const to = (item: string) => go({ caseId, section: "guide", item });
  useEffect(() => { if (first.current) first.current = false; else { head.current?.focus({ preventScroll: true }); head.current?.scrollIntoView?.({ block: "nearest" }); } }, [id]);
  return (
    <div class="page book">
      <header class="pagehead"><div><h1>{t("nav.guide")}</h1><p class="sub">{t("book.lead", { n: STOPS.length })}</p></div></header>
      <div class="actions bookstart">
        <Button g="tour.begin" kind="main" onClick={() => begin()}>{t("book.whole")} <Icon name="right" /></Button>
        {left > 1 && <Button g="tour.begin" onClick={() => begin(left)}>{t("book.continue", { n: left + 1 })}</Button>}</div>
      <div class="bookbody">
        <nav class="bookindex" aria-label={t("book.chapters")}><ol>{PAGES.map((p, n) => (
          <li key={p}><button type="button" data-g="book.chapter" aria-current={p === id ? "page" : undefined} onClick={() => to(p)}><span aria-hidden="true">{n + 1}</span> {t("chap." + p)}</button></li>))}</ol></nav>
        <article>
          <h2 ref={head} tabIndex={-1}>{t("chap." + id)}</h2>
          <p class="lead">{t(`chap.${id}_why`)}</p>
          {c && c.stops.some(s => s.at) && <p><Button g="book.show" onClick={() => begin(0, id)}>{t("book.show", { n: c.stops.length })} <Icon name="right" /></Button></p>}
          {c?.stops.map(s => <section key={s.id} data-stop={`${id}.${s.id}`}><h3>{t(`tour.${id}.${s.id}_t`)}</h3>{s.picture && <Drawing name={s.picture} />}<p class="say">{t(`tour.${id}.${s.id}`)}</p><Explained keys={s.keys} /></section>)}
          {id === "words" && <dl class="explained words">{WORDS.map(w => <div key={w}><dt>{t("word." + w)}</dt><dd>{t(`word.${w}_is`)}</dd></div>)}</dl>}
          {id === "setup" && ["open", { server: "keep", page: "keep_page", file: "keep_file" }[mode()], ...(mode() === "server" ? [] : ["full"]), "move", mode() === "server" ? "size" : "size_page", "new"].map(x => <section key={x}><h3>{t(`setup.${x.replace(/_\w+/, "")}_t`)}</h3><p class="say">{t("setup." + x)}</p></section>)}
          <div class="actions booknext">{i > 0 && <Button g="book.chapter" onClick={() => to(PAGES[i - 1])}><Icon name="left" /> {t("chap." + PAGES[i - 1])}</Button>}
            {i < PAGES.length - 1 && <Button g="book.chapter" onClick={() => to(PAGES[i + 1])}>{t("chap." + PAGES[i + 1])} <Icon name="right" /></Button>}</div>
        </article>
      </div>
    </div>
  );
}
