"""
Architectural rules, enforced rather than merely documented.

A layering rule that lives only in a document is a rule that decays: the first
person who needs a widget from inside `core` adds the import, nothing complains,
and six months later the engine cannot be tested without a display. These tests
make the rules fail loudly at the moment they are broken.
"""

import ast
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
CORE = ROOT / "core"
UI = ROOT / "ui"


def _imports(path: pathlib.Path, include_relative: bool = False):
    """
    Every module name imported by `path`, as written.

    Relative imports are skipped by default because the layering rules below
    care about *packages*, and `from .geo import ...` is by definition
    in-package. Callers that need to see them — the "no app dependencies"
    check, where `from .errors import ...` is exactly the thing being asserted
    about — pass include_relative=True. Leaving them out unconditionally made
    that test unable to fail for the case it described.
    """
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name
        elif isinstance(node, ast.ImportFrom):
            if node.level and not include_relative:
                continue
            if node.level:
                yield "." * node.level + (node.module or "")
            elif node.module:
                yield node.module


def _python_files(directory: pathlib.Path):
    return sorted(p for p in directory.rglob("*.py") if "__pycache__" not in p.parts)


# ── layering ──────────────────────────────────────────────────────────────

def test_core_never_imports_ui():
    """
    The dependency arrow points one way: ui → core, never back.

    Business logic that reaches for a widget cannot be tested without a
    display, cannot be reused headlessly, and drags Tk into every import.
    """
    offenders = []
    for path in _python_files(CORE):
        for name in _imports(path):
            if name == "ui" or name.startswith("ui."):
                offenders.append(f"{path.relative_to(ROOT)} imports {name}")
    assert not offenders, "core must not depend on ui:\n  " + "\n  ".join(offenders)


def test_core_never_imports_tkinter():
    """Same rule, stated against the toolkit rather than our package."""
    banned = ("tkinter", "customtkinter", "tkintermapview")
    offenders = []
    for path in _python_files(CORE):
        # tiles.py is the deliberate exception: it subclasses the map widget to
        # add caching, so it is really a UI adapter that happens to live here.
        if path.name == "tiles.py":
            continue
        for name in _imports(path):
            if name.split(".")[0] in banned:
                offenders.append(f"{path.relative_to(ROOT)} imports {name}")
    assert not offenders, "core must stay headless:\n  " + "\n  ".join(offenders)


def test_transports_do_not_import_the_engine():
    """
    A transport delivers one fix to one device. It must not know what a route
    is, or the dependency becomes circular the moment the engine grows a
    transport-specific branch.
    """
    offenders = []
    for path in _python_files(CORE / "transport"):
        source = path.read_text(encoding="utf-8")
        for banned in ("from ..engine", "from core.engine", "import core.engine"):
            if banned in source:
                offenders.append(f"{path.relative_to(ROOT)}: {banned}")
    assert not offenders, "transports must not import the engine:\n  " + \
        "\n  ".join(offenders)


#: `models` may lean on `errors` (it raises ValidationError) but nothing else.
#: `errors` must stand entirely alone — it is imported by everything, so any
#: dependency it grows becomes a dependency of the whole application.
_VOCABULARY_ALLOWED = {
    "models.py": {".errors"},
    "errors.py": set(),
}


def test_models_and_errors_have_no_app_dependencies():
    """
    The shared vocabulary must be importable from anywhere, including tests
    that have not set anything up.

    Relative imports are included here on purpose. Skipping them made this
    test unable to fail: `core/models.py` opens with `from .errors import
    ValidationError`, the exact kind of edge it claims to police.
    """
    banned_roots = ("ui", "requests", "tkinter", "customtkinter",
                    "pymobiledevice3", "PIL", "tkintermapview")
    for name, allowed in _VOCABULARY_ALLOWED.items():
        path = CORE / name
        for imported in _imports(path, include_relative=True):
            if imported.startswith("."):
                assert imported in allowed, \
                    f"{name} imports {imported}; allowed: {sorted(allowed) or 'none'}"
                continue
            top = imported.split(".")[0]
            assert top not in banned_roots, \
                f"{name} should stay dependency-free, but imports {imported}"


# ── safety rules ──────────────────────────────────────────────────────────

def test_no_subprocess_uses_shell_true():
    """
    `shell=True` anywhere would turn a device serial into command execution.

    Checked as text across the tree so a new call site cannot slip in without
    a test that specifically exercises it.
    """
    offenders = []
    for directory in (CORE, UI):
        for path in _python_files(directory):
            source = path.read_text(encoding="utf-8")
            if "shell=True" in source:
                offenders.append(str(path.relative_to(ROOT)))
    assert not offenders, f"shell=True found in: {offenders}"


def test_no_bare_except():
    """
    `except:` also swallows KeyboardInterrupt and SystemExit, so a Ctrl-C
    during a long snap would be eaten by a retry loop.
    """
    offenders = []
    for directory in (CORE, UI):
        for path in _python_files(directory):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.ExceptHandler) and node.type is None:
                    offenders.append(f"{path.relative_to(ROOT)}:{node.lineno}")
    assert not offenders, "bare `except:` at " + ", ".join(offenders)


def test_no_eval_or_exec():
    offenders = []
    for directory in (CORE, UI):
        for path in _python_files(directory):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                    if node.func.id in ("eval", "exec"):
                        offenders.append(f"{path.relative_to(ROOT)}:{node.lineno}")
    assert not offenders, "eval/exec at " + ", ".join(offenders)


def test_no_pickle_of_untrusted_data():
    """Config and cache are JSON on purpose: unpickling a file an attacker can
    write is arbitrary code execution."""
    offenders = []
    for directory in (CORE, UI):
        for path in _python_files(directory):
            for name in _imports(path):
                if name.split(".")[0] in ("pickle", "cPickle", "dill", "shelve"):
                    offenders.append(str(path.relative_to(ROOT)))
    assert not offenders, f"pickle-family import in: {offenders}"


# ── the engine's central invariant, stated as a rule ──────────────────────

def test_engine_has_no_unbounded_sleep_loop():
    """
    Every wait in the engine must be interruptible.

    A `time.sleep()` inside the worker cannot be cut short, so Stop would have
    to wait out a 60-second reconnect backoff before it took effect.

    Parsed rather than grepped: the module's own comments discuss time.sleep,
    and a substring check flags those too — a test that fails on its own
    documentation teaches people to delete the test.
    """
    tree = ast.parse((CORE / "engine.py").read_text(encoding="utf-8"))
    offenders = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if isinstance(func, ast.Attribute) and func.attr == "sleep":
            owner = getattr(func.value, "id", None)
            if owner in ("time", "asyncio"):
                offenders.append(f"line {node.lineno}: {owner}.sleep(...)")
    assert not offenders, (
        "core/engine.py must wait through _sleep()/Event.wait so stop() can "
        "interrupt it — found " + ", ".join(offenders)
    )


def test_engine_state_machine_covers_every_state():
    """Every EngineState must appear in the transition table, or a state
    becomes a dead end nothing can leave."""
    from core.models import ALLOWED_TRANSITIONS, EngineState

    for state in EngineState:
        assert state in ALLOWED_TRANSITIONS, f"{state} has no transitions defined"
    for state, targets in ALLOWED_TRANSITIONS.items():
        for target in targets:
            assert isinstance(target, EngineState), \
                f"{state} → {target!r} is not an EngineState"


@pytest.mark.parametrize("start,end,reachable", [
    ("IDLE", "STARTING", True),
    ("IDLE", "RUNNING", False),      # must pass through STARTING
    ("RUNNING", "PAUSED", True),
    ("STOPPING", "RUNNING", False),  # a stop cannot be undone
    ("STOPPING", "IDLE", True),
    ("DONE", "STARTING", True),      # a finished engine is reusable
])
def test_forbidden_transitions_stay_forbidden(start, end, reachable):
    from core.models import EngineState, can_transition

    assert can_transition(EngineState[start], EngineState[end]) is reachable
