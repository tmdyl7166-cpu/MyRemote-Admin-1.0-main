// 攻方能力统一接口 + 工具接入中心（后端 A1/A3 第一层）
import { apiRequest } from './http'
import type {
  CapabilityCatalogItem,
  CapabilityInventory,
  CapabilityInvokePayload,
  CapabilityResult,
  ToolImportItem,
  ToolImportAnalysis,
  ToolHealthCheck,
} from '../types/api'

/** GET /api/v1/capabilities —— 能力目录（available / planned） */
export function listCapabilities(): Promise<CapabilityCatalogItem[]> {
  return apiRequest<CapabilityCatalogItem[]>('/capabilities')
}

/** GET /api/v1/capabilities/inventory —— 盘点与配置错误暴露 */
export function getCapabilityInventory(): Promise<CapabilityInventory> {
  return apiRequest<CapabilityInventory>('/capabilities/inventory')
}

/** POST /api/v1/capabilities/{key}/invoke —— 统一调用（管理员） */
export function invokeCapability(key: string, payload: CapabilityInvokePayload): Promise<CapabilityResult> {
  return apiRequest<CapabilityResult>(`/capabilities/${encodeURIComponent(key)}/invoke`, {
    method: 'POST',
    body: payload,
  })
}

/** GET /api/v1/tools/imports —— 导入登记列表（后端主键字段名是 import_id） */
export function listToolImports(): Promise<ToolImportItem[]> {
  return apiRequest<ToolImportItem[]>('/tools/imports')
}

/**
 * 校验能力目录响应，避免把结构不符的数据渲染成"0 条能力"。
 */
export function parseCapabilities(payload: unknown): CapabilityCatalogItem[] {
  if (!Array.isArray(payload)) {
    throw new Error('能力目录接口返回的不是数组')
  }
  return payload.map((item, index) => {
    if (!item || typeof item !== 'object') {
      throw new Error(`能力目录第 ${index + 1} 条不是对象`)
    }
    const row = item as Record<string, unknown>
    if (typeof row.capability_key !== 'string' || typeof row.status !== 'string') {
      throw new Error(`能力目录第 ${index + 1} 条缺少 capability_key/status`)
    }
    return item as CapabilityCatalogItem
  })
}

/** 本机文本文件内容转 base64（浏览器端用，避免把文件路径交给后端） */
export function textToBase64(text: string): string {
  const bytes = new TextEncoder().encode(text)
  let binary = ''
  bytes.forEach((byte) => {
    binary += String.fromCharCode(byte)
  })
  return window.btoa(binary)
}

export interface ImportTextPayload {
  filename: string
  content: string
  declared_plugin_key?: string
  notes?: string
}

/** POST /api/v1/tools/imports —— 导入只存不执行，返回静态分析结论 */
export function importToolText(payload: ImportTextPayload): Promise<ToolImportAnalysis> {
  const body: Record<string, unknown> = {
    filename: payload.filename,
    content_base64: textToBase64(payload.content),
  }
  if (payload.declared_plugin_key) body.declared_plugin_key = payload.declared_plugin_key
  if (payload.notes) body.notes = payload.notes
  return apiRequest<ToolImportAnalysis>('/tools/imports', { method: 'POST', body })
}

/** POST /api/v1/tools/imports/{id}/health-check —— 只验证适配与预算，不执行脚本 */
export function healthCheckToolImport(importId: string): Promise<{ import: ToolImportItem; health_check: ToolHealthCheck }> {
  return apiRequest<{ import: ToolImportItem; health_check: ToolHealthCheck }>(
    `/tools/imports/${encodeURIComponent(importId)}/health-check`,
    { method: 'POST' },
  )
}

/** POST /api/v1/tools/imports/{id}/review —— approve 需要先有 adapter_ok */
export function reviewToolImport(
  importId: string,
  decision: 'approve' | 'reject',
  note?: string,
): Promise<{ import_id: string; status: string; registered_tool?: { tool_id: string; plugin_key: string } }> {
  return apiRequest(`/tools/imports/${encodeURIComponent(importId)}/review`, {
    method: 'POST',
    body: { decision, note },
  })
}
