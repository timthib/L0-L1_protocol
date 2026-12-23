"""Static scan of submitted model code, run before the code is loaded (F2, C3).

    reasons = scan(code)      # [] means the code may be loaded

Each reason is one short line meant for L1, for example
``line 4: refused name f_back (frame access)``. It never echoes data, only
the code's own names. A syntax error is not a scan reason: the loader reports
it as it does today.

Why a scan is needed beside the sliced copies in harness.contract: model code
runs in the same process as the harness. harness.contract keeps the full series
off the model's thread, but a process-wide handle (a frame of another thread,
the garbage collector, a function's __globals__, the real builtins, raw memory)
would still reach it. Every such handle needs one of the names refused here.

The lists are aimed at handles, not at styles of code: ordinary forecasting
code (numpy, pandas, scipy, sklearn, statsmodels, lightgbm, torch, classes,
closures, getattr with a plain name, f-strings, str.format) passes.
The refused names are listed in REFUSED_FOR_PROMPT so the L1 prompt can state
them up front.

getattr/setattr/hasattr/delattr with a name computed at run time cannot be
checked here. The loader must use GUARDED_BUILTINS in place of the real ones,
which refuse the same names when called.

What remains (stated plainly, also in the PR): a Python sandbox inside one
process is not a proof. A route through a library function that hands back a
frame, a module or raw memory under a name not listed here would pass. The
tests crawl the pinned libraries for such routes up to a fixed depth. The
strong fix is a model process that never receives later values (the parent
streams each slice and keeps the targets); that is a larger change of
agents/modelproc.py and harness/referee.py.
"""

from __future__ import annotations

import ast
import builtins as _builtins
import re

# Frame, traceback and interpreter-state handles.
FRAME_NAMES = frozenset({
    "f_back", "f_locals", "f_globals", "f_builtins", "f_code", "f_trace",
    "tb_frame", "tb_next", "gi_frame", "gi_code", "cr_frame", "cr_code", "ag_frame", "ag_code",
    "_getframe", "getframe", "_current_frames", "_current_exceptions", "currentframe",
    "exc_info", "settrace", "setprofile", "gettrace", "getprofile",
    "get_objects", "get_referrers", "get_referents",
})
# Dunder attributes that lead from an ordinary object to a module, a namespace or code.
DUNDER_NAMES = frozenset({
    "__globals__", "__builtins__", "__code__", "__closure__", "__subclasses__",
    "__traceback__", "__dict__", "__getattribute__", "__self__", "__reduce__", "__reduce_ex__",
    "__loader__", "__spec__", "__import__", "__del__", "__array_interface__",
    "__array_struct__", "__cuda_array_interface__", "__dlpack__", "cell_contents",
})
# Raw memory: pointers, or arrays laid over memory the model does not own.
MEMORY_NAMES = frozenset({
    "as_strided", "ctypes", "ctypeslib", "data_ptr", "from_blob", "addressof", "_from_pointer",
    "foreign_buffer", "py_buffer", "from_address", "wintypes",
})
# Reading files: the snapshot on disk ends later than a fit window.
FILE_NAMES = frozenset({
    "open", "load", "loads", "loadtxt", "genfromtxt", "fromfile", "memmap", "read_text",
    "read_bytes", "hub", "urlopen", "getline", "getlines",
    # code.InteractiveInterpreter and friends compile and run text with the real builtins.
    "runsource", "runcode", "InteractiveInterpreter", "InteractiveConsole", "interact",
    "compile_command", "FileIO", "open_code",
})
FILE_PREFIXES = ("read_",)
# Modules that hand out frames, files, processes, the network or the real builtins.
# Refused as an import and as an attribute name, with up to two leading underscores
# (collections._sys, pandas.io.common.os).
MODULE_NAMES = frozenset({
    "sys", "os", "gc", "inspect", "ctypes", "builtins", "importlib", "subprocess", "socket",
    "threading", "thread", "multiprocessing", "pathlib", "shutil", "traceback", "pickle",
    "cPickle", "marshal", "posix", "nt", "faulthandler", "tracemalloc", "pdb", "runpy", "pty",
    "mmap", "urllib", "http", "tempfile", "sysconfig", "zipimport", "fcntl", "asyncio",
    "logging", "weakref", "dill", "cloudpickle", "shelve", "requests", "posixpath",
    "ntpath", "genericpath", "linecache", "pkgutil", "copyreg", "atexit", "ssl", "codeop",
    "bltns", "bltn_open",  # enum and tarfile import builtins / open under these names
    "tarfile", "zipfile", "gzip", "bz2", "lzma", "pyarrow", "fastparquet", "h5py", "tokenize",
})
# Left out on purpose because they are also ordinary names in the pinned libraries
# (scipy.signal, np.select, pandas.api.types, pandas.io, .code): signal, select, types,
# io, code, glob, resource, site, joblib (sklearn uses it). The handles they could give (open, runsource, a
# function built from __code__) are refused by name above.
# Builtins that evaluate text or expose namespaces. None of them is in the loader's table,
# but a name that is defined by the model and then called is also refused.
CALL_NAMES = frozenset({
    "eval", "exec", "compile", "globals", "locals", "vars", "breakpoint", "input", "help",
    "__import__", "open", "memoryview", "dir", "id", "exit", "quit",
})
# Callables that look attributes up by a run-time string. Allowed with literal strings only.
DYNAMIC_ATTR_CALLS = frozenset({"attrgetter", "methodcaller"})
# str.format with a computed template is allowed: a format field reaches only attributes,
# without calls, and returns text, so it needs a frame from elsewhere to see any value.
LITERAL_ONLY_METHODS = frozenset({"eval", "query"})

# Refused only as an attribute (np.x.pa), because as a variable they are ordinary names:
# pandas holds pyarrow as `pa` and pyarrow.compute as `pc`; a pyarrow Buffer has `address`.
# torch holds os.path (posixpath) as `_osp`; osp is the usual alias for it elsewhere.
ATTR_ONLY_NAMES = frozenset({"pa", "pc", "pq", "address", "osp"})

_MODULE_RE = re.compile(r"^_{0,2}(%s)$" % "|".join(sorted(map(re.escape, MODULE_NAMES))))
_STRING_TOKENS = FRAME_NAMES | DUNDER_NAMES | {"as_strided", "ctypes", "data_ptr", "foreign_buffer"}
_STRING_RE = re.compile(r"(?<![A-Za-z0-9_])(%s)(?![A-Za-z0-9_])"
                        % "|".join(sorted(map(re.escape, _STRING_TOKENS), key=len, reverse=True)))

REFUSED_FOR_PROMPT = (
    "Model code is scanned before it runs. It is refused if it imports or names modules "
    "such as sys, os, gc, inspect, pathlib, pickle, threading or ctypes; reads files "
    "(open, read_csv and other read_*, load, loadtxt); uses eval, exec, compile, globals, "
    "locals, vars, dir or id; or names frame and interpreter internals such as f_back, "
    "__globals__, __dict__, __self__, __subclasses__, __traceback__, __del__ or as_strided. "
    "Ordinary numpy, pandas, scipy, sklearn, statsmodels, lightgbm and torch code, classes, "
    "getattr with a plain attribute name and str.format are fine."
)


def refused_name(name: str) -> str | None:
    """Why this attribute or variable name is refused, or None."""
    if not name.isidentifier():
        # Only getattr can reach such a key (pytest's `@py_builtins`); source code cannot.
        return "not an identifier"
    if name in FRAME_NAMES:
        return "frame access"
    if name in DUNDER_NAMES:
        return "interpreter internals"
    if name in MEMORY_NAMES:
        return "raw memory"
    bare = name.lstrip("_")
    if bare in FRAME_NAMES or name in MEMORY_NAMES or bare in MEMORY_NAMES:
        return "frame access" if bare in FRAME_NAMES else "raw memory"
    if bare in FILE_NAMES or bare.startswith(FILE_PREFIXES) or bare.endswith("_open"):
        return "file access"
    if _MODULE_RE.match(name):
        return "restricted module"
    return None


def refused_attribute(name: str) -> str | None:
    """Why this name is refused after a dot (obj.name), or None."""
    if name.lstrip("_") in ATTR_ONLY_NAMES:
        return "raw memory" if name == "address" else "restricted module"
    return refused_name(name)


class _Scanner(ast.NodeVisitor):
    def __init__(self) -> None:
        self.reasons: list[str] = []

    def _add(self, node: ast.AST, text: str) -> None:
        line = getattr(node, "lineno", 0)
        reason = f"line {line}: {text}"
        if reason not in self.reasons:
            self.reasons.append(reason)

    # imports
    def _module(self, node: ast.AST, dotted: str) -> None:
        for part in dotted.split("."):
            why = refused_name(part)
            if why is not None:
                self._add(node, f"refused import {dotted} ({why})")
                return

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            self._module(node, alias.name)
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        if node.level:
            self._add(node, "refused relative import")
        self._module(node, node.module or "")
        for alias in node.names:
            why = refused_name(alias.name)
            if why is not None or alias.name in CALL_NAMES or alias.name in DYNAMIC_ATTR_CALLS:
                self._add(node, f"refused import of {alias.name} ({why or 'dynamic lookup'})")
        self.generic_visit(node)

    # names and attributes
    def visit_Attribute(self, node: ast.Attribute) -> None:
        why = refused_attribute(node.attr)
        if why is not None:
            self._add(node, f"refused name {node.attr} ({why})")
        self.generic_visit(node)

    def visit_Name(self, node: ast.Name) -> None:
        if node.id in CALL_NAMES:
            self._add(node, f"refused name {node.id} (evaluates code or exposes a namespace)")
        else:
            why = refused_name(node.id)
            # A local variable may be called `load` or `stack`; only handles matter as names.
            if why in ("frame access", "interpreter internals", "raw memory", "restricted module"):
                self._add(node, f"refused name {node.id} ({why})")
        self.generic_visit(node)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        if node.name in ("__del__", "__getattribute__", "__reduce__",
                         "__reduce_ex__", "__array_interface__", "__array_struct__"):
            self._add(node, f"refused method {node.name} (runs model code outside its call)")
        self.generic_visit(node)

    visit_AsyncFunctionDef = visit_FunctionDef  # type: ignore[assignment]

    def visit_keyword(self, node: ast.keyword) -> None:
        if node.arg is not None and node.arg in DUNDER_NAMES:
            self._add(node.value, f"refused keyword {node.arg} (interpreter internals)")
        self.generic_visit(node)

    def visit_Constant(self, node: ast.Constant) -> None:
        if isinstance(node.value, str):
            found = _STRING_RE.search(node.value)
            if found:
                self._add(node, f"refused text {found.group(1)} in a string (interpreter internals)")
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        func = node.func
        name = func.attr if isinstance(func, ast.Attribute) else func.id if isinstance(func, ast.Name) else None
        if name in ("getattr", "setattr", "hasattr", "delattr") and isinstance(func, ast.Name):
            if len(node.args) >= 2 and isinstance(node.args[1], ast.Constant):
                attr = node.args[1].value
                if isinstance(attr, str):
                    why = refused_attribute(attr) or ("evaluates code" if attr in CALL_NAMES else None)
                    if why is not None:
                        self._add(node, f"refused {name}(..., {attr!r}) ({why})")
        if name in DYNAMIC_ATTR_CALLS:
            names = node.args if name == "attrgetter" else node.args[:1]
            if not names or not all(isinstance(a, ast.Constant) and isinstance(a.value, str)
                                    for a in names):
                self._add(node, f"refused {name} with a computed name (dynamic lookup)")
            else:
                for arg in names:
                    for part in arg.value.split("."):
                        why = refused_attribute(part)
                        if why is not None:
                            self._add(node, f"refused {name}({arg.value!r}) ({why})")
        if isinstance(func, ast.Attribute) and func.attr in LITERAL_ONLY_METHODS:
            # pandas eval / query return objects found by attribute paths in the text, so the
            # text must be written out (the string check above then applies to it).
            if node.args and not isinstance(node.args[0], (ast.Constant, ast.JoinedStr)):
                self._add(node, f"refused .{func.attr} with a computed expression (dynamic lookup)")
        self.generic_visit(node)


def scan(code: str) -> list[str]:
    """Reasons to refuse this model code, in source order. [] means load it.

    A syntax error returns [] so that the loader reports it in its usual way.
    """
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError):
        return []
    scanner = _Scanner()
    scanner.visit(tree)
    return scanner.reasons


class RefusedAttribute(AttributeError):
    """A guarded getattr/setattr/hasattr/delattr was asked for a refused name."""


def _check(name: object) -> None:
    if isinstance(name, str):
        why = refused_attribute(name)
        if why is not None or name in CALL_NAMES:
            raise RefusedAttribute(f"refused name {name} ({why or 'evaluates code'})")


def guarded_getattr(obj, name, *default):
    _check(name)
    return _builtins.getattr(obj, name, *default)


def guarded_setattr(obj, name, value):
    _check(name)
    return _builtins.setattr(obj, name, value)


def guarded_hasattr(obj, name):
    _check(name)
    return _builtins.hasattr(obj, name)


def guarded_delattr(obj, name):
    _check(name)
    return _builtins.delattr(obj, name)


# Merge into the loader's builtins table in place of the real functions.
GUARDED_BUILTINS = {
    "getattr": guarded_getattr,
    "setattr": guarded_setattr,
    "hasattr": guarded_hasattr,
    "delattr": guarded_delattr,
}


# Libraries and standard modules the loader lets model code import (agents/l1.py, v2).
ALLOWED_ROOTS = (
    "numpy", "pandas", "scipy", "sklearn", "statsmodels", "lightgbm", "torch",
    "math", "cmath", "statistics", "random", "collections", "itertools", "functools",
    "operator", "heapq", "bisect", "copy", "numbers", "decimal", "fractions", "datetime",
    "warnings", "typing", "dataclasses", "enum", "abc",
)
# Reached through sklearn's joblib (as `mp`). It can start processes, which stay inside the
# run's uid, cgroup and firewall; it hands out no frame, file or builtins handle under a name
# the scan allows. Importing it is still refused.
CRAWL_TOLERATED = frozenset({"multiprocessing"})


def crawl_handles(roots=ALLOWED_ROOTS, depth: int = 6) -> dict[str, str]:
    """Search the importable libraries for a handle reachable through names the scan allows.

    Walks module and class attributes breadth first, skipping every name that
    scan() refuses, and reports each restricted module or dangerous builtin it
    still reaches, with the attribute path. {} means no route was found to this
    depth. Roots that do not import are skipped (torch may be absent locally).
    Used by the tests and by setup/launch_gate.sh on the server's interpreter.
    """
    import collections
    import importlib
    import types

    dangerous = {}
    for name in ("eval", "exec", "compile", "__import__", "open", "globals", "locals", "vars",
                 "getattr", "setattr", "delattr", "breakpoint", "input"):
        dangerous[id(getattr(_builtins, name))] = f"builtins.{name}"
    import sys as _sys
    dangerous[id(_sys._getframe)] = "sys._getframe"
    found: dict[str, str] = {}
    for root in roots:
        try:
            module = importlib.import_module(root)
        except Exception:  # noqa: BLE001  absent library: nothing to crawl
            continue
        seen: set[int] = set()
        queue = collections.deque([(module, root, 0)])
        while queue:
            obj, path, level = queue.popleft()
            if id(obj) in seen:
                continue
            seen.add(id(obj))
            if id(obj) in dangerous:
                found.setdefault(dangerous[id(obj)], path)
                continue
            if isinstance(obj, types.ModuleType):
                top = obj.__name__.split(".")[0].lstrip("_")
                if (top in MODULE_NAMES or top in ("thread", "pickle", "posix")) \
                        and top not in CRAWL_TOLERATED:
                    found.setdefault(obj.__name__, path)
                    continue
            if level >= depth or not isinstance(obj, (types.ModuleType, type)):
                continue
            try:
                items = list(vars(obj).items())
            except TypeError:
                continue
            for key, value in items:
                if not isinstance(key, str) or refused_attribute(key) or key in CALL_NAMES:
                    continue
                if key.startswith("__") and key.endswith("__"):
                    continue
                if isinstance(value, (types.ModuleType, type, types.BuiltinFunctionType)):
                    queue.append((value, f"{path}.{key}", level + 1))
    return found
