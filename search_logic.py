import json
import re
from dataclasses import dataclass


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
    regex = re.escape(pattern).replace(r"\*", ".*")
    return re.fullmatch(regex, text, flags=re.IGNORECASE) is not None


def nanocore_candidates(assets):
    """只提取真实核心位置，排除材料、蓝图和补给箱。"""
    section = assets.get("资产", {}) if isinstance(assets, dict) else {}
    names = []

    def add(value):
        value = str(value or "").strip()
        if value and value != "无" and value not in names:
            names.append(value)

    def collect_suffix_core(node):
        if isinstance(node, dict):
            for key, value in node.items():
                if str(key).strip().endswith("核心"):
                    add(key)
                if isinstance(value, (dict, list)):
                    collect_suffix_core(value)
        elif isinstance(node, list):
            for value in node:
                if isinstance(value, str) and value.strip().endswith("核心"):
                    add(value)
                elif isinstance(value, (dict, list)):
                    collect_suffix_core(value)

    nanocore = section.get("纳米核心", {})
    if isinstance(nanocore, dict):
        add(nanocore.get("当前装配"))
        inventory = nanocore.get("库存", {})
        if isinstance(inventory, dict):
            for core_name in inventory:
                add(core_name)

    warehouse = section.get("仓库", {})
    if isinstance(warehouse, dict):
        database_cores = warehouse.get("数据库核心", {})
        if isinstance(database_cores, dict):
            for core_name in database_cores:
                add(core_name)
        collect_suffix_core(warehouse.get("装备", {}))

    collect_suffix_core(section.get("装配", {}))
    return names


def matching_nanocores(assets, rules):
    candidates = nanocore_candidates(assets)
    if not rules:
        return []
    return [
        name for name in candidates
        if any(match_wildcard(rule, name) for rule in rules)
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

    def assign(rule_index, used):
        if rule_index == len(candidates_by_rule):
            return True
        for implant_index in candidates_by_rule[rule_index]:
            if implant_index not in used and assign(
                rule_index + 1, used | {implant_index}
            ):
                return True
        return False

    return assign(0, set())


def filter_records(all_data, numeric, rules):
    results = {}
    invalid = 0
    active = 0

    for sn, account in all_data.items():
        if not isinstance(account, dict) or account.get("在售状态") == "已下架":
            continue
        active += 1
        assets = account.get("精简资产数据", {})
        basic = assets.get("人物", {}).get("基础信息", {})
        try:
            price = float(account.get("价格", 0) or 0)
            skill_points = safe_int(basic.get("技能点", 0))
            reset_points = safe_int(basic.get("洗点点数", 0))
            free_points = safe_int(basic.get("自由技能点", 0))
            insurance = safe_int(assets.get("货币", {}).get("保险点", 0))
        except (TypeError, ValueError):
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

        skill_text = json.dumps(assets.get("技能", {}), ensure_ascii=False).lower()
        if not all(keyword.lower() in skill_text for keyword in rules.get("skill", [])):
            continue

        account_text = json.dumps(account, ensure_ascii=False).lower()
        if not all(keyword.lower() in account_text for keyword in rules.get("global", [])):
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
