import type {
  PageText,
  ServiceStatus,
  TextbookDetail,
  TextbookList,
  TextbookUpload,
} from './types'

type ApiEnvelope<T> = {
  code: number
  msg: string
  data: T
}

const API_BASE = String(import.meta.env.VITE_API_BASE_URL || '/api').replace(/\/$/, '')

export class ApiError extends Error {
  constructor(message: string, readonly status?: number) {
    super(message)
    this.name = 'ApiError'
  }
}

async function request<T>(path: string, init?: RequestInit, timeoutMs = 12_000): Promise<T> {
  const controller = new AbortController()
  const timeoutId = window.setTimeout(() => controller.abort(), timeoutMs)

  try {
    const response = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers: {
        Accept: 'application/json',
        ...init?.headers,
      },
      signal: controller.signal,
    })

    let payload: ApiEnvelope<T> | null = null
    try {
      payload = (await response.json()) as ApiEnvelope<T>
    } catch {
      throw new ApiError('服务返回了无法识别的数据，请检查后端日志。', response.status)
    }

    if (!response.ok || payload.code !== 0) {
      throw new ApiError(payload.msg || `请求失败（${response.status}）`, response.status)
    }

    return payload.data
  } catch (error) {
    if (error instanceof ApiError) throw error
    if (error instanceof DOMException && error.name === 'AbortError') {
      throw new ApiError('请求超时，请确认教材服务正在运行。')
    }
    throw new ApiError('无法连接教材服务，请启动后端或检查网络。')
  } finally {
    window.clearTimeout(timeoutId)
  }
}

export function checkSystem() {
  return request<ServiceStatus>('/sys_check')
}

export function listTextbooks() {
  return request<TextbookList>('/textbooks')
}

export function getTextbook(textbookId: string) {
  return request<TextbookDetail>(`/textbooks/${encodeURIComponent(textbookId)}`)
}

export function getTextbookPage(textbookId: string, pageNumber: number) {
  return request<PageText>(
    `/textbooks/${encodeURIComponent(textbookId)}/pages/${encodeURIComponent(String(pageNumber))}`,
  )
}

export function uploadTextbook(input: TextbookUpload) {
  const body = new FormData()
  body.append('file', input.file)
  if (input.title?.trim()) body.append('title', input.title.trim())
  if (input.subject?.trim()) body.append('subject', input.subject.trim())
  if (input.grade?.trim()) body.append('grade', input.grade.trim())

  return request<TextbookDetail>('/textbooks', { method: 'POST', body }, 600_000)
}
