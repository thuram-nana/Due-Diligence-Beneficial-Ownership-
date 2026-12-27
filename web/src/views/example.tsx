/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */
/** The invented example: one press, from anywhere, leads to a match that waits for a decision. */
import { api, get } from "../api";
import { getLang, t } from "../i18n";
import { go } from "../router";
import { Busy, Button, Icon, Problem, useAct } from "../ui";

/** The first match that waits for a decision, or the overview when there is none. */
export async function openFirst(id: string): Promise<void> {
  const first = (await get(`/cases/${id}/matches`, { verdict: "candidate", view: "strong,unclear", count: 1 })).items[0];
  go(first ? { caseId: id, section: "matches", item: first.id } : { caseId: id, section: "overview" });
}

/** Open the example that is already here, or make it, and go to its first undecided match. */
export async function openExample(): Promise<void> {
  let id: string | undefined;
  try { id = (await get<{ cases: any[] }>("/cases")).cases.find(c => c.invented && !c.problem && c.to_review)?.id; } catch { /* the list is not needed to make a new one */ }
  id ??= (await api("POST", "/cases/example", { json: { lang: getLang() } })).id as string;
  await openFirst(id);
}

export function ExampleButton({ main }: { main?: boolean }) {
  const act = useAct();
  return <><Button g="start.demo" kind={main ? "main" : "plain"} disabled={act.busy} onClick={() => act.run(openExample)}>{t("start.demo")} <Icon name="right" /></Button>
    {act.busy && <Busy text={t("start.busy")} />}<Problem error={act.error} /></>;
}

/** In an investigation without sources: another way on for someone who has no file. */
export function NoFile() {
  return <section class="nofile"><p><b>{t("start.nofile")}</b> {t("start.nofile_why")}</p><ExampleButton /></section>;
}
