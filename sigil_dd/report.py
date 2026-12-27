# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""The report: one HTML file that opens anywhere, prints well, and holds no script and no
link to the outside. Every match in it names its records and their rows, the evidence with
its weights, the run and its settings, and the decision with its history entry."""
from __future__ import annotations

import base64
import math
import os
from html import escape

from . import __version__, exports, ownership
from .util import now
from .words import Words

FONTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "fonts")
STAR = "M0 -8Q1.2 -1.2 8 0Q1.2 1.2 0 8Q-1.2 1.2 -8 0Q-1.2 -1.2 0 -8Z"
INK, INK2, INK3, LINE, GROUND, PAPER, CORAL, OCHRE, TEAL = "#26282b", "#54575b", "#64676b", "#8d897c", "#f6f4ee", "#ffffff", "#e0623f", "#7d5500", "#0d6a62"

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "report.css"), encoding="utf-8") as _fh:
    CSS = _fh.read()


def e(x) -> str:
    return escape("" if x is None else str(x), quote=True)


def _fonts() -> str:
    out = []
    ext, base = "U+0100-02BA, U+1E00-1E9F, U+1EF2-1EFF, U+20A0-20C0", "U+0000-00FF, U+0131, U+0152-0153, U+02BB-02DC, U+2000-206F, U+20AC, U+2122, U+2191-2193, U+2212"
    for name, family, weight, span in (("sans-ext-400", "Plex Sans", 400, ext), ("sans-400", "Plex Sans", 400, base), ("sans-ext-600", "Plex Sans", 600, ext),
                                       ("sans-600", "Plex Sans", 600, base), ("mono-400", "Plex Mono", 400, None)):
        try:
            with open(os.path.join(FONTS, name + ".woff2"), "rb") as fh:
                data = base64.b64encode(fh.read()).decode()
        except OSError:
            continue                                # the page inside a browser has no font files at hand: the reader's own fonts serve
        out.append(f'@font-face {{ font-family: "{family}"; font-weight: {weight}; src: url(data:font/woff2;base64,{data}) format("woff2"){"; unicode-range: " + span if span else ""} }}')
    return "\n".join(out)


class Report:
    def __init__(self, case, who: str, want: dict):
        self.w = Words(want.get("lang"))
        self.t = self.w.t
        self.who, self.want = who, want
        self.g = exports.gather(case, want.get("matches") == "all")
        self.src = {s["id"]: s for s in self.g["sources"]}
        used = [s for s in self.g["sources"] if not s["set_aside"]]
        self.v = ownership.view(case, want.get("focus"), want.get("day"), bool(want.get("positions"))) if used else None
        self.checks = ownership.checks(case, want.get("day")) if used else None
        self.at = now()

    # ------------------------------------------------------------ small pieces
    def sname(self, sid):
        return self.src[sid]["about"]["name"] if sid in self.src else sid

    def rec(self, rid, name=True):
        r = self.g["records"][rid]
        return f'{e(r["name"]) + "<br>" if name else ""}<small><span class="id">{e(rid)}</span> {e(self.sname(r["source"]))}, {e(self.w.places(r["where"]))}</small>'

    def verdict(self, i):
        if i["follows"]:
            return f'<span class="v {i["follows"]}">{e(self.t("verdict." + i["follows"]))}</span>, {e(self.t("verdict.implied"))}'
        if i["behind"]:
            return f'<span class="v candidate">{e(self.t("verdict.behind_id", id=i["behind"]))}</span>'
        return f'<span class="v {i["standing"]}">{e(self.t("verdict." + i["standing"]))}</span>' + (f', {e(self.t("verdict.clash"))}' if i["clash"] else "")

    def field(self, f, kind):
        return self.t(f"f.{f}_{kind}" if f in ("dob", "country", "ids", "links") else "f." + f)

    def weight(self, w):
        cls = "" if abs(w) < 0.05 else "plus" if w > 0 else "minus"
        return f'<span class="{cls}">{e(self.w.times(w))}</span>'

    def evidence(self, i):
        """All the evidence in one line, strongest first, for the matches that are listed in a table."""
        got = [(k, lv, x) for k, lv, x in i["detail"]["steps"] if k != "start" and lv != "missing" and abs(x) >= 0.05]
        got.sort(key=lambda s: -abs(s[2]))
        return "; ".join(f'{e(self.t(f"l.{k}.{lv}") if lv else self.t("m." + k))} ({self.weight(x)})' for k, lv, x in got)

    def node(self, k):
        n = self.v["nodes"].get(k) or self.v.get("others", {}).get(k) or {}
        return self.t("map.unknown") if n.get("kind") == "unknown" else n.get("name") or k

    # ---------------------------------------------------------------- sections
    def head(self):
        c, t, w = self.g["case"], self.t, self.w
        facts = [("case.reference", e(c["reference"]) or None), ("case.basis", e(c["basis"] or t("case.no_basis"))),
                 ("rep.opened", e(t("d.by", who=c["opened_by"], when=w.when(c["opened"])))), ("rep.made", e(t("d.by", who=self.who or t("rep.nobody"), when=w.when(self.at))))]
        out = f'<div class="mast"><span><svg width="26" height="20" viewBox="-13 -10 26 20" aria-hidden="true"><path d="M-12 0H12M0 -9V9" stroke="{INK}" stroke-width="1.2"/><path d="{STAR}" fill="{CORAL}"/></svg>SIGIL Due Diligence</span><span>{e(t("rep.title"))}</span></div>'
        out += f'<h1>{e(c["title"])}</h1>' + (f'<p class="question">{e(c["question"])}</p>' if c["question"] else "")
        if c["invented"]:
            out += f'<p class="box"><b>{e(t("rep.invented"))}</b></p>'
        out += '<dl class="facts">' + "".join(f"<div><dt>{e(t(k))}</dt><dd>{v}</dd></div>" for k, v in facts if v) + "</dl>"
        return out + f'<p class="hint">{e(t("rep.names_as_typed"))}</p>'

    def short(self):
        g, t, w = self.g, self.t, self.w
        n = dict.fromkeys(("supported", "rejected", "inconclusive", "follow", "behind", "weak", "open"), 0)
        for i in g["items"]:
            n[i["group"] if i["group"] in n else i["standing"]] += 1
        kinds = {k: sum(s["stats"]["kinds"][k] for s in g["sources"]) for k in ("person", "entity")}
        links = sum(s["stats"]["relations"] for s in g["sources"])
        items = [e(t("rep.s_sources", n=len(g["sources"]), people=t("src.n_people", n=kinds["person"]), companies=t("src.n_companies", n=kinds["entity"]), links=t("src.n_links", n=links)))]
        if g["run"]:
            items.append(e(t("rep.s_matches", n=len(g["items"]), supported=n["supported"], rejected=n["rejected"], inconclusive=n["inconclusive"], follow=n["follow"])))
            if n["open"]:
                items.append(f'<b>{e(t("rep.s_open", n=n["open"]))}</b>')
            if n["behind"]:
                items.append(e(t("rep.s_behind", n=n["behind"])))
            if n["weak"]:
                items.append(e(t("rep.s_weak", n=n["weak"])))
            if not g["current"]:
                items.append(f'<b>{e(t("run.old"))}</b>')
        else:
            items.append(e(t("run.none")))
        if self.v:
            items += [self.common(c) for c in self.v["common"] if self.v["nodes"][c["node"]]["kind"] == "person"][:8]
            items.append(e(t("rep.s_checks", n=self.checks["problems"])))
        return self.sec("rep.short", '<ul class="short">' + "".join(f"<li>{x}</li>" for x in items) + "</ul>" + f'<p class="box">{e(exports.NOTE[w.lang])}</p>')

    def common(self, c):
        n = self.v["nodes"][c["node"]]
        out = e(self.t("map.common_position" if "position" in c["ways"] else "map.common_own", name=n["name"], list=self.w.join(self.node(f) for f in c["focus"])))
        for s in n["lists"]:
            r = next(r for r in n["records"] if r["source"] == s)
            out += f'<br><b>{e(self.t("map.on_list", source=r["source_name"], role=r["role"] or ""))}</b> <small><span class="id">{e(r["id"])}</span></small>'
        ids = sorted({i["id"] for i in self.g["items"] if i["standing"] == "supported" and {i["a"], i["b"]} <= {r["id"] for r in n["records"]}}, key=lambda m: int(m.split("-M")[1]))
        if ids:
            out += f'<br><small>{e(self.t("rep.rests_on", list=", ".join(ids)))}</small>'
        return out

    def sources(self):
        t, w, rows = self.t, self.w, ""
        for s in self.g["sources"]:
            a, k = s["about"], s["stats"]["kinds"]
            what = [t("src.n_people", n=k["person"]) if k["person"] else "", t("src.n_companies", n=k["entity"]) if k["entity"] else "", t("src.n_links", n=s["stats"]["relations"]) if s["stats"]["relations"] else ""]
            extra = [e(x) for x in (a["origin"], a["retrieved"] and t("rep.got", when=w.when(a["retrieved"])), a["note"]) if x]
            if s["set_aside"]:
                extra.append(f'<b>{e(t("src.is_aside", reason=a["set_aside_reason"]))}</b>')
            rows += f'<tr><td><span class="id">{s["id"]}</span></td><td><b>{e(a["name"])}</b><br><small>{e(t("srckind." + a["kind"]))}{". " + ". ".join(extra) if extra else ""}</small></td>' \
                    f'<td>{e(", ".join(x for x in what if x))}</td><td>{e(s["file_name"])}<br><small>{e(t("src.added", when=w.when(s["at"]), who=s["actor"]))}</small><br><small>SHA-256 <code>{s["file_sha"]}</code></small></td></tr>'
        return self.sec("src.title", f'<table class="list"><thead><tr><td></td><th>{e(t("src.name"))}</th><th>{e(t("src.records"))}</th><th>{e(t("src.file"))}</th></tr></thead><tbody>{rows}</tbody></table>', t("rep.sources_why"))

    def map(self):
        v, t, w = self.v, self.t, self.w
        if not v or not v["nodes"]:
            return ""
        out = f'<p>{e(t("map.lead"))} {e(t("rep.map_day", day=w.when(v["day"]), list=w.join(self.node(f) for f in v["focus"])))}</p>'
        out += f'<figure class="map">{self.picture()}<ul class="legend">{self.legend()}</ul></figure>'
        if v["cut"]:
            out += f'<p class="box bad">{e(t("map.cut"))}</p>'
        if len(v["focus"]) > 1:
            out += f'<h3>{e(t("map.common"))}</h3>' + ("<ul class=\"short\">" + "".join(f"<li>{self.common(c)}</li>" for c in v["common"]) + "</ul>" if v["common"] else f'<p>{e(t("map.common_none"))}</p>')
            waiting = sum(m["standing"] == "candidate" for m in v["maybe"])
            if waiting:
                out += f'<p class="hint">{e(t("map.common_maybe", n=waiting))}</p>'
        out += f'<h3>{e(t("map.chains"))}</h3><p class="hint">{e(t("map.chains_why"))}</p>' + "".join(self.chain(c) for c in v["chains"])
        return self.sec("nav.map", out)

    def chain(self, c):
        t, w = self.t, self.w
        edge = {x["id"]: x for x in self.v["edges"]}
        rows = ""
        for x in c["ends"]:
            total = t("map.chain_unknown") if x["low"] is None else w.share([x["low"], x["high"]]) if x["complete"] else t("map.chain_least", x=w.share([x["low"], x["low"]]))
            ways = ""
            for p in x["paths"][:20]:
                line = e(self.node(c["start"]))
                for s in p["steps"]:
                    claims = ", ".join(k["id"] for k in edge[s["edge"]]["claims"]) if s["edge"] in edge else ""
                    line += f' ← {e(w.share(s["share"]))} {e(self.node(s["party"]))} <span class="id">{e(claims)}</span>'
                if len(p["steps"]) > 1 and p["low"] is not None:
                    line += f'<br><code>{e(" × ".join(w.share(s["share"]) for s in p["steps"]))} = {e(w.share([p["low"], p["high"]]))}</code>'
                ways += f"<br><small>{line}</small>"
            rows += f'<li>{e(self.node(x["node"]))}: <b>{e(total)}</b>{ways}</li>'
        for r in c["circles"]:
            rows += f'<li><b>{e(t("map.chain_circle", list=" ← ".join(self.node(k) for k in [*r, r[0]])))}</b></li>'
        if c["cut"]:
            rows += f'<li>{e(t("map.chain_cut"))}</li>'
        return f'<div class="chain"><p><b>{e(self.node(c["start"]))}</b></p><ul>{rows or "<li>" + e(t("map.chain_none")) + "</li>"}</ul></div>'

    def legend(self):
        v = self.v
        def line(style):
            return f'<svg width="30" height="8" aria-hidden="true"><path d="M0 4H30" fill="none" {style}/></svg>'
        out = [line(f'stroke="{INK2}" stroke-width="1.5"') + " " + e(self.t("map.legend_own"))]
        if any(x["kind"] == "position" for x in v["edges"]):
            out.append(line(f'stroke="{INK2}" stroke-width="1.5" stroke-dasharray="2 4"') + " " + e(self.t("map.legend_position")))
        if v["maybe"]:
            out.append(line(f'stroke="{OCHRE}" stroke-width="2" stroke-dasharray="7 5"') + " " + e(self.t("map.legend_maybe")))
        if any(x["declared_owner"] for x in v["edges"]):
            out.append(f'<svg width="14" height="14" viewBox="-8 -8 16 16" aria-hidden="true"><path d="{STAR}" fill="{CORAL}"/></svg> ' + e(self.t("map.legend_owner")))
        return "".join(f"<li>{x}</li>" for x in out)

    def picture(self):
        """The same picture as on the screen, with its colours written in, because it must stand alone."""
        v, p, w = self.v, self.v["picture"], self.w
        edge = {x["id"]: x for x in v["edges"]}
        o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{p["w"]}" height="{p["h"]}" viewBox="0 0 {p["w"]} {p["h"]}" role="img" aria-label="{e(self.t("map.picture", n=len(p["boxes"]), links=len(p["lines"])))}" font-size="13.5" fill="{INK}">']
        for d in p["dashes"]:
            o.append(f'<path d="{d["d"]}" fill="none" stroke="{OCHRE}" stroke-width="2" stroke-dasharray="7 5"/>')
        for l in p["lines"]:
            x, (lx, ly) = edge[l["id"]], l["label"]
            dash = ' stroke-dasharray="2 4"' if x["kind"] == "position" else ""
            o.append(f'<path d="{l["d"]}" fill="none" stroke="{INK2}" stroke-width="1.5"{dash}/><path d="M0 0L-5 -9L5 -9Z" fill="{INK2}" transform="translate({l["head"][0]} {l["head"][1]}) rotate({l["head"][2]})"/>')
            if x["declared_owner"]:
                o.append(f'<path d="{STAR}" fill="{CORAL}" transform="translate({lx} {ly - 17})"/>')
            if x["kind"] == "own":
                s = w.share(x["share"])
                wide = len(s) * (7.6 if x["share"] else 6.2) + 10
                o.append(f'<rect x="{lx - wide / 2:.1f}" y="{ly - 9}" width="{wide:.1f}" height="18" rx="3" fill="{PAPER}"/><text x="{lx}" y="{ly + 4.5}" text-anchor="middle" font-size="{13 if x["share"] else 12}"{"" if x["share"] else f" fill={chr(34)}{INK3}{chr(34)}"}>{e(s)}</text>')
        for b in p["boxes"]:
            n = v["nodes"][b["id"]]
            fill, ink, sub = (INK, GROUND, GROUND) if n["focus"] else (PAPER if n["kind"] == "person" else GROUND, INK, INK3)
            dash = ' stroke-dasharray="5 4"' if n["ghost"] or n["kind"] == "unknown" else ""
            mid = b["x"] + b["w"] / 2
            o.append(f'<rect x="{b["x"]}" y="{b["y"]}" width="{b["w"]}" height="{b["h"]}" rx="{18 if n["kind"] == "person" else 3}" fill="{fill}" stroke="{INK if n["focus"] else LINE}" stroke-width="1.2"{dash}/>')
            lines = [self.t("map.unknown")] if n["kind"] == "unknown" else b["lines"]
            for i, s in enumerate(lines):
                o.append(f'<text x="{mid}" y="{b["y"] + 24 + i * 17}" text-anchor="middle" font-weight="600" fill="{ink}">{e(s)}</text>')
            low = [(n["date"] or "")[:4] if n["kind"] == "person" else (n["country"] or {}).get("code") or (n["country"] or {}).get("text"), " ".join(n["sources"])]
            y = b["y"] + 24 + len(lines) * 17
            o.append(f'<text x="{mid}" y="{y}" text-anchor="middle" font-size="12" fill="{sub}">{e(" · ".join(x for x in low if x))}</text>')
            if n["lists"]:
                o.append(f'<text x="{mid}" y="{y + 17}" text-anchor="middle" font-size="12" font-weight="600" fill="{"#f4e8c8" if n["focus"] else OCHRE}">{e((n["roles"] or n["lists"])[0][:30])}</text>')
        return "".join(o) + "</svg>"

    def findings(self):
        if not self.checks:
            return ""
        t, w, c = self.t, self.w, self.checks
        out = f'<p>{e(t("chk.lead"))} {e(t("chk.looked", people=t("src.n_people", n=c["looked"]["people"]), companies=t("src.n_companies", n=c["looked"]["companies"]), links=t("src.n_links", n=c["looked"]["links"]), day=w.when(c["day"])))}</p>'
        for level in ("problem", "note"):
            groups = [x for x in c["groups"] if x["level"] == level]
            if level == "problem" and not groups:
                out += f'<p>{e(t("chk.none"))}</p>'
            for x in groups:
                rows = ""
                for i in x["items"][:100]:
                    claims = "; ".join(f'<span class="id">{e(k["id"])}</span> {e(self.sname(k.get("source") or i.get("source")))}, {e(w.place(k["where"]))}' +
                                       (f', {e(k["party"]["name"])} {e(w.percent(k["share"], 2))}' if k.get("party") else "") for k in (i.get("claims") or [])[:12])
                    said = e(self.line(x["code"], i))
                    if said or claims:
                        rows += f'<li>{said}{"<br>" if said and claims else ""}{f"<small>{claims}</small>" if claims else ""}</li>'
                more = f'<p class="hint">{w.num(100)} / {w.num(x["n"])}</p>' if x["n"] > 100 else ""
                out += f'<div class="finding"><h3>{e(t("chk." + x["code"]))}{" (" + e(t("chk.notes").lower()) + ")" if level == "note" else ""}</h3><ul>{rows}</ul>{more}</div>'
        return self.sec("chk.title", out)

    def line(self, code, i):
        """One finding in words, as web/src/views/checks.tsx says it."""
        t, w = self.t, self.w
        n = [x["name"] for x in i.get("nodes") or []]
        num = lambda x: w.num(x, 2)
        if code == "decisions_clash":
            return t("chk.decisions_clash_line", a=i["names"][0], b=i["names"][-1], n=len(i["because"]))
        if code == "owns_self":
            return t("chk.owns_self_line", name=n[0], n=len(i["because"])) if i["because"] else t("chk.owns_self_plain", name=n[0])
        if code == "circle":
            return " ← ".join([*n, n[0]])
        if code == "shares_over":
            return t("chk.shares_over_line", name=n[0], total=num(i["total"]), source=self.sname(i["source"]))
        if code == "sources_disagree":
            return t("chk.sources_disagree_line", owner=n[0], name=n[1], low=num(i["low"]), high=num(i["high"]))
        if code == "company_as_owner":
            return t("chk.company_as_owner_line", owner=n[0], name=n[1])
        if code == "dates_reversed":
            return t("chk.dates_reversed_line", owner=n[0], name=n[1], start=w.when(i["start"]), end=w.when(i["end"]))
        if code in ("group_number", "group_date"):
            return t("chk.group_line", name=n[0], values="; ".join(f'{v["value"]} ({", ".join(v["records"])})' for v in i["values"]))
        if code == "owner_unknown":
            return t("chk.owner_unknown_line", name=n[0], reason=t("why." + (i["reason"].get("reason") or "unknown")))
        if code == "no_owner":
            return n[0]
        if code == "once_unknown":
            return t("chk.once_unknown_line", name=self.sname(i["source"]), kind=t("kind." + i["kind"]))
        if i.get("source"):
            return t("chk.n_line", source=self.sname(i["source"]), n=i["n"])
        return w.num(i["n"]) if i.get("n") is not None else ""

    # ---------------------------------------------------------------- matches
    def matches(self):
        g, t = self.g, self.t
        if not g["run"]:
            return ""
        out = f'<p>{e(t("rep.matches_why"))}</p>'
        check = "rep.checked_ok" if g["ok"] else "rep.checked_bad"
        out += f'<p class="box{"" if g["ok"] else " bad"}">{e(t(check, n=len(g["items"])))}</p>'
        if g["weak_left"]:
            out += f'<p class="hint">{e(t("rep.weak_left", n=g["weak_left"]))}</p>'
        parts = {k: [i for i in g["items"] if i["group"] == k] for k in ("open", "behind", "single", "together", "follow", "weak")}
        if parts["open"]:
            out += f'<h3>{e(t("rep.g_open", n=len(parts["open"])))}</h3>' + "".join(self.card(i) for i in parts["open"][:200]) + self.table(parts["open"][200:])
        if parts["behind"]:
            out += f'<h3>{e(t("rep.g_behind", n=len(parts["behind"])))}</h3><p>{e(t("rep.behind_why"))}</p>' + self.table(parts["behind"])
        if parts["single"]:
            out += f'<h3>{e(t("rep.g_single", n=len(parts["single"])))}</h3>' + "".join(self.card(i) for i in parts["single"])
        sets: dict = {}
        for i in parts["together"]:
            d = i["decisions"][0]
            sets.setdefault((d["actor"], d["at"], d["reason"], d["together"]["rule"]), []).append(i)
        for (who, at, reason, rule), items in sets.items():
            out += f'<h3>{e(t("rep.g_together", n=len(items)))}</h3><p>{e(t("rep.rule_" + rule))}</p><p>{e(t("rep.decided", who=who, when=self.w.when(at)))} <q>{e(reason)}</q></p>' + self.table(items)
        if parts["follow"]:
            out += f'<h3>{e(t("rep.g_follow", n=len(parts["follow"])))}</h3><p>{e(t("rep.follow_why"))}</p>' + self.table(parts["follow"])
        if parts["weak"]:
            out += f'<h3>{e(t("rep.g_weak", n=len(parts["weak"])))}</h3><p>{e(t("rep.weak_why"))}</p>' + self.table(parts["weak"])
        return self.sec("nav.matches", out)

    def bad(self, i):
        return f'<br><b class="minus">{e(self.t("m.check_bad"))}</b>' if i["problems"] else ""

    def table(self, items):
        if not items:
            return ""
        t, rows = self.t, ""
        for i in items:
            last = f'{self.verdict(i)}<br><small>{e(self.t("rep.rests_on", list=", ".join(x["match_id"] for x in i["because"])))}</small>' if i["follows"] else \
                f'{self.verdict(i)}<br><small>{e(t("rep.entry", n=str(i["decisions"][0]["seq"])))}</small>' if i["decisions"] else self.verdict(i)
            rows += f'<tr><td><span class="id">{e(i["id"])}</span><br>{e(self.w.pct(i["p"]))}</td><td>{self.rec(i["a"])}</td><td>{self.rec(i["b"])}</td><td><small>{self.evidence(i)}</small></td><td>{last}{self.bad(i)}</td></tr>'
        return f'<table class="list"><thead><tr><th>{e(t("csv.match"))}</th><th>{e(t("csv.a"))}</th><th>{e(t("csv.b"))}</th><th>{e(t("csv.evidence"))}</th><th>{e(t("csv.standing"))}</th></tr></thead><tbody>{rows}</tbody></table>'

    def value(self, f, r):
        x = r["fields"]
        if f == "name":
            return e(r["name"]) + (f'<br><small>{e(self.t("m.other_names", names=", ".join(x["other_names"])))}</small>' if x.get("other_names") else "")
        if f == "links":
            l = list(dict.fromkeys(x.get("links") or []))
            return e(", ".join(l[:6]) + ("…" if len(l) > 6 else ""))
        if f == "ids":
            return "<br>".join(f'<code>{e(i["value"])}</code> <small>{e(i["type"])}</small>' for i in x.get("ids") or [])
        if f == "country":
            return e(self.w.country(x.get("country")))
        return e(x.get(f))

    def card(self, i):
        t, w, g = self.t, self.w, self.g
        a, b = g["records"][i["a"]], g["records"][i["b"]]
        run, steps = g["runs"][i["run"]], i["detail"]["steps"]
        none = f'<span class="none">{e(t("m.empty"))}</span>'
        rows = f'<tr><td></td><td>{self.rec(i["a"], False)}</td><td></td><td>{self.rec(i["b"], False)}</td></tr>'
        for k, lv, x in steps:
            if k in ("start", "source") or lv is None:
                continue
            va, vb = self.value(k, a), self.value(k, b)
            if lv == "missing" and not va and not vb:
                continue
            rows += f'<tr><th>{e(self.field(k, i["kind"]))}</th><td>{va or none}</td><td>{e(t(f"l.{k}.{lv}"))}{f" <small>{self.weight(x)}</small>" if abs(x) >= 0.05 else ""}</td><td>{vb or none}</td></tr>'
        start = next(x for k, _, x in steps if k == "start")
        other = [f'{t("l.source." + lv) if k == "source" else t("m." + k)}: {self.weight(x)}' for k, lv, x in steps if (k == "source" or (lv is None and k != "start")) and abs(x) >= 0.05]
        calc = f'{e(t("m.start"))}: {e(t("m.start_text", x=max(2, round(1 + math.exp(-start)))))}. ' + ". ".join(other) + (". " if other else "") + e(t("rep.calc", p=w.pct(i["p"]), threshold=w.num(run["summary"]["kinds"][i["kind"]]["threshold"], 2), run=i["run"]))
        lo, hi = (w.pct(x) for x in i["detail"]["range"])
        doubts = ". ".join(t("obj." + o["kind"], field=self.field(o["field"], i["kind"]).lower() if o.get("field") else None, record=(o.get("records") or [None])[0], other=(o.get("records") or [None, None])[-1],
                             n=w.num(o["effective_sources"], 1) if o["kind"] == "copied_support" else w.num(o["expected"], 2 if o["expected"] < 1 else 0) if "expected" in o else None).rstrip(".") for o in i["detail"]["objections"])
        doubts = f'<p><small>{e(t("m.objections"))}: {e(doubts)}.</small></p>' if doubts else ""
        said = "".join(f'<p>{self.verdict(i) if n == 0 else e(t("rep.before")) + " " + e(t("verdict." + d["verdict"]))}. {e(t("rep.decided", who=d["actor"], when=w.when(d["at"])))} <q>{e(d["reason"])}</q> <small>{e(t("rep.entry", n=str(d["seq"])))}</small></p>'
                       for n, d in enumerate(i["decisions"])) or f"<p>{self.verdict(i)}</p>"
        return f'<article class="match"><header><span><span class="id">{e(i["id"])}</span> <b>{e(t("m.head_" + i["view"] + "_" + i["kind"]))}</b></span><span>{e(t("rep.estimate", p=w.pct(i["p"])))}{"" if lo == hi else " " + e(t("rep.range", lo=lo, hi=hi))}</span></header>' \
               f'<table><tbody>{rows}</tbody></table><p><small>{calc}</small></p>{doubts}{said}{self.bad(i)}</article>'

    def method(self):
        t, w = self.t, self.w
        out = "".join(f"<p>{e(t(k))}</p>" for k in ("rep.how_1", "rep.how_2", "rep.how_3"))
        for r in self.g["runs"].values():
            kinds = {k: x for k, x in r["summary"]["kinds"].items() if "threshold" in x}
            facts = [("m.run_by", e(f'{r["id"]}, {t("d.by", who=r["actor"], when=w.when(r["at"]))}')), ("m.engine", e(t("m.engine_is", name=r["engine"]["name"], version=r["engine"]["version"], code=r["engine"]["code_sha256"][:8]))),
                     ("run.compare", e(w.join(t("kind.people" if k == "person" else "kind.companies") for k in kinds))),
                     ("run.threshold", e("; ".join(f'{t("kind.people" if k == "person" else "kind.companies")}: {w.num(x["threshold"], 2)}' for k, x in kinds.items()) + (". " + t("run.threshold_auto") if r["settings"]["threshold"] is None else ""))),
                     ("run.ids_exclude", e(t("src.yes_short" if r["settings"]["different_ids_exclude"] else "rep.no"))),
                     ("rep.pairs", e("; ".join(f'{t("kind.people" if k == "person" else "kind.companies")}: {w.num(x["pairs"])}' for k, x in kinds.items()))),
                     ("m.code", f'<code>{r["engine"]["code_sha256"]}</code>'), ("m.inputs", f'<code>{r["input_hash"]}</code>'), ("rep.result", f'<code>{r["result_hash"]}</code>')]
            out += f'<h3>{e(t("rep.run", run=r["id"]))}</h3><dl class="facts">' + "".join(f"<div><dt>{e(t(k))}</dt><dd>{v}</dd></div>" for k, v in facts) + "</dl>"
        return self.sec("rep.method", out)

    def close(self):
        t, h = self.t, self.g["history"]
        out = f'<p>{e(t("rep.limits_1"))}</p><p>{e(t("rep.limits_2"))}</p><p>{e(t("rep.limits_3"))}</p>'
        out += f'<h3>{e(t("rep.trace"))}</h3><p>{e(t("h.ok" if h["ok"] else "h.bad", n=h["entries"]))} {e(t("h.head"))}: <code>{h["head"]}</code></p><p>{e(t("rep.trace_how"))}</p>'
        return self.sec("rep.limits", out)

    def foot(self):
        t = self.t
        return f'<footer>{e(t("app.name"))} {e(__version__)}. {e(t("app.by"))}. {e(t("rep.not_reviewed"))}</footer>'

    def sec(self, key, body, lead=""):
        return f'<section><h2>{e(self.t(key))}</h2>{f"<p>{e(lead)}</p>" if lead else ""}{body}</section>'

    def body(self) -> str:
        return f'<main><article class="report" lang="{self.w.lang}">{self.head()}{self.short()}{self.map()}{self.findings()}{self.sources()}{self.method()}{self.close()}{self.matches()}{self.foot()}</article></main>'


def html(case, who: str, want: dict) -> bytes:
    r = Report(case, who, want)
    title = e(r.g["case"]["title"])
    return (f'<!doctype html>\n<html lang="{r.w.lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; font-src data:; img-src data:">'
            f"<title>{title}</title><style>{_fonts()}</style><style>{CSS}</style></head><body style=\"margin:0;background:#fff\">{r.body()}</body></html>\n").encode("utf-8")
