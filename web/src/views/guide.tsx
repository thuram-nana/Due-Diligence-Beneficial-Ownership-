/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */
/** The way through the invented example: five steps of one press each, shown one at
 *  a time on the screen where it happens, with the button named as it is written there.
 *  Compare, answer, give a reason, record, see the map. Never in a real investigation. */
import type { ComponentChildren } from "preact";
import { useEffect, useRef, useState } from "preact/hooks";
import { keep, kept } from "../api";
import { t } from "../i18n";
import { Button, Icon } from "../ui";

const here: Record<string, string> = {};                 // for a browser that keeps nothing
const made: Record<string, string[]> = {};               // the two records decided on last; the counts may not have come back yet
const state = (id: string) => here[id] ?? kept("guide." + id);
const note = (id: string, s: "map" | "closed") => { here[id] = s; keep("guide." + id, s); };

export interface Way { on: boolean; decided: boolean; seen: boolean; close: () => void; saw: () => void; did: (records?: string[]) => void; pair?: string[] }

/** Where the person stands: nothing decided yet, something decided, the map seen, or the guide closed. */
export function useGuide(data: any): Way {
  const [, redraw] = useState(0);
  const v = data.counts?.verdict ?? {}, id = data.id as string;
  const last = data.recent?.find((e: any) => e.type === "decision" && e.data.verdict !== "candidate")?.data;        // decided at an earlier visit
  return {
    on: !!data.case.invented && !data.guide && !!data.run && state(id) !== "closed",
    decided: !!made[id] || ["supported", "rejected", "inconclusive"].some(k => v[k] > 0),
    seen: state(id) === "map",
    close: () => { note(id, "closed"); redraw(n => n + 1); },
    saw: () => { if (!state(id)) note(id, "map"); },
    did: (records = []) => { made[id] = records; },
    pair: made[id]?.length ? made[id] : last && [last.a, last.b],
  };
}

/** `brief`: once done, only its title stays, where nothing under the person's finger moves by it. */
export function Step({ n, title, text, done, brief, focus, onClose, children }: { n: number; title: string; text: string; done?: boolean; brief?: boolean; focus?: boolean; onClose: () => void; children?: ComponentChildren }) {
  const head = useRef<HTMLParagraphElement>(null);
  useEffect(() => { if (focus) head.current?.focus({ preventScroll: true }); if (focus && n === 5) head.current?.closest(".guide")?.scrollIntoView?.({ block: "nearest" }); }, [focus]);
  return (
    <aside class={"guide" + (done ? " past" : "")} data-step={n} aria-label={t("g.step", { n })}>
      <p class="gtitle" ref={head} tabIndex={-1}><span class="gstep">{done && <Icon name="check" />}{t("g.step", { n })}</span> <b>{title}</b></p>
      {!done && <button type="button" class="close" data-g="g.close" aria-label={t("g.close")} title={t("g.close")} onClick={onClose}><Icon name="x" /></button>}
      {!(done && brief) && <p class="gtext">{text}</p>}
      {children && !done && <div class="actions">{children}</div>}
    </aside>
  );
}

/** From the list or from a match already open: the last step, once something is decided. */
export const ToMap = ({ g, go }: { g: Way; go: () => void }) =>
  <Step n={5} focus title={t("g.map")} text={t("g.map_text", { button: t("g.map_go") })} onClose={g.close}><Button g="g.go" kind="main" onClick={go}>{t("g.map_go")} <Icon name="right" /></Button></Step>;
