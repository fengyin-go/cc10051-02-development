"""把地区转换领域的新表暴露成通用资源（只读为主），兼容按模块 key 查询的契约。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class RefConsumptionService(BaseModuleService):
    MODULE = "ref_consumption"
    ENTITY = "码表消费记录"
    LIST_FIELDS = ["dataset_code", "version", "entity_code", "batch_no", "batch_id"]
    REQUIRED_FIELDS: list[str] = []
    STATUS_ORDER = ["已关联"]
    ACTION_RULES: dict[str, str] = {}


class ConsumptionRecordService(RefConsumptionService):
    # 模块 key 不同，但读取同一张消费记录表
    MODULE = "ref_consumption"


class RefUsageRecordService(RefConsumptionService):
    MODULE = "ref_consumption"


class RefCodeVersionService(BaseModuleService):
    MODULE = "ref_code_version"
    ENTITY = "参考码表版本"
    LIST_FIELDS = ["dataset_code", "version", "status"]
    REQUIRED_FIELDS: list[str] = []
    STATUS_ORDER = ["草稿", "已发布", "已废弃"]
    ACTION_RULES = {"发布版本": "已发布", "发布数据集": "已发布"}

    def run_action(self, entry_id: int, action: str):  # type: ignore[override]
        from app.services import region_service
        row = self.get_entry(entry_id)
        if row is not None and action in self.ACTION_RULES:
            result = region_service.publish_version(str(row.get("version")))
            if result.get("ok"):
                return self.get_entry(entry_id), str(result.get("message"))
            return None, str(result.get("message"))
        return super().run_action(entry_id, action)


class CleanseBatchResourceService(BaseModuleService):
    """通用资源视角的批次；真正的试算/确认逻辑走 region 专用路由。"""
    MODULE = "cleanse_batch"
    ENTITY = "地区清洗批次"
    LIST_FIELDS = ["batch_no", "entity_code", "entity_name", "status", "version"]
    REQUIRED_FIELDS: list[str] = []
    STATUS_ORDER = ["已受理", "待确认", "已确认"]
    ACTION_RULES = {"版本试算": "待确认", "执行确认": "已确认"}
