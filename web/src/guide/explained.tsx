/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */
import { t } from "../i18n";
import { label, type Key } from "./plan";

/** Buttons and fields, each by the words that stand on it, and what each one does. */
export const Explained = ({ keys }: { keys: Key[] }) => !keys.length ? null :
  <dl class="explained">{keys.map(k => <div key={k} data-k={k}><dt>{label(k)}</dt><dd>{t("what." + k)}</dd></div>)}</dl>;
