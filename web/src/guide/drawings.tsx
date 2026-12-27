/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */
/** Small drawings for the parts of the guide that have no screen to show. Made for this app. */
import { t } from "../i18n";

const Card = ({ x, y, rows }: { x: number; y: number; rows: number[] }) => (
  <g transform={`translate(${x} ${y})`}><rect class="paper" width="92" height="62" rx="4" /><circle class="dot" cx="17" cy="18" r="7" />
    <path class="ink" d={`M32 15h${rows[0]}M32 23h${rows[1]}`} /><path class="faint" d={`M10 38h${rows[2]}M10 48h${rows[3]}`} /></g>);

export function Drawing({ name }: { name: string }) {
  if (name === "two") return (
    <svg class="drawing" viewBox="0 0 300 96" role="img" aria-label={t("draw.two")}>
      <Card x={16} y={17} rows={[44, 26, 66, 40]} /><Card x={192} y={17} rows={[38, 32, 58, 48]} />
      <path class="maybe" d="M112 48H188" /><circle class="paper" cx="150" cy="48" r="17" /><text x="150" y="54.5" text-anchor="middle">?</text></svg>);
  if (name === "own") return (
    <svg class="drawing" viewBox="0 0 300 118" role="img" aria-label={t("draw.own")}>
      <rect class="paper" x="98" y="6" width="104" height="34" rx="17" /><circle class="dot" cx="150" cy="18" r="5" /><path class="ink" d="M128 30h44" />
      <path class="line" d="M128 44L70 78" /><path class="head" d="M62 83l12 -1l-5 -8z" /><path class="line" d="M172 44L230 78" /><path class="head" d="M238 83l-12 -1l5 -8z" />
      <rect class="paper" x="14" y="84" width="104" height="28" rx="3" /><path class="ink" d="M32 98h66" /><rect class="paper" x="182" y="84" width="104" height="28" rx="3" /><path class="ink" d="M200 98h56" />
      <text x="84" y="58" text-anchor="end">60%</text><text x="216" y="58">25%</text></svg>);
  return (                                                          // the way through: one word for each screen, in order
    <ol class="way" aria-label={t("draw.way")}>{["sources", "matches", "map", "checks", "report"].map((s, i) => <li key={s}><span>{i + 1}</span><b>{t("nav." + s)}</b><small>{t("draw.way_" + s)}</small></li>)}</ol>);
}
