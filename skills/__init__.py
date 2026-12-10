"""Load skills whose directory names are not Python identifiers."""

import importlib.util
import sys
from pathlib import Path


def load_skill(relative_path):
    """Load a skill once by its path under skills/, independent of the cwd."""
    root = Path(__file__).resolve().parent
    path = (root / relative_path / "main.py").resolve()
    path.relative_to(root)
    name = "_astock_" + "_".join(path.relative_to(root).parts[:-1]).replace("-", "_")
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(name, None)
        raise
    return module
