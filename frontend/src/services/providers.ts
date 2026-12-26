import { apiRequest } from './http'

export interface ProviderDefinition { provider_key: string; display_name: string; kind: string; adapter_key: string; capabilities?: any }
export interface ProviderConfig { config_ref: string; provider_key: string; name: string; base_url: string; status: string; enabled: boolean }

export function listProviderDefinitions() { return apiRequest<ProviderDefinition[]>('/providers') }
export function listProviderConfigs() { return apiRequest<ProviderConfig[]>('/providers/configurations') }
export function createProviderConfig(payload: any) { return apiRequest<any>('/providers/configurations', { method: 'POST', body: payload }) }
export function enableProviderConfig(ref: string) { return apiRequest<any>(`/providers/configurations/${ref}/enable`, { method: 'POST' }) }
export function disableProviderConfig(ref: string) { return apiRequest<any>(`/providers/configurations/${ref}/disable`, { method: 'POST' }) }
export function healthCheckProvider(ref: string) { return apiRequest<any>(`/providers/configurations/${ref}/health-check`, { method: 'POST' }) }
export function createBinding(payload: any) { return apiRequest<any>('/providers/configurations/' + payload.config_ref + '/bindings', { method: 'POST', body: payload }) }
export function listBindings(model_alias?: string) { const qs = model_alias ? `?model_alias=${encodeURIComponent(model_alias)}` : ''; return apiRequest<any[]>(`/providers/bindings${qs}`) }
export function listProviderRequests() { return apiRequest<any[]>('/providers/requests') }
export function routerChat(payload: any) { return apiRequest<any>('/model-router/chat/completions', { method: 'POST', body: payload }) }
