"""Offline stand-in for the `streamlit` package, used only by `run_tests.py`.

Why this exists
---------------
`streamlit_app.py` and `core/render.py` import streamlit at module level and
call modern APIs (`st.cache_data`, `st.rerun`, `st.tabs`, row-selection
`st.dataframe`). The local interpreter is anaconda py3.8 with streamlit 1.5.0,
which predates all of them, so nine of the eighteen test suites could not even
be imported locally. Since the app is deployed by hand-uploading files to
GitHub, "can't test locally" meant "find out it's broken after it ships".

This module implements just enough of the streamlit surface for those suites to
import and exercise the app's logic. It renders nothing; every display call is
recorded so tests can assert on what *would* have been drawn.

Placement matters
-----------------
This file lives in `tests/_stubs/` and NOT at the repo root. `run_tests.py` puts
that directory on PYTHONPATH for the test subprocesses only. Nothing in the app
adds it to `sys.path`, so a real Streamlit Cloud deployment always imports the
real streamlit even though this file is in the uploaded repo. Do not move it up
a level.

Fidelity notes (deliberate divergences from real streamlit)
-----------------------------------------------------------
- `rerun()` records the call and returns instead of raising `RerunException`.
  Callers therefore continue past it; `_handle_scope_change` still returns True.
- `stop()` raises `StopException`, matching real control flow.
- Widgets are pure functions of `session_state` + their declared default. There
  is no re-run loop, so a widget never "remembers" a user interaction unless a
  test seeds it via `set_widget_value`.
"""

__version__ = "0.0.0-test-stub"

__all__ = [
    "session_state", "sidebar", "cache_data", "cache_resource",
    "StopException", "column_config",
    # test-control surface
    "reset", "calls", "call_contexts", "rendered_text", "set_widget_value",
    "set_dataframe_selection", "rerun_count",
]


# ---------------------------------------------------------------------------
# Recording
# ---------------------------------------------------------------------------

_CALLS = []          # list of (surface, method, args, kwargs)
_CONTEXTS = []       # parallel to _CALLS: label of the innermost open box, or ""
_OPEN = []           # stack of boxes entered with `with st.expander(...)` etc.
_RERUNS = [0]
_WIDGET_VALUES = {}  # key -> value, seeded by tests
_DF_SELECTIONS = {}  # dataframe widget key -> list of row indices


def _record(surface, method, args, kwargs):
    _CALLS.append((surface, method, args, kwargs))
    _CONTEXTS.append(_OPEN[-1] if _OPEN else "")


def call_contexts():
    """For each recorded call, the box it was made inside.

    The label of the innermost `with st.expander(label):` block open at the
    time, "<container>" for a `with st.container():` block, or "" when the
    call was made at the top level. Same length and order as `calls()`. This
    is how a test tells "inside expander X" from "after expander X", which
    the surface name alone cannot say (app code calls `st.markdown`, not the
    expander object).
    """
    return list(_CONTEXTS)


def reset():
    """Clear session state, recorded calls, and any test-seeded widget values."""
    del _CALLS[:]
    del _CONTEXTS[:]
    del _OPEN[:]
    _RERUNS[0] = 0
    _WIDGET_VALUES.clear()
    _DF_SELECTIONS.clear()
    session_state.clear()


def calls(method=None, surface=None):
    """Recorded display/widget calls, optionally filtered by method or surface."""
    out = _CALLS
    if method is not None:
        out = [c for c in out if c[1] == method]
    if surface is not None:
        out = [c for c in out if c[0] == surface]
    return list(out)


def rendered_text(method=None):
    """First positional arg of every recorded call, as strings.

    Convenient for assertions like::

        assert any("Data window" in t for t in st.rendered_text("caption"))
    """
    return [str(c[2][0]) for c in calls(method=method) if c[2]]


def rerun_count():
    return _RERUNS[0]


def set_widget_value(key, value):
    """Pre-set the value a keyed widget will return (simulates user input)."""
    _WIDGET_VALUES[key] = value


def set_dataframe_selection(key, rows):
    """Pre-set the rows a keyed `st.dataframe` reports as selected."""
    _DF_SELECTIONS[key] = list(rows or [])


class StopException(Exception):
    """Raised by `st.stop()`, mirroring streamlit's control-flow abort."""


# ---------------------------------------------------------------------------
# session_state
# ---------------------------------------------------------------------------

class _SessionState(dict):
    """dict with attribute access, matching streamlit's SessionState duality."""

    def __getattr__(self, name):
        try:
            return self[name]
        except KeyError:
            raise AttributeError(name)

    def __setattr__(self, name, value):
        self[name] = value

    def __delattr__(self, name):
        try:
            del self[name]
        except KeyError:
            raise AttributeError(name)


session_state = _SessionState()


# ---------------------------------------------------------------------------
# Cache decorators
# ---------------------------------------------------------------------------

class _CacheDecorator(object):
    """Supports both `@st.cache_data` and `@st.cache_data(ttl=300)`, plus `.clear()`.

    Caching is a no-op: the wrapped function is returned unchanged so tests see
    real call-through behaviour rather than memoised stale values.
    """

    def __init__(self, name):
        self._name = name

    def __call__(self, *args, **kwargs):
        # Bare decorator: @st.cache_data
        if len(args) == 1 and not kwargs and callable(args[0]):
            return args[0]

        # Parameterised: @st.cache_data(ttl=300, show_spinner=False)
        def _wrap(func):
            return func
        return _wrap

    def clear(self):
        _record("root", self._name + ".clear", (), {})


cache_data = _CacheDecorator("cache_data")
cache_resource = _CacheDecorator("cache_resource")
# Legacy alias some code still reaches for.
cache = _CacheDecorator("cache")


# ---------------------------------------------------------------------------
# dataframe return value
# ---------------------------------------------------------------------------

class _Selection(dict):
    def __init__(self, rows=None, columns=None):
        super(_Selection, self).__init__(rows=list(rows or []),
                                         columns=list(columns or []))

    @property
    def rows(self):
        return self["rows"]

    @property
    def columns(self):
        return self["columns"]


class _DataframeReturn(dict):
    """Mimics streamlit's dataframe return: attribute *and* mapping access."""

    def __init__(self, selection):
        super(_DataframeReturn, self).__init__(selection=selection)

    @property
    def selection(self):
        return self["selection"]


# ---------------------------------------------------------------------------
# DeltaGenerator - the shared surface for st.*, st.sidebar.*, columns, tabs
# ---------------------------------------------------------------------------

class _DeltaGenerator(object):
    def __init__(self, surface="root", box=None):
        self._surface = surface
        self._box = box      # label tracked by call_contexts(); None = untracked

    # -- context manager (st.expander, st.container, columns, tabs) ----------

    def __enter__(self):
        if self._box is not None:
            _OPEN.append(self._box)
        return self

    def __exit__(self, exc_type, exc, tb):
        if self._box is not None and _OPEN:
            _OPEN.pop()
        return False

    # -- anything not explicitly modelled becomes a recorded no-op ----------

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)

        def _noop(*args, **kwargs):
            _record(self._surface, name, args, kwargs)
            return self
        _noop.__name__ = name
        return _noop

    # -- layout -------------------------------------------------------------

    def columns(self, spec, **kwargs):
        _record(self._surface, "columns", (spec,), kwargs)
        n = spec if isinstance(spec, int) else len(spec)
        return [_DeltaGenerator("%s.col%d" % (self._surface, i)) for i in range(n)]

    def tabs(self, labels, **kwargs):
        _record(self._surface, "tabs", (labels,), kwargs)
        return [_DeltaGenerator("%s.tab[%s]" % (self._surface, lbl))
                for lbl in labels]

    def expander(self, label="", **kwargs):
        _record(self._surface, "expander", (label,), kwargs)
        return _DeltaGenerator("%s.expander" % self._surface, box=str(label))

    def container(self, **kwargs):
        _record(self._surface, "container", (), kwargs)
        return _DeltaGenerator("%s.container" % self._surface, box="<container>")

    def empty(self, **kwargs):
        _record(self._surface, "empty", (), kwargs)
        return _DeltaGenerator("%s.empty" % self._surface)

    def form(self, key=None, **kwargs):
        _record(self._surface, "form", (key,), kwargs)
        return _DeltaGenerator("%s.form" % self._surface)

    def popover(self, label="", **kwargs):
        _record(self._surface, "popover", (label,), kwargs)
        return _DeltaGenerator("%s.popover" % self._surface)

    def spinner(self, text="", **kwargs):
        _record(self._surface, "spinner", (text,), kwargs)
        return _DeltaGenerator("%s.spinner" % self._surface)

    def status(self, label="", **kwargs):
        _record(self._surface, "status", (label,), kwargs)
        return _DeltaGenerator("%s.status" % self._surface)

    # -- widgets ------------------------------------------------------------
    #
    # Each returns the test-seeded value for its key when one exists, else the
    # declared default. Keyed widgets also write their result back into
    # session_state, the way streamlit does.

    def _resolve(self, key, default):
        if key is not None and key in _WIDGET_VALUES:
            value = _WIDGET_VALUES[key]
        elif key is not None and key in session_state:
            value = session_state[key]
        else:
            value = default
        if key is not None:
            session_state[key] = value
        return value

    def selectbox(self, label, options, index=0, key=None, **kwargs):
        _record(self._surface, "selectbox", (label, options), dict(kwargs, index=index, key=key))
        options = list(options or [])
        if not options:
            default = None
        elif index is None:
            default = None
        else:
            default = options[index] if 0 <= index < len(options) else options[0]
        return self._resolve(key, default)

    def radio(self, label, options, index=0, key=None, **kwargs):
        _record(self._surface, "radio", (label, options), dict(kwargs, index=index, key=key))
        options = list(options or [])
        default = options[index] if options and 0 <= index < len(options) else None
        return self._resolve(key, default)

    def multiselect(self, label, options, default=None, key=None, **kwargs):
        _record(self._surface, "multiselect", (label, options), dict(kwargs, key=key))
        return list(self._resolve(key, list(default or [])) or [])

    def checkbox(self, label, value=False, key=None, **kwargs):
        _record(self._surface, "checkbox", (label,), dict(kwargs, value=value, key=key))
        return bool(self._resolve(key, value))

    def toggle(self, label, value=False, key=None, **kwargs):
        _record(self._surface, "toggle", (label,), dict(kwargs, value=value, key=key))
        return bool(self._resolve(key, value))

    def text_input(self, label, value="", key=None, **kwargs):
        _record(self._surface, "text_input", (label,), dict(kwargs, value=value, key=key))
        return self._resolve(key, value)

    def text_area(self, label, value="", key=None, **kwargs):
        _record(self._surface, "text_area", (label,), dict(kwargs, value=value, key=key))
        return self._resolve(key, value)

    def number_input(self, label, min_value=None, max_value=None, value=None,
                     key=None, **kwargs):
        _record(self._surface, "number_input", (label,),
                dict(kwargs, min_value=min_value, max_value=max_value,
                     value=value, key=key))
        default = value if value is not None else (
            min_value if min_value is not None else 0)
        return self._resolve(key, default)

    def slider(self, label, min_value=None, max_value=None, value=None,
               key=None, **kwargs):
        _record(self._surface, "slider", (label,),
                dict(kwargs, min_value=min_value, max_value=max_value,
                     value=value, key=key))
        default = value if value is not None else min_value
        return self._resolve(key, default)

    def date_input(self, label, value=None, key=None, **kwargs):
        _record(self._surface, "date_input", (label,), dict(kwargs, value=value, key=key))
        if value is None:
            import datetime as _dt
            value = _dt.date.today()
        return self._resolve(key, value)

    def button(self, label, key=None, **kwargs):
        _record(self._surface, "button", (label,), dict(kwargs, key=key))
        return bool(_WIDGET_VALUES.get(key, False)) if key is not None else False

    def download_button(self, label, data=None, key=None, **kwargs):
        _record(self._surface, "download_button", (label,), dict(kwargs, data=data, key=key))
        return bool(_WIDGET_VALUES.get(key, False)) if key is not None else False

    def form_submit_button(self, label="Submit", **kwargs):
        _record(self._surface, "form_submit_button", (label,), kwargs)
        return False

    def file_uploader(self, label, key=None, **kwargs):
        _record(self._surface, "file_uploader", (label,), dict(kwargs, key=key))
        return None

    # -- data display -------------------------------------------------------

    def dataframe(self, data=None, key=None, **kwargs):
        _record(self._surface, "dataframe", (data,), dict(kwargs, key=key))
        rows = _DF_SELECTIONS.get(key, [])
        return _DataframeReturn(_Selection(rows=rows))

    def data_editor(self, data=None, key=None, **kwargs):
        _record(self._surface, "data_editor", (data,), dict(kwargs, key=key))
        return data


# ---------------------------------------------------------------------------
# Module-level surface
# ---------------------------------------------------------------------------

_ROOT = _DeltaGenerator("root")
sidebar = _DeltaGenerator("sidebar")

# Explicit re-exports so the common calls are real functions, not __getattr__
# lookups (keeps tracebacks readable and lets `inspect` see them).
columns = _ROOT.columns
tabs = _ROOT.tabs
expander = _ROOT.expander
container = _ROOT.container
empty = _ROOT.empty
form = _ROOT.form
popover = _ROOT.popover
spinner = _ROOT.spinner
status = _ROOT.status

selectbox = _ROOT.selectbox
radio = _ROOT.radio
multiselect = _ROOT.multiselect
checkbox = _ROOT.checkbox
toggle = _ROOT.toggle
text_input = _ROOT.text_input
text_area = _ROOT.text_area
number_input = _ROOT.number_input
slider = _ROOT.slider
date_input = _ROOT.date_input
button = _ROOT.button
download_button = _ROOT.download_button
form_submit_button = _ROOT.form_submit_button
file_uploader = _ROOT.file_uploader
dataframe = _ROOT.dataframe
data_editor = _ROOT.data_editor


def set_page_config(**kwargs):
    _record("root", "set_page_config", (), kwargs)


def rerun(**kwargs):
    """Recorded, but does NOT abort the script (see module docstring)."""
    _RERUNS[0] += 1
    _record("root", "rerun", (), kwargs)


experimental_rerun = rerun


def stop():
    _record("root", "stop", (), {})
    raise StopException("st.stop()")


class _ColumnConfigNamespace(object):
    """`st.column_config.*` constructors, returning inert descriptors."""

    def __getattr__(self, name):
        def _make(*args, **kwargs):
            return {"_column_config": name, "args": args, "kwargs": kwargs}
        return _make


column_config = _ColumnConfigNamespace()


def __getattr__(name):
    """Fallback for display calls we haven't modelled (markdown, caption, ...).

    PEP 562 module-level __getattr__; Python 3.7+. Anything not defined above
    resolves to a recorded no-op on the root surface, so a new `st.something()`
    in app code never breaks the test run.
    """
    if name.startswith("__"):
        raise AttributeError(name)
    return getattr(_ROOT, name)
