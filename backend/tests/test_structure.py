"""Where code goes. If one of these fails, the code works but is in the wrong place."""

import ast
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "app"
WEB_ONLY = {"fastapi", "pydantic", "starlette"}


def modules(*folders: str) -> list[tuple[str, ast.Module]]:
    paths = [path for folder in folders for path in sorted((APP / folder).rglob("*.py"))]
    return [(str(path.relative_to(APP)), ast.parse(path.read_text())) for path in paths]


def imports(tree: ast.Module) -> set[str]:
    """Every name that is imported, with the module it comes from."""
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            found |= {f"{node.module or ''}.{alias.name}".strip(".") for alias in node.names}
    return found


def test_routes_have_no_sql():
    for name, tree in modules("routes"):
        calls = {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
        assert "execute" not in calls, f"{name}: the query belongs in app/features/"


def test_only_routes_know_about_the_web():
    for name, tree in modules("features", "analysis", "sites"):
        found = imports(tree)
        web = {each for each in found if each.split(".")[0] in WEB_ONLY}
        assert not web, f"{name}: raise something from app/errors.py, and keep {web} in app/routes/"
        assert not any(each.split(".")[0] == "routes" for each in found), f"{name} imports a route"
        assert "config.current_user_id" not in found, f"{name}: take user_id as an argument"


def test_shared_layers_do_not_need_features():
    for name, tree in modules("analysis", "sites"):
        assert not any(each.split(".")[0] == "features" for each in imports(tree)), name


def test_every_route_is_listed():
    main = (APP / "main.py").read_text()
    for name, tree in modules("routes"):
        if "router = APIRouter()" in ast.unparse(tree):
            assert f"{Path(name).stem}.router" in main, f"{name} is missing from ROUTERS"
