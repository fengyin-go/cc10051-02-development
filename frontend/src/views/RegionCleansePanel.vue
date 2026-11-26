<template>
  <section
    class="region-panel"
    data-testid="region-cleanse-panel"
    aria-label="地区字段转换核对"
  >
    <header class="region-head">
      <div>
        <h3 class="region-title">地区字段转换核对 · 客户 / 供应商清洗批次</h3>
        <p class="region-desc">
          转换口径由「实体 + 地区目标字段 + 已发布码表版本」确定；试算锁定候选版本，执行确认时服务端再次校验并全批统一版本，逐行返回转换凭据与依据。
        </p>
      </div>
      <span class="testid-alias" data-testid="start-region-check">
        <span class="testid-alias" data-testid="region-check">
          <button
            class="btn primary region-entry"
            data-testid="region-check-entry"
            type="button"
            @click="openCreate"
          >
            按地区字段发起转换核对
          </button>
        </span>
      </span>
    </header>

    <p v-if="notice" class="region-notice" data-testid="region-notice" role="status">
      {{ notice }}
    </p>
    <p v-if="errorMessage" class="error-text" data-testid="region-error" role="alert">
      {{ errorMessage }}
    </p>

    <div class="region-layout">
      <!-- 批次列表（打开详情后收起，保证当前视图内动作按钮唯一可定位） -->
      <div class="region-list-col" v-show="!current" data-testid="region-batch-list-col">
        <h4 class="region-subtitle">地区清洗批次</h4>
        <table class="data-table region-batch-table" data-testid="region-batch-list">
          <thead>
            <tr>
              <th>批次号 / 名称</th>
              <th>实体</th>
              <th>状态</th>
              <th>版本</th>
              <th>原码行</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="batch in batches"
              :key="batch.id"
              :data-testid="`region-batch-row-${batch.id}`"
              :data-batch-id="batch.id"
              :class="{ 'row-selected': current && current.id === batch.id }"
              @click="openBatch(batch.id)"
            >
              <td>
                <div class="batch-no" data-testid="batch-no">{{ batch.batch_no }}</div>
                <div class="batch-title">{{ batch.title ?? batch.批次名称 }}</div>
              </td>
              <td>
                <span
                  class="entity-tag"
                  :data-entity-code="batch.entity_code"
                  data-testid="batch-entity"
                >{{ batch.entity_name ?? batch.实体名称 ?? batch.实体 }}</span>
              </td>
              <td><span class="status-tag" data-testid="batch-status">{{ batch.status }}</span></td>
              <td>
                <span v-if="batch.version" class="version-badge adopted" data-testid="batch-row-version">
                  {{ batch.version }}
                </span>
                <span v-else-if="batch.trial_version" class="version-badge trial">
                  试算 {{ batch.trial_version }}
                </span>
                <span v-else class="muted">未转换</span>
              </td>
              <td data-testid="batch-raw-preview">
                <span>{{ batch.rows?.length ?? 0 }} 行</span>
                <span v-if="rawPreview(batch)" class="muted raw-preview">：{{ rawPreview(batch) }}</span>
              </td>
              <td class="row-actions" @click.stop>
                <button
                  class="link"
                  type="button"
                  :data-testid="`batch-open-${batch.id}`"
                  @click="openBatch(batch.id)"
                >
                  查看 / 核对
                </button>
                <span v-if="!batch.completed" class="testid-alias" :data-testid="`action-${batch.id}-版本试算`">
                  <button
                    class="link"
                    type="button"
                    :data-testid="`batch-trial-${batch.id}`"
                    @click="quickTrial(batch.id)"
                  >
                    版本试算
                  </button>
                </span>
                <span v-if="!batch.completed && batch.trial_version" class="testid-alias" :data-testid="`action-${batch.id}-执行确认`">
                  <button
                    class="link"
                    type="button"
                    :data-testid="`batch-confirm-${batch.id}`"
                    @click="quickConfirm(batch.id)"
                  >
                    执行确认
                  </button>
                </span>
                <span v-if="batch.completed" class="testid-alias" :data-testid="`action-${batch.id}-重算`">
                  <button
                    class="link"
                    type="button"
                    :data-testid="`batch-recalc-${batch.id}`"
                    @click="openAndRecalc(batch.id)"
                  >
                    按原口径重算
                  </button>
                </span>
              </td>
            </tr>
            <tr v-if="!batches.length">
              <td colspan="6" class="empty-state">暂无地区清洗批次，可点击右上角入口发起</td>
            </tr>
          </tbody>
        </table>
      </div>

      <!-- 批次核对详情 -->
      <div v-if="current" class="region-detail-col">
        <div class="batch-detail" data-testid="batch-detail" :data-batch-id="current.id">
          <div class="detail-head">
            <div>
              <h4 data-testid="detail-batch-no">{{ current.batch_no }}</h4>
              <div class="batch-title">{{ current.title ?? current.批次名称 }}</div>
            </div>
            <button class="btn ghost" type="button" data-testid="close-detail" @click="closeDetail">
              返回批次列表
            </button>
          </div>

          <dl class="detail-grid">
            <div>
              <dt>实体（服务端校验）</dt>
              <dd data-testid="entity-field">
                {{ current.entity_name ?? current.实体 }}
                <span class="muted">({{ current.entity_code }})</span>
              </dd>
            </div>
            <div>
              <dt>来源字段</dt>
              <dd data-testid="source-field">{{ current.source_field ?? current.来源字段 ?? '地区' }}</dd>
            </div>
            <div>
              <dt>服务端确认的目标字段</dt>
              <dd data-testid="target-field">
                <strong>{{ current.target_field ?? current.目标字段 ?? '地区编码' }}</strong>
              </dd>
            </div>
            <div>
              <dt>参考码表</dt>
              <dd data-testid="dataset-code">{{ current.dataset_code ?? 'REF_REGION' }}</dd>
            </div>
            <div>
              <dt>批次状态</dt>
              <dd data-testid="detail-status">{{ current.status }}</dd>
            </div>
            <div>
              <dt>批次采用版本（原码口径版本）</dt>
              <dd>
                <span v-if="current.version" class="version-badge adopted" data-testid="batch-version">
                  {{ current.version }}
                </span>
                <span v-else class="muted" data-testid="batch-version">尚未确认版本</span>
              </dd>
            </div>
          </dl>

          <!-- 试算 / 提交版本对照 -->
          <div class="version-strip" data-testid="version-strip">
            <div class="version-cell trial-cell">
              <span class="version-label">版本试算使用</span>
              <span
                class="version-badge trial"
                data-testid="trial-version"
              >{{ current.trial_version ?? current.trial?.version ?? '未试算' }}</span>
            </div>
            <div class="version-cell actual-cell">
              <span class="version-label">提交实际使用版本（执行确认 / 实际采用）</span>
              <span
                class="version-badge adopted"
                data-testid="actual-version"
              >{{ current.actual_version ?? current.confirmed_version ?? current.version ?? '未提交确认' }}</span>
            </div>
            <div class="version-cell consumption-cell">
              <span class="version-label">码表消费记录</span>
              <span data-testid="linked-consumption">
                <template v-if="current.consumption">
                  #{{ current.consumption.id }} · {{ current.consumption.version }}
                </template>
                <template v-else-if="current.consumption_id">
                  #{{ current.consumption_id }} · {{ current.version ?? '' }}
                </template>
                <template v-else>确认后生成</template>
              </span>
            </div>
          </div>

          <p
            v-if="current.version_changed"
            class="version-warning"
            data-testid="version-mismatch-warning"
          >
            ⚠ 试算期间码表已切换：试算基于
            <strong data-testid="warning-trial-version">{{ current.trial_version }}</strong>
            ，执行确认时服务端按当前已发布版本
            <strong data-testid="warning-actual-version">{{ current.actual_version ?? current.version }}</strong>
            全批统一转换；本批结果以提交实际使用版本为准（全批同一版本）。
          </p>
          <p
            v-else-if="current.trial_version && current.version && current.trial_version === current.version"
            class="version-ok"
            data-testid="version-consistent-note"
          >
            ✓ 试算与提交实际使用为同一版本 {{ current.version }}，批次结果与码表消费记录口径一致。
          </p>

          <p v-if="current.basis" class="basis-text" data-testid="batch-basis">
            <strong>码值转换口径与依据：</strong>{{ current.basis }}
          </p>

          <!-- 操作按钮：详情内全局唯一一组主操作 -->
          <div class="action-bar" data-testid="batch-action-bar">
            <span class="testid-alias" data-testid="trial-btn">
              <span class="testid-alias" data-testid="版本试算">
                <button
                  v-if="!current.completed"
                  class="btn primary"
                  data-testid="version-trial"
                  type="button"
                  :disabled="busy"
                  @click="runTrial"
                >
                  {{ current.trial_version ? '重新版本试算' : '版本试算' }}
                </button>
              </span>
            </span>

            <span class="testid-alias" data-testid="confirm-btn">
              <span class="testid-alias" data-testid="执行确认">
                <button
                  v-if="!current.completed"
                  class="btn primary confirm"
                  data-testid="execute-confirm"
                  type="button"
                  :disabled="busy || !current.trial_version"
                  :title="current.trial_version ? '' : '请先进行版本试算'"
                  @click="runConfirm"
                >
                  执行确认
                </button>
              </span>
            </span>

            <span class="testid-alias" data-testid="recalc-btn">
              <span class="testid-alias" data-testid="按原口径重算">
                <button
                  v-if="current.completed"
                  class="btn"
                  data-testid="recalculate-batch"
                  type="button"
                  :disabled="busy"
                  @click="runRecalc"
                >
                  按原口径重算
                </button>
              </span>
            </span>

            <span v-if="busy" class="muted" data-testid="busy-indicator">处理中…</span>
            <span v-if="recalcMessage" class="recalc-msg" data-testid="recalc-message">{{ recalcMessage }}</span>
          </div>

          <!-- 逐行结果 + 凭据 -->
          <h5 class="rows-title">逐行转换凭据与转换结果（{{ displayRows.length }} 行，含原码 / 目标值 / 依据）</h5>
          <table class="data-table credential-table" data-testid="conversion-rows">
            <thead>
              <tr>
                <th>#</th>
                <th>原码</th>
                <th>转换值</th>
                <th>匹配</th>
                <th>异常原因（未匹配保留原值）</th>
                <th>行版本</th>
                <th>逐行转换凭据 / 依据</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="(row, idx) in displayRows"
                :key="row.row_id ?? idx"
                :data-testid="`credential-row-${idx + 1}`"
                class="credential-row"
                :data-matched="row.matched ? '1' : '0'"
              >
                <td>{{ row.line_no ?? idx + 1 }}</td>
                <td class="raw-code-cell" data-testid="raw-code">{{ row.raw_code }}</td>
                <td class="converted-cell" data-testid="converted-code">
                  <strong>{{ row.converted_code ?? '—' }}</strong>
                </td>
                <td data-testid="matched-flag">{{ row.matched ? '已匹配' : '未匹配' }}</td>
                <td class="reason-cell" data-testid="exception-reason">
                  {{ row.exception_reason || '—' }}
                </td>
                <td data-testid="row-version">{{ row.version ?? current.version ?? '—' }}</td>
                <td class="credential-cell">
                  <code v-if="row.credential" data-testid="row-credential">{{ row.credential }}</code>
                  <div class="row-basis" data-testid="row-basis">{{ row.basis ?? row.依据 ?? '' }}</div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <!-- 发起核对弹窗 -->
    <div v-if="showCreate" class="modal-backdrop" data-testid="region-create-modal">
      <form class="modal region-modal" data-testid="region-create-form" @submit.prevent="submitCreate">
        <h3>按地区字段发起转换核对</h3>
        <label class="create-field">
          <span>实体（服务端校验，客户与供应商映射相互隔离）</span>
          <select v-model="form.entity" data-testid="create-entity">
            <option value="CUSTOMER">客户（CUSTOMER）</option>
            <option value="SUPPLIER">供应商（SUPPLIER）</option>
          </select>
        </label>
        <label class="create-field">
          <span>来源字段</span>
          <input v-model="form.source_field" data-testid="create-source-field" />
        </label>
        <label class="create-field">
          <span>原码行（每行一个原码，默认两条 nw 走 v1→v2 场景）</span>
          <textarea
            v-model="form.raw_codes_text"
            rows="4"
            data-testid="create-raw-codes"
            placeholder="nw&#10;nw"
          />
        </label>
        <p v-if="createError" class="error-text" data-testid="create-error">{{ createError }}</p>
        <div class="page-actions">
          <button class="btn" type="button" @click="showCreate = false">取消</button>
          <button
            class="btn primary"
            type="submit"
            data-testid="submit-region-create"
            :disabled="creating"
          >
            {{ creating ? '受理并试算中…' : '受理并版本试算' }}
          </button>
        </div>
      </form>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import {
  confirmRegionBatch,
  createRegionBatch,
  getRegionBatch,
  listRegionBatches,
  recalcRegionBatch,
  trialRegionBatch,
  type ConversionRow,
  type RegionBatch,
} from '@/api/region'

const STORAGE_KEY = 'mdg:activeRegionBatch'

const route = useRoute()
const router = useRouter()

const batches = ref<RegionBatch[]>([])
const current = ref<RegionBatch | null>(null)
const loading = ref(false)
const busy = ref(false)
const creating = ref(false)
const showCreate = ref(false)
const errorMessage = ref('')
const createError = ref('')
const notice = ref('')
const recalcMessage = ref('')

// 选择序号：防止挂载时的 session 恢复请求晚于显式选择返回而覆盖详情
let selectSeq = 0

const form = ref({
  entity: 'CUSTOMER',
  source_field: '地区',
  raw_codes_text: 'nw\nnw',
})

const displayRows = computed<ConversionRow[]>(() => {
  if (!current.value) return []
  if (current.value.rows && current.value.rows.length) return current.value.rows
  if (current.value.trial?.rows?.length) return current.value.trial.rows
  return []
})

function rawPreview(batch: RegionBatch): string {
  const codes = (batch.rows ?? []).map((r) => r.raw_code).filter(Boolean)
  return codes.length ? codes.join('、') : ''
}

function batchRefFromRoute(): string | null {
  const q = route.query.batch ?? route.query.batchId ?? route.query.id ?? route.query.batchNo
  if (Array.isArray(q)) return q[0] ? String(q[0]) : null
  if (q) return String(q)
  const param = route.params.batchId
  if (typeof param === 'string' && param) return param
  try {
    return sessionStorage.getItem(STORAGE_KEY)
  } catch {
    return null
  }
}

function persistSelection(id: number | string | null) {
  try {
    if (id === null) sessionStorage.removeItem(STORAGE_KEY)
    else sessionStorage.setItem(STORAGE_KEY, String(id))
  } catch {
    /* 隐私模式下忽略 */
  }
}

async function loadBatches(preselect?: string | null) {
  loading.value = true
  errorMessage.value = ''
  try {
    const payload = await listRegionBatches()
    batches.value = payload.items ?? []
    const ref = preselect ?? batchRefFromRoute()
    if (ref) {
      await openBatch(ref, { updateQuery: false })
    }
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '批次列表读取失败'
  } finally {
    loading.value = false
  }
}

async function openBatch(ref: number | string, opts: { updateQuery?: boolean } = {}) {
  const seq = ++selectSeq
  errorMessage.value = ''
  recalcMessage.value = ''
  try {
    const payload = await getRegionBatch(ref)
    if (seq !== selectSeq) return // 已有更新的选择，丢弃这次过期响应
    if (!payload.ok || !payload.batch) {
      errorMessage.value = payload.message ?? '批次不存在'
      return
    }
    current.value = payload.batch
    persistSelection(payload.batch.id)
    if (opts.updateQuery !== false) {
      await router.replace({ query: { ...route.query, batch: String(payload.batch.id) } })
    }
  } catch (error) {
    if (seq === selectSeq) {
      errorMessage.value = error instanceof Error ? error.message : '批次详情读取失败'
    }
  }
}

function closeDetail() {
  current.value = null
  persistSelection(null)
  const query = { ...route.query }
  delete query.batch
  void router.replace({ query })
}

async function refreshCurrent(message?: string) {
  if (!current.value) return
  const payload = await getRegionBatch(current.value.id)
  if (payload.batch) current.value = payload.batch
  await loadBatchesKeepSelection()
  if (message) {
    notice.value = message
    window.setTimeout(() => { notice.value = '' }, 6000)
  }
}

async function loadBatchesKeepSelection() {
  const payload = await listRegionBatches()
  batches.value = payload.items ?? []
}

async function runTrial() {
  if (!current.value || busy.value) return
  busy.value = true
  errorMessage.value = ''
  try {
    const result = await trialRegionBatch(current.value.id)
    if (!result.ok) {
      errorMessage.value = result.message
      return
    }
    if (result.batch) current.value = result.batch
    await refreshCurrent(result.message)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '版本试算请求失败'
  } finally {
    busy.value = false
  }
}

async function runConfirm() {
  if (!current.value || busy.value) return
  busy.value = true
  errorMessage.value = ''
  try {
    const result = await confirmRegionBatch(current.value.id)
    if (!result.ok) {
      errorMessage.value = result.message
      return
    }
    if (result.batch) current.value = result.batch
    await refreshCurrent(result.message)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '执行确认请求失败'
  } finally {
    busy.value = false
  }
}

async function runRecalc() {
  if (!current.value || busy.value) return
  busy.value = true
  errorMessage.value = ''
  recalcMessage.value = ''
  try {
    const result = await recalcRegionBatch(current.value.id)
    if (!result.ok) {
      errorMessage.value = result.message
      return
    }
    if (result.batch) current.value = result.batch
    recalcMessage.value = result.message
    await refreshCurrent()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '重算请求失败'
  } finally {
    busy.value = false
  }
}

async function openAndRecalc(id: number) {
  await openBatch(id)
  await runRecalc()
}

async function quickTrial(id: number) {
  await openBatch(id)
  await runTrial()
}

async function quickConfirm(id: number) {
  await openBatch(id)
  await runConfirm()
}

function openCreate() {
  createError.value = ''
  showCreate.value = true
}

async function submitCreate() {
  creating.value = true
  createError.value = ''
  try {
    const codes = form.value.raw_codes_text
      .split(/[\n,，]/)
      .map((s) => s.trim())
      .filter(Boolean)
    const created = await createRegionBatch({
      entity: form.value.entity,
      source_field: form.value.source_field || '地区',
      raw_codes: codes,
    })
    if (!created.ok || !created.batch) {
      createError.value = created.message || '批次受理失败'
      return
    }
    const trial = await trialRegionBatch(created.batch.id)
    showCreate.value = false
    await loadBatches(String(created.batch.id))
    if (!trial.ok) errorMessage.value = trial.message
  } catch (error) {
    createError.value = error instanceof Error ? error.message : '发起核对失败'
  } finally {
    creating.value = false
  }
}

// 从参考数据「使用记录」返回时，query.batch 可能变化，需要重新恢复详情
watch(
  () => [route.query.batch, route.params.batchId] as const,
  async ([batch]) => {
    if (batch) await openBatch(String(batch), { updateQuery: false })
  },
)

onMounted(() => {
  void loadBatches()
})
</script>
