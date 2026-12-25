"""Offline regression tests. Run python -I -B test_install.py from the release."""
import hashlib
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import install


def row(v, beta=False):
    name = "Amazon-MCP-v" + v + ".zip"
    return dict(tag_name="v" + v, prerelease=beta,
                assets=[dict(name=name + ext, state="uploaded") for ext in ("", ".sha256")])


def archive(extra=None):
    buf = io.BytesIO()
    with ZipFile(buf, "w") as z:
        for f in ["server.py", "prepare.py", "ads_setup.py", "tests/offline.py",
                  "LICENSE", "AGENTS.md", "config.example.json"]:
            z.write(ROOT / f, "Amazon-MCP/" + f)
        if extra:
            z.writestr(extra, "bad")
    return buf.getvalue()


class Installer(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="中文 测试 ")
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.parent = self.home / "ShopBridge"

    def test_numeric_beta(self):
        self.assertEqual(install.latest([row("0.4.9"), row("0.4.10", True)])[0], "0.4.10")

    def test_unpublished(self):
        with self.assertRaises(ValueError):
            install.latest([dict(row("0.5.0"), draft=True), dict(row("0.6.0"), assets=[]), row("0.4.1")])

    def test_hash(self):
        name = "test.zip"
        h = hashlib.sha256(b"ok").hexdigest()
        check = (h + "  " + name).encode()
        install.verify(b"ok", name, check, "sha256:" + h)
        for args in [(b"bad", name, check), (b"ok", "other", check), (b"ok", name, check, "wrong")]:
            with self.assertRaises(ValueError):
                install.verify(*args)

    def test_traversal(self):
        with self.assertRaises(ValueError):
            install.stage(self.parent, "0.4.2", archive("Amazon-MCP/../escape"))
        self.assertFalse((self.parent / "0.4.2").exists())

    def test_preserve_upgrade_repeat(self):
        old = self.parent / "0.4.1" / "server.py"
        config = self.home / ".shopbridge-us" / "config.json"
        for path in (old, config):
            path.parent.mkdir(parents=True)
            path.write_text("untouched")
        with patch.object(Path, "home", return_value=self.home):
            for _ in range(2):
                install.stage(self.parent, "0.4.2", archive())
        for path in (old, config):
            self.assertEqual(path.read_text(), "untouched")
        self.assertTrue((self.parent / "0.4.2/server.py").is_file())

    def test_modified(self):
        target = self.parent / "0.4.2/server.py"
        target.parent.mkdir(parents=True)
        target.write_text("custom")
        with self.assertRaises(ValueError):
            install.stage(self.parent, "0.4.2", archive())
        self.assertEqual(target.read_text(), "custom")

    def test_failed_test(self):
        with patch.object(install, "run", side_effect=RuntimeError), self.assertRaises(RuntimeError):
            install.stage(self.parent, "0.4.2", archive())
        self.assertFalse((self.parent / "0.4.2").exists())

    def test_downgrade(self):
        path = self.parent / "0.5.0/server.py"
        path.parent.mkdir(parents=True)
        path.touch()
        with self.assertRaises(ValueError):
            install.stage(self.parent, "0.4.2", archive())


if __name__ == "__main__":
    unittest.main()
