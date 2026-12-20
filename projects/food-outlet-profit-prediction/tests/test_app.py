import importlib.util
import os
import sys
import unittest

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE, "src"))
sys.path.insert(0, BASE)


def _load_app():
    spec = importlib.util.spec_from_file_location("prod_app", os.path.join(BASE, "app.py"))
    module = importlib.util.module_from_spec(spec)
    sys.modules["prod_app"] = module
    spec.loader.exec_module(module)
    return module


class TestApp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _load_app()

    def test_app_importable(self):
        self.assertTrue(hasattr(self.app, "demo"))

    def test_interface_builds(self):
        self.assertIsNotNone(self.app.demo)

    def test_model_registry(self):
        from model_registry import find_models
        models = find_models()
        self.assertIsInstance(models, list)

    def test_config_dirs_exist(self):
        import config
        self.assertTrue(os.path.isdir(config.MODEL_DIR))
        self.assertTrue(os.path.isdir(config.DATA_DIR))


if __name__ == "__main__":
    unittest.main()
