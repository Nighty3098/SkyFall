import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SETUP_PATH = Path(__file__).resolve().parents[1] / "setup.py"
SPEC = importlib.util.spec_from_file_location("skyfall_setup", SETUP_PATH)
assert SPEC and SPEC.loader
setup = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(setup)


class SetupInstallerTest(unittest.TestCase):
    def setUp(self):
        self._temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._temp_dir.cleanup)
        self.home = Path(self._temp_dir.name)

    def test_installer_defaults_to_current_user(self):
        args = setup.build_parser().parse_args([])

        self.assertTrue(setup.is_user_install(args))

    def test_system_install_requires_explicit_flag(self):
        args = setup.build_parser().parse_args(["--system"])

        self.assertFalse(setup.is_user_install(args))

    def test_windows_user_paths_use_local_app_data(self):
        local_app_data = self.home / "Local"
        with (
            mock.patch.object(setup.sys, "platform", "win32"),
            mock.patch.dict(os.environ, {"LOCALAPPDATA": str(local_app_data)}),
        ):
            app_dir, launcher, desktop_file, share_dir = setup.user_install_paths(
                self.home
            )

            self.assertEqual(app_dir, local_app_data / "Programs" / "SkyFall")
            self.assertEqual(launcher, app_dir / "skyfall.cmd")
            self.assertIsNone(desktop_file)
            self.assertIsNone(share_dir)
            self.assertEqual(
                setup.venv_python_path(app_dir / "venv"),
                app_dir / "venv" / "Scripts" / "python.exe",
            )
            setup.write_launcher(launcher, app_dir, True)
            self.assertIn('"%~dp0venv\\Scripts\\python.exe"', launcher.read_text())

    def test_windows_dependency_repair_removes_conflicting_magic_packages(self):
        venv_python = self.home / "venv" / "Scripts" / "python.exe"
        calls = []

        def fake_run(cmd, **kwargs):
            calls.append(cmd)
            return 0, ""

        with (
            mock.patch.object(setup.sys, "platform", "win32"),
            mock.patch.object(setup, "run", side_effect=fake_run),
        ):
            setup.remove_conflicting_magic_packages(venv_python)

        self.assertEqual(len(calls), 1)
        self.assertEqual(
            calls[0][1:],
            [
                "-m",
                "pip",
                "uninstall",
                "-y",
                "python-magic",
                "python-magic-bin",
            ],
        )

    def test_dependency_repair_is_windows_only(self):
        venv_python = self.home / "venv" / "bin" / "python"
        with (
            mock.patch.object(setup.sys, "platform", "linux"),
            mock.patch.object(setup, "run") as run_mock,
        ):
            setup.remove_conflicting_magic_packages(venv_python)

        run_mock.assert_not_called()

    def test_macos_user_paths_create_application_bundle(self):
        with mock.patch.object(setup.sys, "platform", "darwin"):
            app_dir, launcher, desktop_file, share_dir = setup.user_install_paths(
                self.home
            )

        self.assertEqual(
            app_dir, self.home / "Library" / "Application Support" / "skyfall"
        )
        self.assertEqual(
            launcher,
            self.home
            / "Applications"
            / "SkyFall.app"
            / "Contents"
            / "MacOS"
            / "skyfall",
        )
        self.assertIsNone(desktop_file)
        self.assertIsNone(share_dir)


if __name__ == "__main__":
    unittest.main()
