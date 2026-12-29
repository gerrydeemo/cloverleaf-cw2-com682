import importlib.util
from pathlib import Path
import sys
import unittest


def load_tests(loader: unittest.TestLoader, standard_tests: unittest.TestSuite, pattern: str) -> unittest.TestSuite:
    suite = unittest.TestSuite()
    tests_root = Path(__file__).resolve().parent
    repo_root = str(tests_root.parent)
    if repo_root not in sys.path:
        sys.path.insert(0, repo_root)

    for test_file in sorted(tests_root.glob("*/test*.py")):
        mod_name = f"_suite_{test_file.parent.name}_{test_file.stem}"
        spec = importlib.util.spec_from_file_location(mod_name, test_file)
        if spec and spec.loader:
            module = importlib.util.module_from_spec(spec)
            sys.modules[mod_name] = module
            spec.loader.exec_module(module)
            suite.addTests(loader.loadTestsFromModule(module))
    return suite
