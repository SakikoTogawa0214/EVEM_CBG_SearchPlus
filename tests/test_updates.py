import unittest
from unittest.mock import Mock, patch

from PySide6.QtWidgets import QApplication, QDialog

import gui_search as ui


class UpdateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_release_body_and_tag_are_read_together(self):
        with patch.object(ui.requests, "get") as get, patch.object(ui.subprocess, "run") as git:
            get.return_value.status_code = 200
            get.return_value.json.return_value = {"tag_name": "v4.1.0", "body": "  修复资产读取。\n"}
            self.assertEqual(ui.EveSearchApp.fetch_latest_release(), ("v4.1.0", "修复资产读取。"))
            git.assert_not_called()

    def test_rate_limit_falls_back_to_tag_and_matching_changelog(self):
        window = Mock()
        window.fetch_latest_release = ui.EveSearchApp.fetch_latest_release
        window.fetch_changelog = ui.EveSearchApp.fetch_changelog
        with (
            patch.object(ui.threading, "Thread", side_effect=lambda target, daemon: Mock(start=target)),
            patch.object(ui.requests, "get") as get,
            patch.object(ui.subprocess, "run") as git,
        ):
            get.side_effect = [Mock(status_code=403), Mock(status_code=200, content="更新说明".encode())]
            git.return_value.returncode = 0
            git.return_value.stdout = "a\trefs/tags/v99.1.0\nb\trefs/tags/v99.1.0^{}\n"
            ui.EveSearchApp.check_for_updates(window)
            self.assertTrue(get.call_args.args[0].endswith("/v99.1.0/CHANGELOGV99.1.0.md"))
            window.update_found.emit.assert_called_once_with("v99.1.0", "更新说明")

    def test_current_version_does_not_prompt_or_fetch_changelog(self):
        window = Mock()
        window.fetch_latest_release.return_value = (ui.CURRENT_VERSION, "")
        with patch.object(ui.threading, "Thread", side_effect=lambda target, daemon: Mock(start=target)):
            ui.EveSearchApp.check_for_updates(window)
        window.fetch_changelog.assert_not_called()
        window.update_found.emit.assert_not_called()

    def test_long_release_starts_at_top_and_disables_embedded_resources(self):
        notes = "## 改进\n\n" + "- **更新内容**\n" * 80 + "\n![preview](file:///no-image)"
        dialog = ui.UpdateDialog(None, "v4.1.0", notes)
        self.addCleanup(dialog.close)
        dialog.show()
        self.app.processEvents()
        view = dialog.findChild(ui.ReleaseNotesView)
        self.assertTrue(view.isReadOnly())
        self.assertIn("更新内容", view.toPlainText())
        self.assertNotIn("**", view.toPlainText())
        self.assertGreater(view.verticalScrollBar().maximum(), 0)
        self.assertEqual(view.verticalScrollBar().value(), 0)
        self.assertFalse(view.loadResource(2, "file:///no-image"))

    def test_unavailable_notes_still_allow_downloading(self):
        with patch.object(ui.requests, "get", side_effect=ui.requests.Timeout()):
            notes = ui.EveSearchApp.fetch_changelog("v4.1.0")
        dialog = ui.UpdateDialog(None, "v4.1.0", notes)
        self.addCleanup(dialog.close)
        self.assertIn("暂时无法获取", dialog.findChild(ui.ReleaseNotesView).toPlainText())

    def test_only_accept_opens_the_selected_release_on_github(self):
        with patch.object(ui.UpdateDialog, "exec") as show, patch.object(ui.webbrowser, "open") as open_page:
            show.return_value = QDialog.DialogCode.Rejected
            ui.EveSearchApp.prompt_update(None, "v4.1.0", "更新内容")
            open_page.assert_not_called()
            show.return_value = QDialog.DialogCode.Accepted
            ui.EveSearchApp.prompt_update(None, "v4.1.0", "[其他链接](https://example.org)")
            open_page.assert_called_once_with(f"{ui.GITHUB_PAGE}/releases/tag/v4.1.0")
