"""Observe Python function inputs and outputs from syntax, without importing the source."""

import ast
import builtins
import sys
from collections import defaultdict
from pathlib import PurePosixPath


class Scope:
    def __init__(self, file, node, parent=None, label="<module>"):
        self.file = file
        self.node = node
        self.parent = parent
        self.qual = label if parent is None or parent.parent is None else parent.qual + "." + label
        self.id = f"{file}::{self.qual}"
        self.parameters = set()
        self.names = defaultdict(list)
        self.globals = set()
        self.nonlocals = set()
        self.wildcard = False

    @property
    def is_function(self):
        return isinstance(self.node, (ast.FunctionDef, ast.AsyncFunctionDef))


class _Bindings(ast.NodeVisitor):
    """Collect lexical bindings; each child body has its own visitor."""
    def __init__(self, index, scope):
        self.index = index
        self.scope = scope

    def bind(self, name, node):
        self.scope.names[name].append(node)

    def visit_Call(self, node):
        self.index.call_starts[self.scope.id, node.lineno, node.col_offset] += 1
        self.generic_visit(node)

    def visit_FunctionDef(self, node):
        self.bind(node.name, node)
        # Defaults/decorators are evaluated in the enclosing scope.
        for expr in (*node.decorator_list, *node.args.defaults, *node.args.kw_defaults):
            if expr is not None:
                self.visit(expr)
        self.index._add_scope(self.scope.file, node, self.scope)

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_ClassDef(self, node):
        self.bind(node.name, node)
        for expr in (*node.bases, *node.keywords, *node.decorator_list):
            self.visit(expr)
        self.index._add_scope(self.scope.file, node, self.scope)

    def visit_Lambda(self, node):
        for expr in (*node.args.defaults, *node.args.kw_defaults):
            if expr is not None:
                self.visit(expr)

        # A lambda has its own parameters, lexical body and result port.
        result = ast.copy_location(ast.Return(value=node.body), node.body)
        function = ast.copy_location(ast.FunctionDef(name=f"<lambda>@{node.lineno},{node.col_offset}",
                                     args=node.args, body=[result], decorator_list=[],
                                     returns=None, type_comment=None), node)
        self.index._add_scope(self.scope.file, function, self.scope)

    def visit_Name(self, node):
        if isinstance(node.ctx, (ast.Store, ast.Del)):
            self.bind(node.id, node)

    def visit_Attribute(self, node):
        if isinstance(node.ctx, (ast.Store, ast.Del)):
            self.index.attribute_writes.append((self.scope, node))
        self.generic_visit(node)

    def visit_AnnAssign(self, node):
        self.visit(node.target)
        if node.value is not None:
            self.visit(node.value)

    def visit_comprehension(self, node):
        # Iteration targets belong to the implicit comprehension scope;
        # assignment expressions elsewhere bind in the enclosing scope.
        self.visit(node.iter)
        for expr in node.ifs:
            self.visit(expr)

    def visit_Import(self, node):
        for alias in node.names:
            name = alias.asname or alias.name.split(".")[0]
            self.bind(name, node)

    def visit_ImportFrom(self, node):
        for alias in node.names:
            if alias.name == "*":
                self.scope.wildcard = True
            else:
                self.bind(alias.asname or alias.name, node)

    def visit_Global(self, node):
        self.scope.globals.update(node.names)

    def visit_Nonlocal(self, node):
        self.scope.nonlocals.update(node.names)

    def visit_ExceptHandler(self, node):
        if node.name:
            self.bind(node.name, node)
        self.generic_visit(node)

    def visit_MatchAs(self, node):
        if node.name:
            self.bind(node.name, node)
        self.generic_visit(node)

    visit_MatchStar = visit_MatchAs

    def visit_MatchMapping(self, node):
        if node.rest:
            self.bind(node.rest, node)
        self.generic_visit(node)


def _within_visitor_depth(tree):
    # Recursive AST visitors use several frames per syntax node, even on input
    # the C parser accepted. Decline that file before publishing partial scopes.
    work = [(tree, 0)]
    while work:
        node, depth = work.pop()
        if depth * 8 + 100 >= sys.getrecursionlimit():
            return False
        work.extend((child, depth + 1) for child in ast.iter_child_nodes(node))
    return True


class Index:
    def __init__(self, sources, graph):
        self.functions = []
        self.attribute_writes = []
        self.call_starts = defaultdict(int)
        self.roots = {}
        self.modules = defaultdict(list)
        self.scopes = {}
        self.ids = set()
        self.graph = graph
        for file, raw in sorted(sources.items()):
            try:
                node = compile(raw, file, "exec", ast.PyCF_ONLY_AST, dont_inherit=True)
                compile(node, file, "exec", dont_inherit=True)
            except (SyntaxError, UnicodeError, ValueError, RecursionError, OverflowError) as exc:
                graph.gap(file, getattr(exc, "lineno", None) or 1, "Python source could not be parsed or compiled")
                continue
            if not _within_visitor_depth(node):
                graph.gap(file, 1, "Python AST exceeds safe recursion depth for source inspection")
                continue
            root = self.roots[file] = self._add_scope(file, node)
            parts = list(PurePosixPath(file).with_suffix("").parts)
            if parts[-1] == "__init__":
                parts.pop()
            for name in self._module_names(parts, sources):
                self.modules[name].append(root)
            graph.analyzed(file)
        # A nested writer can replace an otherwise unambiguous callable.
        for scope in self.scopes.values():
            for name in (scope.globals | scope.nonlocals) & scope.names.keys():
                owner = self._owner(scope, name)
                if owner is not None and owner is not scope:
                    owner.names[name].extend(scope.names[name])

        for scope, target in self.attribute_writes:
            owner = self._attribute_owner(scope, target)
            if owner is not None:
                owner.names[target.attr].append(target)

    @staticmethod
    def _module_names(parts, sources):
        if parts:
            yield ".".join(parts)
        if len(parts) > 1 and parts[0] == "src" and "src/__init__.py" not in sources:
            yield ".".join(parts[1:])

    def _add_scope(self, file, node, parent=None):
        scope = Scope(file, node, parent, getattr(node, "name", "<module>"))
        if scope.id in self.ids:
            self.graph.gap(file, node.lineno, "multiple source definitions share this qualified name")
            # Keep both bodies inspectable while refusing an ambiguous call.
            scope.qual += f"@{node.lineno}"
            scope.id = f"{file}::{scope.qual}"
        self.ids.add(scope.id)
        self.scopes[node] = scope
        if scope.is_function:
            self.functions.append(scope)
            self.graph.function(scope.id, file, node.lineno)
            args = node.args
            for arg in (*args.posonlyargs, *args.args, *args.kwonlyargs, args.vararg, args.kwarg):
                if arg is not None:
                    scope.parameters.add(arg.arg)
                    scope.names[arg.arg].append(arg)
        visitor = _Bindings(self, scope)
        for statement in node.body:
            visitor.visit(statement)
        return scope

    def _owner(self, scope, name):
        root = self.roots[scope.file]
        current = scope
        while current.parent is not None:
            if current is scope or current.is_function:
                if name in current.globals:
                    return root
                if name not in current.nonlocals and name in current.names:
                    return current
            current = current.parent
        return root

    def read(self, scope, name):
        owner = self._owner(scope, name)
        if owner.parent is None:
            if name not in owner.names and not owner.wildcard and hasattr(builtins, name):
                return "builtin", f"python:builtins#name:{name}"
            return "global", f"{owner.id}#name:{name}"
        if name in owner.parameters:
            endpoint = f"{owner.id}#param:{name}"
            if len(owner.names[name]) != 1:
                return "unresolved", endpoint
            return ("parameter" if owner is scope else "closure"), endpoint
        return ("local" if owner is scope else "closure"), f"{owner.id}#local:{name}"

    def write(self, scope, name):
        if name not in scope.globals and name not in scope.nonlocals:
            return None
        owner = self._owner(scope, name)
        if owner.parent is None:
            return f"{owner.id}#name:{name}"
        port = "param" if name in owner.parameters else "local"
        return f"{owner.id}#{port}:{name}"

    @staticmethod
    def _binding(owner, name):
        bindings = owner.names.get(name, ())
        if owner.wildcard or len(bindings) != 1 or bindings[0] not in owner.node.body:
            return None
        return bindings[0]

    def _module(self, name):
        matches = self.modules.get(name, ())
        return matches[0] if len(matches) == 1 else None

    def _import_base(self, file, stmt):
        if not stmt.level:
            return stmt.module or ""
        path = PurePosixPath(file)
        parents = list(path.parent.parts)
        if stmt.level > len(parents):
            return None
        prefix = parents[:len(parents) - stmt.level + 1]
        if stmt.module:
            prefix.extend(stmt.module.split("."))
        return ".".join(prefix)

    def _direct_function(self, owner, name):
        if owner is None:
            return None
        binding = self._binding(owner, name)
        if isinstance(binding, (ast.FunctionDef, ast.AsyncFunctionDef)) and not binding.decorator_list:
            return self.scopes[binding]
        return None

    def _attribute_owner(self, scope, expr):
        """Resolve the module object at the base of an explicit attribute."""
        parts = []
        while isinstance(expr, ast.Attribute):
            parts.append(expr.attr)
            expr = expr.value
        if not parts or not isinstance(expr, ast.Name):
            return None
        attrs = list(reversed(parts))
        name = expr.id
        owner = self._owner(scope, name)
        binding = self._binding(owner, name)
        if isinstance(binding, ast.Import):
            alias = next(a for a in binding.names if (a.asname or a.name.split(".")[0]) == name)
            prefix = alias.name if alias.asname else name
            module = ".".join([prefix, *attrs[:-1]])
            if alias.name == module or alias.name.startswith(module + "."):
                return self._module(module)
        if isinstance(binding, ast.ImportFrom) and len(attrs) == 1:
            base = self._import_base(owner.file, binding)
            if base is None:
                return None
            alias = next(a for a in binding.names if (a.asname or a.name) == name)
            # A package's explicit binding can shadow a same-named submodule.
            package = self._module(base)
            if package and (alias.name in package.names or package.wildcard):
                return None
            return self._module(".".join(part for part in (base, alias.name) if part))
        return None

    def module_attribute(self, scope, node):
        owner = self._attribute_owner(scope, node)
        return f"{owner.id}#name:{node.attr}" if owner is not None else None

    def call(self, scope, expr):
        if isinstance(expr, ast.Attribute):
            return self._direct_function(self._attribute_owner(scope, expr), expr.attr)
        if not isinstance(expr, ast.Name):
            return None
        name = expr.id
        owner = self._owner(scope, name)
        binding = self._binding(owner, name)
        if isinstance(binding, ast.ImportFrom):
            base = self._import_base(owner.file, binding)
            if base is None:
                return None
            alias = next(a for a in binding.names if (a.asname or a.name) == name)
            return self._direct_function(self._module(base), alias.name)
        return self._direct_function(owner, name)


def _arguments(call, function):
    """Bind explicit arguments to source parameters only for an unambiguous call."""
    spec = function.node.args
    positional = [a.arg for a in (*spec.posonlyargs, *spec.args)]
    if any(isinstance(arg, ast.Starred) for arg in call.args) or any(kw.arg is None for kw in call.keywords):
        return None
    if len(call.args) > len(positional) and spec.vararg is None:
        return None
    values = [(positional[i] if i < len(positional) else spec.vararg.arg, arg)
              for i, arg in enumerate(call.args)]
    bound = set(positional[:len(call.args)])
    by_keyword = {a.arg for a in (*spec.args, *spec.kwonlyargs)}
    for kw in call.keywords:
        if kw.arg in by_keyword:
            if kw.arg in bound:
                return None
            values.append((kw.arg, kw.value))
            bound.add(kw.arg)
        elif spec.kwarg:
            values.append((spec.kwarg.arg, kw.value))
        else:
            return None
    required = positional[:len(positional) - len(spec.defaults)]
    required += [a.arg for a, default in zip(spec.kwonlyargs, spec.kw_defaults) if default is None]
    return values if all(name in bound for name in required) else None


def _body_nodes(function):
    """Walk this function's body without entering a separate lexical scope."""
    work = list(function.body)
    while work:
        node = work.pop()
        yield node
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            work.extend(ast.iter_child_nodes(node))


class _Flow(ast.NodeVisitor):
    def __init__(self, graph, index, function, generators, returns):
        self.graph = graph
        self.index = index
        self.function = function
        self.generators = generators
        self.returns = returns
        self.handles = {}
        self.comp_names = set()
        self.handlers = 0
        self.pending_finally = 0

    def edge(self, direction, endpoint, kind, node, expression=None):
        write = self.graph.consume if direction == "in" else self.graph.emit
        details = {} if expression is None else {"expression": ast.unparse(expression)}
        write(self.function.id, endpoint, kind, self.function.file, node.lineno, **details)

    def gap(self, node, reason):
        self.graph.gap(self.function.file, node.lineno, reason)

    def visit_Name(self, node):
        if not isinstance(node.ctx, ast.Load) or node.id in self.comp_names:
            return
        category, endpoint = self.index.read(self.function, node.id)
        if category == "unresolved":
            self.gap(node, f"input binding {node.id} may have been replaced")
        elif category != "local":
            self.edge("in", endpoint, category, node)

    def storage(self, node):
        if isinstance(node, ast.Name) and node.id not in self.comp_names:
            category, endpoint = self.index.read(self.function, node.id)
            if category in ("parameter", "closure", "global"):
                return endpoint
        if isinstance(node, ast.Attribute):
            module_state = self.index.module_attribute(self.function, node)
            if module_state:
                return module_state
        if isinstance(node, (ast.Attribute, ast.Subscript)):
            base = self.storage(node.value)
            if base:
                if isinstance(node, ast.Attribute):
                    return f"{base}.{node.attr}"
                key = ast.unparse(node.slice) if isinstance(node.slice, ast.Constant) else "*"
                return f"{base}[{key}]"
        return None

    def member(self, node, *, store=False, delete=False, read=False, expression=None):
        self.visit(node.value)
        if isinstance(node, ast.Subscript):
            self.visit(node.slice)
        endpoint = self.storage(node)
        if endpoint:
            if read:
                self.edge("in", endpoint, "state_read", node)
            if store or delete:
                self.edge("out", endpoint, "state_delete" if delete else "state_write", node, expression)
        elif store or delete:
            self.gap(node, "mutation receiver has an unresolved external identity")

    def visit_Attribute(self, node):
        self.member(node, read=isinstance(node.ctx, ast.Load), store=isinstance(node.ctx, ast.Store),
                    delete=isinstance(node.ctx, ast.Del))

    visit_Subscript = visit_Attribute

    def target(self, node, value=None, augmented=False):
        if isinstance(node, ast.Name):
            if augmented:
                category, endpoint = self.index.read(self.function, node.id)
                if category == "unresolved":
                    self.gap(node, f"input binding {node.id} may have been replaced")
                elif category != "local":
                    self.edge("in", endpoint, category, node)
            endpoint = self.index.write(self.function, node.id)
            if endpoint:
                kind = "state_delete" if isinstance(node.ctx, ast.Del) else "state_write"
                self.edge("out", endpoint, kind, node, value)
        elif isinstance(node, (ast.Attribute, ast.Subscript)):
            self.member(node, read=augmented, store=isinstance(node.ctx, ast.Store),
                        delete=isinstance(node.ctx, ast.Del), expression=value)
        elif isinstance(node, (ast.Tuple, ast.List)):
            for element in node.elts:
                # The source does not establish one RHS per unpacked destination.
                self.target(element)
        elif isinstance(node, ast.Starred):
            self.target(node.value)

    def visit_Assign(self, node):
        self.visit(node.value)
        for target in node.targets:
            self.target(target, node.value)

    def visit_AnnAssign(self, node):
        if node.value is not None:
            self.visit(node.value)
            self.target(node.target, node.value)

    def visit_NamedExpr(self, node):
        self.visit(node.value)
        self.target(node.target, node.value)

    def visit_AugAssign(self, node):
        self.visit(node.value)
        self.target(node.target, node.value, augmented=True)

    def visit_Delete(self, node):
        for target in node.targets:
            self.target(target)

    def iteration(self, expression, asynchronous=False):
        self.visit(expression)
        if isinstance(expression, ast.Call) and not self.comp_names:
            callee = self.index.call(self.function, expression.func)
            if (callee is not None and callee.id in self.generators
                    and isinstance(callee.node, ast.AsyncFunctionDef) == asynchronous
                    and _arguments(expression, callee) is not None):
                self.edge("in", callee.id + "#yield", "iteration_value", expression)

    def visit_For(self, node):
        self.iteration(node.iter, isinstance(node, ast.AsyncFor))
        self.target(node.target)
        for statement in (*node.body, *node.orelse):
            self.visit(statement)

    visit_AsyncFor = visit_For

    def visit_Return(self, node):
        if node.value:
            self.visit(node.value)
        if self.pending_finally:
            self.gap(node, "pending finally block can replace this return")
            return
        self.edge("out", self.function.id + "#return", "return", node,
                  node.value if node.value is not None else ast.Constant(None))

    def visit_Yield(self, node):
        if node.value:
            self.visit(node.value)
        self.edge("out", self.function.id + "#yield", "yield", node,
                  node.value if node.value is not None else ast.Constant(None))

    def visit_YieldFrom(self, node):
        self.iteration(node.value)
        self.edge("out", self.function.id + "#yield", "yield_from", node, node.value)

    def visit_Raise(self, node):
        self.generic_visit(node)
        if self.handlers or self.pending_finally:
            self.gap(node, "exception may be handled or replaced inside this function")
        else:
            self.edge("out", self.function.id + "#raise", "raise", node, node.exc)

    def visit_Try(self, node):
        self.pending_finally += bool(node.finalbody)
        self.handlers += bool(node.handlers)
        for stmt in node.body:
            self.visit(stmt)
        self.handlers -= bool(node.handlers)
        for stmt in (*node.handlers, *node.orelse):
            self.visit(stmt)
        self.pending_finally -= bool(node.finalbody)
        for stmt in node.finalbody:
            self.visit(stmt)

    visit_TryStar = visit_Try

    def visit_Expr(self, node):
        if isinstance(node.value, ast.Call):
            self.call(node.value, used=False)
        elif isinstance(node.value, ast.Await) and isinstance(node.value.value, ast.Call):
            self.call(node.value.value, used=False, awaited=True)
        else:
            self.visit(node.value)

    def opaque_call(self, node, used):
        # AST columns count UTF-8 bytes. Chained calls may share a start.
        site = f"{self.function.id}#call:{node.lineno}:{node.col_offset}"
        if self.index.call_starts[self.function.id, node.lineno, node.col_offset] > 1:
            site += f"@{node.end_lineno}:{node.end_col_offset}"
        for i, arg in enumerate(node.args):
            slot = f"*{i}" if isinstance(arg, ast.Starred) else str(i)
            self.edge("out", f"{site}#arg:{slot}", "callsite_argument", node, arg)
        for i, kw in enumerate(node.keywords):
            slot = kw.arg if kw.arg is not None else f"**{i}"
            expr = kw.value if kw.arg is not None else kw
            self.edge("out", f"{site}#arg:{slot}", "callsite_argument", node, expr)
        if used:
            self.edge("in", site + "#result", "callsite_result", node)
        self.gap(node, "call target or its effects require runtime resolution")

    def call(self, node, used=True, awaited=False):
        for arg in node.args:
            self.visit(arg)
        for kw in node.keywords:
            self.visit(kw.value)
        root = node.func
        while isinstance(root, ast.Attribute):
            root = root.value
        callee = None if isinstance(root, ast.Name) and root.id in self.comp_names else self.index.call(self.function, node.func)
        if callee is None:
            handle = self.open_handle(node)
            if handle:
                endpoint, mode = handle
                # Opening in w/a/x mode can truncate or create a file without a write().
                if any(flag in mode for flag in "wax"):
                    self.edge("out", endpoint, "open_for_write", node)
                else:
                    self.edge("in", endpoint, "open_existing", node)
                return
            if (isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name)
                    and node.func.value.id in self.handles and node.func.value.id not in self.comp_names):
                endpoint, mode = self.handles[node.func.value.id]
                method = node.func.attr
                if method in ("read", "readline", "readlines") and ("r" in mode or "+" in mode):
                    self.edge("in", endpoint, "file_read", node)
                    return
                if method in ("write", "writelines") and ("r" not in mode or "+" in mode):
                    self.edge("out", endpoint, "file_write", node, node)
                    return
            self.visit(node.func)
            if isinstance(node.func, ast.Name) and node.func.id not in self.comp_names:
                category, _ = self.index.read(self.function, node.func.id)
                if category == "builtin" and node.func.id in ("print", "input"):
                    self.stream_call(node, node.func.id)
                    return
            self.opaque_call(node, used)
            return
        self.edge("in", callee.id, "call_target", node)
        arguments = _arguments(node, callee)
        if arguments is None:
            self.gap(node, f"argument binding for {callee.id} is invalid or requires runtime expansion")
            return
        for name, arg in arguments:
            self.edge("out", f"{callee.id}#param:{name}", "argument", node, arg)
        if used:
            port = "return"
            if callee.id in self.generators:
                port = "generator"
            elif isinstance(callee.node, ast.AsyncFunctionDef) and not awaited:
                port = "coroutine"
            if port == "return" and callee.id not in self.returns:
                self.gap(node, "call result is used but the callee has no explicit return source")
            else:
                self.edge("in", callee.id + "#" + port, "call_result", node)

    def open_handle(self, node):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "open"
                and node.func.id not in self.comp_names and self.index.read(self.function, "open")[0] == "builtin"):
            return None
        if any(isinstance(a, ast.Starred) for a in node.args) or any(kw.arg is None for kw in node.keywords):
            return None
        fields = {kw.arg: kw.value for kw in node.keywords}
        formal = ("file", "mode", "buffering", "encoding", "errors", "newline", "closefd", "opener")
        if (len(node.args) > len(formal) or set(fields) - set(formal) or set(fields) & set(formal[:len(node.args)])
                or "opener" in fields or len(node.args) >= 8):
            return None
        path = node.args[0] if node.args else fields.get("file")
        mode = node.args[1] if len(node.args) > 1 else fields.get("mode", ast.Constant("r"))
        if (not isinstance(mode, ast.Constant) or not isinstance(mode.value, str)
                or len(set(mode.value) & set("rwax")) != 1
                or set(mode.value) - set("rwaxbt+") or len(set(mode.value)) != len(mode.value)
                or ("b" in mode.value and "t" in mode.value)):
            return None
        if isinstance(path, ast.Constant) and isinstance(path.value, str):
            endpoint = "file:" + repr(path.value)
        else:
            storage = self.storage(path)
            if not storage:
                return None
            endpoint = "file-at:" + storage
        return endpoint, mode.value

    def visit_With(self, node):
        outer = self.handles.copy()
        for item in node.items:
            self.visit(item.context_expr)
            if item.optional_vars is None:
                continue
            self.target(item.optional_vars)
            if isinstance(item.optional_vars, ast.Name):
                handle = self.open_handle(item.context_expr)
                name = item.optional_vars.id
                if handle and len(self.function.names.get(name, ())) == 1:
                    self.handles[name] = handle
        self.handlers += 1   # A context manager can suppress an exception on exit.
        for statement in node.body:
            self.visit(statement)
        self.handlers -= 1
        self.handles = outer

    def visit_Call(self, node):
        self.call(node)

    def visit_Await(self, node):
        if isinstance(node.value, ast.Call):
            self.call(node.value, awaited=True)
        else:
            self.visit(node.value)

    def stream_call(self, node, name):
        if any(isinstance(a, ast.Starred) for a in node.args) or any(kw.arg is None for kw in node.keywords):
            self.gap(node, f"{name} stream arguments require runtime expansion")
            return
        if name == "input":
            if len(node.args) > 1 or node.keywords:
                self.gap(node, "invalid input call")
                return
            self.edge("in", "stdio:stdin", "read", node)
            if node.args:
                self.edge("out", "stdio:stdout", "write", node, node.args[0])
            return
        if any(kw.arg not in ("file", "sep", "end", "flush") for kw in node.keywords):
            self.gap(node, "invalid print keyword")
            return
        file = next((kw.value for kw in node.keywords if kw.arg == "file"), None)
        if file is None or isinstance(file, ast.Constant) and file.value is None:
            endpoint = "stdio:stdout"
        else:
            endpoint = self.storage(file)
        if endpoint:
            self.edge("out", endpoint, "write", node, node)
        else:
            self.gap(node, "print output stream requires runtime resolution")

    def visit_FunctionDef(self, node):
        for expr in (*node.decorator_list, *node.args.defaults, *node.args.kw_defaults):
            if expr is not None:
                self.visit(expr)
        if node.decorator_list:
            self.gap(node, "effects of applying nested function decorators are unresolved")

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_ClassDef(self, node):
        for expr in (*node.bases, *node.keywords, *node.decorator_list):
            self.visit(expr)
        self.gap(node, "effects of executing a nested class body are unresolved")

    def visit_Lambda(self, node):
        for expr in (*node.args.defaults, *node.args.kw_defaults):
            if expr is not None:
                self.visit(expr)


    def comprehension(self, node):
        outer = self.comp_names
        self.comp_names = outer.copy()
        for gen in node.generators:
            self.iteration(gen.iter, bool(gen.is_async))
            self.comp_names.update(n.id for n in ast.walk(gen.target) if isinstance(n, ast.Name))
            for condition in gen.ifs:
                self.visit(condition)
        if isinstance(node, ast.DictComp):
            self.visit(node.key)
            self.visit(node.value)
        else:
            self.visit(node.elt)
        self.comp_names = outer

    visit_GeneratorExp = visit_ListComp = visit_SetComp = visit_DictComp = comprehension


def analyze_python(sources, graph):
    """Collect source-observed function interfaces without importing the repository."""
    index = Index(sources, graph)
    generators = {fn.id for fn in index.functions
                  if any(isinstance(node, (ast.Yield, ast.YieldFrom)) for node in _body_nodes(fn.node))}
    returns = {fn.id for fn in index.functions if any(isinstance(node, ast.Return) for node in _body_nodes(fn.node))}
    for function in index.functions:
        flow = _Flow(graph, index, function, generators, returns)
        try:
            if function.id in generators:
                flow.edge("out", function.id + "#generator", "generator_object", function.node)
            elif isinstance(function.node, ast.AsyncFunctionDef):
                flow.edge("out", function.id + "#coroutine", "coroutine_object", function.node)
            for statement in function.node.body:
                flow.visit(statement)
        except (RecursionError, OverflowError):
            graph.gap(function.file, function.node.lineno, "nested Python syntax exceeds reader capacity")
