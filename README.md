# 主数据治理与参考数据管理平台

覆盖主数据抽取、标准化清洗、去重合并、金记录发布与下游订阅分发的治理平台

这是一个前后端分离的管理平台：前端 Vue 3 + Vite + TypeScript，后端 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8021/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5201/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8021`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 源系统登记 | `source_system` | 源系统 | 系统标识、系统名称、数据域 |
| 主数据实体 | `entity_model` | 实体定义 | 实体编码、实体名称、唯一键规则 |
| 记录抽取作业 | `record_extract` | 抽取作业 | 作业名称、源系统、实体编码 |
| 标准化清洗 | `std_cleanse` | 清洗规则 | 规则名称、实体编码、清洗阶段 |
| 重复检测器 | `dup_detect` | 检测结果 | 检测批次、实体编码、候选组数 |
| 金记录合并 | `golden_merge` | 合并任务 | 合并任务、实体编码、候选组 |
| 金记录发布 | `golden_publish` | 发布批次 | 发布批次、实体编码、金记录数 |
| 下游订阅方 | `subscriber_mgr` | 订阅方 | 订阅方标识、订阅实体、分发格式 |
| 分发任务 | `dist_task` | 分发批次 | 分发批次、订阅方、记录范围 |
| 血缘关系图 | `lineage_graph` | 血缘边 | 血缘边标识、上游节点、下游节点 |
| 质量规则库 | `quality_rule` | 质量规则 | 规则名称、实体编码、检查维度 |
| 质量报告 | `quality_result` | 质量结果 | 报告批次、实体编码、检查总数 |
| 合并复核队列 | `merge_review` | 复核记录 | 记录编号、候选组、复核结论 |
| 版本回滚器 | `version_rollback` | 回滚任务 | 回滚任务、目标版本、回滚原因 |
| 同步游标 | `sync_cursor` | 游标记录 | 源系统、实体编码、游标值 |
| 标识交叉映射 | `id_cross_map` | 交叉映射 | 映射批次、源系统标识、金记录标识 |
| 分发回执中心 | `dist_receipt` | 回执记录 | 回执编号、分发批次、订阅方 |
| 实体变更审批 | `model_change` | 变更单 | 变更单号、实体编码、变更内容 |
| 治理看板数据 | `stats_overview` | 统计快照 | 统计时间、实体编码、金记录数 |
| 参考数据管理 | `ref_data_mgr` | 参考数据集 | 数据集编码、数据集名称、码值条目 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 每个模块仍保留独立`backend/app/services/<模块>.py`；纯前端保留
  `frontend/src/domain/<模块>.ts`，用于承载真实业务差异并维持36题位容量。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

领域：数据工程
子方向：数仓与数据湖

## 地区字段转换核对（客户 / 供应商）

标准化清洗页顶部新增「按地区字段发起转换核对」，参考数据管理页提供
「码表版本发布 · 消费 / 使用记录」。口径由 **实体 + 来源/目标字段 + 已发布码表版本**
唯一确定；客户与供应商即使原码相同（如 `nw`），也只走各自实体绑定的映射。

内置场景数据：

- 地区码表 `REF_REGION`：`v1` 已发布（客户 `nw → NW-01`），`v2` 草稿待发布（`nw → NW-02`）。
- `CC-REGION-CUST-V1`：上一份 v1 已确认批次（两条 `nw` → `NW-01`），可「按原口径重算」。
- `CC-REGION-CUST-NEW` / `CC-REGION-SUP-NEW`：已受理待转换批次（各两条 `nw`）。

批次一次执行只解析一次版本，保证全批同一版本；未匹配行保留原码并写异常原因；
每行返回 `credential` 转换凭据与 `basis` 依据；确认后在参考数据管理生成/更新按批次
唯一的消费记录（版本与批次实际采用版本一致）。试算后若码表换版，详情会同时展示
「试算版本」与「提交实际使用版本」并给出换版提示。

常用接口（同一能力提供 `/api/cleanse/...`、`/api/std_cleanse/batches/...` 等别名）：

```text
GET  /api/cleanse/batches                 批次列表（?entity=&status=）
POST /api/cleanse/batches                 受理批次 {entity, source_field, raw_codes}
GET  /api/cleanse/batches/{id|batch_no|alias}   按批次查询（原码/结果/凭据/版本）
POST /api/cleanse/batches/{ref}/trial      版本试算
POST /api/cleanse/batches/{ref}/confirm    执行确认（服务端重校验并按当前已发布版本统一转换）
POST /api/cleanse/batches/{ref}/recalculate 按确认时锁定的原口径版本重算
POST /api/cleanse/trial                    免建批次即席试算
GET  /api/ref_data_mgr/versions            码表版本
POST /api/ref_data_mgr/publish-version     发布版本（不传 version 则发布下一草稿，幂等）
GET  /api/ref_data_mgr/consumptions?batch_id=  消费/使用记录
GET  /api/ref_data_mgr/mapping?entity=客户&version=v2  查询转换口径
POST /api/reset                            恢复上述内置场景
```

前端从「使用记录 → 查看清洗批次」会跳转 `/std_cleanse?batch=<id>`，
由服务端数据恢复目标字段、两行原码与版本（另用 sessionStorage 兜底）。
