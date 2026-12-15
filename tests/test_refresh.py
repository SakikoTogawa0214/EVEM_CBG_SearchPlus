import os
import tempfile
import threading
import unittest
from unittest.mock import patch

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QHeaderView, QMessageBox, QPushButton, QStyledItemDelegate

import gui_search
import scan


class CountingDelegate(QStyledItemDelegate):
    """统计 Qt 测量单元格的次数，避免使用依赖机器性能的耗时断言。"""

    def __init__(self, parent):
        super().__init__(parent)
        self.measurements = 0

    def sizeHint(self, option, index):
        self.measurements += 1
        return super().sizeHint(option, index)


class RefreshTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = os.path.join(directory.name, "database.json")
        self.enterContext(patch.object(gui_search, "DB_FILE", self.path))
        self.records = {
            str(i): {"真实昵称": f"角色{i}", "价格": i} for i in range(40)
        }
        scan.save_database_atomic(self.records, self.path)
        self.load = self.enterContext(patch.object(scan, "load_database", wraps=scan.load_database))
        self.window = gui_search.EveSearchApp(check_updates=False)
        self.addCleanup(self.window.close)
        self.window.show()
        self.app.processEvents()

    def test_search_immediately_after_refresh_measures_columns_in_bulk(self):
        self.assertEqual(self.load.call_count, 1)
        table = self.window.result_table
        table.sortItems(1, Qt.SortOrder.DescendingOrder)
        delegate = CountingDelegate(table)
        table.setItemDelegate(delegate)
        self.app.processEvents()
        delegate.measurements = 0

        self.records["1"].update({"真实昵称": "新角色", "价格": 500})
        scan.save_database_atomic(self.records, self.path)
        with patch.object(QMessageBox, "information"):
            self.window.finish_crawl(scan.ScanResult(True, updated=1))
        button = next(
            b for b in self.window.findChildren(QPushButton) if b.text() == "开始检索"
        )
        button.click()
        self.app.processEvents()

        self.assertEqual(self.load.call_count, 2)
        self.assertEqual(table.rowCount(), len(self.records))
        self.assertEqual(self.window.detail_panel.name_label.text(), "新角色")
        self.assertLess(delegate.measurements, 20 * table.rowCount() * table.columnCount())
        self.assertTrue(table.isSortingEnabled())
        self.assertEqual(table.horizontalHeader().sectionResizeMode(0), QHeaderView.ResizeMode.Stretch)
        self.assertEqual(table.horizontalHeader().sectionResizeMode(1), QHeaderView.ResizeMode.ResizeToContents)

        self.window.price_input.setText("10")
        self.window.price_input.returnPressed.emit()
        self.assertEqual(table.rowCount(), 10)
        self.assertEqual(self.load.call_count, 2)

    def test_invalid_refresh_does_not_replace_good_snapshot_or_report_success(self):
        with open(self.path, "w", encoding="utf-8") as stream:
            stream.write("{")
        with patch.object(QMessageBox, "critical") as error, patch.object(
            QMessageBox, "information"
        ) as success:
            self.window.finish_crawl(scan.ScanResult(True, updated=1))
        error.assert_called_once()
        success.assert_not_called()
        self.assertEqual(self.window.all_data, self.records)
        scan.save_database_atomic({}, self.path)
        self.window.do_search()
        self.assertEqual(self.window.result_table.rowCount(), 0)

    def test_incomplete_scan_shows_saved_rows_and_reports_failure(self):
        scan.save_database_atomic({"A": {"真实昵称": "已保存", "价格": 200}}, self.path)
        with patch.object(QMessageBox, "critical") as error:
            self.window.finish_crawl(scan.ScanResult(
                False, processed=1, updated=1, message="商品列表响应不完整"
            ))
        self.assertEqual(self.window.detail_panel.name_label.text(), "已保存")
        self.assertIn("商品列表响应不完整", error.call_args.args[2])
        self.assertIn("更新未完成", self.window.crawl_status.text())

    def test_incomplete_scan_removes_withdrawn_row_even_without_price_updates(self):
        self.records["1"]["在售状态"] = "已下架"
        scan.save_database_atomic(self.records, self.path)
        with patch.object(QMessageBox, "critical") as error:
            self.window.finish_crawl(scan.ScanResult(
                False, withdrawn=1, message="商品列表响应不完整"
            ))
        self.assertNotIn("1", self.window.filtered_data)
        self.assertEqual(self.window.result_table.rowCount(), len(self.records) - 1)
        self.assertIn("卖家取回 1", error.call_args.args[2])

    def test_retained_assets_are_reported_as_partial_refresh(self):
        with patch.object(QMessageBox, "warning") as warning:
            self.window.finish_crawl(scan.ScanResult(
                True, processed=1, updated=1, retained_assets=1
            ))
        self.assertIn("沿用上次资产", warning.call_args.args[2])

    def test_non_finite_price_filters_are_rejected(self):
        for value in ("NaN", "inf", "1e999"):
            self.window.price_input.setText(value)
            with self.assertRaises(ValueError):
                self.window.parse_numeric_filters()

    def test_close_waits_for_worker_without_blocking_the_window(self):
        running = threading.Event()
        saved = threading.Event()

        def run(worker):
            running.set()
            saved.wait(5)
            worker.result = scan.ScanResult(True, stopped=True)

        with (
            patch.object(gui_search.CrawlWorker, "run", run),
            patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes),
            patch.object(gui_search.QInputDialog, "getInt", return_value=(1, True)),
        ):
            self.window.start_crawl()
            worker = self.window.crawl_worker
            try:
                self.assertTrue(running.wait(2))
                self.assertFalse(self.window.close())
                self.assertTrue(worker.stop_event.is_set())
                self.assertTrue(self.window.isVisible())
            finally:
                saved.set()
                self.assertTrue(worker.wait(3000))
                self.app.processEvents()
        self.assertIsNone(self.window.crawl_worker)
        self.assertFalse(self.window.isVisible())


if __name__ == "__main__":
    unittest.main()
