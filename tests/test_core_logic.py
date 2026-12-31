import copy
import json
import os
import tempfile
import unittest
from unittest.mock import patch

import gui_search
import scan
from PySide6.QtWidgets import QApplication
from search_logic import NumericFilters, filter_records


class FakeResponse:
    status_code = 200

    def __init__(self, tabs):
        self.tabs = tabs

    def json(self):
        return {
            "equip_desc": json.dumps(
                {"display_content": self.tabs}, ensure_ascii=False
            )
        }


class BrowserResponse:
    request = object()

    def __init__(self, payload=None, error=None):
        self.payload = payload
        self.error = error

    def json(self):
        if self.error:
            raise self.error
        return self.payload


class ApiResponse:
    def __init__(self, payload, status=200):
        self.payload = payload
        self.status = status
        self.ok = 200 <= status < 300
        self.disposed = False

    def json(self):
        return self.payload

    def dispose(self):
        self.disposed = True


class RequestContext:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = 0

    def fetch(self, request, timeout):
        self.calls += 1
        self.last_request = request
        self.last_timeout = timeout
        return self.responses.pop(0)


class FilterLogicTests(unittest.TestCase):
    def test_filter_records_requires_every_configured_condition(self):
        matching = {
            "在售状态": "在售",
            "价格": 999,
            "真实昵称": "先锋号",
            "服务器": "征程",
            "精简资产数据": {
                "人物": {
                    "基础信息": {
                        "技能点": 200000,
                        "洗点点数": 300000,
                        "自由技能点": 400000,
                    },
                    "植入体": [
                        {"名称": "聚焦晶体 标准型", "等级": 20},
                        {"名称": "热能循环 进阶型", "等级": 15},
                    ],
                },
                "技能": {
                    "巡洋舰": ["LV5 先进巡洋舰操作", "LV5 激光炮操作"]
                },
                "货币": {"保险点": 5000},
                "资产": {
                    "纳米核心": {
                        "当前装配": "元帅级碎星核心",
                        "库存": {"渡鸦级热磁核心": 1},
                    }
                },
            },
        }
        records = {"MATCH": matching}

        def add_decoy(sn, update):
            record = copy.deepcopy(matching)
            update(record)
            records[sn] = record

        add_decoy("PRICE", lambda item: item.update({"价格": 1001}))
        add_decoy(
            "SKILL_POINTS",
            lambda item: item["精简资产数据"]["人物"]["基础信息"].update(
                {"技能点": 189999}
            ),
        )
        add_decoy(
            "RESET_POINTS",
            lambda item: item["精简资产数据"]["人物"]["基础信息"].update(
                {"洗点点数": 249999}
            ),
        )
        add_decoy(
            "FREE_POINTS",
            lambda item: item["精简资产数据"]["人物"]["基础信息"].update(
                {"自由技能点": 349999}
            ),
        )
        add_decoy(
            "INSURANCE",
            lambda item: item["精简资产数据"]["货币"].update({"保险点": 3999}),
        )
        add_decoy(
            "SKILL_KEYWORD",
            lambda item: item["精简资产数据"].update(
                {"技能": {"巡洋舰": ["LV5 先进巡洋舰操作"]}}
            ),
        )
        add_decoy("GLOBAL_KEYWORD", lambda item: item.update({"真实昵称": "后备号"}))
        add_decoy(
            "NANOCORE",
            lambda item: item["精简资产数据"]["资产"]["纳米核心"].update(
                {"库存": {}}
            ),
        )
        add_decoy(
            "IMPLANT",
            lambda item: item["精简资产数据"]["人物"].update(
                {"植入体": [{"名称": "聚焦晶体 标准型", "等级": 20}]}
            ),
        )
        add_decoy("OFF_MARKET", lambda item: item.update({"在售状态": "已下架"}))

        numeric = NumericFilters(
            max_price=1000,
            min_skill_points=190000,
            min_insurance=4000,
            min_reset_points=250000,
            min_free_points=350000,
        )
        rules = {
            "skill": ["先进巡洋舰", "激光炮"],
            "global": ["先锋", "征程"],
            "nanocore": ["元帅级*", "*热磁核心"],
            "imp": [
                {"name": "聚焦晶体", "model": "标准型", "lv": 20},
                {"name": "热能循环", "model": "进阶型", "lv": 15},
            ],
        }

        results, stats = filter_records(records, numeric, rules)

        self.assertEqual(list(results), ["MATCH"])
        self.assertEqual(stats.total, 11)
        self.assertEqual(stats.active, 10)
        self.assertEqual(stats.matched, 1)

    def test_nanocore_candidates_exclude_unrelated_assets(self):
        assets = {
            "资产": {
                "仓库": {
                    "舰船": {"弦月级原型": 1},
                    "材料": {"数据核心 - 艾玛星舰工程": 5},
                    "物资补给箱": {"纳米核心自选补给": 2},
                    "装备": {"乌鸦级热磁风暴核心": 1, "跃迁核心稳定器": 1},
                }
            }
        }
        self.assertEqual(
            gui_search.EveSearchApp._nanocore_candidates(assets),
            ["乌鸦级热磁风暴核心"],
        )

    def test_warehouse_and_ship_cores_are_searchable_together(self):
        assets = {
            "资产": {
                "仓库": {
                    "纳米核心": {"旭日级红色力量核心": 2, "渡鸦级热磁核心": 1},
                    "数据库核心": {"涅斯托级先锋核心": 1},
                    "物资补给箱": {"护卫舰纳米核心自选箱": 2},
                },
                "装配": {
                    "默认分类": {
                        "辉月级终焉回响智能核心 III型": 1,
                        "跃迁核心优化系统 三型": 1,
                        "狙击技术核心": 1,
                        "纳福超级航母数据核心": 1,
                    },
                },
            },
        }
        self.assertCountEqual(gui_search.nanocore_candidates(assets), [
            "旭日级红色力量核心", "渡鸦级热磁核心", "涅斯托级先锋核心",
            "辉月级终焉回响智能核心 III型",
        ])
        rules = {"nanocore": ["旭日级*", "*先锋核心", "辉月级*III型"]}
        results, _ = filter_records(
            {"A": {"精简资产数据": assets}}, NumericFilters(), rules
        )
        self.assertIn("A", results)
        self.assertEqual(
            gui_search.matching_nanocores(assets, ["旭日级*核心"]),
            ["旭日级红色力量核心"],
        )
        self.assertFalse(gui_search.matching_nanocores(assets, ["仓库"]))

    def test_wildcard_is_bounded_to_one_name(self):
        match = gui_search.EveSearchApp._match_wildcard
        self.assertTrue(match("*级*核心", "乌鸦级热磁风暴核心"))
        self.assertFalse(match("元帅级*", "前缀元帅级碎星核心"))
        self.assertTrue(match("*碎星*", "元帅级碎星智能核心"))
        self.assertTrue(match("巴戈龙级***[KOFR]*", "巴戈龙级征服核心-[KOFR]示例"))
        self.assertFalse(match("*[KOFR]*", "FOO"))
        self.assertFalse(match("元帅级?核心*", "元帅级星核心"))

    def test_unused_text_filters_do_not_serialize_entire_accounts(self):
        with patch("search_logic.json.dumps") as dumps:
            results, _ = filter_records({"A": {"价格": 1}}, NumericFilters(), {})
        self.assertIn("A", results)
        dumps.assert_not_called()

    def test_malformed_records_do_not_break_the_rest_of_the_search(self):
        records = {
            "good": {"价格": 100},
            "bad_price": {"价格": "NaN"},
            "bad_data": {"精简资产数据": None},
            "bad_person": {"精简资产数据": {"人物": None}},
            "bad_skills": {"精简资产数据": {"技能": {"技能组": None}}},
            "bad_implants": {"精简资产数据": {"人物": {"植入体": [None]}}},
            "bad_assets": {"精简资产数据": {"资产": None}},
        }
        results, stats = filter_records(records, NumericFilters(), {})
        self.assertEqual(list(results), ["good"])
        self.assertEqual(stats.invalid, 6)

    def test_implant_rules_require_distinct_entries(self):
        implants = [{"名称": "聚焦晶体 标准型", "等级": 20}]
        rules = [
            {"name": "聚焦", "model": "全部", "lv": 10},
            {"name": "晶体", "model": "标准型", "lv": 10},
        ]
        self.assertFalse(gui_search.EveSearchApp._implants_match_rules(implants, rules))
        implants.append({"名称": "聚焦晶体 标准型", "等级": 18})
        self.assertTrue(gui_search.EveSearchApp._implants_match_rules(implants, rules))

    def test_overlapping_implant_rules_can_reassign_a_previous_match(self):
        implants = [{"名称": name} for name in ("甲乙", "甲", "乙")]
        rules = [{"name": name} for name in ("甲", "乙", "乙")]
        self.assertTrue(gui_search.implants_match_rules(implants, rules))
        self.assertFalse(gui_search.implants_match_rules(implants, [{"name": "甲"}] * 3))

    def test_version_parser_rejects_non_version_tags(self):
        parse = gui_search.EveSearchApp._parse_version
        self.assertEqual(parse("v2.2.1"), (2, 2, 1, 1))
        self.assertEqual(parse("v2.2.1-rc2"), (2, 2, 1, 0))
        self.assertIsNone(parse("release-2026.05"))
        self.assertIsNone(parse("foo2"))


class ResponseRecoveryTests(unittest.TestCase):
    def test_stop_during_replay_delay_prevents_another_request(self):
        first = ApiResponse({}, status=503)
        context = RequestContext([first])
        with self.assertRaises(InterruptedError):
            scan.read_response_json(
                BrowserResponse(error=RuntimeError("missing body")),
                context, wait=lambda _: True,
            )
        self.assertEqual(context.calls, 1)
        self.assertTrue(first.disposed)

    def test_browser_response_is_used_when_body_is_available(self):
        expected = {"status": 1}
        context = RequestContext([])

        payload, recovered = scan.read_response_json(
            BrowserResponse(payload=expected), context
        )

        self.assertEqual(payload, expected)
        self.assertFalse(recovered)
        self.assertEqual(context.calls, 0)

    def test_missing_cdp_body_is_replayed_with_browser_session(self):
        expected = {"status": 1, "equip": {}}
        replay = ApiResponse(expected)
        context = RequestContext([replay])
        response = BrowserResponse(
            error=RuntimeError(
                "Protocol error (Network.getResponseBody): "
                "No resource with given identifier found"
            )
        )

        payload, recovered = scan.read_response_json(
            response, context, wait=lambda _seconds: None
        )

        self.assertEqual(payload, expected)
        self.assertTrue(recovered)
        self.assertEqual(context.calls, 1)
        self.assertIs(context.last_request, response.request)
        self.assertTrue(replay.disposed)

    def test_replay_retries_non_success_status(self):
        first = ApiResponse({}, status=503)
        second = ApiResponse({"status": 1})
        context = RequestContext([first, second])
        waits = []

        payload, recovered = scan.read_response_json(
            BrowserResponse(error=RuntimeError("body unavailable")),
            context,
            retries=2,
            wait=waits.append,
        )

        self.assertEqual(payload, {"status": 1})
        self.assertTrue(recovered)
        self.assertEqual(context.calls, 2)
        self.assertEqual(waits, [0.4])
        self.assertTrue(first.disposed)
        self.assertTrue(second.disposed)


class GuiSelectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt_app = QApplication.instance() or QApplication([])

    @staticmethod
    def account(name):
        return {
            "真实昵称": name,
            "价格": 100,
            "服务器": "征程",
            "在售状态": "在售",
            "精简资产数据": {
                "人物": {"基础信息": {}, "植入体": []},
                "技能": {},
                "货币": {},
                "资产": {},
            },
        }

    def test_nanocore_list_merges_sources_and_highlights_by_name(self):
        panel = gui_search.CharacterDetailWidget()
        self.addCleanup(panel.close)
        account = self.account("测试角色")
        account["精简资产数据"]["资产"] = {
            "纳米核心": {"当前装配": "元帅级碎星核心"},
            "装配": {"默认分类": {"元帅级碎星核心": 1}},
            "仓库": {
                "纳米核心": {"旭日级红色力量核心": 1},
                "数据库核心": {"涅斯托级先锋核心": 1, "元帅级碎星核心": 1},
            },
        }
        panel.set_account("A", account, {"nanocore": ["旭日级*核心"]})
        self.assertEqual(panel.core_list.count(), 3)
        self.assertIn("3 种", panel.core_title.text())
        self.assertIn("数据库 2", " ".join(panel.core_summary.text().split()))
        items = [panel.core_list.item(i) for i in range(3)]
        self.assertIn("元帅级碎星核心", items[0].text())
        self.assertIn("当前装配", items[0].text())
        self.assertIn("数据库", items[0].text())
        highlighted = [i for i in items if i.background().color().name() == "#cfe8e3"]
        self.assertEqual(len(highlighted), 1)
        self.assertIn("旭日级红色力量核心", highlighted[0].text())
        self.assertIn("仓库", highlighted[0].text())
        panel.set_account("B", self.account("空角色"), {})
        self.assertEqual(panel.core_summary.text(), "")
        self.assertEqual(panel.core_list.item(0).text(), "未发现可识别的纳米核心")

    def test_single_new_result_replaces_previous_row_zero_detail(self):
        def load_empty(window, show_error=True):
            window.all_data = {}
            return True

        with (
            patch.object(gui_search.EveSearchApp, "load_data", load_empty),
            patch.object(gui_search.EveSearchApp, "check_for_updates", lambda _window: None),
        ):
            window = gui_search.EveSearchApp()

        try:
            old_account = self.account("旧账号")
            new_account = self.account("新账号")

            window.filtered_data = {"OLD": old_account}
            window.populate_results()
            self.assertIs(window.detail_panel.account, old_account)

            window.filtered_data = {"NEW": new_account}
            window.populate_results()

            self.assertIs(window.detail_panel.account, new_account)
            self.assertEqual(window.detail_panel.name_label.text(), "新账号")
            self.assertEqual(window.result_table.currentRow(), 0)

            window.filtered_data = {}
            window.populate_results()
            self.assertIsNone(window.detail_panel.account)
        finally:
            window.close()


class ParserTests(unittest.TestCase):
    def test_standalone_asset_errors_expose_only_exception_class(self):
        for error in (scan.requests.exceptions.SSLError, scan.requests.exceptions.ProxyError,
                      scan.requests.ConnectionError, scan.requests.Timeout):
            with self.subTest(error=error), patch.object(
                scan.requests, "get", side_effect=error("private URL and headers")
            ):
                with self.assertRaisesRegex(scan.ScanError, error.__name__) as raised:
                    scan.fetch_static_assets("fixture")
                self.assertNotIn("private", str(raised.exception))

    def test_invalid_asset_description_reports_only_the_failing_field(self):
        for body in ({}, {"equip_desc": "private data"}, {"equip_desc": '{"display_content": null}'}):
            with self.subTest(body=body), patch.object(scan.requests, "get") as get:
                get.return_value.status_code = 200
                get.return_value.json.return_value = body
                with self.assertRaisesRegex(scan.ScanError, "equip_desc|display_content") as raised:
                    scan.fetch_static_assets("fixture")
                self.assertNotIn("private", str(raised.exception))

    def parse_tabs(self, tabs):
        with patch.object(scan.requests, "get", return_value=FakeResponse(tabs)):
            return scan.fetch_static_assets("fixture")["精简资产数据"]

    def test_empty_or_unrecognized_asset_page_is_unavailable(self):
        for tabs in ([], [{"tab_name": "未知页面"}], [{"tab_name": "资产", "contents": []}]):
            with self.subTest(tabs=tabs), patch.object(
                scan.requests, "get", return_value=FakeResponse(tabs)
            ):
                self.assertIsNone(scan.fetch_static_assets("fixture"))

    def test_asset_tab_is_parsed_regardless_of_currency_order(self):
        asset_tab = {
            "tab_name": "资产",
            "contents": [
                {
                    "type": "tabs",
                    "contents": [
                        {
                            "tab_name": "涂装",
                            "contents": [
                                {
                                    "type": "icon-list",
                                    "contents": [{"label": "Skin A"}],
                                }
                            ],
                        }
                    ],
                }
            ],
        }
        money_tab = {
            "tab_name": "货币",
            "contents": [
                {"type": "kv-list", "contents": [{"label": "ISK", "value": "100"}]}
            ],
        }
        for tabs in ([asset_tab], [asset_tab, money_tab], [money_tab, asset_tab]):
            with self.subTest(order=[tab["tab_name"] for tab in tabs]):
                parsed = self.parse_tabs(tabs)
                self.assertEqual(parsed["资产"]["涂装"], ["Skin A"])

    def test_comma_separated_skill_points_are_not_truncated(self):
        skill_tab = {
            "tab_name": "技能",
            "contents": [
                {
                    "type": "tag-list",
                    "contents": [{"content": "技能总数 123,456,789"}],
                }
            ],
        }
        parsed = self.parse_tabs([skill_tab])
        self.assertEqual(parsed["人物"]["基础信息"]["技能点"], "123456789")

    def test_nested_nanocore_inventory_is_initialized(self):
        asset_tab = {
            "tab_name": "资产",
            "contents": [
                {
                    "type": "tabs",
                    "contents": [
                        {
                            "tab_name": "纳米核心",
                            "contents": [
                                {
                                    "type": "icon-list",
                                    "contents": [{"label": "元帅级碎星核心"}],
                                }
                            ],
                        }
                    ],
                }
            ],
        }
        parsed = self.parse_tabs([asset_tab])
        self.assertEqual(parsed["资产"]["纳米核心"]["库存"]["元帅级碎星核心"], 1)

    def test_equipped_core_and_mode_array_are_both_retained(self):
        core_tab = {
            "tab_name": "纳米核心",
            "contents": [
                {"type": "title", "content": "当前装配纳米核心：元帅级落雪碎冰智能核心"},
                {"type": "title", "content": "[模式阵列]元帅级星辰之音智能核心"},
                {"type": "kv-list", "contents": [{"label": "生效属性", "value": "属性值"}]},
            ],
        }
        parsed = self.parse_tabs([{
            "tab_name": "资产",
            "contents": [{"type": "tabs", "contents": [core_tab]}],
        }])
        self.assertEqual(gui_search.nanocore_candidates(parsed), [
            "元帅级落雪碎冰智能核心", "元帅级星辰之音智能核心",
        ])

    def test_warehouse_cores_without_a_separate_nanocore_tab(self):
        warehouse = {
            "tab_name": "仓库",
            "contents": [
                {"type": "text", "content": "纳米核心"},
                {"type": "icon-list", "contents": [
                    {"label": "旭日级红色力量核心"}, {"label": "冲锋者级森林核心"},
                ]},
                {"type": "text", "content": "数据库核心"},
                {"type": "icon-list", "contents": [{"label": "涅斯托级先锋核心"}]},
            ],
        }
        parsed = self.parse_tabs([{
            "tab_name": "资产",
            "contents": [{"type": "tabs", "contents": [warehouse]}],
        }])
        self.assertEqual(gui_search.nanocore_sources(parsed), {
            "旭日级红色力量核心": ["仓库"],
            "冲锋者级森林核心": ["仓库"],
            "涅斯托级先锋核心": ["数据库"],
        })


class StorageTests(unittest.TestCase):
    def test_gui_and_scanner_use_the_same_database_path(self):
        self.assertEqual(os.path.abspath(gui_search.DB_FILE), os.path.abspath(scan.DB_FILE))

    def test_atomic_database_round_trip(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "database.json")
            expected = {"SN-1": {"价格": 100}}
            scan.save_database_atomic(expected, path)
            self.assertEqual(scan.load_database(path), expected)
            self.assertFalse(any(name.endswith(".tmp") for name in os.listdir(directory)))

    def test_zero_byte_database_is_not_a_missing_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "database.json")
            self.assertEqual(scan.load_database(path), {})
            with open(path, "wb"):
                pass
            with self.assertRaises(ValueError):
                scan.load_database(path)
            self.assertFalse(scan.run_scan(1, db_file=path, logger=lambda _: None).success)
            self.assertEqual(os.path.getsize(path), 0)

    def test_short_windows_read_lock_retries_only_the_replace(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "database.json")
            scan.save_database_atomic({"old": {}}, path)
            replace = os.replace
            busy = PermissionError()
            busy.winerror = 5

            def replace_after_read(source, target):
                self.assertEqual(scan.load_database(target), {"old": {}})
                if replace_mock.call_count == 1:
                    raise busy
                replace(source, target)

            with patch.object(os, "replace", side_effect=replace_after_read) as replace_mock:
                scan.save_database_atomic({"new": {}}, path)
            self.assertEqual(replace_mock.call_count, 2)
            self.assertEqual(scan.load_database(path), {"new": {}})

    def test_invalid_scroll_count_is_reported(self):
        result = scan.run_scan(-1, logger=lambda _message: None)
        self.assertFalse(result.success)
        self.assertIn("大于或等于 0", result.message)


if __name__ == "__main__":
    unittest.main()
