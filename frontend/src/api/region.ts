/** 地区字段转换核对领域接口：批次试算/确认/重算、码表版本与消费记录。 */
import { request } from './client'

export type ConversionRow = {
  row_id?: string
  line_no?: number
  raw_code: string
  原码?: string
  converted_code?: string | null
  转换值?: string | null
  target_field?: string
  目标字段?: string
  matched: boolean
  exception_reason?: string
  异常原因?: string
  credential?: string | null
  凭据?: string | null
  basis?: string
  依据?: string
  rule_id?: string
  version?: string | null
  版本?: string | null
  phase?: string
}

export type TrialInfo = {
  token?: string
  version?: string
  at?: string
  rows?: ConversionRow[]
  credentials?: ConversionRow[]
  basis?: string
}

export type Consumption = {
  id: number
  dataset_code: string
  dataset_name?: string
  version: string
  entity_code?: string
  entity_name?: string
  实体名称?: string
  source_field?: string
  target_field?: string
  batch_id: number
  batch_no: string
  row_count?: number
  usage?: string
  consumed_at?: string
  status?: string
}

export type CodeVersion = {
  id: number
  dataset_code: string
  dataset_name?: string
  version: string
  status: string
  current?: boolean
  published_at?: string | null
  change_note?: string
  bindings?: unknown[]
}

export type RegionBatch = {
  id: number
  batch_no: string
  批次号?: string
  title?: string
  批次名称?: string
  entity_code: string
  entity_name?: string
  实体名称?: string
  实体?: string
  source_field?: string
  来源字段?: string
  target_field?: string
  目标字段?: string
  dataset_code?: string
  status: string
  状态?: string
  completed?: boolean
  version?: string | null
  版本?: string | null
  adopted_version?: string | null
  trial_version?: string | null
  confirmed_version?: string | null
  actual_version?: string | null
  version_changed?: boolean
  basis?: string
  依据?: string
  message?: string
  rows: ConversionRow[]
  credentials?: ConversionRow[]
  trial?: TrialInfo
  consumption_id?: number
  consumption?: Consumption
  recalc_count?: number
  last_recalc_at?: string
  [key: string]: unknown
}

export type BatchListResult = {
  items: RegionBatch[]
  total: number
}

export type RegionActionResult = {
  ok: boolean
  message: string
  batch?: RegionBatch
  entry?: RegionBatch
  trial_version?: string | null
  actual_version?: string | null
  confirmed_version?: string | null
  version?: string | null
  version_changed?: boolean
  consumption?: Consumption
  rows?: ConversionRow[]
  credentials?: ConversionRow[]
}

async function readJson<T>(response: Response): Promise<T> {
  return (await response.json()) as T
}

export async function listRegionBatches(params: { entity?: string; status?: string } = {}) {
  const query = new URLSearchParams()
  if (params.entity) query.set('entity', params.entity)
  if (params.status) query.set('status', params.status)
  const suffix = query.toString() ? `?${query.toString()}` : ''
  const response = await request(`/api/cleanse/batches${suffix}`)
  return readJson<BatchListResult>(response)
}

export async function getRegionBatch(ref: string | number) {
  const response = await request(`/api/cleanse/batches/${encodeURIComponent(String(ref))}`)
  return readJson<{ ok: boolean; batch: RegionBatch; message?: string }>(response)
}

export async function trialRegionBatch(ref: string | number, body: Record<string, unknown> = {}) {
  const response = await request(`/api/cleanse/batches/${encodeURIComponent(String(ref))}/trial`, {
    method: 'POST',
    body: JSON.stringify(body),
  })
  return readJson<RegionActionResult>(response)
}

export async function confirmRegionBatch(ref: string | number, body: Record<string, unknown> = {}) {
  const response = await request(`/api/cleanse/batches/${encodeURIComponent(String(ref))}/confirm`, {
    method: 'POST',
    body: JSON.stringify(body),
  })
  return readJson<RegionActionResult>(response)
}

export async function recalcRegionBatch(ref: string | number) {
  const response = await request(
    `/api/cleanse/batches/${encodeURIComponent(String(ref))}/recalculate`,
    { method: 'POST', body: JSON.stringify({}) },
  )
  return readJson<RegionActionResult>(response)
}

export async function createRegionBatch(body: Record<string, unknown>) {
  const response = await request('/api/cleanse/batches', {
    method: 'POST',
    body: JSON.stringify(body),
  })
  return readJson<{ ok: boolean; message: string; batch?: RegionBatch }>(response)
}

export async function listConsumptions(batchRef?: string | number) {
  const query = batchRef ? `?batch_id=${encodeURIComponent(String(batchRef))}` : ''
  const response = await request(`/api/ref_data_mgr/consumptions${query}`)
  return readJson<{ items: Consumption[]; total: number }>(response)
}

export async function listCodeVersions() {
  const response = await request('/api/ref_data_mgr/versions')
  return readJson<{ items: CodeVersion[] }>(response)
}

export async function publishCodeVersion(version?: string) {
  const response = await request('/api/ref_data_mgr/publish-version', {
    method: 'POST',
    body: JSON.stringify(version ? { version } : {}),
  })
  return readJson<{ ok: boolean; message: string; version?: string }>(response)
}
