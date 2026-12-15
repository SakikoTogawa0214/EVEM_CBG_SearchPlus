import copy
import threading
import unittest
from unittest.mock import MagicMock, Mock, patch

import scan
from search_logic import NumericFilters, filter_records


def listing(day, price):
    return {
        "服务器": "征程",
        "真实昵称": "先锋号",
        "在售状态": "在售",
        "抓取时间": f"2026-12-{day:02d} 12:00:00",
        "价格": price,
    }


class RelistingTests(unittest.TestCase):
    def test_legacy_duplicates_are_resolved_before_filters_without_mutating_data(self):
        records = {"new": listing(15, 500), "old": listing(12, 100)}
        records["old"]["精简资产数据"] = {"资产": {"仓库": {"纳米核心": {"旭日级红色力量核心": 1}}}}
        results, stats = filter_records(records, NumericFilters(), {})
        self.assertEqual(list(results), ["new"])
        self.assertEqual((stats.total, stats.active, stats.matched), (2, 1, 1))
        self.assertFalse(filter_records(records, NumericFilters(max_price=200), {})[0])
        self.assertFalse(filter_records(records, NumericFilters(), {"nanocore": ["旭日级*"]})[0])
        self.assertEqual(records["old"]["在售状态"], "在售")

    def test_different_servers_and_incomplete_identities_remain_separate(self):
        records = {
            "first": listing(14, 100),
            "other": dict(listing(15, 200), 服务器="另一服"),
            "unknown1": dict(listing(14, 300), 真实昵称=""),
            "unknown2": dict(listing(15, 400), 真实昵称=None),
            "off": dict(listing(16, 200), 在售状态="已下架"),
        }
        results, _ = filter_records(records, NumericFilters(), {})
        self.assertEqual(set(results), {"first", "other", "unknown1", "unknown2"})

    def test_late_response_for_an_older_listing_cannot_win_in_a_mixed_database(self):
        records = {
            "legacy": listing(10, 100),
            "latest": dict(listing(14, 500), 上架时间="2026-12-14 10:00:00"),
            "late": dict(listing(15, 200), 上架时间="2026-12-12 10:00:00"),
        }
        results, _ = filter_records(records, NumericFilters(), {})
        self.assertEqual(list(results), ["latest"])

    def simulate_scan(self, listings, *, limit=1, assets=None, stop_event=None, expected_success=True):
        records = {"old": listing(10, 100), "other": dict(listing(11, 200), 真实昵称="其他角色")}
        saves = []
        session = MagicMock()
        context = MagicMock()
        session.__enter__.return_value.chromium.connect_over_cdp.return_value.contexts = [context]
        page = Mock(url="https://example.test/cgi/mweb/pl")
        context.pages = [page]
        reply = Mock(status=200, url="https://example.test/search.py")
        reply.json.return_value = {"result": [{"game_ordersn": sn} for sn in listings]}
        page.reload.side_effect = lambda **_: page.on.call_args.args[1](reply)
        detail = context.new_page.return_value
        response = detail.expect_response.return_value.__enter__.return_value.value
        response.json.side_effect = [
            {"status": 1, "equip": {
                "server_name": "征程", "equip_name": "先锋号", "price": 50000,
                "selling_time": time, "status_desc": status,
            }}
            for time, status in listings.values()
        ]
        with (
            patch("playwright.sync_api.sync_playwright", return_value=session),
            patch.object(scan, "wait_for_list_events", return_value=False),
            patch.object(scan.time, "sleep"),
            patch.object(scan, "load_database", return_value=records),
            patch.object(scan, "save_database_atomic", side_effect=lambda db, _: saves.append(copy.deepcopy(db))),
            patch.object(scan, "fetch_static_assets", return_value=assets),
        ):
            result = scan.run_scan(limit, logger=Mock(), stop_event=stop_event)
        self.assertEqual(result.success, expected_success, result.message)
        return result, saves, records

    def test_partial_scan_retires_old_listing_in_the_same_save(self):
        result, saves, _ = self.simulate_scan(
            {"new": ("2026-12-15 10:00:00", "上架中")}, assets={"精简资产数据": {}}
        )
        self.assertFalse(result.reached_end)
        self.assertEqual(len(saves), 1)
        self.assertEqual(saves[0]["new"]["在售状态"], "在售")
        self.assertEqual(saves[0]["old"]["在售状态"], "已下架")
        self.assertEqual(saves[0]["old"]["价格"], 100)
        self.assertEqual(saves[0]["other"]["在售状态"], "在售")

    def test_failed_new_listing_does_not_hide_previous_snapshot(self):
        result, saves, records = self.simulate_scan(
            {"new": ("2026-12-15 10:00:00", "上架中")}, expected_success=False
        )
        self.assertEqual(result.failed, 1)
        self.assertFalse(saves)
        self.assertEqual(records["old"]["在售状态"], "在售")

    def test_full_scan_with_all_details_failed_does_not_delist_anything(self):
        result, saves, records = self.simulate_scan(
            {"new": ("2026-12-15 10:00:00", "上架中")}, limit=0, expected_success=False
        )
        self.assertIn("全部读取失败", result.message)
        self.assertFalse(saves)
        self.assertTrue(all(row["在售状态"] == "在售" for row in records.values()))

    def test_stop_during_batch_preserves_unrelated_listings(self):
        stop = threading.Event()
        with patch.object(stop, "wait", side_effect=lambda _: stop.set() or True):
            result, saves, _ = self.simulate_scan({
                "new": ("2026-12-15 10:00:00", "上架中"),
                "pending": ("2026-12-16 10:00:00", "上架中"),
            }, limit=0, assets={"精简资产数据": {}}, stop_event=stop)
        self.assertTrue(result.stopped)
        self.assertNotIn("pending", saves[0])
        self.assertEqual(saves[0]["old"]["在售状态"], "已下架")
        self.assertEqual(saves[0]["new"]["在售状态"], "在售")
        self.assertEqual(saves[0]["other"]["在售状态"], "在售")

    def test_withdrawn_only_response_does_not_delist_other_characters(self):
        _, saves, _ = self.simulate_scan({"old": ("2026-12-10 10:00:00", "卖家取回")}, limit=0)
        self.assertEqual(saves[-1]["old"]["在售状态"], "已下架")
        self.assertEqual(saves[-1]["other"]["在售状态"], "在售")

    def test_full_scan_does_not_reactivate_an_older_or_withdrawn_listing(self):
        for status in ("上架中", "卖家取回"):
            with self.subTest(status=status):
                result, saves, _ = self.simulate_scan({
                    "new": ("2026-12-15 10:00:00", "上架中"),
                    "old": ("2026-12-10 10:00:00", status),
                }, limit=0, assets={"精简资产数据": {}})
                self.assertTrue(result.reached_end)
                self.assertTrue(saves)
                for saved in saves:
                    self.assertEqual(saved["old"]["在售状态"], "已下架")
                    self.assertEqual(saved["new"]["在售状态"], "在售")
                self.assertEqual(saves[-1]["other"]["在售状态"], "已下架")
