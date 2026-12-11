import ast
from importlib.util import resolve_name
from pathlib import Path
from unittest import TestCase


APP_DIR = Path(__file__).resolve().parents[1] / "app"


class ArchitectureBoundaryTest(TestCase):
    def test_verification_and_vision_depend_on_lower_layers(self):
        http_and_wiring = (
            "fastapi",
            "starlette",
            "app.api",
            "app.schemas",
            "app.main",
            "app.infrastructure",
        )
        forbidden_by_layer = {
            "vision": (*http_and_wiring, "app.services"),
            "services": (*http_and_wiring, "onnxruntime", "app.vision.arcface", "app.vision.scrfd"),
        }
        for layer, forbidden in forbidden_by_layer.items():
            for path in (APP_DIR / layer).rglob("*.py"):
                with self.subTest(module=path.relative_to(APP_DIR)):
                    tree = ast.parse(path.read_text())
                    package = ".".join(("app", *path.parent.relative_to(APP_DIR).parts))
                    imports = []
                    for node in ast.walk(tree):
                        if isinstance(node, ast.Import):
                            imports.extend(alias.name for alias in node.names)
                        elif isinstance(node, ast.ImportFrom):
                            module = node.module or ""
                            if node.level:
                                module = resolve_name("." * node.level + module, package)
                            imports.extend(f"{module}.{alias.name}" for alias in node.names)
                    for name in imports:
                        self.assertFalse(
                            any(name == prefix or name.startswith(prefix + ".") for prefix in forbidden),
                            f"{path.name} imports {name}",
                        )
