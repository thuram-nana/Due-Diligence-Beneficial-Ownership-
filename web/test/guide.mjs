/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */
// The guide, walked from the first step to the last as a new person would, in both languages; then every screen of the
// app with everything on it opened, to see that no button or field is without an explanation.   npm test
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { open, root, server } from "./app.mjs";

const plan = JSON.parse(readFileSync(join(root, "web", "src", "guide", "plan.json"), "utf8"));
const stops = plan.chapters.flatMap(c => c.stops.map(s => ({ ...s, chapter: c.id })));
const texts = l => JSON.parse(readFileSync(join(root, "sigil_dd", "i18n", l + ".json"), "utf8"));
let bad = 0, checks = 0;
const ok = (yes, what) => { checks++; if (!yes) { bad++; console.log("NOT SO:", what); } };
const srv = await server();

/** Every control now on the screen belongs to a control the guide explains. */
const seen = new Set();
function covered(a, where) {
  for (const e of a.$$("button, input, select, textarea, summary, a[href], [role=button], [tabindex='0']")) {
    if (e.closest("[hidden]") || e.classList.contains("hidden")) continue;
    const g = e.closest("[data-g]")?.dataset.g;
    if (g) seen.add(g);
    ok(g && g in plan.labels, `${where}: nothing in the guide explains ${e.outerHTML.slice(0, 140)}`);
  }
  const words = a.d.body.cloneNode(true); words.querySelectorAll("pre").forEach(x => x.remove());
  ok(!/\{\w+\}|undefined|\bNaN\b|\[object/.test(words.textContent), `${where}: an unfinished text`);
  ok(!/\b(what|name|tour|chap|word|setup|book|draw)\.[a-z_.]+\b/.test(words.textContent), `${where}: a text that does not exist`);
}

async function walk(lang, width) {
  const a = await open(srv, { lang, width }), T = texts(lang), at = `${lang} ${width}`;
  const hello = await a.until(() => a.$("[data-a~=welcome]"), "the welcome");
  covered(a, at + " welcome");
  ok(hello.contains(a.d.activeElement), "the welcome takes the keyboard");
  await a.press("[data-g='tour.begin']", hello);
  for (const [i, s] of stops.entries()) {
    const id = `${s.chapter}.${s.id}`, where = `${at} step ${i + 1} ${id}`;
    const card = await a.until(() => { const c = a.$(`.tour[data-stop='${id}']`); return c && c.dataset.found !== "wait" && a.$(".say", c) ? c : null; }, where, 30_000);
    ok(card.dataset.found === (s.at ? "yes" : "none"), `${where}: the part of the screen it speaks of is not there`);
    ok(a.$("h2", card).textContent === T[`tour.${id}_t`] && a.$(".say", card).textContent === T[`tour.${id}`], `${where}: its words`);
    ok(a.d.activeElement === a.$("h2", card), `${where}: the keyboard follows the guide`);
    ok(a.$$(".explained [data-k]", card).map(x => x.dataset.k).join() === (s.keys ?? []).join(), `${where}: the buttons it explains`);
    covered(a, where);
    if (i === 14) {                                                           // the screen behind is at rest
      const n = a.calls.length; for (const b of a.$$("#app button").filter(b => !b.closest(".tour"))) b.click();
      await a.sleep(60); ok(a.$(".tour").dataset.stop === id && a.calls.length === n, `${where}: a press on the screen behind does something`);
    }
    if (i === 20) { await a.key("ArrowLeft"); await a.until(() => a.$(".tour").dataset.stop !== id, "one step back"); await a.key("ArrowRight"); await a.until(() => a.$(".tour").dataset.stop === id, "one step on"); }
    if (i < stops.length - 1) await a.press("[data-next]", a.$(".tour"));
  }
  ok(!a.calls.some(c => /decision|exports?|PUT|DELETE/.test(c[0] + c[1])), at + ": the guide changes nothing");
  ok(!a.calls.some(c => c[2] >= 400), at + ": a call failed: " + JSON.stringify(a.calls.filter(c => c[2] >= 400)));
  await a.press("[data-next]", a.$(".tour"));
  await a.until(() => !a.$(".tour") && a.$(".doors, .door"), "the first screen again");
  ok(!a.$("[data-a~=welcome]"), at + ": the welcome comes a second time");
  ok(!(await (await a.w.fetch("/api/cases", { method: "GET", headers: { "X-SDD": "1" } })).json()).cases.length, at + ": the guide's example is in the person's list");
  ok(!a.errors.length, at + ": " + a.errors.join("\n"));
  return a;
}

/** Skipped, left in the middle, opened again, one part only. */
async function choices() {
  const a = await open(srv);
  await a.press("[data-a~=welcome] [data-g='tour.skip']"); ok(!a.$("[data-a~=welcome]") && !a.$(".tour"), "skipping closes the welcome");
  const b = await open(srv, { kept: { tour: "done" } }); await a.until(() => b.$(".door"), "the first screen"); ok(!b.$("[data-a~=welcome]"), "someone who skipped it sees no welcome the next day");
  await b.press("[data-g='top.guide']"); await b.until(() => b.$(".book"), "the Guide screen"); covered(b, "Guide");
  ok(b.$$(".bookindex button").length === plan.chapters.length + 2, "every part is in the list");
  for (const c of b.$$(".bookindex button")) {
    await b.press(c); covered(b, "Guide, " + c.textContent);
    ok(b.$(".book article h2").textContent === c.textContent.replace(/^\d+\s*/, ""), "the part opened");
  }
  await b.press(b.$$(".bookindex button")[6]); const n = plan.chapters[6].stops.length;
  await b.press("[data-g='book.show']"); await b.until(() => b.$(".tour[data-found=yes]"), "one part on the screen");
  ok(b.$(".tourhead p").textContent.startsWith(`Step 1 of ${n}`), "only the steps of that part are counted");
  const long = b.$(".tourcard"), say = () => b.w.dispatchEvent(new b.w.Event("resize")); ok(!b.$(".tourmore"), "a step that fits says nothing of more");
  Object.defineProperty(long, "scrollHeight", { value: 900, configurable: true }); Object.defineProperty(long, "clientHeight", { value: 600, configurable: true }); say(); await b.sleep(30);
  ok(b.$(".tourmore")?.textContent.includes("More below"), "a step longer than the window says that there is more");
  long.scrollTop = 300; long.dispatchEvent(new b.w.Event("scroll")); await b.sleep(30); ok(!b.$(".tourmore"), "and no longer at its end");
  await b.key("Escape"); await b.until(() => !b.$(".tour") && b.$(".book"), "back on the Guide screen");
  await b.press("[data-g='tour.begin']"); for (let i = 0; i < 9; i++) await b.press("[data-next]", b.$(".tour"));
  await b.press(".tour [data-g='tour.leave']"); await b.until(() => b.$(".book"), "back again");
  ok(/step 10\b/.test(b.$(".bookstart").textContent), "it can go on at step 10: " + b.$(".bookstart").textContent);
  await b.press(b.$$(".bookstart button")[1]); await b.until(() => b.$(`.tour[data-stop='${stops[9].chapter}.${stops[9].id}']`), "step 10");
  b.w.history.back(); await b.until(() => !b.$(".tour") && b.$(".book"), "the browser's Back button closes the guide");
  ok(!a.errors.length && !b.errors.length, [...a.errors, ...b.errors].join("\n"));
}

/** The real app, every screen with everything opened. */
async function screens() {
  const a = await open(srv, { kept: { tour: "done", reviewer: "Awa N." } }), id = (await (await a.w.fetch("/api/cases/example", { method: "POST", headers: { "X-SDD": "1", "Content-Type": "application/json" }, body: "{}" })).json()).id;
  const go = async (hash, there, what) => { a.w.location.hash = `#/${id}/${hash}`; await a.sleep(60); await a.until(() => a.$(there) && !a.$("main .busy"), what); a.$$("summary").forEach(x => { x.parentElement.open = true; }); covered(a, what); };
  await a.until(() => a.$(".door"), "start"); covered(a, "start");
  await a.press("[data-g='start.new']"); covered(a, "new investigation"); await a.type(a.$("[data-g='case.title'] input"), "Mine"); await a.press("[data-g='case.create']");
  await a.until(() => a.$("[data-g='reviewer.start']"), "the name is asked at the first change"); covered(a, "name"); await a.press("[data-g='reviewer.start']");
  await a.until(() => a.$(".nofile"), "an empty investigation"); covered(a, "empty sources"); await a.press("[data-g='src.add']"); covered(a, "add a source");
  for (const s of ["matches", "map", "checks", "report", "history", "overview"]) { await a.press(`[data-g='side.${s}']`); await a.sleep(150); covered(a, "empty " + s); }
  await a.press("[data-g='over.edit']"); covered(a, "edit"); await a.press("[data-g='cancel']"); await a.press("[data-g='over.delete']"); covered(a, "delete"); await a.press("[data-g='cancel']");
  for (const [s, part] of [["overview", "overview"], ["sources", "sources"], ["matches", "matches"], ["map", "map"], ["checks", "checks"], ["report", "report"], ["history", "history"]]) for (const button of ["top.guide", "side.guide"]) {
    await go(s, "main h1, main h2", s); await a.press(`[data-g='${button}']`); await a.until(() => a.$(".book"), "the Guide"); ok(a.w.location.hash === `#/${id}/guide/${part}`, `${button} on ${s} opens ${a.w.location.hash}`);
    await a.press("[data-g='side.guide']"); ok(a.w.location.hash === `#/${id}/guide/${part}`, "pressed again, it stays there");
  }
  await go("overview", ".nextstep", "overview"); await go("sources", ".sources", "sources"); await go("sources/S3", ".records", "a source"); await a.press("[data-g='src.record']"); covered(a, "a record"); await a.press(".dialog .close");
  await a.press("[data-g='src.edit']"); covered(a, "edit a source"); await a.press("[data-g='cancel']");
  await a.press("[data-g='src.set_aside']"); covered(a, "set aside"); await a.type(a.$("[data-g='src.aside_reason'] textarea"), "old"); await a.press(".dialog .danger"); await a.until(() => a.$("[data-g='src.use_again']"), "a source set aside"); covered(a, "set aside"); await a.press("[data-g='src.use_again']"); await a.sleep(300);
  await go("matches", ".matchlist li", "matches"); await a.press("[data-g='run.settings']"); a.$("[data-g='run.threshold'] input:not(:checked)").click(); await a.sleep(30); covered(a, "settings");
  await a.press("[data-g='tog.open']"); covered(a, "together"); await a.press("[data-g='tog.save']"); await a.until(() => !a.$(".dialog"), "decided"); await a.sleep(300);
  await a.press("[data-g='list.open']"); await a.until(() => a.$(".compare"), "a match"); a.$("[data-g='d.supported'] input").click(); await a.sleep(30); await a.press("[data-g='d.quick']"); covered(a, "a match with an answer");
  const m = a.$(".steps code").textContent; await a.press("[data-g='d.save']"); await a.until(() => a.$(".steps code")?.textContent !== m, "the next match");
  await go("matches/" + m, ".decide.done", "a decided match"); await a.press("[data-g='d.change']"); await a.type(a.$("[data-g='d.reason'] textarea"), "not sure"); covered(a, "change"); await a.press("[data-g='d.reopen']"); await a.until(() => a.$("[data-g='d.past']"), "earlier decisions"); covered(a, "earlier decisions");
  await a.press("[data-g='m.check']"); await a.until(() => a.$(".checked"), "checked"); covered(a, "checked");
  const all = (await (await a.w.fetch(`/api/cases/${id}/matches?count=300`, { method: "GET", headers: { "X-SDD": "1" } })).json()).items;
  await go("matches/" + all.find(x => x.follows).id, ".because", "a match that follows"); await a.press("[data-g='d.own']"); a.$("[data-g='d.rejected'] input").click(); await a.sleep(30); await a.press("[data-g='d.quick']"); await a.press("[data-g='d.save']"); await a.until(() => a.$(".decide.done"), "a decision against the others");
  await go("matches/" + all.find(x => x.behind)?.id, ".behind", "a match behind another");
  await go("map", "svg.map", "map"); for (const b of a.$$("[data-g='map.box']").map(x => x.getAttribute("aria-label"))) { await a.press(`[data-g='map.box'][aria-label="${b}"]`); covered(a, "a card"); await a.press(".dialog .close"); } await a.press("[data-g='map.add']"); await a.until(() => a.$(".finder li"), "names"); covered(a, "find"); await a.press("[data-g='map.pick']"); await a.sleep(400); covered(a, "map from more");
  await go("checks", ".finding", "checks"); await go("report", ".files", "report"); await go("history", ".log", "history"); await a.press("[data-g='h.verify']"); await a.until(() => a.$(".checked"), "verified"); covered(a, "history checked"); await go("guide", ".book", "guide");
  ok(!a.errors.length, a.errors.join("\n"));
}

try {
  await walk("en", 1536); await walk("fr", 1536); await walk("fr", 390); await choices(); await screens();
  // Seen only in a situation that this walk does not make: a file with several sheets, and a load that failed.
  const rare = ["src.sheet", "retry"], never = Object.keys(plan.labels).filter(k => !seen.has(k) && !rare.includes(k));
  ok(!never.length, "explained, but never met on a screen: " + never.join(", "));
} catch (e) { bad++; console.log("STOPPED:", e.message); } finally { srv.stop(); }
console.log(bad ? `${bad} of ${checks} checks did not hold` : `The guide holds: ${stops.length} steps, ${Object.keys(plan.labels).length} buttons and fields, ${checks} checks`);
process.exit(bad ? 1 : 0);
