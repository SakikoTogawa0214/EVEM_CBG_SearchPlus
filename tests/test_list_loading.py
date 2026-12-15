import unittest
from unittest.mock import MagicMock, Mock, patch

import scan


class ListLoadingTests(unittest.TestCase):
    def test_accepts_empty_and_nested_lists_but_rejects_errors(self):
        response = Mock(status=200, url="https://example.test/search.py")
        for payload in ({"result": []}, {"result": {"equip_list": []}}):
            response.json.return_value = payload
            self.assertEqual(scan.list_response_items(response), [])
        for payload in ({}, {"status": 0, "result": []}, {"result": {}}):
            response.json.return_value = payload
            self.assertIsNone(scan.list_response_items(response))
        response.json.side_effect = ValueError("not JSON")
        self.assertIsNone(scan.list_response_items(response))

    def test_navigation_timeout_can_continue_with_received_list(self):
        page = Mock()
        page.reload.side_effect = TimeoutError
        self.assertTrue(scan.reload_list_page(
            page, lambda: True, lambda: False, Mock(), TimeoutError
        ))
        page.reload.assert_called_once_with(wait_until="domcontentloaded", timeout=15000)

    def test_delayed_response_is_dispatched(self):
        page = Mock()
        ready = [False]
        page.wait_for_timeout.side_effect = lambda _: ready.__setitem__(0, True)
        self.assertTrue(scan.reload_list_page(
            page, lambda: ready[0], lambda: False, Mock(), TimeoutError
        ))
        page.wait_for_timeout.assert_called_once_with(100)

    def test_no_list_fails_after_three_attempts(self):
        page = Mock()
        with patch.object(scan.time, "monotonic", side_effect=[0, 16, 20, 36, 40, 56]):
            with self.assertRaisesRegex(RuntimeError, "商品列表加载失败"):
                scan.reload_list_page(page, lambda: False, lambda: False, Mock(), TimeoutError)
        self.assertEqual(page.reload.call_count, 3)

    def test_second_attempt_can_recover(self):
        page = Mock()
        page.reload.side_effect = [None, None]
        def has_list():
            return page.reload.call_count == 2
        with patch.object(scan.time, "monotonic", side_effect=[0, 16, 20]):
            self.assertTrue(scan.reload_list_page(page, has_list, lambda: False, Mock(), TimeoutError))
        self.assertEqual(page.reload.call_count, 2)

    def test_stop_during_wait(self):
        page = Mock()
        stopped = Mock(side_effect=[False, True])
        self.assertFalse(scan.reload_list_page(page, lambda: False, stopped, Mock(), TimeoutError))
        page.wait_for_timeout.assert_not_called()

    def test_scroll_response_processed_before_batch_and_cleanup_before_disconnect(self):
        calls = []
        session = MagicMock()
        browser = session.__enter__.return_value.chromium.connect_over_cdp.return_value
        context = MagicMock()
        browser.contexts = [context]
        listing = Mock(url="https://example.test/cgi/mweb/pl")
        context.pages = [listing]
        detail = context.new_page.return_value
        response = detail.expect_response.return_value.__enter__.return_value.value
        response.json.return_value = {"status": 1, "equip": {"equip_name": "测试", "price": 10000}}
        detail.close.side_effect = lambda: calls.append("close")
        listing.remove_listener.side_effect = lambda *_: calls.append("remove")
        session.__exit__.side_effect = lambda *_: calls.append("disconnect")

        def dispatch(sn):
            reply = Mock(status=200, url="https://example.test/search.py")
            reply.json.return_value = {"result": [{"game_ordersn": sn}]}
            listing.on.call_args.args[1](reply)

        clock = [0]
        listing.reload.side_effect = lambda **_: dispatch("initial")

        def process_events(_ms):
            clock[0] += 0.1
            if listing.evaluate.called:
                dispatch("after-scroll")

        listing.wait_for_timeout.side_effect = process_events
        with (
            patch("playwright.sync_api.sync_playwright", return_value=session),
            patch.object(scan.time, "monotonic", side_effect=lambda: clock[0]),
            patch.object(scan.time, "sleep"),
            patch.object(scan, "load_database", return_value={}),
            patch.object(scan, "save_database_atomic") as save,
            patch.object(scan, "fetch_static_assets", return_value={"精简资产数据": {}}),
        ):
            result = scan.run_scan(1, logger=Mock())

        self.assertTrue(result.success, result.message)
        self.assertEqual(result.processed, 2)
        self.assertEqual(set(save.call_args.args[0]), {"initial", "after-scroll"})
        self.assertEqual(calls, ["remove", "remove", "remove", "close", "disconnect"])
        self.assertCountEqual(listing.on.call_args_list, listing.remove_listener.call_args_list)
        listing.close.assert_not_called()
        browser.close.assert_not_called()


if __name__ == "__main__":
    unittest.main()
