import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from local_config import persist_configuration


class PersistentConfigurationTests(unittest.TestCase):
    def test_reclone_reuses_configuration(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            first = root / "first"
            second = root / "second"
            first.mkdir()
            second.mkdir()
            (first / ".env").write_text("EXAMPLE=private\n")
            with patch.dict(os.environ, {"DAJIS_CONFIG_DIR": str(root / "config")}):
                target = persist_configuration(first, "")
                (first / ".env").unlink()
                self.assertEqual(persist_configuration(second, "replacement"), target)
                self.assertTrue((second / ".env").is_symlink())
                self.assertEqual((second / ".env").read_text(), "EXAMPLE=private\n")

    def test_conflicting_configuration_is_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".env").write_text("first")
            with patch.dict(os.environ, {"DAJIS_CONFIG_DIR": str(root / "config")}):
                target = persist_configuration(root, "")
                target.write_text("second")
                with self.assertRaises(RuntimeError):
                    persist_configuration(root, "")
                self.assertEqual((root / ".env").read_text(), "first")
                self.assertEqual(target.read_text(), "second")
