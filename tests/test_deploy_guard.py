"""The deployment guard at the top of streamlit_app.py.

Streamlit Cloud deploys a push by updating the files under a server process
that keeps running. Modules imported by the previous version can stay in
sys.modules, and the new entry script then imports a new module against an
old one: on 12 Dec 2026 `core.freshness` (new) could not import names added to
`core.config` in the same push, and the deployed app showed an ImportError.

The guard drops the project's own modules when the code on disk differs from
what the process last ran with. These tests cover the decision, the stamp,
which modules count as the project's, and the guard end to end.
"""
import importlib
import os as _os
import sys
import tempfile
import types

_REPO_ROOT = _os.path.abspath(_os.path.join(_os.path.dirname(__file__), ".."))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

import streamlit as st  # noqa: E402

if not getattr(st, "__version__", "").endswith("test-stub"):
    print("  SKIP - needs the offline streamlit stub; run via `py run_tests.py`")
    print("\n0 ok, 0 fail")
    sys.exit(0)

from core import config as config_before  # noqa: E402  (imported before the app, as a test does)
import streamlit_app  # noqa: E402

PASS = 0
FAIL = 0
def expect(label, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ok - {label}")
    else:
        FAIL += 1
        print(f"  FAIL - {label}  {detail}")


ATTR = streamlit_app._CODE_STAMP_ATTR

# ---------------------------------------------------------------------------
# 1. Under the test stub the guard leaves modules alone
# ---------------------------------------------------------------------------
expect("importing the app under the stub keeps the modules a test already imported",
       sys.modules["core.config"] is config_before)
expect("... and still records the code stamp", getattr(sys, ATTR, None) == streamlit_app._project_code_stamp())
expect("the guard runs before the first project import",
       open(_os.path.join(_REPO_ROOT, "streamlit_app.py"), encoding="utf-8").read()
       .index("\n_drop_stale_project_modules()\n")
       < open(_os.path.join(_REPO_ROOT, "streamlit_app.py"), encoding="utf-8").read().index("\nfrom core."))

# ---------------------------------------------------------------------------
# 2. The decision
# ---------------------------------------------------------------------------
decide = streamlit_app._should_reload_project
A, B = (("core/config.py", 1, 10),), (("core/config.py", 2, 12),)
expect("same code as last run: nothing to do", decide(A, A, True) is False)
expect("cold start (nothing loaded yet): nothing to do", decide(None, A, False) is False)
expect("first run of the guard with modules left by an older version: reload",
       decide(None, A, True) is True)
expect("code changed since the last run: reload", decide(A, B, True) is True)
expect("code changed and nothing loaded: harmless", decide(A, B, False) is True)

# ---------------------------------------------------------------------------
# 3. The stamp follows the files on disk
# ---------------------------------------------------------------------------
root = tempfile.mkdtemp()
_os.makedirs(_os.path.join(root, "core"))
_os.makedirs(_os.path.join(root, "utils"))
mod = _os.path.join(root, "core", "config.py")
with open(mod, "w") as fh:
    fh.write("X = 1\n")
with open(_os.path.join(root, "core", "notes.txt"), "w") as fh:
    fh.write("not a module\n")
s1 = streamlit_app._project_code_stamp(root)
expect("the stamp lists the project's .py files only", [e[0] for e in s1] == ["core/config.py"], str(s1))
expect("the stamp is stable while nothing changes", streamlit_app._project_code_stamp(root) == s1)
with open(mod, "w") as fh:
    fh.write("X = 1\nY = 2\n")
s2 = streamlit_app._project_code_stamp(root)
expect("editing a module changes the stamp", s2 != s1)
with open(_os.path.join(root, "utils", "extra.py"), "w") as fh:
    fh.write("Z = 3\n")
s3 = streamlit_app._project_code_stamp(root)
expect("adding a module changes the stamp", s3 != s2 and [e[0] for e in s3] == ["core/config.py", "utils/extra.py"])
expect("a missing folder gives an empty stamp, not an error",
       streamlit_app._project_code_stamp(_os.path.join(root, "nowhere")) == ())
expect("the real stamp covers the modules of this push",
       {"core/config.py", "core/freshness.py", "core/loaders.py", "utils/text.py"}
       <= {e[0] for e in streamlit_app._project_code_stamp()})

# ---------------------------------------------------------------------------
# 4. Which modules are the project's
# ---------------------------------------------------------------------------
def fake(name, file):
    m = types.ModuleType(name)
    m.__file__ = file
    return m


inside = _os.path.join(_REPO_ROOT, "core", "x.py")
fakes = {
    "core": fake("core", _os.path.join(_REPO_ROOT, "core", "__init__.py")),
    "core.config": fake("core.config", inside),
    "utils.text": fake("utils.text", _os.path.join(_REPO_ROOT, "utils", "text.py")),
    "corelib": fake("corelib", _os.path.join(_REPO_ROOT, "corelib.py")),
    "utils": fake("utils", _os.path.join(root, "site-packages", "utils", "__init__.py")),
    "streamlit": fake("streamlit", _os.path.join(root, "streamlit", "__init__.py")),
    "core.builtin": types.ModuleType("core.builtin"),
}
expect("only this project's packages, loaded from the project folder",
       streamlit_app._project_module_names(fakes) == ["core", "core.config", "utils.text"],
       str(streamlit_app._project_module_names(fakes)))
expect("the real list includes the modules the app imports",
       {"core", "core.config", "core.freshness", "core.loaders", "utils.text"}
       <= set(streamlit_app._project_module_names()))
expect("... and never streamlit, pandas or the entry script",
       not {"streamlit", "pandas", "streamlit_app"} & set(streamlit_app._project_module_names()))

# ---------------------------------------------------------------------------
# 5. End to end, as on a server (the stub's version marker is hidden for it)
# ---------------------------------------------------------------------------
class _ServerStreamlit(object):
    __version__ = "1.40.1"


real_st = streamlit_app.st
streamlit_app.st = _ServerStreamlit()
try:
    # (a) the incident: a process that predates the guard, old modules loaded.
    if hasattr(sys, ATTR):
        delattr(sys, ATTR)
    stale = sys.modules["core.config"]
    dropped = streamlit_app._drop_stale_project_modules()
    expect("modules left by an older version are dropped",
           "core.config" in dropped and "core.freshness" in dropped and "utils.text" in dropped
           and "core.config" not in sys.modules, str(dropped))
    expect("nothing outside the project is dropped",
           "streamlit" in sys.modules and "streamlit_app" in sys.modules and "pandas" in sys.modules)
    fresh = importlib.import_module("core.config")
    expect("the next import reads the module from disk again",
           fresh is not stale and hasattr(fresh, "FRESHNESS_THRESHOLDS"))
    importlib.import_module("core.freshness")
    expect("... so a new module imports against the new config",
           sys.modules["core.freshness"].FRESHNESS_THRESHOLDS is fresh.FRESHNESS_THRESHOLDS)

    # (b) the next run of the same code: nothing happens.
    expect("an unchanged run drops nothing", streamlit_app._drop_stale_project_modules() == []
           and sys.modules["core.config"] is fresh)

    # (c) a later deployment: the files on disk differ from the recorded stamp.
    setattr(sys, ATTR, (("core/config.py", 0, 0),))
    dropped = streamlit_app._drop_stale_project_modules()
    expect("a deployment drops the project's modules again",
           "core.config" in dropped and "core.config" not in sys.modules
           and getattr(sys, ATTR) == streamlit_app._project_code_stamp())

    # (d) a cold start: nothing loaded, nothing dropped, stamp recorded.
    delattr(sys, ATTR)
    expect("a cold start drops nothing and records the stamp",
           streamlit_app._drop_stale_project_modules() == []
           and getattr(sys, ATTR) == streamlit_app._project_code_stamp())
finally:
    streamlit_app.st = real_st


print(f"\n{PASS} ok, {FAIL} fail")
sys.exit(0 if FAIL == 0 else 1)
