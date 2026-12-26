import React, { useEffect, useState } from 'react'
import { listProviderDefinitions, listProviderConfigs, createProviderConfig, healthCheckProvider, routerChat } from '../services/providers'

export default function ProviderCenterPage() {
  const [defs, setDefs] = useState<any[]>([])
  const [configs, setConfigs] = useState<any[]>([])
  const [name, setName] = useState('local-llama')
  const [baseUrl, setBaseUrl] = useState('http://127.0.0.1:18080')
  const [result, setResult] = useState<string>('')
  const [chat, setChat] = useState<string>('')

  const load = async () => {
    setDefs(await listProviderDefinitions())
    setConfigs(await listProviderConfigs())
  }
  useEffect(() => { load() }, [])

  const create = async () => {
    await createProviderConfig({ provider_key: 'LOCAL_LLAMA_CPP', name, base_url: baseUrl })
    await load()
  }
  const hc = async (ref: string) => { const r = await healthCheckProvider(ref); alert(JSON.stringify(r)) }
  const doChat = async () => {
    const r = await routerChat({ model_alias: 'local-chat', messages: [{ role: 'user', content: chat }], max_tokens: 32, temperature: 0.2 })
    setResult(JSON.stringify(r))
  }

  return (
    <div style={{ padding: 16 }}>
      <h2>Provider Center</h2>
      <h3>Definitions</h3>
      <ul>{defs.map((d) => <li key={d.provider_key}>{d.provider_key} - {d.display_name}</li>)}</ul>
      <h3>Create Config</h3>
      <input value={name} onChange={(e) => setName(e.target.value)} placeholder="name" />
      <input value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)} placeholder="base_url" />
      <button onClick={create}>Create</button>
      <h3>Configs</h3>
      <ul>{configs.map((c) => <li key={c.config_ref}>{c.name} ({c.status}) <button onClick={() => hc(c.config_ref)}>Health</button></li>)}</ul>
      <h3>Router Chat</h3>
      <input value={chat} onChange={(e) => setChat(e.target.value)} placeholder="prompt" />
      <button onClick={doChat}>Send</button>
      <pre>{result}</pre>
    </div>
  )
}
