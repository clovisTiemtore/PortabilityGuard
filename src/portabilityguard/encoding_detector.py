"""Detect text-mode file open calls without an explicit encoding."""

import ast

MISSING_ENCODING_MESSAGE = (
    "open() uses text mode without an explicit encoding; results may vary across "
    "platforms."
)


def _is_valid_file_mode(mode: str) -> bool:
    """Return whether *mode* is a statically valid mode for ``open()``."""
    allowed_characters = set("rwaxbt+")
    access_modes = "rwax"

    return (
        bool(mode)
        and set(mode) <= allowed_characters
        and sum(mode.count(character) for character in access_modes) == 1
        and all(mode.count(character) <= 1 for character in allowed_characters)
        and not ("b" in mode and "t" in mode)
    )


def _text_mode(mode_node: ast.expr | None) -> bool | None:
    """Return True for text, False for binary, or None for unknown mode."""
    if mode_node is None:
        return True
    if not isinstance(mode_node, ast.Constant) or not isinstance(mode_node.value, str):
        return None
    if not _is_valid_file_mode(mode_node.value):
        return None
    return "b" not in mode_node.value


def _missing_encoding(node: ast.Call, path_method: bool) -> bool:
    """Check a call against the appropriate open signature."""
    parameters = ["mode", "buffering", "encoding", "errors", "newline"]
    if not path_method:
        parameters = ["file", *parameters, "closefd", "opener"]
    if len(node.args) > len(parameters) or any(
        isinstance(argument, ast.Starred) for argument in node.args
    ):
        return False
    arguments = dict(zip(parameters, node.args, strict=False))
    for keyword in node.keywords:
        if keyword.arg not in parameters or keyword.arg in arguments:
            return False
        arguments[keyword.arg] = keyword.value
    if not path_method and "file" not in arguments:
        return False
    encoding = arguments.get("encoding")
    return (
        encoding is None
        or isinstance(encoding, ast.Constant)
        and encoding.value is None
    ) and _text_mode(arguments.get("mode")) is True


class _Bindings(ast.NodeVisitor):
    """Collect names bound in a scope, without entering nested scopes."""

    def __init__(self) -> None:
        self.names: set[str] = set()

    def generic_visit(self, node: ast.AST) -> None:
        """Record exception and pattern captures stored as strings in the AST."""
        if isinstance(node, (ast.ExceptHandler, ast.MatchAs, ast.MatchStar)):
            if node.name is not None:
                self.names.add(node.name)
        elif isinstance(node, ast.MatchMapping) and node.rest is not None:
            self.names.add(node.rest)
        super().generic_visit(node)

    def visit_Name(self, node: ast.Name) -> None:
        """Record assignments and deletions."""
        if isinstance(node.ctx, (ast.Store, ast.Del)):
            self.names.add(node.id)

    def visit_Attribute(self, node: ast.Attribute) -> None:
        """Invalidate a known receiver when one of its attributes is changed."""
        if isinstance(node.ctx, (ast.Store, ast.Del)):
            root = node.value
            while isinstance(root, ast.Attribute):
                root = root.value
            if isinstance(root, ast.Name):
                self.names.add(root.id)
        self.generic_visit(node)

    def visit_Import(self, node: ast.Import) -> None:
        """Record imported names."""
        self.names.update(
            alias.asname or alias.name.split(".")[0] for alias in node.names
        )

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        """Record names imported from a module."""
        self.names.update(alias.asname or alias.name for alias in node.names)

    def visit_FunctionDef(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        """Record a function binding without entering its body."""
        self.names.add(node.name)

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        """Record a class binding without entering its body."""
        self.names.add(node.name)

    def visit_Lambda(self, node: ast.Lambda) -> None:
        """Do not treat lambda-local bindings as enclosing bindings."""


def _bound_names(nodes: list[ast.AST]) -> set[str]:
    """Return names bound by the given nodes in their enclosing scope."""
    collector = _Bindings()
    for node in nodes:
        collector.visit(node)
    return collector.names


class _EncodingVisitor(ast.NodeVisitor):
    """Track simple bindings while examining calls in source order."""

    def __init__(self, tree: ast.Module) -> None:
        self.bindings: dict[str, str] = {"open": "open"}
        self.findings: list[tuple[int, int, str]] = []
        self.blocked: set[str] = set()
        self.outer_locals: set[str] = set()
        # Deferred functions can run after any module-level reassignment.
        counts: dict[str, int] = {}
        for statement in tree.body:
            for name in _bound_names([statement]):
                counts[name] = counts.get(name, 0) + 1
        self.unstable_globals = {name for name, count in counts.items() if count > 1}
        self.wildcard_global = "*" in counts
        if "open" in counts:
            self.unstable_globals.add("open")

    def _kind(self, node: ast.expr) -> str | None:
        if isinstance(node, ast.Name):
            return self.bindings.get(node.id)
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            module = self.bindings.get(node.value.id)
            if module == "io" and node.attr == "open":
                return "open"
            if module == "pathlib" and node.attr == "Path":
                return "constructor"
        if isinstance(node, ast.Call) and self._kind(node.func) == "constructor":
            if not node.keywords and not any(
                isinstance(arg, ast.Starred) for arg in node.args
            ):
                return "path"
        return None

    def visit_Call(self, node: ast.Call) -> None:
        """Inspect known open calls and nested expressions."""
        kind = self._kind(node.func)
        path_method = (
            isinstance(node.func, ast.Attribute)
            and node.func.attr == "open"
            and self._kind(node.func.value) == "path"
        )
        if (kind == "open" or path_method) and _missing_encoding(node, path_method):
            self.findings.append(
                (node.lineno, node.col_offset, MISSING_ENCODING_MESSAGE)
            )
        self.generic_visit(node)

    def visit_Import(self, node: ast.Import) -> None:
        """Track direct imports of the supported modules."""
        for alias in node.names:
            name = alias.asname or alias.name.split(".")[0]
            self.bindings.pop(name, None)
            if name not in self.blocked and alias.name in {"io", "pathlib"}:
                self.bindings[name] = alias.name

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        """Track supported imported constructors and functions."""
        for alias in node.names:
            if alias.name == "*":
                self.bindings.clear()
                continue
            name = alias.asname or alias.name
            self.bindings.pop(name, None)
            if (
                name not in self.blocked
                and node.level == 0
                and (node.module, alias.name)
                in {
                    ("io", "open"),
                    ("pathlib", "Path"),
                }
            ):
                self.bindings[name] = "open" if alias.name == "open" else "constructor"

    def visit_Assign(self, node: ast.Assign) -> None:
        """Track straightforward Path assignments after evaluating their value."""
        self.visit(node.value)
        kind = self._kind(node.value)
        for target in node.targets:
            for name in _bound_names([target]):
                self.bindings.pop(name, None)
            if (
                isinstance(target, ast.Name)
                and target.id not in self.blocked
                and kind == "path"
            ):
                self.bindings[target.id] = kind

    def visit_FunctionDef(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        """Analyze function bodies with local and unstable names shadowed."""
        for decorator in node.decorator_list:
            self.visit(decorator)
        for default in [*node.args.defaults, *node.args.kw_defaults]:
            if default is not None:
                self.visit(default)
        for argument in ast.iter_child_nodes(node.args):
            if isinstance(argument, ast.arg) and argument.annotation is not None:
                self.visit(argument.annotation)
        if node.returns is not None:
            self.visit(node.returns)
        saved = self.bindings.copy()
        local = (
            _bound_names(list(node.body)) | self.unstable_globals | self.outer_locals
        )
        if self.wildcard_global:
            local.update(self.bindings)
        local.update(
            arg.arg
            for arg in (*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs)
        )
        if node.args.vararg:
            local.add(node.args.vararg.arg)
        if node.args.kwarg:
            local.add(node.args.kwarg.arg)
        for name in local:
            self.bindings.pop(name, None)
        outer_locals = self.outer_locals
        self.outer_locals = outer_locals | local
        for statement in node.body:
            self.visit(statement)
        self.outer_locals = outer_locals
        self.bindings = saved
        self.bindings.pop(node.name, None)

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_NamedExpr(self, node: ast.NamedExpr) -> None:
        """Invalidate a name rebound by an assignment expression."""
        self.visit(node.value)
        self.bindings.pop(node.target.id, None)

    def visit_Lambda(self, node: ast.Lambda) -> None:
        """Analyze lambda bodies with their parameters shadowed."""
        for default in [*node.args.defaults, *node.args.kw_defaults]:
            if default is not None:
                self.visit(default)
        saved = self.bindings.copy()
        for arg in (*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs):
            self.bindings.pop(arg.arg, None)
        for arg in (node.args.vararg, node.args.kwarg):
            if arg is not None:
                self.bindings.pop(arg.arg, None)
        self.visit(node.body)
        self.bindings = saved

    def _comprehension(self, node: ast.AST) -> None:
        """Analyze comprehensions without mistaking targets for outer names."""
        saved = self.bindings.copy()
        generators = node.generators
        self.visit(generators[0].iter)
        for name in _bound_names([generator.target for generator in generators]):
            self.bindings.pop(name, None)
        for index, generator in enumerate(generators):
            if index:
                self.visit(generator.iter)
            for condition in generator.ifs:
                self.visit(condition)
        if isinstance(node, ast.DictComp):
            self.visit(node.key)
            self.visit(node.value)
        else:
            self.visit(node.elt)
        self.bindings = saved
        for expression in ast.walk(node):
            if isinstance(expression, ast.NamedExpr):
                self.bindings.pop(expression.target.id, None)

    visit_ListComp = _comprehension
    visit_SetComp = _comprehension
    visit_DictComp = _comprehension
    visit_GeneratorExp = _comprehension

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        """Analyze a class body without exposing class locals to methods."""
        for expression in [
            *node.decorator_list,
            *node.bases,
            *(k.value for k in node.keywords),
        ]:
            self.visit(expression)
        outer = self.bindings.copy()
        class_names = _bound_names(list(node.body))
        for statement in node.body:
            if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef)):
                class_scope = self.bindings
                self.bindings = {k: v for k, v in outer.items() if k not in class_names}
                self.visit(statement)
                self.bindings = class_scope
            else:
                self.visit(statement)
        self.bindings = outer
        self.bindings.pop(node.name, None)

    def generic_visit(self, node: ast.AST) -> None:
        """Conservatively invalidate names affected by complex statements."""
        if isinstance(node, ast.stmt) and not isinstance(node, (ast.Module, ast.Expr)):
            changed = _bound_names([node])
            if "*" in changed:
                changed.update(self.bindings)
            for name in changed:
                self.bindings.pop(name, None)
            saved = self.bindings.copy()
            blocked = self.blocked
            self.blocked = blocked | changed
            super().generic_visit(node)
            self.blocked = blocked
            self.bindings = saved
        else:
            super().generic_visit(node)


def find_missing_encodings(source: str) -> list[tuple[int, str]]:
    """Find statically identifiable text-mode open calls without an encoding.

    Parameters
    ----------
    source : str
        Python source code to parse, without executing it.

    Returns
    -------
    list of tuple
        One ``(line_number, message)`` pair per match, in source order.
        Line numbers start at one.

    Raises
    ------
    SyntaxError
        If the source cannot be parsed as Python.

    Notes
    -----
    Recognizes built-in and ``io.open`` calls, and ``Path.open`` calls
    identified through supported imports and simple assignments. An omitted
    encoding or literal ``None`` is missing. Binary modes, dynamic modes or
    encodings, unpacking, ambiguous calls and uncertain bindings are skipped.

    Examples
    --------
    >>> find_missing_encodings('open("notes.txt")')[0][0]
    1
    >>> find_missing_encodings('open("image.png", "rb")')
    []
    """
    tree = ast.parse(source)
    visitor = _EncodingVisitor(tree)
    visitor.visit(tree)
    visitor.findings.sort(key=lambda finding: (finding[0], finding[1]))
    return [(line, message) for line, _, message in visitor.findings]
