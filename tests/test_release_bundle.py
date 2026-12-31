"""Run against a real bundle with EVECBG_RELEASE_DIR set to its directory."""

import os
from pathlib import Path
import subprocess
import sys
import unittest


@unittest.skipUnless(
    sys.platform == "win32" and os.environ.get("EVECBG_RELEASE_DIR"),
    "requires a Windows release bundle (EVECBG_RELEASE_DIR)",
)
class ReleaseBundleTests(unittest.TestCase):
    def test_bundle_includes_original_license_and_chinese_translation(self):
        root = Path(__file__).resolve().parents[1]
        bundle = Path(os.environ["EVECBG_RELEASE_DIR"]).resolve()
        for source, output in [("LICENSE", "LICENSE.txt"), ("LICENSE.zh-CN.txt", "LICENSE.zh-CN.txt")]:
            with self.subTest(output=output):
                text = (bundle / output).read_text(encoding="utf-8-sig")
                self.assertEqual(text, (root / source).read_text(encoding="utf-8-sig"))
                self.assertIn("LicenseRef-MITNC-1.1", text)
                if output == "LICENSE.zh-CN.txt":
                    self.assertIn("免责声明", text)

    def test_qt_core_loads_with_bundled_dependencies(self):
        bundle = Path(os.environ["EVECBG_RELEASE_DIR"]).resolve()
        # A fresh process prevents the development environment's already loaded
        # Qt/ICU libraries from hiding an incompatible DLL in the release.
        probe = """
import ctypes
import os
from pathlib import Path
import sys
root = Path(sys.argv[1]) / '_internal'
handles = [os.add_dll_directory(str(p)) for p in
           (root, root / 'PySide6', root / 'shiboken6')]
ctypes.WinDLL(str(root / 'PySide6' / 'Qt6Core.dll'))
"""
        result = subprocess.run(
            [sys.executable, "-I", "-c", probe, str(bundle)],
            capture_output=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr.decode(errors="replace"))

    def test_frozen_application_initializes_tls_and_starts(self):
        bundle = Path(os.environ["EVECBG_RELEASE_DIR"]).resolve()
        env = os.environ.copy()
        # The executable must run without Python or developer tools on PATH.
        env["PATH"] = os.path.join(os.environ["SystemRoot"], "System32")
        result = subprocess.run(
            [str(bundle / "EVEM_CBG_SearchPlus.exe"), "--smoke-test"],
            cwd=bundle, env=env, capture_output=True, timeout=30,
        )
        self.assertNotEqual(result.returncode, 2, "打包程序无法加载 HTTPS 证书，请检查 ssl 和 certifi 数据文件")
        self.assertEqual(result.returncode, 0, result.stderr.decode(errors="replace"))


if __name__ == "__main__":
    unittest.main()
