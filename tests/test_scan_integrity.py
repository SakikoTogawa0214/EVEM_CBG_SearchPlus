import os
import tempfile
import unittest
from unittest.mock import MagicMock, Mock, patch

import scan
from tests.test_core_logic import FakeResponse


class ScanIntegrityTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = os.path.join(directory.name, "test.json")
        self.previous = {
            "A": {"价格": 150, "在售状态": "在售", "AUR": "20", "PLEX": "10",
                  "精简资产数据": {"资产": {"仓库": {"原有": 2}}}},
            "B": {"价格": 400, "在售状态": "在售"},
            "C": {"价格": 200, "在售状态": "已下架"},
        }
        scan.save_database_atomic(self.previous, self.path)

        session = MagicMock()
        context = MagicMock()
        session.__enter__.return_value.chromium.connect_over_cdp.return_value.contexts = [context]
        self.page = Mock(url="https://example.test/cgi/mweb/pl")
        context.pages = [self.page]
        self.listeners = {}
        self.page.on.side_effect = self.listeners.__setitem__
        self.page.reload.side_effect = lambda **_: self.send_list("A")
        self.detail = context.new_page.return_value.expect_response.return_value.__enter__.return_value.value
        self.detail.json.return_value = self.detail_payload("A")
        self.enterContext(patch("playwright.sync_api.sync_playwright", return_value=session))
        self.enterContext(patch.object(scan, "wait_for_list_events", return_value=False))
        self.enterContext(patch.object(scan.time, "sleep"))
        self.assets = self.enterContext(patch.object(scan.requests, "get", return_value=FakeResponse([
            {"tab_name": "货币", "contents": [
                {"type": "kv-list", "contents": [{"label": "保险点", "value": "100"}]}
            ]},
        ])))

    @staticmethod
    def detail_payload(sn):
        return {"status": 1, "equip": {"game_ordersn": sn, "equip_name": sn, "price": 30000}}

    def send_list(self, *sns):
        request = Mock(method="GET", url="https://example.test/search.py")
        self.listeners["request"](request)
        response = Mock(status=200, url=request.url, request=request)
        response.json.return_value = {"result": [{"game_ordersn": sn} for sn in sns]}
        self.listeners["response"](response)

    def scan(self, limit=0):
        result = scan.run_scan(limit, db_file=self.path, logger=Mock())
        return result, scan.load_database(self.path)

    def test_detail_with_wrong_order_is_retried_without_writing_crossed_data(self):
        self.detail.json.return_value = self.detail_payload("B")
        result, data = self.scan()
        self.assertFalse(result.success)
        self.assertEqual(self.detail.json.call_count, scan.DETAIL_PAGE_ATTEMPTS)
        self.assertEqual(data, self.previous)
        self.assets.assert_not_called()

    def test_empty_assets_retain_previous_inventory_and_report_it(self):
        self.assets.return_value = FakeResponse([])
        result, data = self.scan(limit=1)
        self.assertTrue(result.success)
        self.assertEqual(result.retained_assets, 1)
        self.assertEqual(data["A"]["价格"], 300)
        self.assertEqual((data["A"]["AUR"], data["A"]["PLEX"]), ("20", "10"))
        self.assertEqual(data["A"]["精简资产数据"], self.previous["A"]["精简资产数据"])

    def test_missing_price_cannot_overwrite_saved_price_with_zero(self):
        self.detail.json.return_value = {"status": 1, "equip": {"game_ordersn": "A"}}
        result, data = self.scan()
        self.assertFalse(result.success)
        self.assertEqual(data, self.previous)

    def test_limited_scan_with_idle_scrolls_never_delists_missing_orders(self):
        result, data = self.scan(limit=scan.MAX_IDLE_SCROLLS + 1)
        self.assertTrue(result.success)
        self.assertEqual(data["A"]["价格"], 300)
        self.assertEqual(data["B"], self.previous["B"])

    def test_withdrawal_and_failed_detail_are_reported_separately(self):
        self.page.reload.side_effect = lambda **_: self.send_list("A", "B")
        self.detail.json.side_effect = [
            {"status": 1, "equip": {"game_ordersn": "A", "status_desc": "卖家取回"}},
            {"status": 0},
        ]
        result, data = self.scan()
        self.assertEqual(data["A"]["在售状态"], "已下架")
        self.assertEqual(data["B"], self.previous["B"])
        self.assertNotIn("全部读取失败", result.message)
        self.assertEqual((result.withdrawn, result.failed, result.processed), (1, 1, 0))

    def test_failed_save_does_not_count_uncommitted_updates(self):
        with patch.object(scan, "save_database_atomic", side_effect=PermissionError()):
            result, data = self.scan()
        self.assertFalse(result.success)
        self.assertEqual((result.processed, result.updated), (0, 0))
        self.assertEqual(data, self.previous)

    def test_browser_exception_body_is_not_forwarded_to_logs_or_summary(self):
        self.page.evaluate.side_effect = RuntimeError("private request contents")
        messages = []
        result = scan.run_scan(1, db_file=self.path, logger=messages.append)
        self.assertFalse(result.success)
        self.assertIn("RuntimeError", result.message)
        self.assertNotIn("private request contents", "".join(messages) + result.message)

    def test_partial_detail_failure_neither_reactivates_nor_delists_other_orders(self):
        self.page.reload.side_effect = lambda **_: self.send_list("A", "C")
        self.detail.json.side_effect = [self.detail_payload("A"), {"status": 0}]
        result, data = self.scan()
        self.assertEqual((result.processed, result.failed), (1, 1))
        self.assertEqual(data["A"]["价格"], 300)
        self.assertEqual(data["B"], self.previous["B"])
        self.assertEqual(data["C"], self.previous["C"])

    def test_incomplete_list_never_triggers_bulk_delisting(self):
        def request_next_page(_script):
            request = Mock(method="GET", url="https://example.test/search.py?page=2")
            self.listeners["request"](request)
            if problem == "network":
                self.listeners["requestfailed"](request)
            elif problem == "http":
                self.listeners["response"](Mock(url=request.url, request=request, status=503))
            elif problem == "malformed":
                response = Mock(url=request.url, request=request, status=200)
                response.json.return_value = {"result": [{}]}
                self.listeners["response"](response)

        self.page.evaluate.side_effect = request_next_page
        for problem in ("network", "http", "malformed", "pending"):
            with self.subTest(problem=problem):
                result, data = self.scan()
                self.assertFalse(result.success)
                self.assertFalse(result.reached_end)
                self.assertEqual(data["A"]["价格"], 300)
                self.assertEqual(data["B"], self.previous["B"])

    def test_last_scroll_drains_items_received_while_reading_details(self):
        def read_detail():
            if self.detail.json.call_count == 1:
                self.send_list("D")
                return self.detail_payload("A")
            return self.detail_payload("D")

        self.detail.json.side_effect = read_detail
        result, data = self.scan(limit=1)
        self.assertEqual(result.processed, 2)
        self.assertEqual(data["D"]["价格"], 300)
        self.page.evaluate.assert_called_once()
