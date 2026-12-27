# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Starting with one double-click: the app as one file, and the start files that open it where there is no Python."""
import os
import shutil
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import page_check  # noqa: E402

NAME = "SIGIL-Due-Diligence.html"
ONE = next((p for p in (os.path.join(ROOT, "dist", NAME), os.path.join(ROOT, NAME)) if os.path.isfile(p)), None)     # built here, or in the ZIP
built = pytest.mark.skipif(not ONE, reason="the one file is not built here")
posix = pytest.mark.skipif(os.name == "nt", reason="start.sh is for Mac and Linux")


def text(name):
    with open(os.path.join(ROOT, name), encoding="utf-8-sig", newline="") as fh:
        return fh.read()


@built
def test_the_one_file_is_the_app_as_it_stands():
    assert page_check.missing(*page_check.unpacked(ONE)) == []


@built
def test_the_one_file_can_reach_nothing_outside_itself(tmp_path):
    assert page_check.reaches(ONE) == []
    with open(ONE, encoding="utf-8", newline="") as fh:
        html = fh.read()
    worse = tmp_path / "worse.html"
    for a, b, said in (("connect-src 'none'", "connect-src *", "let in *"), ("<body>", '<body><img src="https://example.org/x.png">', "names another"), ("base-uri 'none'", "", "lack: base-uri")):
        assert a in html
        worse.write_text(html.replace(a, b, 1), encoding="utf-8")
        assert any(said in x for x in page_check.reaches(str(worse))), said


@built
def test_the_one_file_carries_its_licences():
    with open(ONE, encoding="utf-8", newline="") as fh:
        html = fh.read()
    for words in ("Mozilla Public License Version 2.0", "SIL OPEN FONT LICENSE", "Apache License", "UNICODE LICENSE", "PYTHON SOFTWARE FOUNDATION LICENSE", "Preact"):
        assert words in html, words


# ------------------------------------------------- the start files

def folder(tmp_path, tools, *, page=True, system="Linux"):
    """A folder with the start file, on a computer that has only these programs."""
    here, bin_ = tmp_path / "app folder", tmp_path / "bin"
    here.mkdir()
    bin_.mkdir()
    shutil.copy(os.path.join(ROOT, "start.sh"), here)
    if page:
        (here / NAME).write_text("the app")
    for n in ("dirname", "cat"):
        os.symlink(shutil.which(n), bin_ / n)
    for n, body in {"uname": f"echo {system}", **tools}.items():
        (bin_ / n).write_text(f"#!/bin/sh\n{body}\n")
        (bin_ / n).chmod(0o755)
    r = subprocess.run(["/bin/sh", str(here / "start.sh"), "--port", "9"], env={"PATH": str(bin_), "LOG": str(tmp_path / "log")}, input="\n", capture_output=True, text=True, timeout=20)
    log = tmp_path / "log"
    return r, log.read_text().split("\n")[:-1] if log.exists() else []


GOOD, OLD = 'case "$1" in -c) exit 0;; *) echo "python $*" >> "$LOG";; esac', 'case "$1" in -c) exit 1;; *) echo "old $*" >> "$LOG";; esac'
SHOW = 'echo "opened $1" >> "$LOG"'


@posix
def test_with_python_the_faster_version_starts(tmp_path):
    r, log = folder(tmp_path, {"python3": GOOD, "xdg-open": SHOW})
    assert (r.returncode, log) == (0, ["python -m sigil_dd --port 9"])


@posix
def test_an_old_python_is_passed_over_for_a_newer_one(tmp_path):
    r, log = folder(tmp_path, {"python3": OLD, "python3.12": GOOD, "xdg-open": SHOW})
    assert (r.returncode, log) == (0, ["python -m sigil_dd --port 9"])


@posix
@pytest.mark.parametrize("tools, system", [({"xdg-open": SHOW}, "Linux"), ({"python3": OLD, "xdg-open": SHOW}, "Linux"), ({"open": SHOW}, "Darwin")])
def test_without_python_the_one_file_opens(tmp_path, tools, system):
    r, log = folder(tmp_path, tools, system=system)
    assert (r.returncode, log) == (0, [f"opened {NAME}"]) and "works without it" in r.stdout


@posix
def test_without_python_or_a_way_to_open_it_the_words_say_which_file(tmp_path):
    r, log = folder(tmp_path, {"xdg-open": "exit 3"})
    assert r.returncode == 1 and log == [] and f"app folder/{NAME}" in r.stdout


@posix
def test_a_zip_that_was_not_unpacked_is_named(tmp_path):
    r, _ = folder(tmp_path, {"xdg-open": SHOW}, page=False)
    assert r.returncode == 1 and "unpack the whole ZIP" in r.stdout


def test_a_mac_is_not_asked_to_install_developer_tools():
    s = text("start.sh")
    assert s.index("xcode-select -p") < s.index("exec \"$p\"") and '"$at" = /usr/bin/python3' in s
    assert text("start.command") == s


def test_the_windows_start_file_does_the_same():
    s = text("start.bat")
    s.encode("ascii")                                       # a console may show anything else wrong
    assert "\n" not in s.replace("\r\n", ""), "a line without its Windows ending"
    lines = [x.strip() for x in s.split("\r\n")]
    assert "%SDD% -m sigil_dd %*" in lines and f'start "" "{NAME}"' in lines and 'cd /d "%~dp0"' in lines
    for label in ("run", "page"):
        assert lines.count(":" + label) == 1 and any(x.endswith("goto " + label) for x in lines)
    assert lines.index("if defined SDD goto run") < lines.index(f'if exist "{NAME}" goto page') < lines.index(":page") < lines.index(":run")


def test_the_first_words_name_what_is_there():
    import json
    s = " ".join(text("START-HERE.txt").split())
    for lang in ("en", "fr"):
        t = json.loads(text(f"sigil_dd/i18n/{lang}.json"))
        for k in ("tour.begin", "case.save_file"):
            assert t[k].replace("’", "'").replace("\u202f", " ").replace("\u00a0", " ") in s, (lang, k)
    for n in (NAME, "start.bat", "start.command", "start.sh", "README.md"):
        assert n in s and (n == NAME or os.path.isfile(os.path.join(ROOT, n)))
