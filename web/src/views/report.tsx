/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */
import { useEffect, useRef, useState } from "preact/hooks";
import { download, mode, textOf } from "../api";
import { getLang, t } from "../i18n";
import { go } from "../router";
import { Button, Busy, Icon, Problem, useAct, useLoad } from "../ui";
import { reportStyles } from "../onefile";
import { mapAsk } from "./map";

declare const ONE_FILE: boolean;             // true in the app that is one file; set by the build
const FILES = ["report", "evidence", "decisions", "bods"] as const;

export function Report({ data, reload }: { data: any; reload: () => void }) {
  const id = data.id;
  const [lang, setLang] = useState<string>(getLang());
  const [all, setAll] = useState(false);
  const want = { lang, matches: all ? "all" : "", ...mapAsk(id) };
  const { data: html, error } = useLoad(() => data.sources.length ? textOf(`/cases/${id}/report`, want) : Promise.resolve(null), [id, lang, all, data.head.entries]);
  const act = useAct();
  const open = data.counts?.to_review ?? 0;
  const save = (what: string) => act.run(async () => { await download(`/cases/${id}/export/${what}`, want); reload(); });
  return (
    <div class="page">
      <header class="pagehead"><div><h1>{t("nav.report")}</h1><p class="sub">{t("rv.lead")}</p></div></header>
      {!data.sources.length ? <p class="empty">{t("over.next_sources")}</p> : <>
        {open > 0 && <p class="problem" data-a="repset"><Icon name="warn" /> <span>{t("rep.s_open", { n: open })} <button type="button" class="linklike" data-g="rv.review" onClick={() => go({ caseId: id, section: "matches" })}>{t("over.go_review")}</button></span></p>}
        <section class="repset" data-a="repset">
          <label data-g="rv.lang"><span>{t("rv.lang")}</span><select value={lang} onChange={e => setLang(e.currentTarget.value)}><option value="en" lang="en">English</option><option value="fr" lang="fr">Français</option></select></label>
          <label class="tick" data-g="rv.weak"><input type="checkbox" checked={all} onChange={e => setAll(e.currentTarget.checked)} /> {t("rv.weak")}</label>
          <p class="hint">{t("rv.map")} <button type="button" class="linklike" data-g="rv.map" onClick={() => go({ caseId: id, section: "map" })}>{t("nav.map")}</button></p>
        </section>
        <section data-a="files"><h2>{t("rv.save")}</h2>
          <ul class="files">{FILES.map(f => <li key={f}><div><b>{t("rv." + f)}</b><p class="hint">{t(`rv.${f}_why`)}</p></div><Button g={`rv.${f}`} kind={f === "report" ? "main" : "plain"} disabled={act.busy} onClick={() => save(f)} aria-label={t("rv.save_it", { what: t("rv." + f) })}><Icon name="file" /> {t("rv.save_short")}</Button></li>)}</ul>
          <Problem error={act.error} />
          <p class="hint">{t("rv.logged")}{mode() !== "page" && <> {t("rv.pdf")}</>}</p></section>
        <section data-a="preview"><h2>{t("rv.preview")}</h2>
          <Problem error={error} />{!html && !error ? <Busy /> : html && <Sheet html={html} />}</section>
      </>}
    </div>
  );
}

/** The report as it will be saved, kept apart from the app's own styles. Its rules come from a file:
 *  the app's security policy lets no style stand in the page itself. */
function Sheet({ html }: { html: string }) {
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = box.current!;
    const root = el.shadowRoot ?? el.attachShadow({ mode: "open" });
    let css: Element | null = root.querySelector("link,style");
    if (!css) {
      if (ONE_FILE) { css = document.createElement("style"); css.textContent = reportStyles(); }
      else { css = document.createElement("link"); css.setAttribute("rel", "stylesheet"); css.setAttribute("href", "report.css"); }
      root.append(css);
    }
    const doc = new DOMParser().parseFromString(html, "text/html");
    [...root.children].forEach(x => x !== css && x.remove());
    root.append(...[...doc.querySelectorAll(".report")].map(x => document.importNode(x, true)));
  }, [html]);
  return <div class="sheet" data-g="rv.preview" ref={box} role="region" aria-label={t("rv.preview")} tabIndex={0} />;
}
