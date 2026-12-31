import time
import json
import os
import sys
import tempfile
import requests
import re
import math
from contextlib import ExitStack, suppress
from dataclasses import dataclass
from urllib.parse import urlsplit

# --- 配置区 ---
if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

DB_FILE = os.path.join(BASE_DIR, "eve_full_data.json")
DETAIL_API_PATH = "get_equip_detail"
MAX_IDLE_SCROLLS = 3  # 连续几次没有扫到新号就判定为到底并停止
DETAIL_PAGE_ATTEMPTS = 3
DETAIL_BODY_RETRIES = 2
LIST_PAGE_ATTEMPTS = 3


class ScanError(RuntimeError):
    """由程序生成、可直接写入日志的抓取错误。"""


def error_summary(exc):
    # 浏览器和网络库的异常正文可能带有请求头或完整查询参数。
    if isinstance(exc, ScanError):
        return str(exc)
    if isinstance(exc, PermissionError):
        return "文件被占用或访问权限不足"
    if isinstance(exc, OSError) and exc.errno is not None:
        return f"系统错误（{exc.errno}）"
    return type(exc).__name__


def is_list_url(url):
    return urlsplit(url).path.endswith(("/recommend.py", "/search.py"))


def list_response_items(response):
    """只接受商品列表响应，空列表也是有效结果。"""
    if response.status != 200 or not is_list_url(response.url):
        return None
    try:
        payload = response.json()
        if payload.get("status", 1) != 1:
            return None
        items = payload.get("result")
        if isinstance(items, dict):
            items = next((items[k] for k in ("equip_list", "items", "list")
                          if isinstance(items.get(k), list)), None)
        return items if isinstance(items, list) else None
    except Exception:
        # 登录页、无效 JSON 或 CDP 正文暂不可读都不能视为列表就绪。
        return None


def reload_list_page(page, ready, stopped, emit, timeout_error):
    """等待实际列表数据，不依赖页面所有后台请求结束。"""
    for attempt in range(1, LIST_PAGE_ATTEMPTS + 1):
        if stopped():
            return False
        try:
            page.reload(wait_until="domcontentloaded", timeout=15000)
        except timeout_error:
            # DOM 等待超时后，列表接口仍可能已经返回或稍后返回。
            emit("页面刷新等待超时，正在检查商品列表响应")
        deadline = time.monotonic() + 15
        while not ready() and time.monotonic() < deadline:
            if stopped():
                return False
            # 必须让 Playwright 分发 response 事件，不能用 time.sleep。
            page.wait_for_timeout(100)
        if stopped():
            return False
        if ready():
            return True
        if attempt < LIST_PAGE_ATTEMPTS:
            emit(f"尚未收到有效商品列表，正在重试 {attempt + 1}/{LIST_PAGE_ATTEMPTS}")
    raise ScanError(f"商品列表加载失败：已尝试 {LIST_PAGE_ATTEMPTS} 次，仍未收到有效列表响应，请检查浏览器登录状态、验证码及网络")


def wait_for_list_events(page, milliseconds, stopped):
    """等待列表响应时让 Playwright 分发事件，同时响应停止请求。"""
    deadline = time.monotonic() + milliseconds / 1000
    while not stopped():
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return False
        page.wait_for_timeout(min(100, remaining * 1000))
    return True


@dataclass
class ScanResult:
    success: bool
    stopped: bool = False
    discovered: int = 0
    processed: int = 0
    added: int = 0
    updated: int = 0
    failed: int = 0
    reached_end: bool = False
    message: str = ""
    retained_assets: int = 0
    withdrawn: int = 0


def read_response_json(response, request_context, retries=DETAIL_BODY_RETRIES, wait=time.sleep,
                       stopped=None):
    """读取浏览器响应；CDP 正文已释放时，用同一登录会话重放原请求。"""
    try:
        return response.json(), False
    except Exception as exc:
        original_error = exc
        last_error = exc

    for attempt in range(1, retries + 1):
        if stopped and stopped():
            raise InterruptedError("任务已停止")
        api_response = None
        try:
            api_response = request_context.fetch(response.request, timeout=10000)
            if not api_response.ok:
                raise ScanError(f"HTTP {api_response.status}")
            return api_response.json(), True
        except Exception as exc:
            last_error = exc
        finally:
            if api_response is not None:
                try:
                    api_response.dispose()
                except Exception:
                    pass

        if attempt < retries and wait(0.4 * attempt):
            raise InterruptedError("任务已停止")

    raise ScanError(
        f"详情响应正文不可用，会话重试 {retries} 次仍失败（{error_summary(last_error)}）"
    ) from original_error


def load_database(db_file=DB_FILE):
    """读取数据库；损坏时明确抛错，避免把坏文件误当成空库。"""
    try:
        with open(db_file, "r", encoding="utf-8") as f:
            contents = f.read()
    except FileNotFoundError:
        return {}
    # Windows 下读句柄会阻止原子替换，耗时的解析放在关闭文件之后。
    data = json.loads(contents)
    if not isinstance(data, dict):
        raise ValueError("数据库根节点必须是对象")
    return data


def superseded_listing_ids(records):
    """同服同名角色重新上架会更换商品编号。只比较仍标为在售的记录。"""
    groups = {}
    for sn, record in records.items():
        if not isinstance(record, dict) or record.get("在售状态") == "已下架":
            continue
        server = str(record.get("服务器") or "").strip()
        name = str(record.get("真实昵称") or "").strip()
        if server and name:
            groups.setdefault((server, name), []).append(sn)

    superseded = set()
    for sns in groups.values():
        if len(sns) < 2:
            continue
        # 排除已知更早上架的商品，避免旧单的详情晚返回反而覆盖新单。
        listed = {sn: str(records[sn].get("上架时间") or "") for sn in sns}
        newest = max(listed.values())
        # 旧库没有上架时间，按抓取时间与最新商品比较。同秒时后追加的优先。
        candidates = [sn for sn in sns if not listed[sn] or listed[sn] == newest]
        latest = max(reversed(candidates), key=lambda sn: str(records[sn].get("抓取时间") or listed[sn]))
        if not newest and not records[latest].get("抓取时间"):
            continue
        superseded.update(sn for sn in sns if sn != latest)
    return superseded


def save_database_atomic(data, db_file=DB_FILE):
    """先写临时文件再原子替换，避免中断时留下半份 JSON。"""
    target = os.path.abspath(db_file)
    directory = os.path.dirname(target)
    os.makedirs(directory, exist_ok=True)
    fd, temp_path = tempfile.mkstemp(prefix=".eve_full_data_", suffix=".tmp", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=4)
            f.flush()
            os.fsync(f.fileno())
        # 检索可能正在读取同一文件，短暂等待读句柄释放，只重试替换操作。
        for attempt in range(5):
            try:
                os.replace(temp_path, target)
                break
            except PermissionError as exc:
                if getattr(exc, "winerror", None) not in (5, 32) or attempt == 4:
                    raise
                time.sleep(0.05 * 2 ** attempt)
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)


def clean_html(html_str):

    if not html_str: return ""
    tmp = re.sub(r'<br\s*/?>', '\n', html_str)
    clean_text = re.sub(r'<[^>]+>', '', tmp)
    return clean_text.replace('&nbsp;', ' ').strip()


def extract_count(item):

    if "sub_icons" in item and item["sub_icons"]:
        html = item["sub_icons"][0].get("html", "")
        # 正则匹配 <div>数字</div>
        match = re.search(r'>\s*([\d,]+)\s*<', html)
        if match:
            return int(match.group(1).replace(',', ''))
    return 1


def parse_nanocore(contents, target_dict):

    for c in contents:
        c_type = c.get("type")
        if c_type == "title":
            t_text = clean_html(c.get("content", ""))
            if "当前装配" in t_text:
                target_dict["当前装配"] = t_text.replace("当前装配纳米核心：", "").replace("当前装配：", "").strip()
            elif t_text.startswith("[模式阵列]"):
                name = t_text.removeprefix("[模式阵列]").strip()
                if name and name != "无":
                    target_dict.setdefault("模式阵列", []).append(name)
        elif c_type == "kv-list":
            for kv in c.get("contents", []):
                lbl = kv.get("label", kv.get("lable", ""))  # 兼容网易错别字
                val = kv.get("value", "")
                if lbl and val:
                    target_dict["属性"][lbl] = val
        elif c_type == "icon-list":
            for item in c.get("contents", []):
                lbl = item.get("label", item.get("lable", ""))
                if lbl:
                    target_dict["库存"][lbl] = target_dict["库存"].get(lbl, 0) + extract_count(item)


def asset_request_error(exc):
    """只输出固定分类和已知错误码，Playwright 的原始异常可能含完整请求头。"""
    if isinstance(exc, requests.RequestException):
        return type(exc).__name__
    if isinstance(exc, FileNotFoundError):
        return "FileNotFoundError（请检查 HTTPS 证书文件）"
    if isinstance(exc, OSError):
        return error_summary(exc)

    # Playwright 会把 Node 的网络错误包装为 Error，不能直接打印异常正文。
    message = str(exc).partition("\n")[0].upper()
    if "TIMEOUT" in message or "TIMED OUT" in message or "ETIMEDOUT" in message:
        return "TimeoutError（请求超时）"
    if "PROXY" in message or "TUNNEL_CONNECTION_FAILED" in message:
        return "ProxyError（代理连接失败）"
    if any(marker in message for marker in (
        "CERTIFICATE", "CERT_", "SELF_SIGNED", "ERR_SSL", "ERR_TLS", "UNABLE_TO_GET_ISSUER_CERT",
    )):
        return "SSLError（TLS 或证书校验失败）"
    if "SOCKET HANG UP" in message:
        return "ConnectionError（连接中断）"
    for code in ("ENOTFOUND", "EAI_AGAIN", "ECONNREFUSED", "ECONNRESET", "ENETUNREACH", "EHOSTUNREACH"):
        if code in message:
            return f"ConnectionError（{code}）"
    return error_summary(exc)


def read_asset_payload(url, request_context):
    response = None
    try:
        if request_context is not None:
            response = request_context.get(url, timeout=10000, max_redirects=0, ignore_https_errors=False)
            status = response.status
        else:
            # 供脱离浏览器的独立调用使用，扫描时不切换会话或重复请求。
            response = requests.get(url, timeout=10, allow_redirects=False)
            status = response.status_code
        if not isinstance(status, int):
            raise ScanError("资产接口缺少 HTTP 状态码")
        if status != 200:
            raise ScanError(f"资产接口返回 HTTP {status}")
        try:
            return response.json()
        except ValueError:
            raise ScanError("资产响应不是有效的 JSON") from None
    except (ScanError, InterruptedError):
        raise
    except Exception as exc:
        raise ScanError(f"资产请求失败（{asset_request_error(exc)}）") from None
    finally:
        if response is not None and request_context is not None:
            with suppress(Exception):
                response.dispose()


def fetch_static_assets(game_ordersn, request_context=None):
    url = f"https://cbg-other-desc.res.netease.com/evem/static/equipdesc/{game_ordersn}.json"
    raw_data = read_asset_payload(url, request_context)
    raw_desc = raw_data.get("equip_desc") if isinstance(raw_data, dict) else None
    if not isinstance(raw_desc, str) or not raw_desc.strip():
        raise ScanError("资产响应缺少有效的 equip_desc")

    try:
        display_content = json.loads(raw_desc).get("display_content", [])
        if not isinstance(display_content, list):
            raise ScanError("资产页签 display_content 格式异常")

        clean_data = {
            "人物": {"基础信息": {}, "认知神经科学": {}, "植入体": []},
            "技能": {},
            "货币": {},
            "资产": {}
        }

        for tab in display_content:
            t_name = tab.get("tab_name", "")

            # ================= 解析【人物】页签 =================
            if t_name == "人物":
                cur_sec = ""
                skip_sec = False

                for content in tab.get("contents", []):
                    c_type = content.get("type")
                    if c_type == "title":
                        cur_sec = content.get("content", "")
                        skip_sec = "雇佣" in cur_sec  # 拦截雇佣记录
                        continue

                    if skip_sec or c_type != "kv-list":
                        continue

                    kv_items = content.get("contents", [])

                    if "基础信息" in cur_sec:
                        for kv in kv_items:
                            lbl, val = kv.get("label", kv.get("lable", "")), kv.get("value")
                            if lbl not in ["名称"] and "到期" not in lbl:
                                clean_data["人物"]["基础信息"][lbl] = val

                    elif "认知神经科学" in cur_sec:
                        for kv in kv_items:
                            lbl = kv.get("label", kv.get("lable", ""))
                            clean_data["人物"]["认知神经科学"][lbl] = kv.get("value")

                    elif "植入体" in cur_sec:
                        implant_cache = {}
                        for kv in kv_items:
                            lbl = kv.get("label", kv.get("lable", ""))
                            val, html = kv.get("value"), kv.get("html", "")
                            if "等级" in lbl:
                                if implant_cache:
                                    clean_data["人物"]["植入体"].append(implant_cache)
                                implant_cache = {"名称": lbl.replace(" 等级", ""), "等级": val, "通用元件": "无"}
                            elif "通用元件" in lbl:
                                implant_cache["通用元件"] = clean_html(html) or "无"
                        if implant_cache:
                            clean_data["人物"]["植入体"].append(implant_cache)

            # ================= 解析【技能】页签 =================
            # 🌟 这里修复了缩进错误，与 t_name == "人物" 保持同级
            elif t_name == "技能":
                for content in tab.get("contents", []):
                    # --- 处理新的 tag-list 结构 (总技能点、自由点、洗点) ---
                    if content.get("type") == "tag-list":
                        for tag in content.get("contents", []):
                            text = tag.get("content", "")

                            # 提取数字的通用正则
                            num_match = re.search(r'[\d,]+', text)
                            if not num_match:
                                continue
                            val = num_match.group().replace(',', '')

                            if "技能总数" in text:
                                clean_data["人物"]["基础信息"]["技能点"] = val
                            elif "自由技能点" in text:
                                clean_data["人物"]["基础信息"]["自由技能点"] = val
                            elif "技能重置载体" in text or "重置载体" in text:
                                clean_data["人物"]["基础信息"]["洗点点数"] = val

                    # --- 处理旧的 kv-list 结构（兼容老数据）---
                    elif content.get("type") == "kv-list":
                        for kv in content.get("contents", []):
                            lbl = kv.get("label", kv.get("lable", ""))
                            val = kv.get("value")
                            if lbl and val:
                                if "技能总数" in lbl:
                                    clean_data["人物"]["基础信息"]["技能点"] = val
                                elif "自由技能点" in lbl:
                                    clean_data["人物"]["基础信息"]["自由技能点"] = val
                                elif "重置载体" in lbl:
                                    clean_data["人物"]["基础信息"]["洗点点数"] = val

                    # --- 原有的详细技能列表解析 ---
                    if content.get("type") == "icon-list":
                        for group in content.get("contents", []):
                            try:
                                g_name = group["contents"][0]["content"]
                                sks = []
                                for pop in group.get("pop-page", {}).get("contents", []):
                                    if pop.get("type") == "kv-list":
                                        for sk in pop.get("contents", []):
                                            if sk.get("value") and sk.get("value") != "无":
                                                sks.append(sk.get("value"))
                                if sks:
                                    clean_data["技能"][g_name] = sks
                            except (KeyError, IndexError, TypeError):
                                continue

            # ================= 解析【货币】页签 =================
            elif t_name == "货币":
                for content in tab.get("contents", []):
                    if content.get("type") == "kv-list":
                        for kv in content.get("contents", []):
                            lbl = kv.get("label", kv.get("lable", ""))
                            clean_data["货币"][lbl] = kv.get("value")


            elif t_name == "纳米核心":
                clean_data["资产"].setdefault("纳米核心", {"当前装配": "无", "属性": {}, "库存": {}})
                parse_nanocore(tab.get("contents", []), clean_data["资产"]["纳米核心"])

            # ================= 解析【资产】页签 =================
            elif t_name == "资产":
                for content in tab.get("contents", []):
                    # 兼容旧结构：部分页面把货币 kv-list 放在资产页签中。
                    if content.get("type") == "kv-list" and not clean_data["货币"]:
                        for kv in content.get("contents", []):
                            lbl = kv.get("label", kv.get("lable", ""))
                            if lbl:
                                clean_data["货币"][lbl] = kv.get("value")

                    if content.get("type") == "tabs":
                        for sub_tab in content.get("contents", []):
                            sub_n = sub_tab.get("tab_name", "未知类别")

                            # 1. 处理涂装 (直接用列表)
                            if sub_n == "涂装":
                                clean_data["资产"].setdefault(sub_n, [])
                                for sub_c in sub_tab.get("contents", []):
                                    if sub_c.get("type") == "icon-list":
                                        for item in sub_c.get("contents", []):
                                            lbl = item.get("label", item.get("lable", ""))
                                            if lbl: clean_data["资产"][sub_n].append(lbl)

                            # 2. 处理纳米核心 (放在资产平级)
                            elif sub_n == "纳米核心":
                                clean_data["资产"].setdefault(
                                    sub_n, {"当前装配": "无", "属性": {}, "库存": {}}
                                )
                                parse_nanocore(sub_tab.get("contents", []), clean_data["资产"][sub_n])

                            # 3. 处理仓库、装配及其他
                            else:
                                clean_data["资产"].setdefault(sub_n, {})
                                category = "默认分类"

                                for sub_c in sub_tab.get("contents", []):
                                    if sub_c.get("type") == "text" and sub_c.get("content") not in ["无", ""]:
                                        category = sub_c.get("content")

                                    elif sub_c.get("type") == "icon-list":
                                        # 【防爆破核心点】: 无论如何，强制确保 category 字典已被初始化
                                        clean_data["资产"][sub_n].setdefault(category, {})
                                        target_dict = clean_data["资产"][sub_n][category]

                                        for item in sub_c.get("contents", []):
                                            label = item.get("label", item.get("lable", ""))
                                            if not label: continue
                                            target_dict[label] = target_dict.get(label, 0) + extract_count(item)

        # ================= 数据收尾：清理空节点 =================
        # 防止页面中虽然存在该页签，但没有任何物品，导致的冗余空字典
        for k in list(clean_data["资产"].keys()):
            # 纳米核心如果全为空则清理
            if k == "纳米核心":
                nano = clean_data["资产"][k]
                if nano["当前装配"] == "无" and not any(
                    nano.get(key) for key in ("属性", "库存", "模式阵列")
                ):
                    del clean_data["资产"][k]
            # 普通字典或列表为空则清理
            elif not clean_data["资产"][k]:
                del clean_data["资产"][k]
            # 清理仓库、装配中空的默认分类
            elif isinstance(clean_data["资产"][k], dict):
                for sub_k in list(clean_data["资产"][k].keys()):
                    if not clean_data["资产"][k][sub_k]:
                        del clean_data["资产"][k][sub_k]
                if not clean_data["资产"][k]:
                    del clean_data["资产"][k]

        # HTTP 200 也可能只返回空壳，不能用解析器初始化的空字典覆盖已有资产。
        if not (any(clean_data["人物"].values()) or clean_data["技能"]
                or clean_data["货币"] or clean_data["资产"]):
            return None
        return {"精简资产数据": clean_data}

    except json.JSONDecodeError:
        raise ScanError("资产字段 equip_desc 不是有效的 JSON") from None
    except (ValueError, TypeError, KeyError, IndexError, AttributeError) as exc:
        raise ScanError(f"资产数据格式异常（{type(exc).__name__}）") from None


def run_scan(max_scrolls_param=0, db_file=None, logger=print, stop_event=None):
    """扫描列表并刷新本地库，返回可供 GUI 判断的真实执行结果。"""
    db_file = os.path.abspath(db_file or DB_FILE)

    def emit(message):
        logger(str(message))

    def stopped():
        return bool(stop_event and stop_event.is_set())

    def interruptible_wait(seconds):
        if stop_event:
            return stop_event.wait(seconds)
        time.sleep(seconds)
        return False

    def release_page_resource(action, *args):
        # 用户可能已手动关闭页面。
        with suppress(Exception):
            action(*args)

    try:
        max_scrolls = int(max_scrolls_param)
        if max_scrolls < 0:
            raise ValueError
    except (TypeError, ValueError):
        return ScanResult(False, message="拉取次数必须是大于或等于 0 的整数")

    try:
        character_db = load_database(db_file)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        message = f"数据库读取失败：{exc}"
        emit(message)
        return ScanResult(False, message=message)

    emit("开始连接 Chrome 调试环境")
    emit("模式：无限扫描至列表底部" if max_scrolls == 0 else f"模式：最多滚动 {max_scrolls} 次")

    session_seen_sns = set()
    pending_sns = []
    processed = added = updated = failed = retained_assets = withdrawn = 0
    reached_end = False

    def save_batch():
        # 新单和旧单的状态一起落盘，限次扫描或中途停止也不会留下两条在售记录。
        for old_sn in superseded_listing_ids(character_db):
            character_db[old_sn]["在售状态"] = "已下架"
        save_database_atomic(character_db, db_file)

    try:
        # Playwright 体积较大，只在真正更新数据时加载，避免拖慢 GUI 首屏。
        from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError

        # 在 Playwright 停止事件循环之前撤销监听并关闭本轮创建的详情页。
        with sync_playwright() as playwright, ExitStack() as cleanup:
            browser = playwright.chromium.connect_over_cdp("http://localhost:9222")
            if not browser.contexts:
                raise ScanError("Chrome 中没有可用的浏览器上下文")
            context = browser.contexts[0]
            list_page = next((page for page in context.pages if "/cgi/mweb/pl" in page.url), None)
            if not list_page:
                return ScanResult(False, message="请先在调试浏览器中打开藏宝阁商品列表")

            detail_page = context.new_page()
            cleanup.callback(release_page_resource, detail_page.close)

            def load_detail_json(sn):
                last_error = None
                detail_url = f"https://evem.cbg.163.com/cgi/mweb/equip/1/{sn}"

                for attempt in range(1, DETAIL_PAGE_ATTEMPTS + 1):
                    if stopped():
                        raise InterruptedError("任务已停止")
                    try:
                        with detail_page.expect_response(
                            lambda response: DETAIL_API_PATH in response.url and response.status == 200,
                            timeout=10000,
                        ) as response_info:
                            detail_page.goto(detail_url, wait_until="domcontentloaded")

                        payload, recovered = read_response_json(
                            response_info.value,
                            context.request,
                            wait=interruptible_wait,
                            stopped=stopped,
                        )
                        equip = payload.get("equip") if isinstance(payload, dict) else None
                        if isinstance(equip, dict) and str(equip.get("game_ordersn", sn)) != sn:
                            raise ScanError("详情编号与请求不一致")
                        if recovered:
                            emit(f"响应正文已通过登录会话自动恢复 · {sn}")
                        return payload
                    except Exception as exc:
                        last_error = exc
                        if stopped():
                            raise InterruptedError("任务已停止") from exc
                        if attempt < DETAIL_PAGE_ATTEMPTS:
                            emit(
                                f"详情读取异常，正在重试 {attempt + 1}/{DETAIL_PAGE_ATTEMPTS}"
                                f" · {sn} · {error_summary(exc)}"
                            )
                            if interruptible_wait(0.8 * attempt):
                                raise InterruptedError("任务已停止") from exc

                raise ScanError(
                    f"详情读取尝试 {DETAIL_PAGE_ATTEMPTS} 次后仍失败（{error_summary(last_error)}）"
                ) from last_error

            list_ready = False
            list_incomplete = False
            pending_requests = set()

            def on_request(request):
                if request.method != "OPTIONS" and is_list_url(request.url):
                    pending_requests.add(request)

            def on_request_failed(request):
                nonlocal list_incomplete
                if request in pending_requests:
                    pending_requests.discard(request)
                    list_incomplete = True

            def on_list(response):
                nonlocal list_ready, list_incomplete
                if not is_list_url(response.url) or response.request.method == "OPTIONS":
                    return
                try:
                    items = list_response_items(response)
                    if items is None:
                        list_incomplete = True
                        return
                    list_ready = True
                    for item in items:
                        sn = item.get("game_ordersn") if isinstance(item, dict) else None
                        if not isinstance(sn, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", sn):
                            list_incomplete = True
                            continue
                        if sn not in session_seen_sns:
                            session_seen_sns.add(sn)
                            pending_sns.append(sn)
                finally:
                    pending_requests.discard(response.request)

            for event, handler in (
                ("request", on_request), ("requestfailed", on_request_failed), ("response", on_list)
            ):
                list_page.on(event, handler)
                cleanup.callback(release_page_resource, list_page.remove_listener, event, handler)
            emit("已连接，正在读取商品列表")
            if not reload_list_page(
                list_page, lambda: list_ready, stopped, emit, PlaywrightTimeoutError
            ):
                return ScanResult(True, stopped=True, message="任务已停止")
            if wait_for_list_events(list_page, 2000, stopped):
                return ScanResult(True, stopped=True, message="任务已停止")

            scroll_count = 0
            idle_count = 0

            while not stopped():
                if max_scrolls > 0 and scroll_count >= max_scrolls:
                    # 读取详情期间仍会收到本轮滚动触发的列表响应，先处理完再停止。
                    if not pending_sns:
                        emit(f"已达到设定的 {max_scrolls} 次滚动")
                        break
                else:
                    scroll_count += 1
                    list_page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                    if wait_for_list_events(list_page, 3000, stopped):
                        break

                current_batch = pending_sns[:]
                pending_sns.clear()

                if current_batch:
                    idle_count = 0
                    emit(f"第 {scroll_count} 轮：累计发现 {len(session_seen_sns)} 个账号，本轮刷新 {len(current_batch)} 个")
                else:
                    idle_count += 1
                    emit(f"第 {scroll_count} 轮：没有发现新条目（{idle_count}/{MAX_IDLE_SCROLLS}）")

                batch_added = batch_updated = batch_retained = batch_withdrawn = 0
                for index, sn in enumerate(current_batch, start=1):
                    if stopped():
                        break
                    emit(f"读取详情 {index}/{len(current_batch)} · {sn}")
                    try:
                        api_json = load_detail_json(sn)
                        if (not isinstance(api_json, dict) or api_json.get("status") != 1
                                or not isinstance(api_json.get("equip"), dict)):
                            raise ScanError("详情接口返回异常")

                        equip = api_json["equip"]
                        # 列表可能滞后于详情，已取回的商品不能在整轮结束时重新激活。
                        if equip.get("status_desc") == "卖家取回":
                            if (isinstance(character_db.get(sn), dict)
                                    and character_db[sn].get("在售状态") != "已下架"):
                                character_db[sn]["在售状态"] = "已下架"
                                batch_withdrawn += 1
                            continue
                        try:
                            price = float(equip.get("price")) / 100
                        except (TypeError, ValueError, OverflowError):
                            raise ScanError("商品价格缺失或无效") from None
                        if not math.isfinite(price) or price < 0:
                            raise ScanError("商品价格无效")
                        old_record = character_db.get(sn, {})
                        record = dict(old_record)
                        record.update({
                            "真实昵称": equip.get("equip_name") or old_record.get("真实昵称"),
                            "价格": price,
                            "AUR": old_record.get("AUR", "0"),
                            "PLEX": old_record.get("PLEX", "0"),
                            "服务器": equip.get("server_name") or old_record.get("服务器"),
                            "藏宝阁链接": f"https://evem.cbg.163.com/cgi/mweb/equip/1/{sn}",
                            "抓取时间": time.strftime("%Y-%m-%d %H:%M:%S"),
                            "在售状态": "在售",
                        })
                        if equip.get("selling_time"):
                            record["上架时间"] = equip["selling_time"]
                        for attr in (equip.get("other_info") or {}).get("basic_attrs") or []:
                            if isinstance(attr, (list, tuple)) and len(attr) >= 2 and attr[1] not in (None, ""):
                                if attr[0] == "AUR":
                                    record["AUR"] = attr[1]
                                elif attr[0] == "PLEX":
                                    record["PLEX"] = attr[1]

                        try:
                            full_assets = fetch_static_assets(sn, context.request)
                            if not full_assets:
                                raise ScanError("资产响应中没有可用数据")
                        except ScanError as exc:
                            if not old_record.get("精简资产数据"):
                                raise ScanError(f"{exc}，留待下次重试") from None
                            batch_retained += 1
                            emit(f"{sn} · {exc}，已保留该账号上次的资产数据")
                        else:
                            record.update(full_assets)

                        is_new = sn not in character_db
                        character_db[sn] = record
                        batch_added += int(is_new)
                        batch_updated += int(not is_new)
                    except InterruptedError:
                        if stopped():
                            break
                        raise
                    except Exception as exc:
                        failed += 1
                        emit(f"读取失败：{sn} · {error_summary(exc)}")

                    if interruptible_wait(0.35):
                        break

                if batch_added or batch_updated or batch_withdrawn:
                    save_batch()
                    added += batch_added
                    updated += batch_updated
                    processed += batch_added + batch_updated
                    retained_assets += batch_retained
                    withdrawn += batch_withdrawn

                if idle_count >= MAX_IDLE_SCROLLS:
                    reached_end = not (list_incomplete or pending_requests)
                    if reached_end:
                        emit("已到达列表底部")
                    break

            # 限次模式即使连续空滚动，也不按缺失编号推断其他商品已下架。
            list_incomplete = list_incomplete or bool(pending_requests)
            if max_scrolls == 0 and reached_end and processed and not (stopped() or failed or list_incomplete):
                state_changed = False
                for sn, record in character_db.items():
                    if (sn not in session_seen_sns and isinstance(record, dict)
                            and record.get("在售状态") != "已下架"):
                        record["在售状态"] = "已下架"
                        state_changed = True
                if state_changed:
                    save_batch()

    except Exception as exc:
        message = f"抓取任务失败：{error_summary(exc)}"
        emit(message)
        return ScanResult(
            False, stopped=stopped(), discovered=len(session_seen_sns), processed=processed,
            added=added, updated=updated, failed=failed, reached_end=reached_end, message=message,
            retained_assets=retained_assets, withdrawn=withdrawn,
        )

    was_stopped = stopped()
    success = True
    if was_stopped:
        message = "任务已停止"
    elif list_incomplete:
        success = False
        message = "商品列表响应不完整，未按缺失编号批量下架，请重新更新"
    elif failed and failed == len(session_seen_sns):
        success = False
        message = "商品详情全部读取失败，未批量下架，请检查登录状态和网络后重试"
    elif failed:
        message = "部分商品更新失败，未按缺失编号批量下架"
    else:
        message = "抓取完成"
    emit(f"{message}：新增 {added}，更新 {updated}，卖家取回 {withdrawn}，失败 {failed}")
    return ScanResult(
        success, stopped=was_stopped, discovered=len(session_seen_sns), processed=processed,
        added=added, updated=updated, failed=failed, reached_end=reached_end, message=message,
        retained_assets=retained_assets, withdrawn=withdrawn,
    )

if __name__ == "__main__":
    run_scan(0)
