import ast
import re
import sys
import warnings


BUILTINS = frozenset("""
    abs all any bin bool chr dict divmod enumerate float hex int len list max min
    oct ord pow print range repr reversed round set sorted str sum tuple zip
""".split())
MODULES = {
    "json": {"loads", "dumps"},
    "math": {"ceil", "floor", "isfinite", "log", "log10", "sqrt", "prod", "gcd"},
    "re": {"findall", "fullmatch", "match", "search", "split", "sub", "escape"},
    "pathlib": set(),
    "sys": set(),
}
METHODS = frozenset("""
    capitalize casefold count endswith find get group groups index isdigit items
    join keys lower lstrip partition removeprefix removesuffix replace rfind
    rsplit rstrip split splitlines startswith strip title upper values
""".split())
KEYWORDS = {
    "print": {"sep", "end", "flush"},
    "sorted": {"reverse"},
    "dumps": {"indent", "sort_keys", "ensure_ascii", "separators"},
}
OPEN_OPTIONS = {"mode": ("r", "rt", "rb"), "encoding": ("utf-8", "utf8", "ascii")}
RESERVED = BUILTINS.union(MODULES, {"open", "Path"})
SENSITIVE = re.compile(
    r"secret|credential|password|passwd|token|private|api[_.-]?key|id_(rsa|dsa|ecdsa|ed25519)|"
    r"kubeconfig|(?:^|[/.])(?:env|pem|key|p12|pfx|gpg|kdbx|keystore)(?:[/.]|$)", re.I
)


def project_file(node):
    if not isinstance(node, ast.Constant) or not isinstance(node.value, str):
        return False
    path = node.value.removeprefix("./")
    return (not SENSITIVE.search(path)
            and all(re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_. -]*", part) for part in path.split("/")))


def literal(node, choices):
    return isinstance(node, ast.Constant) and node.value in choices


def recognized(source):
    # A coding cookie can change how the interpreter reads the same bytes.
    header = re.split(r"\r\n?|\n", source, maxsplit=2)[:2]
    if any(re.match(r"^[ \t\f]*#.*?coding[:=]", line) for line in header):
        return False
    body = ast.parse(source).body
    imports = set()
    names = set()

    def imported(node, module, attr):
        return (isinstance(node, ast.Attribute) and node.attr == attr
                and isinstance(node.value, ast.Name) and node.value.id == module and module in imports)

    def reader(node):
        if imported(node, "sys", "stdin"):
            return True
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name) or node.func.id != "open":
            return False
        if not node.args or not project_file(node.args[0]) or len(node.args) > 2:
            return False
        return ((len(node.args) == 1 or literal(node.args[1], OPEN_OPTIONS["mode"]))
                and all(literal(kw.value, OPEN_OPTIONS.get(kw.arg, ())) for kw in node.keywords))

    # Keep Path objects out of ordinary value chains. Path.replace moves files.
    def project_path(obj):
        if not isinstance(obj, ast.Call) or len(obj.args) != 1 or obj.keywords or not project_file(obj.args[0]):
            return False
        if isinstance(obj.func, ast.Name):
            return obj.func.id == "Path" and "Path" in imports
        return imported(obj.func, "pathlib", "Path")

    def call(node):
        func = node.func
        if isinstance(func, ast.Name) and func.id in BUILTINS:
            name = func.id
        elif isinstance(func, ast.Attribute):
            obj, name = func.value, func.attr
            if imported(func, "json", "load"):
                return len(node.args) == 1 and reader(node.args[0]) and not node.keywords
            if name in {"read", "readline", "readlines"}:
                return (reader(obj) and len(node.args) <= 1 and not node.keywords
                        and all(value(a) for a in node.args))
            if name == "read_bytes":
                return project_path(obj) and not node.args and not node.keywords
            if name == "read_text":
                return (project_path(obj) and not node.args
                        and all(kw.arg == "encoding" and literal(kw.value, OPEN_OPTIONS["encoding"])
                                for kw in node.keywords))
            if isinstance(obj, ast.Name) and obj.id in imports:
                if name not in MODULES.get(obj.id, ()):
                    return False
            elif name not in METHODS or not value(obj):
                return False
        else:
            return False
        return (all(value(a) for a in node.args)
                and all(kw.arg in KEYWORDS.get(name, ()) and value(kw.value) for kw in node.keywords))

    def value(node):
        if isinstance(node, ast.Name):
            return node.id in names
        if isinstance(node, ast.Call):
            return call(node)
        if isinstance(node, (ast.Constant, ast.operator, ast.unaryop, ast.boolop, ast.cmpop, ast.Load)):
            return True
        if isinstance(node, (ast.BinOp, ast.UnaryOp, ast.BoolOp, ast.Compare, ast.IfExp,
                             ast.List, ast.Tuple, ast.Dict, ast.Set, ast.Subscript, ast.Slice,
                             ast.JoinedStr, ast.FormattedValue)):
            return all(value(child) for child in ast.iter_child_nodes(node))
        return False

    for stmt in body:
        if isinstance(stmt, ast.Import):
            for alias in stmt.names:
                if alias.asname or alias.name not in MODULES:
                    return False
                imports.add(alias.name)
        elif isinstance(stmt, ast.ImportFrom):
            if stmt.level or stmt.module != "pathlib" or any(a.name != "Path" or a.asname for a in stmt.names):
                return False
            imports.add("Path")
        elif isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
            name = stmt.targets[0].id
            if name.startswith("_") or name in RESERVED or not value(stmt.value):
                return False
            names.add(name)
        elif not isinstance(stmt, ast.Expr) or not value(stmt.value):
            return False
    return bool(body)


if __name__ == "__main__":
    warnings.simplefilter("error")
    try:
        allowed = recognized(sys.stdin.buffer.read().decode("utf-8"))
    except (SyntaxError, ValueError, RecursionError, OverflowError, Warning):
        allowed = False
    sys.exit(0 if allowed else 1)
