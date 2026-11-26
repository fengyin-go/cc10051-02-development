<template>
  <section class="ref-panel" data-testid="ref-usage-panel" aria-label="码表版本与使用记录">
    <header class="region-head">
      <div>
        <h3 class="region-title">地区码表版本发布 · 消费 / 使用记录</h3>
        <p class="region-desc">
          参考数据管理负责发布可用码表版本；清洗执行读到对应映射后，会把批次实际采用的版本关联到这里的消费记录，可从使用记录回到批次复核原码与版本。
        </p>
      </div>
      <div class="ref-tabs" role="tablist">
        <button
          class="btn"
          :class="{ primary: tab === 'usage' }"
          type="button"
          role="tab"
          :aria-selected="tab === 'usage'"
          data-testid="open-usage-records"
          @click="tab = 'usage'"
        >
          使用记录（码表消费记录）
        </button>
        <button
          class="btn"
          :class="{ primary: tab === 'versions' }"
          type="button"
          role="tab"
          :aria-selected="tab === 'versions'"
          data-testid="open-code-versions"
          @click="tab = 'versions'"
        >
          码表版本与发布
        </button>
      </div>
    </header>

    <p v-if="message" class="region-notice" data-testid="ref-message" role="status">{{ message }}</p>
    <p v-if="errorMessage" class="error-text" data-testid="ref-error" role="alert">{{ errorMessage }}</p>

    <!-- 使用 / 消费记录 -->
    <div v-if="tab === 'usage'" data-testid="usage-records-panel">
      <h4 class="region-subtitle">
        使用记录 · 码表消费记录
        <button class="link refresh-link" type="button" data-testid="refresh-consumptions" @click="loadConsumptions">
          刷新
        </button>
      </h4>
      <table class="data-table" data-testid="usage-records">
        <thead>
          <tr>
            <th>记录号</th>
            <th>码表</th>
            <th>消费版本</th>
            <th>实体</th>
            <th>目标字段</th>
            <th>清洗批次</th>
            <th>行数</th>
            <th>环节</th>
            <th>消费时间</th>
            <th>回到批次</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="record in consumptions"
            :key="record.id"
            :data-testid="`usage-record-${record.id}`"
            :data-version="record.version"
            :data-batch-id="record.batch_id"
            class="usage-record-row"
          >
            <td>#{{ record.id }}</td>
            <td>
              <div>{{ record.dataset_code }}</div>
              <div class="batch-title">{{ record.dataset_name }}</div>
            </td>
            <td><span class="version-badge adopted" data-testid="usage-version">{{ record.version }}</span></td>
            <td data-testid="usage-entity">{{ record.entity_name ?? record.entity_code }}</td>
            <td data-testid="usage-target-field">{{ record.target_field }}</td>
            <td>
              <span class="batch-no" data-testid="usage-batch-no">{{ record.batch_no }}</span>
            </td>
            <td>{{ record.row_count }}</td>
            <td>{{ record.usage }}</td>
            <td class="muted">{{ formatTime(record.consumed_at) }}</td>
            <td class="row-actions">
              <button
                class="link"
                type="button"
                :data-testid="`goto-batch-${record.batch_id}`"
                @click="gotoBatch(record.batch_id)"
              >
                查看清洗批次
              </button>
              <button
                class="link"
                type="button"
                :data-testid="`return-batch-${record.batch_id}`"
                @click="gotoBatch(record.batch_id)"
              >
                返回清洗批次
              </button>
            </td>
          </tr>
          <tr v-if="!consumptions.length">
            <td colspan="10" class="empty-state">暂无消费记录，执行确认清洗批次后会在此关联所用码表版本</td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- 码表版本 -->
    <div v-else data-testid="code-versions-panel">
      <h4 class="region-subtitle">地区码表版本（REF_REGION）</h4>
      <table class="data-table" data-testid="code-versions">
        <thead>
          <tr>
            <th>版本</th>
            <th>发布状态</th>
            <th>说明</th>
            <th>发布时间</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="ver in versions"
            :key="ver.id"
            :data-testid="`code-version-row-${ver.version}`"
            :data-version="ver.version"
          >
            <td><span class="version-badge" :class="ver.status === '已发布' ? 'adopted' : 'draft'">{{ ver.version }}</span></td>
            <td data-testid="version-status">{{ ver.status }}</td>
            <td>{{ ver.change_note }}</td>
            <td class="muted">{{ formatTime(ver.published_at) }}</td>
            <td>
              <span class="testid-alias" data-testid="publish-version-btn">
                <button
                  v-if="ver.status !== '已发布'"
                  class="btn primary"
                  type="button"
                  :data-testid="`publish-${ver.version}`"
                  :disabled="publishing"
                  @click="publish(ver.version)"
                >
                  发布数据集（发布 {{ ver.version }}）
                </button>
                <span v-else class="muted">已发布可用</span>
              </span>
            </td>
          </tr>
        </tbody>
      </table>
      <p class="region-hint" data-testid="publish-hint">
        场景提示：客户原码 nw 在 v1 映射为 NW-01，在 v2 映射为 NW-02；发布 v2 后新确认的批次统一按 v2 转换，已确认的 v1 批次仍按原口径重算。
      </p>
    </div>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import {
  listCodeVersions,
  listConsumptions,
  publishCodeVersion,
  type CodeVersion,
  type Consumption,
} from '@/api/region'

const router = useRouter()

const tab = ref<'usage' | 'versions'>('usage')
const consumptions = ref<Consumption[]>([])
const versions = ref<CodeVersion[]>([])
const message = ref('')
const errorMessage = ref('')
const publishing = ref(false)

function formatTime(value?: string | null): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleString('zh-CN', { hour12: false })
}

async function loadConsumptions() {
  try {
    const payload = await listConsumptions()
    consumptions.value = payload.items ?? []
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '消费记录读取失败'
  }
}

async function loadVersions() {
  try {
    const payload = await listCodeVersions()
    versions.value = payload.items ?? []
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '码表版本读取失败'
  }
}

async function publish(version: string) {
  publishing.value = true
  errorMessage.value = ''
  message.value = ''
  try {
    const result = await publishCodeVersion(version)
    if (!result.ok) {
      errorMessage.value = result.message
      return
    }
    message.value = result.message
    await loadVersions()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '发布请求失败'
  } finally {
    publishing.value = false
  }
}

function gotoBatch(batchId: number) {
  try {
    sessionStorage.setItem('mdg:activeRegionBatch', String(batchId))
  } catch {
    /* ignore */
  }
  void router.push({ path: '/std_cleanse', query: { batch: String(batchId), from: 'ref-usage' } })
}

onMounted(() => {
  void loadConsumptions()
  void loadVersions()
})
</script>
