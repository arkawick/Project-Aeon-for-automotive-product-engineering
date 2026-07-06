import axios from 'axios'

const api = axios.create({
  baseURL: '/api',
  headers: { 'Content-Type': 'application/json' },
  timeout: 30000,
})

// Design analysis (LangGraph agent)
export async function analyzeDesign(query, context = {}, mode = 'quick') {
  const { data } = await api.post('/design/analyze', { query, context, mode })
  return data
}

export function streamDesignAnalysis(query) {
  return new EventSource(`/api/design/stream?query=${encodeURIComponent(query)}`)
}

export function streamDesignResearch(query) {
  return new EventSource(`/api/design/research/stream?query=${encodeURIComponent(query)}`)
}

export async function getRiskRegister() {
  const { data } = await api.get('/design/register')
  return data
}

// Design change impact (blast-radius equivalent)
export function streamImpact(component, change) {
  return new EventSource(
    `/api/impact/stream?component=${encodeURIComponent(component)}&change=${encodeURIComponent(change)}`
  )
}

// Co-failure coupling
export function streamCoFailure(subsystem = '', minCoupling = 0) {
  return new EventSource(
    `/api/cofailure/stream?subsystem=${encodeURIComponent(subsystem)}&min_coupling=${minCoupling}`
  )
}

// Failure records + domain catalog
export async function getFailures(subsystem = '') {
  const { data } = await api.get(`/failures/?subsystem=${encodeURIComponent(subsystem)}`)
  return data
}

export async function searchFailures(q, top_k = 5) {
  const { data } = await api.get(`/failures/similar?q=${encodeURIComponent(q)}&top_k=${top_k}`)
  return data
}

export async function getComponents(subsystem = '') {
  const { data } = await api.get(`/failures/components?subsystem=${encodeURIComponent(subsystem)}`)
  return data
}

export async function getSimulations(component = '') {
  const { data } = await api.get(`/failures/simulations?component=${encodeURIComponent(component)}`)
  return data
}

// Memory
export async function importFailuresCsv(file) {
  const form = new FormData()
  form.append('file', file)
  const { data } = await api.post('/memory/import', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
  return data
}

// Chat assistant
export function streamChat(message, sessionId) {
  return new EventSource(
    `/api/chat/stream?message=${encodeURIComponent(message)}&session_id=${encodeURIComponent(sessionId)}`
  )
}

export async function resetChat(sessionId) {
  const { data } = await api.post(`/chat/reset?session_id=${encodeURIComponent(sessionId)}`)
  return data
}

// JIRA
export async function getJiraStatus() {
  const { data } = await api.get('/jira/status')
  return data
}

export async function createJiraTicket(payload) {
  const { data } = await api.post('/jira/ticket', payload)
  return data
}

export async function importFromJira(max_results = 10) {
  const { data } = await api.post('/jira/import', { max_results })
  return data
}

// Live ingestion
export async function startFeed() {
  const { data } = await api.post('/ingest/feed/start')
  return data
}

export async function stopFeed() {
  const { data } = await api.post('/ingest/feed/stop')
  return data
}

export async function getFeedStatus() {
  const { data } = await api.get('/ingest/feed/status')
  return data
}

export async function getIngestLog(limit = 50) {
  const { data } = await api.get(`/ingest/log?limit=${limit}`)
  return data
}

export async function seedMemory() {
  const { data } = await api.post('/memory/seed')
  return data
}

export async function getMemoryStatus() {
  const { data } = await api.get('/memory/status')
  return data
}

// Integrations
export async function getIntegrationsStatus() {
  const { data } = await api.get('/integrations/status')
  return data
}

export default api
