export type ServiceStatus = {
  service: string
  status: string
  version: string
}

export type Textbook = {
  id: string
  sha256: string
  filename: string
  title: string
  subject?: string | null
  grade?: string | null
  page_count: number
  text_page_count: number
  text_char_count: number
  requires_ocr: boolean
  ocr_reason?: string | null
  created_at: string
}

export type Section = {
  id: string
  textbook_id: string
  title: string
  level: number
  start_page: number
  end_page: number
}

export type TextbookList = {
  items: Textbook[]
  total: number
}

export type TextbookDetail = {
  textbook: Textbook
  sections: Section[]
}

export type PageText = {
  textbook_id: string
  page_number: number
  text: string
  char_count: number
}

export type TextbookUpload = {
  file: File
  title?: string
  subject?: string
  grade?: string
}
