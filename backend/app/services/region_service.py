"""地区字段码值转换核对领域服务。

承载「客户 / 供应商地区清洗批次」的版本试算、执行确认、按原口径重算，
以及参考数据码表版本与消费记录的联动。

核心口径（与需求逐条对应）：
* 转换口径由「实体 + 来源/目标字段 + 当前已发布码表版本」唯一确定；
* 客户与供应商即使原码相同，也各自走各自实体绑定的映射规则；
* 一个批次一次执行只解析一次版本，全批同一版本，杜绝半批 v1、半批 v2；
* 未匹配行保留原码并写入异常原因；
* 每行返回可校验的转换凭据与依据；
* 确认后把批次采用的版本写入参考数据管理的消费记录；
* 已完成批次保存确认时的映射快照，重算始终按原口径（原版本）解释。

本服务只依赖内存仓库，方法返回普通 dict，方便路由层和脚本直接调用。
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Any

from app.store import store

DATASET_CODE = "REF_REGION"
DATASET_NAME = "客户与供应商地区标准码表"
SOURCE_FIELD = "地区"
TARGET_FIELD = "地区编码"

BATCH_TABLE = "cleanse_batch"
VERSION_TABLE = "ref_code_version"
CONSUMPTION_TABLE = "ref_consumption"

# 实体名 / 编码的各种常见写法 -> 标准实体编码
ENTITY_ALIASES: dict[str, str] = {
    "客户": "CUSTOMER",
    "客户实体": "CUSTOMER",
    "customer": "CUSTOMER",
    "customer_entity": "CUSTOMER",
    "cust": "CUSTOMER",
    "kh": "CUSTOMER",
    "client": "CUSTOMER",
    "供应商": "SUPPLIER",
    "供应商实体": "SUPPLIER",
    "supplier": "SUPPLIER",
    "supplier_entity": "SUPPLIER",
    "vendor": "SUPPLIER",
    "gys": "SUPPLIER",
}
ENTITY_NAMES = {"CUSTOMER": "客户", "SUPPLIER": "供应商"}

# 地区目标字段的常见叫法；服务端绑定的标准字段是「地区编码」
TARGET_FIELD_ALIASES = {
    "地区编码", "地区代码", "标准地区编码", "标准地区码", "地区标准码",
    "region_code", "regioncode", "region_id", "area_code",
}
SOURCE_FIELD_ALIASES = {
    "地区", "地区字段", "所在地区", "区域", "区域字段",
    "region", "area", "region_field", "area_field",
}

SEEDED = False


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def norm_key(value: Any) -> str:
    return str(value if value is not None else "").strip()


def normalize_entity(value: Any) -> tuple[str | None, str | None]:
    """把任意实体写法归一化为实体编码，返回 (code, error_message)。"""
    raw = norm_key(value)
    if not raw:
        return None, "缺少实体：必须指定客户或供应商实体"
    code = ENTITY_ALIASES.get(raw) or ENTITY_ALIASES.get(raw.casefold())
    if code:
        return code, None
    # 兼容主数据实体模块里登记过的实体（按编码或名称匹配）
    for row in store.rows("entity_model"):
        if raw in {norm_key(row.get("实体编码")), norm_key(row.get("实体名称")),
                   norm_key(row.get("id"))}:
            return norm_key(row.get("实体编码")) or raw, None
    return None, f"服务端校验未通过：实体「{raw}」不存在，仅支持已登记的客户、供应商实体"


def normalize_source_field(value: Any) -> str:
    raw = norm_key(value)
    if not raw:
        return SOURCE_FIELD
    compact = raw.casefold().replace(" ", "")
    for alias in SOURCE_FIELD_ALIASES:
        if compact == alias.casefold().replace(" ", ""):
            return SOURCE_FIELD
    return raw


def target_field_matches(bound_target: str, given: Any) -> bool:
    raw = norm_key(given)
    if not raw:
        return True
    if raw == bound_target:
        return True
    alias_set = {bound_target, *TARGET_FIELD_ALIASES}
    return raw in alias_set


# ---------------------------------------------------------------------------
# 种子数据
# ---------------------------------------------------------------------------

def _v1_bindings() -> list[dict[str, Any]]:
    return [
        {
            "rule_id": "MAP-CUST-REGION-v1",
            "entity_code": "CUSTOMER",
            "entity_name": "客户",
            "source_field": SOURCE_FIELD,
            "target_field": TARGET_FIELD,
            "mapping": {"nw": "NW-01", "bj": "BJ-01", "sh": "SH-01", "gz": "GZ-01"},
        },
        {
            "rule_id": "MAP-SUP-REGION-v1",
            "entity_code": "SUPPLIER",
            "entity_name": "供应商",
            "source_field": SOURCE_FIELD,
            "target_field": TARGET_FIELD,
            # 与客户规则刻意不同：相同原码 nw 不能串用映射
            "mapping": {"nw": "SUP-NW-01", "bj": "SUP-BJ-01", "sh": "SUP-SH-01"},
        },
    ]


def _v2_bindings() -> list[dict[str, Any]]:
    return [
        {
            "rule_id": "MAP-CUST-REGION-v2",
            "entity_code": "CUSTOMER",
            "entity_name": "客户",
            "source_field": SOURCE_FIELD,
            "target_field": TARGET_FIELD,
            "mapping": {"nw": "NW-02", "bj": "BJ-02", "sh": "SH-02", "gz": "GZ-02"},
        },
        {
            "rule_id": "MAP-SUP-REGION-v2",
            "entity_code": "SUPPLIER",
            "entity_name": "供应商",
            "source_field": SOURCE_FIELD,
            "target_field": TARGET_FIELD,
            "mapping": {"nw": "SUP-NW-02", "bj": "SUP-BJ-02", "sh": "SUP-SH-02"},
        },
    ]


def ensure_seed(force: bool = False) -> None:
    """初始化地区码表版本、客户 v1 已确认批次、已受理批次与消费记录。"""
    global SEEDED
    if SEEDED and not force:
        return
    if force:
        store._tables[BATCH_TABLE] = []  # noqa: SLF001
        store._tables[VERSION_TABLE] = []  # noqa: SLF001
        store._tables[CONSUMPTION_TABLE] = []  # noqa: SLF001
    elif store.rows(VERSION_TABLE):
        SEEDED = True
        return

    versions = store.rows(VERSION_TABLE)
    versions.extend([
        {
            "id": 1,
            "dataset_code": DATASET_CODE,
            "dataset_name": DATASET_NAME,
            "version": "v1",
            "status": "已发布",
            "current": False,
            "published_at": "2026-09-20T10:00:00+00:00",
            "publisher": "参考数据管理员",
            "change_note": "地区码表首版：nw -> NW-01（客户口径）",
            "bindings": _v1_bindings(),
        },
        {
            "id": 2,
            "dataset_code": DATASET_CODE,
            "dataset_name": DATASET_NAME,
            "version": "v2",
            "status": "草稿",
            "current": False,
            "published_at": None,
            "publisher": "参考数据管理员",
            "change_note": "地区码表新版：nw -> NW-02（客户口径），待发布",
            "bindings": _v2_bindings(),
        },
    ])

    # 上一份 v1 已确认批次（两条 nw，均转换为 NW-01）
    old_batch = _new_batch_record(
        batch_id=1,
        batch_no="CC-REGION-CUST-V1",
        title="客户地区清洗批次·v1已确认批次",
        entity_code="CUSTOMER",
        raw_codes=["nw", "nw"],
        aliases=["cust-v1", "v1-batch", "legacy", "old", "上一份", "v1"],
    )
    v1 = versions[0]
    trial = _run_conversion(old_batch, v1, phase="确认")
    trial_at = "2026-11-20T09:05:00+00:00"
    old_batch.update({
        "status": "已确认",
        "状态": "已确认",
        "completed": True,
        "accepted_at": "2026-11-20T09:00:00+00:00",
        "trial_at": trial_at,
        "confirmed_at": "2026-11-20T09:06:00+00:00",
        "trial_version": "v1",
        "version": "v1",
        "adopted_version": "v1",
        "confirmed_version": "v1",
        "actual_version": "v1",
        "version_changed": False,
        "trial": {"version": "v1", "at": trial_at,
                  "rows": trial["rows"], "credentials": trial["credentials"]},
        "rows": trial["rows"],
        "credentials": trial["credentials"],
        "mapping_snapshot": trial["mapping_snapshot"],
        "basis": trial["basis"],
        "basis_detail": trial["basis_detail"],
        "recalc_count": 0,
        "recalc_history": [],
    })
    store.rows(BATCH_TABLE).append(old_batch)

    # 已受理、尚未开始转换的客户批次：两条 nw
    new_batch = _new_batch_record(
        batch_id=2,
        batch_no="CC-REGION-CUST-NEW",
        title="客户地区清洗批次·已受理待转换",
        entity_code="CUSTOMER",
        raw_codes=["nw", "nw"],
        aliases=["cust-accepted", "accepted", "new", "new-batch", "待转换"],
    )
    new_batch.update({
        "status": "已受理",
        "状态": "已受理",
        "completed": False,
        "accepted_at": "2026-11-26T08:30:00+00:00",
        "rows": [_raw_row(i + 1, code) for i, code in enumerate(["nw", "nw"])],
    })
    store.rows(BATCH_TABLE).append(new_batch)

    # 已受理的供应商批次：同样两条 nw，但必须走供应商自己的映射
    sup_batch = _new_batch_record(
        batch_id=3,
        batch_no="CC-REGION-SUP-NEW",
        title="供应商地区清洗批次·已受理待转换",
        entity_code="SUPPLIER",
        raw_codes=["nw", "nw"],
        aliases=["sup-accepted", "supplier", "sup", "供应商"],
    )
    sup_batch.update({
        "status": "已受理",
        "状态": "已受理",
        "completed": False,
        "accepted_at": "2026-11-26T08:40:00+00:00",
        "rows": [_raw_row(i + 1, code, prefix="S") for i, code in enumerate(["nw", "nw"])],
    })
    store.rows(BATCH_TABLE).append(sup_batch)

    # v1 批次对应的码表消费记录
    consumptions = store.rows(CONSUMPTION_TABLE)
    consumptions.append({
        "id": 1,
        "dataset_code": DATASET_CODE,
        "dataset_name": DATASET_NAME,
        "version": "v1",
        "entity_code": "CUSTOMER",
        "entity_name": "客户",
        "source_field": SOURCE_FIELD,
        "target_field": TARGET_FIELD,
        "batch_id": 1,
        "batch_no": "CC-REGION-CUST-V1",
        "row_count": 2,
        "usage": "执行确认",
        "consumed_at": "2026-11-20T09:06:00+00:00",
        "operator": "数据管理员",
        "status": "已关联",
    })
    old_batch["consumption_id"] = 1

    _ensure_generic_ref_row()

    SEEDED = True


def _ensure_generic_ref_row() -> None:
    """在通用参考数据模块列表里放一行地区码表，复用通用「发布数据集」动作。"""
    rows = store.rows("ref_data_mgr")
    row = next((r for r in rows if r.get("数据集编码") == DATASET_CODE), None)
    v1 = get_version(DATASET_CODE, "v1")
    if row is None:
        next_id = max((int(r.get("id", 0)) for r in rows), default=0) + 1
        row = {"id": next_id}
        rows.append(row)
    customer_map = next((b["mapping"] for b in (v1 or {}).get("bindings", [])
                         if b.get("entity_code") == "CUSTOMER"), {"nw": "NW-01"})
    row.update({
        "status": "已发布",
        "pending": False,
        "abnormal": False,
        "数据集编码": DATASET_CODE,
        "数据集名称": DATASET_NAME,
        "码值条目": ",".join(f"{k}={v}" for k, v in customer_map.items()),
        "生效版本": "v1",
        "映射规则": "按实体+目标字段绑定：客户/供应商地区→地区编码 各自映射",
        "结构化数据集": True,
    })


def _raw_row(index: int, code: str, prefix: str = "C") -> dict[str, Any]:
    return {
        "row_id": f"{prefix}-R{index:03d}",
        "line_no": index,
        "raw_code": code,
        "原码": code,
        "source_field": SOURCE_FIELD,
        "converted_code": None,
        "转换值": None,
        "matched": False,
        "匹配": False,
        "exception_reason": "",
        "异常原因": "",
        "credential": None,
        "凭据": None,
        "version": None,
        "版本": None,
    }


def _new_batch_record(
    *, batch_id: int, batch_no: str, title: str, entity_code: str,
    raw_codes: list[str], aliases: list[str],
) -> dict[str, Any]:
    entity_name = ENTITY_NAMES[entity_code]
    return {
        "id": batch_id,
        "batch_no": batch_no,
        "批次号": batch_no,
        "title": title,
        "批次名称": title,
        "entity_code": entity_code,
        "实体编码": entity_code,
        "entity_name": entity_name,
        "实体名称": entity_name,
        "实体": entity_name,
        "source_field": SOURCE_FIELD,
        "来源字段": SOURCE_FIELD,
        "target_field": TARGET_FIELD,
        "目标字段": TARGET_FIELD,
        "field": SOURCE_FIELD,
        "dataset_code": DATASET_CODE,
        "数据集编码": DATASET_CODE,
        "status": "草稿",
        "状态": "草稿",
        "version": None,
        "版本": None,
        "adopted_version": None,
        "采用版本": None,
        "trial_version": None,
        "confirmed_version": None,
        "actual_version": None,
        "basis": "",
        "依据": "",
        "rows": [],
        "credentials": [],
        "aliases": aliases,
        "pending": True,
        "abnormal": False,
        "created_at": now_iso(),
        "raw_codes": raw_codes,
    }


# ---------------------------------------------------------------------------
# 码表版本与绑定解析
# ---------------------------------------------------------------------------

def list_versions(dataset_code: str | None = None) -> list[dict[str, Any]]:
    ensure_seed()
    rows = store.rows(VERSION_TABLE)
    if dataset_code and norm_key(dataset_code) not in {"", DATASET_CODE, "REF-REGION",
                                                       "REGION", "地区码表", "地区标准码表"}:
        rows = [r for r in rows if r.get("dataset_code") == norm_key(dataset_code)]
    return rows


def latest_published_version(dataset_code: str = DATASET_CODE) -> dict[str, Any] | None:
    published = [r for r in store.rows(VERSION_TABLE)
                 if r.get("dataset_code") == dataset_code and r.get("status") == "已发布"]
    if not published:
        return None
    return max(published, key=lambda r: int(str(r.get("version", "v0")).lstrip("v") or 0))


def get_version(dataset_code: str, version: str) -> dict[str, Any] | None:
    for row in store.rows(VERSION_TABLE):
        if row.get("dataset_code") == dataset_code and row.get("version") == version:
            return row
    return None


def publish_version(version: str | None = None) -> dict[str, Any]:
    """发布指定版本；不传则发布下一个草稿版本（幂等：已发布直接返回）。"""
    ensure_seed()
    rows = store.rows(VERSION_TABLE)
    target: dict[str, Any] | None = None
    if version:
        target = get_version(DATASET_CODE, version)
        if target is None:
            return {"ok": False, "message": f"码表版本 {version} 不存在，无法发布"}
    else:
        drafts = [r for r in rows if r.get("status") == "草稿"]
        if not drafts:
            current = latest_published_version()
            return {"ok": True, "message": "没有待发布的草稿版本，当前已发布版本保持不变",
                    "version": current.get("version") if current else None, "idempotent": True}
        target = min(drafts, key=lambda r: r.get("id", 0))

    if target.get("status") != "已发布":
        target["status"] = "已发布"
        target["published_at"] = now_iso()
    for row in rows:
        row["current"] = row.get("id") == target.get("id") and row.get("status") == "已发布"

    # 同步通用参考数据模块里的地区数据集行（若存在）
    for row in store.rows("ref_data_mgr"):
        if row.get("数据集编码") == DATASET_CODE:
            row["status"] = "已发布"
            row["生效版本"] = target["version"]
            row["pending"] = False

    return {"ok": True, "message": f"地区码表 {target['version']} 已发布",
            "version": target["version"], "dataset_code": DATASET_CODE,
            "entry": target}


def resolve_binding(
    entity_code: str,
    source_field: str,
    target_field: Any = None,
    version: dict[str, Any] | None = None,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None, str | None]:
    """返回 (版本行, 绑定规则, 错误信息)。严格按实体 + 字段绑定解析。"""
    vrow = version or latest_published_version()
    if vrow is None:
        return None, None, "服务端校验未通过：没有已发布的参考码表版本，不能发起转换"
    if vrow.get("status") != "已发布":
        return vrow, None, (
            f"服务端校验未通过：码表版本 {vrow.get('version')} 当前状态为"
            f"「{vrow.get('status')}」，不是已发布状态，不能用于转换")
    source = normalize_source_field(source_field)
    candidates = [
        b for b in vrow.get("bindings", [])
        if b.get("entity_code") == entity_code
        and normalize_source_field(b.get("source_field")) == source
    ]
    if target_field and norm_key(target_field):
        narrowed = [b for b in candidates if target_field_matches(
            b.get("target_field", ""), target_field)]
        if not narrowed and candidates:
            return vrow, None, (
                f"服务端校验未通过：实体 {ENTITY_NAMES.get(entity_code, entity_code)}"
                f"的 {source} 字段未绑定目标字段「{norm_key(target_field)}」")
        candidates = narrowed
    if not candidates:
        return vrow, None, (
            f"服务端校验未通过：实体 {ENTITY_NAMES.get(entity_code, entity_code)}"
            f" / 字段 {source} 在码表 {vrow.get('version')} 上没有已绑定的转换映射规则")
    return vrow, candidates[0], None


def make_credential(
    *, batch_no: str, row_id: str, entity_code: str, target_field: str,
    version: str, raw: str, converted: str, rule_id: str, line_no: int,
) -> str:
    payload = "|".join([
        batch_no, row_id, str(line_no), entity_code, target_field,
        version, raw, converted or "", rule_id,
    ])
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12].upper()
    return f"CRED-{entity_code}-{version}-{digest}"


def _basis_text(vrow: dict[str, Any], binding: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    detail = {
        "口径": "按实体 + 字段绑定 + 已发布码表版本判定",
        "dataset_code": vrow.get("dataset_code"),
        "dataset_name": vrow.get("dataset_name"),
        "version": vrow.get("version"),
        "publish_status": vrow.get("status"),
        "rule_id": binding.get("rule_id"),
        "entity_code": binding.get("entity_code"),
        "entity_name": binding.get("entity_name"),
        "source_field": binding.get("source_field"),
        "target_field": binding.get("target_field"),
        "published_at": vrow.get("published_at"),
    }
    text = (
        f"码表 {vrow.get('dataset_code')}《{vrow.get('dataset_name')}》"
        f"{vrow.get('version')}（{vrow.get('status')}）；"
        f"口径=实体 {binding.get('entity_name')}({binding.get('entity_code')}) + "
        f"{binding.get('source_field')}→{binding.get('target_field')} 绑定映射 "
        f"{binding.get('rule_id')}"
    )
    return text, detail


def _run_conversion(
    batch: dict[str, Any], vrow: dict[str, Any],
    *, phase: str, binding_override: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """按给定版本（及绑定）对批次全部行执行一次统一口径转换。"""
    entity_code = batch["entity_code"]
    source_field = batch.get("source_field") or SOURCE_FIELD
    if binding_override is not None:
        binding = binding_override
    else:
        _, binding, err = resolve_binding(
            entity_code, source_field, batch.get("target_field"), vrow)
        if err:
            return {"ok": False, "message": err}
    assert binding is not None
    mapping: dict[str, str] = binding.get("mapping", {})
    version = str(vrow.get("version"))
    target_field = binding.get("target_field", TARGET_FIELD)

    result_rows: list[dict[str, Any]] = []
    credentials: list[dict[str, Any]] = []
    raw_rows = batch.get("rows") or []
    if not raw_rows and batch.get("raw_codes"):
        raw_rows = [_raw_row(i + 1, c) for i, c in enumerate(batch["raw_codes"])]

    for idx, original in enumerate(raw_rows, start=1):
        if isinstance(original, str):
            original = _raw_row(idx, original)
        raw = norm_key(original.get("raw_code", original.get("原码", original.get("code", ""))))
        row_id = str(original.get("row_id") or f"R-{idx:03d}")
        line_no = int(original.get("line_no") or idx)
        # 精确匹配优先，再做大小写不敏感兜底；原码始终原样保留
        converted = mapping.get(raw)
        matched = converted is not None
        if not matched:
            for key, value in mapping.items():
                if key.casefold() == raw.casefold():
                    converted = value
                    matched = True
                    break
        reason = ""
        if not matched:
            converted = raw  # 未匹配：保留原值
            reason = (f"未匹配：原码「{raw}」在 {entity_code} / {target_field} "
                      f"绑定的 {version} 版映射规则 {binding.get('rule_id')} 中无对应码值，"
                      f"保留原值并转异常核对")
        credential = make_credential(
            batch_no=str(batch.get("batch_no")), row_id=row_id,
            entity_code=entity_code, target_field=target_field, version=version,
            raw=raw, converted=str(converted), rule_id=str(binding.get("rule_id")),
            line_no=line_no)
        basis_line = f"{binding.get('rule_id')}@{version}: {raw} -> {converted}"
        row = {
            "row_id": row_id,
            "id": row_id,
            "line_no": line_no,
            "raw_code": raw,
            "raw": raw,
            "source_value": raw,
            "原始码值": raw,
            "原码": raw,
            "source_field": binding.get("source_field"),
            "converted_code": converted,
            "target_value": converted,
            "standard_code": converted,
            "normalized": converted,
            "转换值": converted,
            "标准码": converted,
            "target_field": target_field,
            "目标字段": target_field,
            "matched": matched,
            "mapped": matched,
            "匹配": matched,
            "exception_reason": reason,
            "reason": reason,
            "异常原因": reason,
            "credential": credential,
            "credential_no": credential,
            "凭据编号": credential,
            "凭据": credential,
            "basis": basis_line,
            "evidence": basis_line,
            "依据": basis_line,
            "rule_id": binding.get("rule_id"),
            "mapping_rule": binding.get("rule_id"),
            "version": version,
            "code_version": version,
            "版本": version,
            "phase": phase,
        }
        result_rows.append(row)
        credentials.append({
            "row_id": row_id,
            "line_no": line_no,
            "raw_code": raw,
            "raw": raw,
            "原码": raw,
            "converted_code": converted,
            "target_value": converted,
            "转换值": converted,
            "matched": matched,
            "exception_reason": reason,
            "reason": reason,
            "credential": credential,
            "credential_no": credential,
            "凭据": credential,
            "rule_id": binding.get("rule_id"),
            "version": version,
            "版本": version,
            "entity_code": entity_code,
            "target_field": target_field,
            "basis": basis_line,
            "evidence": basis_line,
            "依据": basis_line,
        })

    basis, basis_detail = _basis_text(vrow, binding)
    return {
        "ok": True,
        "rows": result_rows,
        "credentials": credentials,
        "basis": basis,
        "basis_detail": basis_detail,
        "mapping_snapshot": {
            "dataset_code": vrow.get("dataset_code"),
            "version": version,
            "status": vrow.get("status"),
            "rule_id": binding.get("rule_id"),
            "entity_code": entity_code,
            "source_field": binding.get("source_field"),
            "target_field": target_field,
            "mapping": dict(mapping),
        },
        "version": version,
    }


# ---------------------------------------------------------------------------
# 批次查询 / 创建
# ---------------------------------------------------------------------------

def find_batch(ref: Any) -> dict[str, Any] | None:
    ensure_seed()
    text = norm_key(ref)
    if not text:
        return None
    for batch in store.rows(BATCH_TABLE):
        if text == str(batch.get("id")):
            return batch
        if text == norm_key(batch.get("batch_no")) or text == norm_key(batch.get("批次号")):
            return batch
        if text.casefold() in {norm_key(a).casefold() for a in batch.get("aliases", [])}:
            return batch
    return None


def list_batches(
    *, entity: str | None = None, status: str | None = None,
    keyword: str | None = None,
) -> list[dict[str, Any]]:
    ensure_seed()
    rows = list(store.rows(BATCH_TABLE))
    if entity:
        code, err = normalize_entity(entity)
        if not err:
            rows = [b for b in rows if b.get("entity_code") == code]
        else:
            rows = [b for b in rows if entity in {
                b.get("entity_name"), b.get("实体"), b.get("entity_code")}]
    if status:
        rows = [b for b in rows if status in {b.get("status"), b.get("状态")}]
    if keyword:
        kw = keyword.casefold()
        rows = [b for b in rows if kw in norm_key(b.get("batch_no")).casefold()
                or kw in norm_key(b.get("title")).casefold()]
    return rows


def extract_raw_codes(payload: dict[str, Any]) -> list[Any]:
    for key in ("raw_codes", "codes"):
        value = payload.get(key)
        if isinstance(value, list) and value:
            return list(value)
    for key in ("rows", "records", "items", "data"):
        value = payload.get(key)
        if isinstance(value, list) and value:
            return list(value)
    text = payload.get("raw_codes_text") or payload.get("codes_text")
    if isinstance(text, str) and text.strip():
        return [part.strip() for part in text.replace("\n", ",").split(",") if part.strip()]
    return []


def create_batch(payload: dict[str, Any]) -> dict[str, Any]:
    ensure_seed()
    entity_value = (payload.get("entity") or payload.get("entity_code")
                    or payload.get("实体") or payload.get("实体编码")
                    or payload.get("entity_name"))
    code, err = normalize_entity(entity_value)
    if err:
        return {"ok": False, "message": err}
    source_field = normalize_source_field(
        payload.get("source_field") or payload.get("field")
        or payload.get("来源字段") or payload.get("字段") or SOURCE_FIELD)

    raw_inputs = extract_raw_codes(payload)
    if not raw_inputs:
        return {"ok": False, "message": "缺少待转换原码行：请至少提供一行地区原码（如两条 nw）"}

    rows: list[dict[str, Any]] = []
    raw_codes: list[str] = []
    for idx, item in enumerate(raw_inputs, start=1):
        if isinstance(item, dict):
            raw = norm_key(item.get("raw_code") or item.get("原码")
                           or item.get("code") or item.get("raw")
                           or item.get("地区") or item.get("source_value"))
            row = _raw_row(idx, raw)
            row_id = item.get("row_id") or item.get("id")
            if row_id is not None:
                row["row_id"] = str(row_id)
        else:
            raw = norm_key(item)
            row = _raw_row(idx, raw)
        if not raw:
            return {"ok": False, "message": f"第 {idx} 行原码为空，服务端不予受理"}
        rows.append(row)
        raw_codes.append(raw)

    table = store.rows(BATCH_TABLE)
    batch_id = max((int(b.get("id", 0)) for b in table), default=0) + 1
    entity_name = ENTITY_NAMES[code]
    batch_no = norm_key(payload.get("batch_no") or payload.get("批次号")) or (
        f"CC-REGION-{code}-{batch_id:03d}")
    title = norm_key(payload.get("title") or payload.get("批次名称")) or (
        f"{entity_name}地区清洗批次·{batch_no}")
    batch = _new_batch_record(
        batch_id=batch_id, batch_no=batch_no, title=title,
        entity_code=code, raw_codes=raw_codes, aliases=[])
    batch["source_field"] = source_field
    batch["来源字段"] = source_field
    batch["rows"] = rows
    batch["status"] = "已受理"
    batch["状态"] = "已受理"
    batch["accepted_at"] = now_iso()
    table.append(batch)
    return {"ok": True, "message": f"清洗批次 {batch_no} 已受理，共 {len(rows)} 行，尚未转换",
            "batch": batch, "entry": batch}


# ---------------------------------------------------------------------------
# 试算 / 确认 / 重算
# ---------------------------------------------------------------------------

def trial_batch(ref: Any, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    ensure_seed()
    payload = payload or {}
    batch = find_batch(ref)
    if batch is None:
        return {"ok": False, "status_code": 404,
                "message": f"清洗批次 {ref} 不存在，无法版本试算"}

    requested_version = (payload.get("version") or payload.get("trial_version")
                         or payload.get("expected_version") or payload.get("版本"))
    dataset = payload.get("dataset_code") or batch.get("dataset_code") or DATASET_CODE
    if requested_version:
        vrow = get_version(str(dataset), str(requested_version))
        if vrow is None:
            return {"ok": False,
                    "message": f"服务端校验未通过：指定码表版本 {requested_version} 不存在"}
    else:
        vrow = latest_published_version(str(dataset))

    code, err = normalize_entity(batch.get("entity_code") or batch.get("entity"))
    if err:
        return {"ok": False, "message": err}
    _, binding, berr = resolve_binding(
        code, batch.get("source_field"), batch.get("target_field"), vrow)
    if berr:
        return {"ok": False, "message": berr}

    result = _run_conversion(batch, vrow, phase="试算", binding_override=binding)
    if not result.get("ok"):
        return result

    # 已完成（已确认）批次的结果/版本必须保持可按原口径解释，试算只给只读预览，
    # 不覆盖已确认行、版本与状态；这类批次的正式复核动作是「按原口径重算」。
    if batch.get("completed") or batch.get("status") == "已确认":
        return {
            "ok": True, "read_only": True,
            "message": (f"批次已确认并锁定 {batch.get('version')} 口径；本次 {result['version']} "
                        f"试算仅为只读预览，不会改变已确认结果。请使用「按原口径重算」复核。"),
            "batch": batch, "entry": batch, "result": batch,
            "rows": result["rows"], "credentials": result["credentials"],
            "trial_version": result["version"], "version": result["version"],
            "basis": result["basis"],
        }

    token_digest = hashlib.sha256(
        f"{batch['batch_no']}|trial|{result['version']}|{now_iso()}".encode()).hexdigest()[:16]
    trial_info = {
        "token": f"TRIAL-{token_digest.upper()}",
        "version": result["version"],
        "at": now_iso(),
        "rows": result["rows"],
        "credentials": result["credentials"],
        "basis": result["basis"],
        "basis_detail": result["basis_detail"],
    }
    batch["trial"] = trial_info
    batch["trial_version"] = result["version"]
    # 把试算结果也落到批次当前行，供批次查询/页面回显；原码 raw_code 原样保留，
    # 重新试算或确认时仍以 raw_code 为唯一输入。确认后会被确认口径结果覆盖。
    batch["rows"] = result["rows"]
    batch["credentials"] = result["credentials"]
    batch["trial_basis"] = result["basis"]
    batch["status"] = "待确认"
    batch["状态"] = "待确认"
    batch["pending"] = True
    return {
        "ok": True,
        "message": f"版本试算完成：试算使用 {result['version']}，共 {len(result['rows'])} 行，"
                   f"请核对后执行确认",
        "batch": batch, "entry": batch, "result": batch,
        "rows": result["rows"], "credentials": result["credentials"],
        "trial_version": result["version"], "version": result["version"],
        "trial": trial_info, "basis": result["basis"],
    }


def confirm_batch(ref: Any, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    """执行确认：服务端重新校验并按提交时刻当前已发布版本全批统一转换。

    即使试算后码表从 v1 换到 v2，也以本次解析到的已发布版本为准，
    同时保留 trial_version 供页面辨认两版差异。
    """
    ensure_seed()
    payload = payload or {}
    batch = find_batch(ref)
    if batch is None:
        return {"ok": False, "status_code": 404,
                "message": f"清洗批次 {ref} 不存在，无法执行确认"}

    code, err = normalize_entity(batch.get("entity_code") or batch.get("entity"))
    if err:
        return {"ok": False, "message": err}

    dataset = payload.get("dataset_code") or batch.get("dataset_code") or DATASET_CODE
    # 提交时重新解析「当前已发布版本」——一次解析，全批共用
    requested = payload.get("version") or payload.get("confirm_version") or payload.get("版本")
    if requested:
        vrow = get_version(str(dataset), str(requested))
    else:
        vrow = latest_published_version(str(dataset))
    _, binding, berr = resolve_binding(
        code, batch.get("source_field"), batch.get("target_field"), vrow)
    if berr:
        return {"ok": False, "message": berr}

    # 严格模式：若调用方显式要求与试算版本一致而码表已换版，则拒绝并提示重试算
    strict = bool(payload.get("strict") or payload.get("strict_version"))
    trial_version = batch.get("trial_version") or (batch.get("trial") or {}).get("version")
    if strict and trial_version and vrow and trial_version != vrow.get("version"):
        return {
            "ok": False, "status_code": 409, "code": "VERSION_CHANGED",
            "message": (f"码表版本已从试算时的 {trial_version} 变更为 "
                        f"{vrow.get('version')}，严格模式下请重新版本试算后再确认"),
            "trial_version": trial_version, "current_version": vrow.get("version"),
        }

    result = _run_conversion(batch, vrow, phase="确认", binding_override=binding)
    if not result.get("ok"):
        return result

    actual_version = result["version"]
    version_changed = bool(trial_version and trial_version != actual_version)
    batch["rows"] = result["rows"]
    batch["credentials"] = result["credentials"]
    batch["mapping_snapshot"] = result["mapping_snapshot"]
    batch["basis"] = result["basis"]
    batch["basis_detail"] = result["basis_detail"]
    batch["version"] = actual_version
    batch["版本"] = actual_version
    batch["adopted_version"] = actual_version
    batch["采用版本"] = actual_version
    batch["confirmed_version"] = actual_version
    batch["actual_version"] = actual_version
    batch["confirmed_at"] = now_iso()
    batch["status"] = "已确认"
    batch["状态"] = "已确认"
    batch["completed"] = True
    batch["pending"] = False
    batch["abnormal"] = any(not r["matched"] for r in result["rows"])
    batch["version_changed"] = version_changed

    consumption = _upsert_consumption(batch, usage="执行确认")
    batch["consumption_id"] = consumption["id"]
    batch["consumption"] = consumption

    if version_changed:
        message = (f"执行确认完成：试算基于 {trial_version}，提交时码表已发布 "
                   f"{actual_version}，本批 {len(result['rows'])} 行统一按 "
                   f"{actual_version} 转换并关联消费记录")
    else:
        message = (f"执行确认完成：全批 {len(result['rows'])} 行统一采用 "
                   f"{actual_version}，逐行凭据与消费记录已保存")
    return {
        "ok": True, "message": message,
        "batch": batch, "entry": batch, "result": batch,
        "rows": result["rows"], "credentials": result["credentials"],
        "version": actual_version, "actual_version": actual_version,
        "confirmed_version": actual_version,
        "trial_version": trial_version, "version_changed": version_changed,
        "consumption": consumption, "basis": result["basis"],
    }


def recalculate_batch(ref: Any, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    """按原口径重算：始终使用批次确认时锁定的版本与映射快照，不跟随最新码表。"""
    ensure_seed()
    batch = find_batch(ref)
    if batch is None:
        return {"ok": False, "status_code": 404,
                "message": f"清洗批次 {ref} 不存在，无法重算"}
    pinned = batch.get("version") or batch.get("confirmed_version")
    snapshot = batch.get("mapping_snapshot")
    if not pinned or not snapshot:
        return {"ok": False,
                "message": "该批次尚未执行确认，没有锁定的原口径版本；请先版本试算并执行确认"}

    vrow = get_version(str(snapshot.get("dataset_code") or DATASET_CODE), str(pinned))
    if vrow is None:
        # 即使版本记录缺失，也允许用批次内保存的映射快照按原口径重算
        vrow = {
            "dataset_code": snapshot.get("dataset_code", DATASET_CODE),
            "dataset_name": DATASET_NAME,
            "version": pinned,
            "status": "已发布",
            "published_at": None,
            "bindings": [],
        }
    binding = {
        "rule_id": snapshot.get("rule_id"),
        "entity_code": snapshot.get("entity_code"),
        "entity_name": ENTITY_NAMES.get(snapshot.get("entity_code"), ""),
        "source_field": snapshot.get("source_field", SOURCE_FIELD),
        "target_field": snapshot.get("target_field", TARGET_FIELD),
        "mapping": snapshot.get("mapping", {}),
    }
    result = _run_conversion(batch, vrow, phase="重算", binding_override=binding)
    if not result.get("ok"):
        return result

    history = batch.setdefault("recalc_history", [])
    history.append({
        "at": now_iso(),
        "version": pinned,
        "row_count": len(result["rows"]),
        "credentials": result["credentials"],
    })
    batch["recalc_count"] = int(batch.get("recalc_count", 0)) + 1
    # 重算结果覆盖展示行，但原码与版本保持不变
    batch["rows"] = result["rows"]
    batch["credentials"] = result["credentials"]
    batch["last_recalc_at"] = now_iso()

    consumption = None
    if batch.get("consumption_id") is not None:
        consumption = find_consumption(batch["consumption_id"])
        if consumption is not None:
            consumption["last_recalc_at"] = batch["last_recalc_at"]
            consumption["recalc_count"] = batch["recalc_count"]
    else:
        consumption = _upsert_consumption(batch, usage="重算")
        batch["consumption_id"] = consumption["id"]

    return {
        "ok": True,
        "message": f"已按原口径 {pinned} 重算完成：{len(result['rows'])} 行仍按确认时版本解释",
        "batch": batch, "entry": batch, "result": batch,
        "rows": result["rows"], "credentials": result["credentials"],
        "version": pinned, "recalculated_version": pinned,
        "consumption": consumption,
    }


# ---------------------------------------------------------------------------
# 参考数据消费记录
# ---------------------------------------------------------------------------

def _upsert_consumption(batch: dict[str, Any], *, usage: str) -> dict[str, Any]:
    table = store.rows(CONSUMPTION_TABLE)
    existing = None
    cid = batch.get("consumption_id")
    if cid is not None:
        existing = find_consumption(cid)
    if existing is None:
        for row in table:
            if row.get("batch_id") == batch.get("id"):
                existing = row
                break
    if existing is None:
        cid = max((int(r.get("id", 0)) for r in table), default=0) + 1
        existing = {"id": cid}
        table.append(existing)
    existing.update({
        "dataset_code": batch.get("dataset_code", DATASET_CODE),
        "dataset_name": DATASET_NAME,
        "version": batch.get("version") or batch.get("actual_version"),
        "entity_code": batch.get("entity_code"),
        "entity_name": batch.get("entity_name") or ENTITY_NAMES.get(batch.get("entity_code")),
        "source_field": batch.get("source_field", SOURCE_FIELD),
        "target_field": batch.get("target_field", TARGET_FIELD),
        "batch_id": batch.get("id"),
        "batch_no": batch.get("batch_no"),
        "row_count": len(batch.get("rows") or []),
        "usage": usage,
        "consumed_at": now_iso(),
        "operator": "数据管理员",
        "status": "已关联",
        "batch_status": batch.get("status"),
    })
    return existing


def find_consumption(ref: Any) -> dict[str, Any] | None:
    ensure_seed()
    text = norm_key(ref)
    for row in store.rows(CONSUMPTION_TABLE):
        if text == str(row.get("id")):
            return row
        if text.casefold() == norm_key(row.get("batch_no")).casefold():
            return row
        if text == str(row.get("batch_id")):
            return row
    return None


def list_consumptions(
    *, dataset_code: str | None = None, version: str | None = None,
    batch_ref: Any = None,
) -> list[dict[str, Any]]:
    ensure_seed()
    rows = list(store.rows(CONSUMPTION_TABLE))
    if dataset_code:
        rows = [r for r in rows if r.get("dataset_code") == dataset_code]
    if version:
        rows = [r for r in rows if r.get("version") == version]
    if batch_ref is not None and norm_key(batch_ref):
        batch = find_batch(batch_ref)
        bid = batch.get("id") if batch else batch_ref
        rows = [r for r in rows if str(r.get("batch_id")) == str(bid)
                or norm_key(r.get("batch_no")).casefold() == norm_key(batch_ref).casefold()]
    return rows


def add_binding(payload: dict[str, Any]) -> dict[str, Any]:
    """供接口/测试新增「实体 + 字段」绑定映射，写入指定（默认最新草稿）版本。"""
    ensure_seed()
    code, err = normalize_entity(
        payload.get("entity") or payload.get("entity_code") or payload.get("实体"))
    if err:
        return {"ok": False, "message": err}
    version_str = payload.get("version")
    if version_str:
        vrow = get_version(payload.get("dataset_code", DATASET_CODE), str(version_str))
    else:
        drafts = [r for r in store.rows(VERSION_TABLE) if r.get("status") == "草稿"]
        vrow = max(drafts, key=lambda r: r.get("id", 0)) if drafts else latest_published_version()
    if vrow is None:
        return {"ok": False, "message": "没有可写入映射的码表版本"}

    mapping = payload.get("mapping") or payload.get("mappings")
    if isinstance(mapping, str):
        parsed: dict[str, str] = {}
        for pair in mapping.replace("\n", ",").split(","):
            if "=" in pair:
                k, v = pair.split("=", 1)
                parsed[k.strip()] = v.strip()
        mapping = parsed
    if not isinstance(mapping, dict) or not mapping:
        items = payload.get("items") or payload.get("码值条目")
        if isinstance(items, str):
            mapping = {}
            for pair in items.split(","):
                if "=" in pair:
                    k, v = pair.split("=", 1)
                    mapping[k.strip()] = v.strip()
    if not mapping:
        return {"ok": False, "message": "缺少映射内容 mapping，例如 {\"nw\": \"NW-09\"}"}

    source_field = normalize_source_field(
        payload.get("source_field") or payload.get("来源字段") or SOURCE_FIELD)
    target_field = norm_key(payload.get("target_field") or payload.get("目标字段")) or TARGET_FIELD
    binding = {
        "rule_id": payload.get("rule_id") or (
            f"MAP-{code}-{source_field}-{vrow.get('version')}-"
            f"{len(vrow.get('bindings', [])) + 1}"),
        "entity_code": code,
        "entity_name": ENTITY_NAMES.get(code, code),
        "source_field": source_field,
        "target_field": target_field,
        "mapping": {str(k): str(v) for k, v in mapping.items()},
    }
    vrow.setdefault("bindings", []).append(binding)
    return {"ok": True, "message": "绑定映射已写入码表版本 " + str(vrow.get("version")),
            "binding": binding, "version": vrow.get("version")}


def reset_demo() -> dict[str, Any]:
    global SEEDED
    SEEDED = False
    ensure_seed(force=True)
    return {"ok": True, "message": "演示数据已重置为初始场景"}


ensure_seed()
