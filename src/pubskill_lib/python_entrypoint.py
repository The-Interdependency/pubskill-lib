"""Inspect a console-script attribute in source without importing the target."""

import ast
from pathlib import Path


def _plain_signature(function):
    """These header expressions cannot install additional module bindings."""
    arguments = function.args
    parameters = [*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs]
    parameters.extend(arg for arg in (arguments.vararg, arguments.kwarg) if arg)
    expressions = [*arguments.defaults, *arguments.kw_defaults, function.returns]
    expressions.extend(arg.annotation for arg in parameters)
    return (
        not function.decorator_list
        and not getattr(function, "type_params", ())
        and all(expr is None or isinstance(expr, (ast.Constant, ast.Name)) for expr in expressions)
    )


def _script_guard(statement):
    if not isinstance(statement, ast.If) or statement.orelse:
        return False
    test = statement.test
    return (
        isinstance(test, ast.Compare)
        and isinstance(test.left, ast.Name) and test.left.id == "__name__"
        and len(test.ops) == 1 and isinstance(test.ops[0], ast.Eq)
        and isinstance(test.comparators[0], ast.Constant) and test.comparators[0].value == "__main__"
    )


def inspect_attribute(module_file: Path, attribute: str) -> str:
    """Return observed, missing or unresolved for one source declaration.

    Observed means a directly declared function, with no later unexamined
    binding. Missing requires a closed sequence of simple declarations.
    Imports, re-exports, nested attributes and dynamic bindings can require
    runtime evidence. Even an observed declaration has never been invoked.
    """
    if not attribute.isidentifier() or attribute.startswith("__") and attribute.endswith("__"):
        return "unresolved"
    try:
        # Passing bytes preserves Python's encoding-cookie and BOM handling.
        module = ast.parse(module_file.read_bytes(), filename=str(module_file))
        # Parsing alone accepts invalid scopes, e.g. a module-level return.
        compile(module, str(module_file), "exec", dont_inherit=True)
    except (OSError, SyntaxError, ValueError, RecursionError):
        return "unresolved"

    state = "missing"
    import_name_intact = True
    for statement in module.body:
        if import_name_intact and _script_guard(statement):
            continue
        if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef)):
            plain_signature = _plain_signature(statement)
            if not plain_signature or statement.name == "__name__":
                import_name_intact = False
            if statement.name == attribute:
                state = "unresolved" if statement.decorator_list else "observed"
            elif not plain_signature or statement.name == "__getattr__" and state == "missing":
                state = "unresolved"
        elif isinstance(statement, ast.Pass) or (
            isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Constant)
        ):
            continue
        elif isinstance(statement, ast.Assign) and isinstance(statement.value, ast.Constant):
            if all(isinstance(target, ast.Name) and target.id not in (attribute, "__getattr__", "__name__")
                   for target in statement.targets):
                continue
            if any(not isinstance(target, ast.Name) or target.id == "__name__" for target in statement.targets):
                import_name_intact = False
            state = "unresolved"
        else:
            # A later declaration can restore evidence about this function.
            # It cannot restore what earlier code did to the module name.
            import_name_intact = False
            state = "unresolved"
    return state
