import ast
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class FastAPIRoute:
    method: str
    path: str
    handler: str
    app_name: str | None


@dataclass(frozen=True)
class SourceCapabilities:
    functions: tuple[str, ...]
    routes: tuple[FastAPIRoute, ...]
    has_internal_calls: bool
    integration_functions: tuple[str, ...]

    def supported_test_types(self) -> list[str]:
        supported = ["unit", "edge_case"] if self.functions else []
        if self.has_internal_calls:
            supported.append("integration")
        if any(route.app_name for route in self.routes):
            supported.append("api")
        return supported


def analyze_source_capabilities(source_code: str) -> SourceCapabilities:
    """Détecte les capacités de test sans exécuter le code."""
    tree = ast.parse(source_code)
    functions = [
        node
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    ]
    function_names = {function.name for function in functions}
    integration_functions: set[str] = set()

    for function in functions:
        called_names = {
            node.func.id if isinstance(node.func, ast.Name) else node.func.attr
            for node in ast.walk(function)
            if isinstance(node, ast.Call) and isinstance(node.func, (ast.Name, ast.Attribute))
        }
        called_internal_functions = called_names & (function_names - {function.name})
        if called_internal_functions:
            integration_functions.add(function.name)
            integration_functions.update(called_internal_functions)

    fastapi_apps = {
        target.id
        for node in ast.walk(tree)
        if isinstance(node, (ast.Assign, ast.AnnAssign))
        and isinstance(node.value, ast.Call)
        and isinstance(node.value.func, ast.Name)
        and node.value.func.id == "FastAPI"
        for target in (
            node.targets if isinstance(node, ast.Assign) else [node.target]
        )
        if isinstance(target, ast.Name)
    }
    router_bindings: dict[str, tuple[str, str]] = {}
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "include_router"
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id in fastapi_apps
            and node.args
            and isinstance(node.args[0], ast.Name)
        ):
            prefix = next(
                (
                    keyword.value.value
                    for keyword in node.keywords
                    if keyword.arg == "prefix"
                    and isinstance(keyword.value, ast.Constant)
                    and isinstance(keyword.value.value, str)
                ),
                "",
            )
            router_bindings[node.args[0].id] = (node.func.value.id, prefix)

    routes: list[FastAPIRoute] = []
    for function in functions:
        for decorator in function.decorator_list:
            route = _route_from_decorator(
                decorator,
                function.name,
                fastapi_apps,
                router_bindings,
            )
            if route is not None:
                routes.append(route)

    return SourceCapabilities(
        functions=tuple(dict.fromkeys(function.name for function in functions)),
        routes=tuple(routes),
        has_internal_calls=bool(integration_functions),
        integration_functions=tuple(sorted(integration_functions)),
    )


def capabilities_to_dict(capabilities: SourceCapabilities) -> dict:
    return {
        "function_names": list(capabilities.functions),
        "routes": [asdict(route) for route in capabilities.routes],
        "supported_test_types": capabilities.supported_test_types(),
        "has_internal_calls": capabilities.has_internal_calls,
        "integration_functions": list(capabilities.integration_functions),
    }


def _route_from_decorator(
    decorator: ast.expr,
    handler: str,
    fastapi_apps: set[str],
    router_bindings: dict[str, tuple[str, str]],
) -> FastAPIRoute | None:
    if not isinstance(decorator, ast.Call) or not isinstance(decorator.func, ast.Attribute):
        return None

    route_path = next(
        (
            argument.value
            for argument in decorator.args
            if isinstance(argument, ast.Constant) and isinstance(argument.value, str)
        ),
        None,
    )
    if route_path is None:
        return None

    owner = decorator.func.value.id if isinstance(decorator.func.value, ast.Name) else None
    route_method = decorator.func.attr.lower()
    methods = [route_method.upper()] if route_method in {
        "get", "post", "put", "patch", "delete", "options", "head"
    } else []

    if route_method == "api_route":
        methods_arg = next(
            (keyword.value for keyword in decorator.keywords if keyword.arg == "methods"),
            None,
        )
        if isinstance(methods_arg, (ast.List, ast.Tuple)):
            methods.extend(
                item.value.upper()
                for item in methods_arg.elts
                if isinstance(item, ast.Constant) and isinstance(item.value, str)
            )

    if not methods:
        return None

    if owner in fastapi_apps:
        app_name = owner
        prefix = ""
    elif owner in router_bindings:
        app_name, prefix = router_bindings[owner]
    else:
        app_name = None
        prefix = ""
    return FastAPIRoute(
        method=", ".join(dict.fromkeys(methods)),
        path=f"{prefix.rstrip('/')}/{route_path.lstrip('/')}" if prefix else route_path,
        handler=handler,
        app_name=app_name,
    )
