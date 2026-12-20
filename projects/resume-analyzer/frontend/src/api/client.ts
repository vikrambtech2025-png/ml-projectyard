const API_BASE = '/api/v1'

export class ApiError extends Error {
  status: number
  details?: Record<string, unknown>

  constructor(status: number, message: string, details?: Record<string, unknown>) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.details = details
  }
}

function validateAnalysisResponse(data: unknown): data is AnalysisResponse {
  if (typeof data !== 'object' || data === null) return false
  const d = data as Record<string, unknown>
  return (
    typeof d.request_id === 'string' &&
    typeof d.overall_score === 'number' &&
    typeof d.keyword_score === 'number' &&
    typeof d.section_score === 'number' &&
    typeof d.ats_score === 'number' &&
    Array.isArray(d.matched_keywords) &&
    Array.isArray(d.missing_keywords) &&
    Array.isArray(d.weak_keywords) &&
    Array.isArray(d.sections) &&
    Array.isArray(d.formatting_issues)
  )
}

const DEFAULT_TIMEOUT_MS = 30000

export async function apiClient<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const requestId = crypto.randomUUID()
  const controller = new AbortController()
  const timeout = setTimeout(() => controller.abort(), DEFAULT_TIMEOUT_MS)

  try {
    const response = await fetch(`${API_BASE}${path}`, {
      ...options,
      signal: controller.signal,
      headers: {
        'X-Request-ID': requestId,
        ...options.headers,
      },
    })

    if (!response.ok) {
      let errorData: { error?: { message?: string; details?: Record<string, unknown> } } = {}
      try {
        errorData = await response.json()
      } catch {
        // Response body isn't JSON
      }
      throw new ApiError(
        response.status,
        errorData.error?.message || `Request failed with status ${response.status}`,
        errorData.error?.details,
      )
    }

    const data: unknown = await response.json()

    // Runtime validation for analysis responses
    if (path.includes('/analyze') && !validateAnalysisResponse(data)) {
      throw new ApiError(500, 'Invalid response format from server')
    }

    return data as T
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') {
      throw new ApiError(408, 'Request timed out. The server may be busy.')
    }
    throw error
  } finally {
    clearTimeout(timeout)
  }
}

export interface FormattingIssue {
  severity: 'warning' | 'error'
  category: string
  message: string
  page: number | null
}

export interface KeywordResult {
  keyword: string
  matched: boolean
  score: number
  source: 'resume' | 'jd'
}

export interface SectionStatus {
  name: string
  found: boolean
  page: number | null
}

export interface AnalysisResponse {
  request_id: string
  overall_score: number
  keyword_score: number
  section_score: number
  ats_score: number
  matched_keywords: KeywordResult[]
  missing_keywords: KeywordResult[]
  weak_keywords: KeywordResult[]
  sections: SectionStatus[]
  formatting_issues: FormattingIssue[]
  llm_suggestions: string | null
  resume_text_length: number
  resume_pages: number | null
  processing_time_ms: number
}

export interface HealthResponse {
  status: string
  version: string
  llm_available: boolean
}

export async function uploadAndAnalyze(
  file: File,
  jobDescription: string,
): Promise<AnalysisResponse> {
  const formData = new FormData()
  formData.append('resume', file)
  formData.append('job_description', jobDescription)

  return apiClient<AnalysisResponse>('/analyze', {
    method: 'POST',
    body: formData,
  })
}

export async function checkHealth(): Promise<HealthResponse> {
  return apiClient<HealthResponse>('/health')
}
