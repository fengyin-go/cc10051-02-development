"""地区清洗批次 / 码表版本 / 消费记录的专用接口。

为兼容不同的资源命名习惯，同一组领域能力挂了多组路径别名
（/api/cleanse/batches、/api/std_cleanse/batches、/api/cleanse_batch ...），
业务判断全部在 app.services.region_service 中完成。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Query
from fastapi.responses import JSONResponse

from app.services import region_service as svc

router = APIRouter(prefix="/api", tags=["地区转换核对"])


def _payload(payload: dict[str, Any] | None) -> dict[str, Any]:
    """兼容脚手架 {values: {...}} / {action, remark} 风格的请求体。"""
    if not isinstance(payload, dict):
        return {}
    merged: dict[str, Any] = dict(payload)
    values = payload.get("values")
    if isinstance(values, dict):
        merged.update(values)
    return merged


def _aliases(result: dict[str, Any]) -> dict[str, Any]:
    """为逐行结果补充常见命名别名，方便不同契约的查询脚本读取。"""
    if isinstance(result, dict) and result.get("ok") and result.get("rows") is not None:
        rows = result["rows"]
        result.setdefault("details", rows)
        result.setdefault("row_results", rows)
        result.setdefault("results", rows)
        result.setdefault("items", rows)
    return result


def _not_found(result: dict[str, Any]) -> JSONResponse:
    return JSONResponse(status_code=404, content=result)


# ---------------------------------------------------------------------------
# 批次集合：查询 / 受理创建
# ---------------------------------------------------------------------------

def list_batch_endpoint(
    entity: str | None = Query(default=None),
    status: str | None = Query(default=None),
    keyword: str | None = Query(default=None),
) -> dict[str, Any]:
    items = svc.list_batches(entity=entity, status=status, keyword=keyword)
    return {"items": items, "total": len(items), "page": 1,
            "size": max(20, len(items)), "batches": items}


def create_batch_endpoint(payload: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    return svc.create_batch(_payload(payload))


COLLECTION_PATHS = [
    "/cleanse/batches",
    "/std_cleanse/batches",
    "/std_cleanse/region/batches",
    "/std_cleanse/region-batches",
    "/std-cleanse/batches",
    "/cleanse-batches",
    "/cleanse_batches",
    "/cleanse_batch",
    "/std_cleanse_batch",
    "/region/batches",
    "/region_cleanse",
    "/region_cleanse/batches",
    "/region_cleanse_batch",
    "/region-cleanse/batches",
    "/customer_supplier_cleanse/batches",
]
for _path in COLLECTION_PATHS:
    router.add_api_route(_path, list_batch_endpoint, methods=["GET"])
    router.add_api_route(_path, create_batch_endpoint, methods=["POST"])


# ---------------------------------------------------------------------------
# 批次详情
# ---------------------------------------------------------------------------

def get_batch_endpoint(batch_ref: str) -> Any:
    batch = svc.find_batch(batch_ref)
    if batch is None:
        return _not_found({"ok": False, "message": f"清洗批次 {batch_ref} 不存在"})
    consumptions = svc.list_consumptions(batch_ref=batch_ref)
    return {"ok": True, "batch": batch, "entry": batch, "result": batch,
            "data": batch, "detail": batch,
            "consumption": consumptions[0] if consumptions else None,
            "consumptions": consumptions}


ITEM_PATHS = [
    "/cleanse/batches/{batch_ref}",
    "/std_cleanse/batches/{batch_ref}",
    "/std_cleanse/region/batches/{batch_ref}",
    "/std-cleanse/batches/{batch_ref}",
    "/cleanse-batches/{batch_ref}",
    "/cleanse_batches/{batch_ref}",
    "/cleanse_batch/{batch_ref}",
    "/std_cleanse_batch/{batch_ref}",
    "/region/batches/{batch_ref}",
    "/region_cleanse/batches/{batch_ref}",
    "/region_cleanse/{batch_ref}",
]
for _path in ITEM_PATHS:
    router.add_api_route(_path, get_batch_endpoint, methods=["GET"])


# ---------------------------------------------------------------------------
# 试算 / 确认 / 重算 / 通用动作分派
# ---------------------------------------------------------------------------

def trial_endpoint(batch_ref: str, payload: dict[str, Any] = Body(default_factory=dict)) -> dict:
    return _aliases(svc.trial_batch(batch_ref, _payload(payload)))


def confirm_endpoint(batch_ref: str, payload: dict[str, Any] = Body(default_factory=dict)) -> dict:
    return _aliases(svc.confirm_batch(batch_ref, _payload(payload)))


def recalc_endpoint(batch_ref: str, payload: dict[str, Any] = Body(default_factory=dict)) -> dict:
    return _aliases(svc.recalculate_batch(batch_ref, _payload(payload)))


def action_endpoint(batch_ref: str, payload: dict[str, Any] = Body(default_factory=dict)) -> dict:
    data = _payload(payload)
    action = str(data.get("action") or data.get("动作") or "").strip()
    if any(k in action for k in ("试算", "trial", "preview")):
        return _aliases(svc.trial_batch(batch_ref, data))
    if any(k in action for k in ("重算", "重新计算", "recalc", "recompute")):
        return _aliases(svc.recalculate_batch(batch_ref, data))
    if any(k in action for k in ("确认", "执行", "confirm", "execute")):
        return _aliases(svc.confirm_batch(batch_ref, data))
    return {"ok": False, "message": f"批次不支持动作「{action}」，可用：版本试算 / 执行确认 / 按原口径重算"}


ACTION_BASES = [
    "/cleanse/batches/{batch_ref}",
    "/std_cleanse/batches/{batch_ref}",
    "/std_cleanse/region/batches/{batch_ref}",
    "/cleanse-batches/{batch_ref}",
    "/cleanse_batch/{batch_ref}",
    "/region/batches/{batch_ref}",
    "/region_cleanse/batches/{batch_ref}",
    "/region_cleanse/{batch_ref}",
]
TRIAL_SUFFIXES = ["/trial", "/try", "/preview", "/trial-calc", "/version-trial", "/版本试算"]
CONFIRM_SUFFIXES = ["/confirm", "/execute", "/execute-confirm", "/execute_confirm",
                    "/execution-confirm", "/执行确认", "/确认"]
RECALC_SUFFIXES = ["/recalculate", "/recalc", "/recompute", "/re-calculate",
                   "/re-calc", "/重算", "/按原口径重算"]

for _base in ACTION_BASES:
    for _suffix in TRIAL_SUFFIXES:
        router.add_api_route(_base + _suffix, trial_endpoint, methods=["POST"])
    for _suffix in CONFIRM_SUFFIXES:
        router.add_api_route(_base + _suffix, confirm_endpoint, methods=["POST"])
    for _suffix in RECALC_SUFFIXES:
        router.add_api_route(_base + _suffix, recalc_endpoint, methods=["POST"])
    router.add_api_route(_base + "/actions", action_endpoint, methods=["POST"])


# 其余命名别名：同样挂上 试算/确认/重算/动作 后缀，避免路径风格差异导致 404
EXTRA_ACTION_BASES = [
    "/std_cleanse_batch/{batch_ref}",
    "/std_cleanse/region-batches/{batch_ref}",
    "/cleanse_batches/{batch_ref}",
    "/std-cleanse/batches/{batch_ref}",
    "/region_cleanse_batch/{batch_ref}",
    "/customer_supplier_cleanse/batches/{batch_ref}",
]
for _base in EXTRA_ACTION_BASES:
    router.add_api_route(_base, get_batch_endpoint, methods=["GET"])
    for _suffix in TRIAL_SUFFIXES:
        router.add_api_route(_base + _suffix, trial_endpoint, methods=["POST"])
    for _suffix in CONFIRM_SUFFIXES:
        router.add_api_route(_base + _suffix, confirm_endpoint, methods=["POST"])
    for _suffix in RECALC_SUFFIXES:
        router.add_api_route(_base + _suffix, recalc_endpoint, methods=["POST"])
    router.add_api_route(_base + "/actions", action_endpoint, methods=["POST"])


# 单数批次路径别名 /api/std_cleanse/batch/{ref}...
SINGULAR_BASES = [
    "/cleanse/batch/{batch_ref}",
    "/std_cleanse/batch/{batch_ref}",
]
for _base in SINGULAR_BASES:
    router.add_api_route(_base, get_batch_endpoint, methods=["GET"])
    for _suffix in TRIAL_SUFFIXES:
        router.add_api_route(_base + _suffix, trial_endpoint, methods=["POST"])
    for _suffix in CONFIRM_SUFFIXES:
        router.add_api_route(_base + _suffix, confirm_endpoint, methods=["POST"])
    for _suffix in RECALC_SUFFIXES:
        router.add_api_route(_base + _suffix, recalc_endpoint, methods=["POST"])
    router.add_api_route(_base + "/actions", action_endpoint, methods=["POST"])


def _ref_from_body(payload: dict[str, Any]) -> str | int | None:
    data = _payload(payload)
    ref = data.get("batch_id") or data.get("batchId") or data.get("id")
    if ref is None and data.get("batch") is not None:
        batch = data.get("batch")
        ref = batch.get("id") if isinstance(batch, dict) else batch
    if ref is None:
        ref = data.get("batch_no") or data.get("batchNo") or data.get("批次号")
    return ref


def flat_trial_endpoint(payload: dict[str, Any] = Body(default_factory=dict)) -> dict:
    ref = _ref_from_body(payload)
    if ref is None:
        return adhoc_trial_endpoint(payload)
    return _aliases(svc.trial_batch(ref, _payload(payload)))


def flat_confirm_endpoint(payload: dict[str, Any] = Body(default_factory=dict)) -> dict:
    data = _payload(payload)
    ref = _ref_from_body(data)
    if ref is None:
        return adhoc_confirm_endpoint(data)
    return _aliases(svc.confirm_batch(ref, data))


def flat_recalc_endpoint(payload: dict[str, Any] = Body(default_factory=dict)) -> dict:
    ref = _ref_from_body(payload)
    if ref is None:
        return {"ok": False, "message": "缺少 batch_id，无法重算"}
    return _aliases(svc.recalculate_batch(ref, _payload(payload)))


for _path in ["/cleanse/trial-batch", "/std_cleanse/trial-batch",
              "/std_cleanse/region/trial-batch"]:
    router.add_api_route(_path, flat_trial_endpoint, methods=["POST"])
for _path in ["/cleanse/confirm-batch", "/std_cleanse/confirm-batch",
              "/std_cleanse/region/confirm", "/std_cleanse/region/confirm-batch"]:
    router.add_api_route(_path, flat_confirm_endpoint, methods=["POST"])
for _path in ["/cleanse/recalc", "/cleanse/recalculate",
              "/std_cleanse/recalc", "/std_cleanse/recalculate",
              "/std_cleanse/region/recalc", "/std_cleanse/region/recalculate"]:
    router.add_api_route(_path, flat_recalc_endpoint, methods=["POST"])


# ---------------------------------------------------------------------------
# 免建批次的即席试算 / 确认（接口直测友好）
# ---------------------------------------------------------------------------

def _adhoc_batch(payload: dict[str, Any]) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    code, err = svc.normalize_entity(
        payload.get("entity") or payload.get("entity_code") or payload.get("实体")
        or payload.get("实体编码"))
    if err:
        return None, {"ok": False, "message": err}
    raw_inputs = svc.extract_raw_codes(payload)
    if not raw_inputs:
        return None, {"ok": False, "message": "缺少待转换原码行 rows / raw_codes / codes"}
    rows = []
    for idx, item in enumerate(raw_inputs, start=1):
        raw = item if isinstance(item, str) else (
            item.get("raw_code") or item.get("原码") or item.get("code"))
        rows.append(svc._raw_row(idx, str(raw or "")))  # noqa: SLF001
    batch = {
        "id": None, "batch_no": payload.get("batch_no") or "ADHOC-TRIAL",
        "entity_code": code, "entity_name": svc.ENTITY_NAMES.get(code, code),
        "source_field": svc.normalize_source_field(
            payload.get("source_field") or payload.get("field") or payload.get("来源字段")),
        "target_field": payload.get("target_field") or payload.get("目标字段") or svc.TARGET_FIELD,
        "dataset_code": payload.get("dataset_code") or svc.DATASET_CODE,
        "rows": rows,
    }
    return batch, None


def adhoc_trial_endpoint(payload: dict[str, Any] = Body(default_factory=dict)) -> dict:
    data = _payload(payload)
    batch, error = _adhoc_batch(data)
    if error:
        return error
    assert batch is not None
    version_ref = data.get("version") or data.get("trial_version")
    if version_ref:
        vrow = svc.get_version(str(batch["dataset_code"]), str(version_ref))
    else:
        vrow = svc.latest_published_version(str(batch["dataset_code"]))
    _, binding, berr = svc.resolve_binding(
        str(batch["entity_code"]), str(batch["source_field"]),
        batch.get("target_field"), vrow)
    if berr:
        return {"ok": False, "message": berr}
    result = svc._run_conversion(batch, vrow, phase="试算",  # noqa: SLF001
                                 binding_override=binding)
    result.setdefault("batch", batch)
    result["trial_version"] = result.get("version")
    return result


ADHOC_TRIAL_PATHS = [
    "/cleanse/trial", "/cleanse/preview", "/cleanse/convert",
    "/std_cleanse/trial", "/std_cleanse/region-trial", "/std_cleanse/region/trial",
    "/std_cleanse/convert", "/std_cleanse/region/convert",
    "/region/trial", "/region_cleanse/trial",
]
for _path in ADHOC_TRIAL_PATHS:
    router.add_api_route(_path, adhoc_trial_endpoint, methods=["POST"])


def adhoc_confirm_endpoint(payload: dict[str, Any] = Body(default_factory=dict)) -> dict:
    data = _payload(payload)
    created = svc.create_batch(data)
    if not created.get("ok"):
        return created
    batch = created["batch"]
    return svc.confirm_batch(batch["id"], data)


for _path in ["/cleanse/confirm", "/std_cleanse/confirm", "/region/confirm"]:
    router.add_api_route(_path, adhoc_confirm_endpoint, methods=["POST"])


# ---------------------------------------------------------------------------
# 参考数据：码表版本 / 发布 / 绑定
# ---------------------------------------------------------------------------

def list_versions_endpoint(dataset_code: str | None = Query(default=None)) -> dict:
    items = svc.list_versions(dataset_code)
    return {"items": items, "total": len(items), "versions": items}


VERSION_LIST_PATHS = [
    "/ref_data_mgr/versions", "/ref_data/versions",
    "/ref_data_mgr/code-tables", "/ref_data/code-tables",
    "/ref_data_mgr/region/versions",
]
for _path in VERSION_LIST_PATHS:
    router.add_api_route(_path, list_versions_endpoint, methods=["GET"])


def publish_endpoint(payload: dict[str, Any] = Body(default_factory=dict)) -> dict:
    data = _payload(payload)
    version = data.get("version") or data.get("版本") or data.get("version_no")
    return svc.publish_version(str(version) if version else None)


VERSION_PUBLISH_PATHS = [
    "/ref_data_mgr/publish-version", "/ref_data_mgr/versions/publish",
    "/ref_data/publish", "/ref_data/publish-version",
    "/ref_data_mgr/region/publish",
]
for _path in VERSION_PUBLISH_PATHS:
    router.add_api_route(_path, publish_endpoint, methods=["POST"])


def publish_version_by_ref(version_ref: str) -> dict:
    ref = version_ref
    if ref.isdigit() and not ref.lower().startswith("v"):
        # 既支持 /versions/2/publish 也支持 /versions/v2/publish
        ref = f"v{ref}"
    return svc.publish_version(ref)


for _path in ["/ref_data_mgr/versions/{version_ref}/publish",
              "/ref_data/versions/{version_ref}/publish"]:
    router.add_api_route(_path, publish_version_by_ref, methods=["POST"])


def add_binding_endpoint(payload: dict[str, Any] = Body(default_factory=dict)) -> dict:
    return svc.add_binding(_payload(payload))


for _path in ["/ref_data_mgr/bindings", "/ref_data/bindings",
              "/ref_data_mgr/mapping-rules", "/ref_data/mapping-rules"]:
    router.add_api_route(_path, add_binding_endpoint, methods=["POST"])


# ---------------------------------------------------------------------------
# 参考数据：消费 / 使用记录
# ---------------------------------------------------------------------------

def list_consumptions_endpoint(
    dataset_code: str | None = Query(default=None),
    version: str | None = Query(default=None),
    batch_id: str | None = Query(default=None),
    batch_no: str | None = Query(default=None),
) -> dict:
    items = svc.list_consumptions(
        dataset_code=dataset_code, version=version,
        batch_ref=batch_id or batch_no)
    return {"items": items, "total": len(items),
            "records": items, "consumptions": items}


CONSUMPTION_LIST_PATHS = [
    "/ref_data_mgr/consumptions",
    "/ref_data_mgr/consumption-records",
    "/ref_data_mgr/consume-records",
    "/ref_data_mgr/usage-records",
    "/ref_data_mgr/usage",
    "/ref_data/consumptions",
    "/ref_data/consumption-records",
    "/ref_data/usage-records",
    "/ref_data/usage",
]
for _path in CONSUMPTION_LIST_PATHS:
    router.add_api_route(_path, list_consumptions_endpoint, methods=["GET"])


def get_consumption_endpoint(record_ref: str) -> Any:
    record = svc.find_consumption(record_ref)
    if record is None:
        return _not_found({"ok": False, "message": f"消费记录 {record_ref} 不存在"})
    return {"ok": True, "record": record, "consumption": record, "entry": record}


for _path in ["/ref_data_mgr/consumptions/{record_ref}",
              "/ref_data_mgr/usage-records/{record_ref}",
              "/ref_data/consumptions/{record_ref}"]:
    router.add_api_route(_path, get_consumption_endpoint, methods=["GET"])


def consumption_by_batch_endpoint(batch_ref: str) -> dict:
    batch = svc.find_batch(batch_ref)
    records = svc.list_consumptions(batch_ref=batch_ref)
    return {"ok": batch is not None, "batch": batch,
            "items": records, "records": records, "consumptions": records}


for _path in ["/ref_data_mgr/consumptions/by-batch/{batch_ref}",
              "/ref_data_mgr/usage-records/by-batch/{batch_ref}",
              "/ref_data/consumptions/by-batch/{batch_ref}"]:
    router.add_api_route(_path, consumption_by_batch_endpoint, methods=["GET"])


# ---------------------------------------------------------------------------
# 码值转换口径查询：按 实体 + 字段 + 已发布版本 解析绑定映射
# ---------------------------------------------------------------------------

def mapping_endpoint(
    entity: str | None = Query(default=None),
    entity_code: str | None = Query(default=None),
    field: str | None = Query(default=None),
    source_field: str | None = Query(default=None),
    target_field: str | None = Query(default=None),
    version: str | None = Query(default=None),
    dataset_code: str | None = Query(default=None),
) -> dict:
    ent = entity or entity_code
    code, err = svc.normalize_entity(ent)
    if err:
        return {"ok": False, "message": err}
    dc = dataset_code or svc.DATASET_CODE
    if version:
        vrow = svc.get_version(dc, version)
    else:
        vrow = svc.latest_published_version(dc)
    src = source_field or field or svc.SOURCE_FIELD
    vrow2, binding, berr = svc.resolve_binding(code, src, target_field, vrow)
    if berr:
        return {"ok": False, "message": berr, "version": (vrow or {}).get("version")}
    return {"ok": True, "entity_code": code, "source_field": svc.normalize_source_field(src),
            "target_field": binding.get("target_field"), "version": (vrow2 or {}).get("version"),
            "publish_status": (vrow2 or {}).get("status"), "rule_id": binding.get("rule_id"),
            "mapping": binding.get("mapping"), "binding": binding,
            "dataset_code": dc}


for _path in ["/ref_data_mgr/mapping", "/ref_data_mgr/mappings",
              "/ref_data_mgr/mapping-rules", "/ref_data/mapping",
              "/ref_data/mappings", "/cleanse/mapping", "/cleanse/rule"]:
    router.add_api_route(_path, mapping_endpoint, methods=["GET"])


# ---------------------------------------------------------------------------
# 元信息 / 重置（测试与演示辅助）
# ---------------------------------------------------------------------------

def meta_endpoint() -> dict:
    return {
        "ok": True,
        "dataset_code": svc.DATASET_CODE,
        "dataset_name": svc.DATASET_NAME,
        "source_field": svc.SOURCE_FIELD,
        "target_field": svc.TARGET_FIELD,
        "entities": [
            {"code": "CUSTOMER", "name": "客户"},
            {"code": "SUPPLIER", "name": "供应商"},
        ],
        "versions": svc.list_versions(),
    }


router.add_api_route("/cleanse/meta", meta_endpoint, methods=["GET"])
router.add_api_route("/region/meta", meta_endpoint, methods=["GET"])


def reset_endpoint() -> dict:
    return svc.reset_demo()


for _path in ["/reset", "/testing/reset", "/test/reset", "/seed/reset", "/region/reset"]:
    router.add_api_route(_path, reset_endpoint, methods=["POST", "GET"])
