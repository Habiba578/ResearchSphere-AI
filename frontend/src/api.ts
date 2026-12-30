const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || ''

export interface HealthResponse {
  status: string
  service: string
}

export interface ResearchState {
  [key: string]: unknown
}

export interface PendingInterrupt {
  type: 'tool_approval' | 'human_review'
  [key: string]: unknown
}

export interface ResearchResponse {
  thread_id: string
  state: ResearchState
  pending_interrupt: PendingInterrupt | null
  waiting_for_review: boolean
}

export interface HistoryItem {
  thread_id: string
  topic: string
  status: string
  created_at: string
  updated_at: string
  has_final: boolean
}

export interface HistoryResponse {
  items: HistoryItem[]
  total: number
}

export interface AuthResponse {
  authenticated: boolean
}

async function apiRequest<T>(
  endpoint: string,
  options: RequestInit = {},
): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${endpoint}`, {
    ...options,
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      ...options.headers,
    },
  })

  if (!response.ok) {
    let message = `API request failed (${response.status})`

    try {
      const error = await response.json()
      message = error.detail || message
    } catch {
      // Keep the default error message.
    }

    throw new Error(message)
  }

  return response.json() as Promise<T>
}

export function checkHealth() {
  return apiRequest<HealthResponse>('/api/health')
}

export function login(password: string) {
  return apiRequest<AuthResponse>('/api/auth/login', {
    method: 'POST',
    body: JSON.stringify({ password }),
  })
}

export function checkSession() {
  return apiRequest<AuthResponse>('/api/auth/session')
}

export function logout() {
  return apiRequest<AuthResponse>('/api/auth/logout', {
    method: 'POST',
  })
}

export function startResearch(topic: string, instructions = '') {
  return apiRequest<ResearchResponse>('/api/research', {
    method: 'POST',
    body: JSON.stringify({ topic, instructions }),
  })
}

export function getResearch(threadId: string) {
  return apiRequest<ResearchResponse>(
    `/api/research/${encodeURIComponent(threadId)}`,
  )
}

export function resumeResearch(
  threadId: string,
  decision: 'approve' | 'reject',
  feedback = '',
) {
  return apiRequest<ResearchResponse>(
    `/api/research/${encodeURIComponent(threadId)}/resume`,
    {
      method: 'POST',
      body: JSON.stringify({ decision, feedback }),
    },
  )
}

export function getHistory(limit = 50) {
  return apiRequest<HistoryResponse>(`/api/history?limit=${limit}`)
}

export function getReportPdfUrl(threadId: string) {
  return `${API_BASE_URL}/api/research/${encodeURIComponent(threadId)}/report.pdf`
}