/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */
/** The notes above every screen on what the browser keeps: before it is full, and when it kept nothing. One at a time, the most serious. */
import { useState } from "preact/hooks";
import { mode, saveCase } from "../api";
import { t } from "../i18n";
import { LIMITS, near, size, tight, used, useStore } from "../room";
import { Button, Icon, Problem, useAct } from "../ui";

export function RoomNote({ caseId }: { caseId?: string }) {
  const s = useStore(), act = useAct(), [closed, close] = useState<string[]>([]);
  if (mode() === "server") return null;
  const lost = s.unsaved[0], mine = caseId ? s.sizes[caseId] ?? 0 : 0, level = near(s), more = t(mode() === "file" ? "room.more_file" : "room.more_page");
  const full = level ? t(tight(s) ? "room.tight" : "room.much", { size: size(used(s)) }) : "";
  const [key, text] =
    !s.works ? ["none", t(mode() === "file" ? "app.file_note_lost" : "app.page_note_lost")] :
    s.unread ? caseId || lost ? ["unread:" + s.failed, t("room.unread") + (lost ? " " + t("room.unread_now", { title: lost.title }) : "")] : ["", ""] :
    lost ? ["unsaved:" + s.failed, t("room.unsaved", { title: lost.title })] :
    s.full ? ["full:" + s.failed, t("room.full") + " " + more] :
    level === 2 ? ["last", full + " " + t("room.last") + " " + t("room.make") + " " + more] :
    mine >= LIMITS.one ? ["big:" + caseId, t("room.big", { size: size(mine), max: size(LIMITS.one) }) + " " + more] :
    level ? ["near", full + " " + t("room.make") + " " + more] : ["", ""];
  if (!key || closed.includes(key)) return null;
  const serious = !s.works || s.unread || !!lost || s.full || level === 2;
  return (
    <div class={"pagenote" + (serious ? " serious" : "")} data-note={key.split(":")[0]} role={serious ? "alert" : "status"}>
      <Icon name="warn" /><p>{text}</p>
      {lost && <Button g="over.save_file" disabled={act.busy} onClick={() => act.run(() => saveCase(lost.id))}><Icon name="file" /> {t("case.save_file")}</Button>}
      <button type="button" class="close" data-g="close" aria-label={t("act.close")} onClick={() => close([...closed, key])}><Icon name="x" /></button>
      <Problem error={act.error} />
    </div>
  );
}
