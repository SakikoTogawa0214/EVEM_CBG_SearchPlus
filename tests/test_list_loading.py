import unittest
from unittest.mock import Mock, patch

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


if __name__ == "__main__":
    unittest.main()
