import json
import math
import re
from dataclasses import dataclass
from fnmatch import fnmatchcase

from scan import superseded_listing_ids


@dataclass(frozen=True)
class NumericFilters:
    max_price: float = float("inf")
    min_skill_points: int = 0
    min_insurance: int = 0
    min_reset_points: int = 0
    min_free_points: int = 0


@dataclass(frozen=True)
class SearchStats:
    total: int
    active: int
    matched: int
    invalid: int


def safe_int(value):
    if value in (None, ""):
        return 0
    return int(str(value).replace(",", "").replace(" ", ""))


def match_wildcard(pattern, text):
    """无通配符时做子串匹配；有通配符时匹配完整的单个名称。"""
    pattern = str(pattern).strip().lower()
    text = str(text).lower()
    if not pattern:
        return False
    if "*" not in pattern:
        return pattern in text
    # fnmatch 会合并连续的 *，避免多个 .* 产生大量回溯。其余符号按字面匹配。
    return fnmatchcase(text, pattern.replace("[", "[[]").replace("?", "[?]"))


def matches_any_wildcard(patterns, text):
    return any(match_wildcard(pattern, text) for pattern in patterns)


# 混合装备清单中的核心名包含舰船级别，有时还带有型号或军团后缀。
_SHIP_CORE = re.compile(r".+级.+核心(?:\s*[IVX]+型|-\[[^]]+\].+)?")


def _equipment_nanocores(node):
    if isinstance(node, dict):
        for key, value in node.items():
            yield from _equipment_nanocores(key)
            if isinstance(value, (dict, list, str)):
                yield from _equipment_nanocores(value)
    elif isinstance(node, list):
        for value in node:
            yield from _equipment_nanocores(value)
    elif isinstance(node, str):
        name = node.strip()
        if "数据核心" not in name and _SHIP_CORE.fullmatch(name):
            yield name


def nanocore_sources(assets):
    """按名称合并核心来源，当前装配优先。"""
    section = assets.get("资产", {}) if isinstance(assets, dict) else {}
    sources = {}

    def add(name, source):
        if not isinstance(name, str):
            return
        name = name.strip()
        if not name or name == "无":
            return
        locations = sources.setdefault(name, [])
        if source not in locations:
            locations.append(source)

    def add_group(group, source):
        if isinstance(group, (dict, list)):
            for name in group:
                add(name, source)

    nanocore = section.get("纳米核心", {})
    if isinstance(nanocore, dict):
        add(nanocore.get("当前装配"), "当前装配")
        add_group(nanocore.get("模式阵列"), "模式阵列")
        add_group(nanocore.get("库存"), "库存")

    for name in _equipment_nanocores(section.get("装配")):
        if "当前装配" not in sources.get(name, []):
            add(name, "装配清单")

    warehouse = section.get("仓库", {})
    if isinstance(warehouse, dict):
        add_group(warehouse.get("纳米核心"), "仓库")
        add_group(warehouse.get("数据库核心"), "数据库")
        for name in _equipment_nanocores(warehouse.get("装备")):
            add(name, "仓库装备")
    return sources


def nanocore_candidates(assets):
    return list(nanocore_sources(assets))


def matching_nanocores(assets, rules):
    if not rules:
        return []
    return [
        name for name in nanocore_candidates(assets)
        if matches_any_wildcard(rules, name)
    ]


def implant_matches_rule(implant, rule):
    try:
        level = safe_int(implant.get("等级", 0))
    except (TypeError, ValueError):
        return False
    full_name = str(implant.get("名称", ""))
    clean_name = re.sub(r"[\(（].*?[\)）]", "", full_name).strip().lower()
    return (
        level >= int(rule.get("lv", 0))
        and str(rule.get("name", "")).lower() in clean_name
        and (
            rule.get("model") == "全部"
            or str(rule.get("model", "")) in full_name
        )
    )


def implants_match_rules(implants, rules):
    """每条规则必须分配到不同的植入体。"""
    if not rules:
        return True
    if len(rules) > len(implants):
        return False
    candidates_by_rule = []
    for rule in rules:
        matches = [
            index for index, implant in enumerate(implants)
            if implant_matches_rule(implant, rule)
        ]
        if not matches:
            return False
        candidates_by_rule.append(matches)

    candidates_by_rule.sort(key=len)
    assigned = {}

    # 用增广路径调整已有分配，不穷举相似条件下的所有排列。
    def assign(rule_index, seen):
        for implant_index in candidates_by_rule[rule_index]:
            if implant_index in seen:
                continue
            seen.add(implant_index)
            previous = assigned.get(implant_index)
            if previous is None or assign(previous, seen):
                assigned[implant_index] = rule_index
                return True
        return False

    return all(assign(index, set()) for index in range(len(candidates_by_rule)))


def _valid_asset_sections(assets):
    """允许旧库缺少分类，但已有分类应能被检索和详情页正常读取。"""
    if not isinstance(assets, dict):
        return False
    person = assets.get("人物", {})
    skills = assets.get("技能", {})
    if not isinstance(person, dict) or not isinstance(skills, dict):
        return False
    implants = person.get("植入体", [])
    return (
        isinstance(person.get("基础信息", {}), dict)
        and isinstance(person.get("认知神经科学", {}), dict)
        and isinstance(implants, list)
        and all(isinstance(implant, dict) for implant in implants)
        and all(isinstance(group, list) for group in skills.values())
        and isinstance(assets.get("货币", {}), dict)
        and isinstance(assets.get("资产", {}), dict)
    )


def filter_records(all_data, numeric, rules):
    results = {}
    invalid = 0
    active = 0
    skill_terms = [term.lower() for term in rules.get("skill", [])]
    global_terms = [term.lower() for term in rules.get("global", [])]
    # 旧库可能在局部更新后仍有多个在售编号，筛选前排除旧单，避免命中历史价格或资产。
    superseded = superseded_listing_ids(all_data)

    for sn, account in all_data.items():
        if not isinstance(account, dict):
            invalid += 1
            continue
        if sn in superseded or account.get("在售状态") == "已下架":
            continue
        active += 1
        assets = account.get("精简资产数据", {})
        if not _valid_asset_sections(assets) or not isinstance(account.get("真实昵称") or "", str):
            invalid += 1
            continue
        basic = assets.get("人物", {}).get("基础信息", {})
        try:
            price = float(account.get("价格", 0) or 0)
            skill_points = safe_int(basic.get("技能点", 0))
            reset_points = safe_int(basic.get("洗点点数", 0))
            free_points = safe_int(basic.get("自由技能点", 0))
            insurance = safe_int(assets.get("货币", {}).get("保险点", 0))
            if price < 0 or not all(map(math.isfinite, (
                price, skill_points, reset_points, free_points, insurance
            ))):
                raise ValueError
        except (TypeError, ValueError, OverflowError):
            invalid += 1
            continue

        if (
            price > numeric.max_price
            or skill_points < numeric.min_skill_points
            or insurance < numeric.min_insurance
            or reset_points < numeric.min_reset_points
            or free_points < numeric.min_free_points
        ):
            continue

        if skill_terms:
            skill_text = json.dumps(assets.get("技能", {}), ensure_ascii=False).lower()
            if not all(term in skill_text for term in skill_terms):
                continue

        if global_terms:
            account_text = json.dumps(account, ensure_ascii=False).lower()
            if not all(term in account_text for term in global_terms):
                continue

        core_rules = rules.get("nanocore", [])
        if core_rules:
            cores = nanocore_candidates(assets)
            if not all(
                any(match_wildcard(rule, core) for core in cores)
                for rule in core_rules
            ):
                continue

        implants = assets.get("人物", {}).get("植入体", [])
        if not implants_match_rules(implants, rules.get("imp", [])):
            continue

        results[sn] = account

    return results, SearchStats(
        total=len(all_data), active=active, matched=len(results), invalid=invalid
    )


def parse_version(value):
    match = re.fullmatch(
        r"[vV]?(\d+)\.(\d+)(?:\.(\d+))?(?:-([0-9A-Za-z.-]+))?"
        r"(?:\+[0-9A-Za-z.-]+)?",
        str(value).strip(),
    )
    if not match:
        return None
    major = int(match.group(1))
    minor = int(match.group(2))
    patch = int(match.group(3) or 0)
    stable = 0 if match.group(4) else 1
    return major, minor, patch, stable


def version_gt(left, right):
    parsed_left, parsed_right = parse_version(left), parse_version(right)
    return bool(parsed_left and parsed_right and parsed_left > parsed_right)
