# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""The page that runs without a server must carry every file of the engine. One left out shows only when a
run reaches it: the rule for shared birthdays, for one, imports its helper in the middle of a run."""
import json
import os
import random
import shutil
import subprocess
import sys

import pytest

from sigil_dd import matching
from sigil_dd.api import Api, Request
from sigil_dd.workspace import Workspace

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import page_check  # noqa: E402

PAGE = os.path.join(ROOT, "dist", "page")
built = pytest.mark.skipif(not os.path.isfile(os.path.join(PAGE, "index.html")), reason="the page is not built here")
LIBRARY = {n.replace(".", "/") + ".py": "" for n in sys.stdlib_module_names}            # this Python's own, by name


def lacks(app):
    return [x for x in page_check.missing(app, LIBRARY) if "the page's Python" not in x]


def test_a_missing_engine_file_is_always_noticed():
    app = page_check.ours()
    engine = [n for n in app if n.startswith("engine/")]
    assert len(engine) == matching.engine_identity()["files"] == 26 and lacks(app) == []
    for name in engine:
        assert f"{name} is not in the page" in lacks({k: v for k, v in app.items() if k != name}), name
        assert lacks({**app, name: app[name] + " "}) == [f"{name} is not the same in the page"], name


def test_an_import_in_the_middle_of_a_function_is_followed():
    app = page_check.ours()
    del app["engine/ddlink/fastname.py"]                    # what the toolkit's own page once lacked
    assert "engine/ddlink/engine.py imports ddlink.fastname, which is not in the page" in lacks(app)
    app = {"engine/ddlink/a.py": "def f():\n    from . import gone\n", "engine/ddlink/__init__.py": "", "engine/ddlink/b.py": "def g():\n    import colorsys\n"}
    said = page_check.missing(app, {})
    assert "engine/ddlink/a.py imports ddlink.gone, which is not in the page" in said
    assert "engine/ddlink/b.py imports colorsys, which is not in the page's Python" in said


@built
def test_the_built_page_lacks_nothing():
    assert page_check.missing(*page_check.loaded(PAGE)) == []


# ------------------------------------------------- a run that needs the late import

FIRST = "Ada Bola Chidi Dayo Efua Femi Gozie Hawa Ife Jomo Kemi Lami Musa Nana Obi Pela Rike Sade Tunde Uche".split()
LAST = "Abara Bakare Coker Danso Eze Falana Garba Hassan Ibekwe Jalloh Kamara Lawal Mensah Njoku Okafor Peters Quaye Rotimi Sowah Traore Udoh Vanza Wusu Yeboah Zongo".split()


def many_birthdays(n=800, dates=60, listed=80, seed=5):
    """An invented register of n people who share a few birth dates between them, and a list of some of them."""
    rnd = random.Random(seed)
    days = [f"{y}-{m:02}-{d:02}" for y in (1970, 1971) for m in range(1, 13) for d in range(1, 30) if not (m == 2 and d == 29)][:dates]
    people, used = [], set()
    while len(people) < n:
        name = f"{rnd.choice(FIRST)} {rnd.choice(FIRST)} {rnd.choice(LAST)}"
        if name not in used:
            used.add(name)
            people.append((name, rnd.choice(days)))

    def table(rows):
        return ("Name,Date of birth,Nationality\n" + "".join(f"{a},{b},GH\n" for a, b in rows)).encode()
    return table(people), table(rnd.sample(people, listed))


def here(folder, tables):
    """The same run in the local version."""
    api = Api(Workspace(str(folder)))

    def ask(method, path, body=b"", **q):
        r = api.handle(Request(method, path, q, body if isinstance(body, bytes) else json.dumps(body).encode(), "Test Reviewer"))
        assert r.status == 200, r.body[:300]
        return json.loads(r.body)
    cid = ask("POST", "/api/cases", {"title": "A register nobody described"})["id"]
    for i, body in enumerate(tables):
        up, once = ask("POST", f"/api/cases/{cid}/uploads", body, name=f"{i}.csv"), "yes" if i else "unknown"
        ask("POST", f"/api/cases/{cid}/sources", {"upload": up["upload"], "mapping": up["suggested"], "about": {"name": f"List {i}", "once_person": once, "once_entity": once}})
    api.ws.wait(ask("POST", f"/api/cases/{cid}/runs", {})["id"])
    return ask("GET", f"/api/cases/{cid}")["run"]


@built
@pytest.mark.skipif(not shutil.which("node"), reason="Node.js is not installed")
def test_the_birthday_rule_runs_inside_the_page(tmp_path):
    tables = many_birthdays()
    for i, body in enumerate(tables):
        (tmp_path / f"{i}.csv").write_bytes(body)
    r = subprocess.run(["node", os.path.join(ROOT, "web", "page", "run-page.mjs"), PAGE, str(tmp_path / "0.csv"), str(tmp_path / "1.csv")],
                       capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, (r.stdout + r.stderr)[-1500:]
    got = json.loads(r.stdout.strip().splitlines()[-1])
    assert got["engine"] == matching.engine_identity(), "the fingerprint is over every file of the engine"
    person = got["summary"]["kinds"]["person"]
    assert person["records"] == 880
    once = person["once"]["S1"]
    assert once["answer"] == "unknown" and once["same_day_by_chance"] > 0 and once["repeats"] > 0, "the run reached the rule"
    run = here(tmp_path / "local", tables)
    assert run["summary"]["kinds"]["person"]["once"] == person["once"]
    assert (run["input_hash"], run["result_hash"]) == (got["input_hash"], got["result_hash"]), "the page and the local version give one result"
