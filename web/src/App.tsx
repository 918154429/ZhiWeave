import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type FormEvent,
} from 'react'
import {
  checkSystem,
  getTextbook,
  getTextbookPage,
  listTextbooks,
  uploadTextbook,
} from './api'
import {
  AlertIcon,
  ArrowLeftIcon,
  BookIcon,
  BooksIcon,
  CheckIcon,
  ChevronLeftIcon,
  ChevronRightIcon,
  ClockIcon,
  DatabaseIcon,
  FileTextIcon,
  LayersIcon,
  LogoMark,
  NetworkIcon,
  RefreshIcon,
  SearchIcon,
  ServerIcon,
  SpinnerIcon,
  UploadIcon,
} from './icons'
import type {
  PageText,
  Section,
  ServiceStatus,
  Textbook,
  TextbookDetail,
} from './types'

type ServiceState = 'checking' | 'online' | 'offline'
const MAX_UPLOAD_BYTES = 128 * 1024 * 1024

function formatNumber(value: number) {
  return new Intl.NumberFormat('zh-CN').format(value)
}

function formatDate(value: string) {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '导入时间未知'
  return date.toLocaleDateString('zh-CN', {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
  })
}

function readableError(error: unknown, fallback: string) {
  return error instanceof Error && error.message ? error.message : fallback
}

function ocrMessage(reason?: string | null) {
  if (reason === 'no_extractable_text') return '没有检测到可提取文字，可能是扫描版教材。'
  if (reason === 'very_little_extractable_text') return '可提取文字过少，建议先完成 OCR。'
  return '这本教材需要 OCR 后才能继续生成知识卡片。'
}

function isPdf(file: File) {
  return file.type === 'application/pdf' || file.name.toLowerCase().endsWith('.pdf')
}

function focusMain() {
  window.requestAnimationFrame(() => {
    document.getElementById('main-content')?.focus({ preventScroll: true })
    window.scrollTo({ top: 0 })
  })
}

function Brand() {
  return (
    <div className="brand" aria-label="ZhiWeave 知织">
      <span className="brand-mark"><LogoMark /></span>
      <span className="brand-copy">
        <strong>ZhiWeave <span>知织</span></strong>
        <small>把教材织成可追溯的知识网络</small>
      </span>
    </div>
  )
}

function ServiceIndicator({
  state,
  status,
  checking,
  onRefresh,
}: {
  state: ServiceState
  status: ServiceStatus | null
  checking: boolean
  onRefresh: () => void
}) {
  const label = state === 'online' ? '教材服务在线' : state === 'offline' ? '教材服务离线' : '正在检查服务'

  return (
    <div className={`service-indicator is-${state}`}>
      <span className="service-icon"><ServerIcon /></span>
      <span className="service-copy">
        <strong>
          <span className="service-label-full">{label}</span>
          <span className="service-label-compact">{state === 'online' ? '在线' : state === 'offline' ? '离线' : '检查中'}</span>
        </strong>
        <small>{state === 'online' ? `v${status?.version || '0.1.0'}` : '127.0.0.1:8001'}</small>
      </span>
      <button
        className="icon-button"
        type="button"
        onClick={onRefresh}
        disabled={checking}
        aria-label="重新检查教材服务"
        title="重新检查"
      >
        <RefreshIcon className={checking ? 'is-spinning' : undefined} />
      </button>
    </div>
  )
}

function TextbookStatus({ textbook }: { textbook: Textbook }) {
  if (textbook.requires_ocr) {
    return (
      <span className="status-badge status-warning">
        <AlertIcon />
        待 OCR
      </span>
    )
  }

  return (
    <span className="status-badge status-ready">
      <CheckIcon />
      文本就绪
    </span>
  )
}

function UploadPanel({
  disabled,
  onUploaded,
}: {
  disabled: boolean
  onUploaded: (detail: TextbookDetail) => void
}) {
  const fileInputRef = useRef<HTMLInputElement>(null)
  const filePickerRef = useRef<HTMLButtonElement>(null)
  const [file, setFile] = useState<File | null>(null)
  const [title, setTitle] = useState('')
  const [subject, setSubject] = useState('')
  const [grade, setGrade] = useState('')
  const [uploading, setUploading] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const selectFile = (nextFile?: File) => {
    if (!nextFile) return
    if (!isPdf(nextFile)) {
      setError('请选择 PDF 格式的教材文件。')
      setFile(null)
      if (fileInputRef.current) fileInputRef.current.value = ''
      filePickerRef.current?.focus()
      return
    }
    if (nextFile.size > MAX_UPLOAD_BYTES) {
      setError('教材文件不能超过 128 MiB，请压缩 PDF 后重试。')
      setFile(null)
      if (fileInputRef.current) fileInputRef.current.value = ''
      filePickerRef.current?.focus()
      return
    }

    setFile(nextFile)
    setError('')
    setNotice('')
    if (!title.trim()) setTitle(nextFile.name.replace(/\.pdf$/i, ''))
  }

  const resetForm = () => {
    setFile(null)
    setTitle('')
    setSubject('')
    setGrade('')
    if (fileInputRef.current) fileInputRef.current.value = ''
  }

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setNotice('')
    if (!file) {
      setError('请先选择一本 PDF 教材。')
      filePickerRef.current?.focus()
      return
    }

    setUploading(true)
    setError('')
    try {
      const detail = await uploadTextbook({ file, title, subject, grade })
      onUploaded(detail)
      setNotice(detail.textbook.requires_ocr ? '教材已导入，系统标记为待 OCR。' : '教材已导入，分页文本可以开始审核。')
      resetForm()
    } catch (uploadError) {
      setError(readableError(uploadError, '教材上传失败，请稍后重试。'))
    } finally {
      setUploading(false)
    }
  }

  const busy = disabled || uploading

  return (
    <section className="paper-panel upload-panel" aria-labelledby="upload-heading">
      <div className="panel-heading">
        <span className="panel-icon"><UploadIcon /></span>
        <div>
          <p className="eyebrow">新建教材</p>
          <h2 id="upload-heading">导入 PDF</h2>
        </div>
      </div>
      <p className="panel-intro">系统仅提取分页文本与目录；知识卡片和图谱会在人工核对证据后生成。</p>

      <form className="upload-form" onSubmit={submit}>
        <div className="field-group">
          <label htmlFor="textbook-file">教材文件 <span className="required-mark" aria-hidden="true">*</span></label>
          <input
            ref={fileInputRef}
            id="textbook-file"
            className="visually-hidden"
            type="file"
            accept="application/pdf,.pdf"
            onChange={(event) => selectFile(event.target.files?.[0])}
            disabled={busy}
          />
          <button
            ref={filePickerRef}
            className="file-picker"
            type="button"
            onClick={() => fileInputRef.current?.click()}
            disabled={busy}
          >
            <span className="file-picker-icon"><FileTextIcon /></span>
            <span className="file-picker-copy">
              <strong>{file?.name || '选择 PDF 教材'}</strong>
              <small>{file ? `${(file.size / 1024 / 1024).toFixed(1)} MB` : '文本型与扫描型 PDF 均可导入'}</small>
            </span>
          </button>
        </div>

        <div className="field-group">
          <label htmlFor="textbook-title">教材名</label>
          <input
            id="textbook-title"
            value={title}
            onChange={(event) => setTitle(event.target.value)}
            placeholder="例如：高中数学必修第一册"
            disabled={busy}
          />
        </div>

        <div className="field-row">
          <div className="field-group">
            <label htmlFor="textbook-subject">学科</label>
            <input
              id="textbook-subject"
              value={subject}
              onChange={(event) => setSubject(event.target.value)}
              placeholder="数学"
              disabled={busy}
            />
          </div>
          <div className="field-group">
            <label htmlFor="textbook-grade">年级</label>
            <input
              id="textbook-grade"
              value={grade}
              onChange={(event) => setGrade(event.target.value)}
              placeholder="高一"
              disabled={busy}
            />
          </div>
        </div>

        {error && (
          <p className="form-message is-error" role="alert">
            <AlertIcon />
            {error}
          </p>
        )}
        {notice && (
          <p className="form-message is-success" role="status">
            <CheckIcon />
            {notice}
          </p>
        )}

        <button className="primary-button" type="submit" disabled={busy}>
          {uploading ? <SpinnerIcon className="is-spinning" /> : <UploadIcon />}
          {uploading ? '正在解析教材…' : disabled ? '教材服务未连接' : '上传并解析'}
        </button>
      </form>
    </section>
  )
}

function BookCard({
  textbook,
  opening,
  onOpen,
}: {
  textbook: Textbook
  opening: boolean
  onOpen: () => void
}) {
  const metadata = [textbook.subject, textbook.grade].filter(Boolean).join(' · ')

  return (
    <button className="book-card" type="button" onClick={onOpen} disabled={opening}>
      <span className="book-card-topline">
        <span className="book-glyph"><BookIcon /></span>
        <TextbookStatus textbook={textbook} />
      </span>
      <span className="book-card-copy">
        <strong>{textbook.title}</strong>
        <small title={textbook.filename}>{metadata || textbook.filename}</small>
      </span>
      <span className="book-metrics" aria-label="教材统计">
        <span><small>总页数</small><strong>{formatNumber(textbook.page_count)}</strong></span>
        <span><small>文本页</small><strong>{formatNumber(textbook.text_page_count)}</strong></span>
        <span><small>字符数</small><strong>{formatNumber(textbook.text_char_count)}</strong></span>
      </span>
      <span className="book-card-footer">
        <small>{formatDate(textbook.created_at)}</small>
        <span className="open-label">
          {opening ? <SpinnerIcon className="is-spinning" /> : null}
          {opening ? '正在打开' : '进入审核'}
          {!opening ? <ChevronRightIcon /> : null}
        </span>
      </span>
    </button>
  )
}

function LibraryView({
  books,
  loading,
  error,
  openingId,
  serviceOnline,
  onRefresh,
  onUploaded,
  onOpen,
}: {
  books: Textbook[]
  loading: boolean
  error: string
  openingId: string | null
  serviceOnline: boolean
  onRefresh: () => void
  onUploaded: (detail: TextbookDetail) => void
  onOpen: (textbook: Textbook) => void
}) {
  const [query, setQuery] = useState('')

  const filteredBooks = useMemo(() => {
    const keyword = query.trim().toLowerCase()
    if (!keyword) return books
    return books.filter((book) =>
      [book.title, book.filename, book.subject, book.grade]
        .filter(Boolean)
        .join(' ')
        .toLowerCase()
        .includes(keyword),
    )
  }, [books, query])

  const readyCount = books.filter((book) => !book.requires_ocr).length
  const ocrCount = books.length - readyCount

  return (
    <div className="library-shell">
      <section className="library-overview" aria-labelledby="library-heading">
        <div>
          <p className="eyebrow">教材库</p>
          <h1 id="library-heading">证据先于结论</h1>
          <p>从原始页文本开始整理目录，再进入知识卡片与关系审核。</p>
        </div>
        <div className="overview-stats" aria-label="教材库统计">
          <span><strong>{formatNumber(books.length)}</strong><small>本教材</small></span>
          <span><strong>{formatNumber(readyCount)}</strong><small>文本就绪</small></span>
          <span><strong>{formatNumber(ocrCount)}</strong><small>待 OCR</small></span>
        </div>
      </section>

      <div className="library-layout">
        <aside className="library-sidebar">
          <UploadPanel disabled={!serviceOnline} onUploaded={onUploaded} />
        </aside>

        <section className="library-list" aria-labelledby="books-heading">
          <div className="list-toolbar">
            <div>
              <p className="eyebrow">本地工作集</p>
              <h2 id="books-heading">已导入教材</h2>
            </div>
            <div className="toolbar-actions">
              <label className="search-field">
                <SearchIcon />
                <span className="search-visible-label">搜索</span>
                <input
                  type="search"
                  value={query}
                  onChange={(event) => setQuery(event.target.value)}
                  placeholder="教材名、学科或年级"
                />
              </label>
              <button
                className="secondary-button icon-only"
                type="button"
                onClick={onRefresh}
                disabled={loading}
                aria-label="刷新教材列表"
                title="刷新教材列表"
              >
                <RefreshIcon className={loading ? 'is-spinning' : undefined} />
              </button>
            </div>
          </div>

          {error && (
            <div className="inline-alert" role="alert">
              <AlertIcon />
              <div><strong>教材列表加载失败</strong><p>{error}</p></div>
              <button className="text-button" type="button" onClick={onRefresh}>重试</button>
            </div>
          )}

          {loading && books.length === 0 ? (
            <div className="book-grid" aria-label="正在加载教材">
              {[0, 1, 2, 3].map((item) => <div className="book-skeleton" key={item} />)}
            </div>
          ) : filteredBooks.length > 0 ? (
            <div className="book-grid">
              {filteredBooks.map((book) => (
                <BookCard
                  key={book.id}
                  textbook={book}
                  opening={openingId === book.id}
                  onOpen={() => onOpen(book)}
                />
              ))}
            </div>
          ) : (
            <div className="empty-library">
              <span><BooksIcon /></span>
              <h3>{query.trim() ? '没有匹配的教材' : '还没有导入教材'}</h3>
              <p>{query.trim() ? '换一个教材名、学科或年级试试。' : '从左侧选择 PDF，教材会保存在本地工作集中。'}</p>
            </div>
          )}
        </section>
      </div>
    </div>
  )
}

function TableOfContents({
  sections,
  selectedId,
  onSelect,
}: {
  sections: Section[]
  selectedId: string | null
  onSelect: (section: Section) => void
}) {
  return (
    <aside className="workspace-panel toc-panel" aria-labelledby="toc-heading">
      <div className="workspace-panel-heading">
        <div><p className="eyebrow">结构</p><h2 id="toc-heading">教材目录</h2></div>
        <span className="count-badge">{sections.length} 节</span>
      </div>
      {sections.length > 0 ? (
        <ol className="toc-list">
          {sections.map((section) => (
            <li key={section.id}>
              <button
                type="button"
                className={selectedId === section.id ? 'is-selected' : undefined}
                aria-current={selectedId === section.id ? 'true' : undefined}
                onClick={() => onSelect(section)}
                style={{ paddingLeft: `${16 + Math.min(section.level - 1, 4) * 14}px` }}
              >
                <span>{section.title}</span>
                <small>{section.start_page === section.end_page ? `${section.start_page}` : `${section.start_page}–${section.end_page}`}</small>
              </button>
            </li>
          ))}
        </ol>
      ) : (
        <div className="small-empty-state">
          <LayersIcon />
          <strong>尚未识别目录</strong>
          <p>可先按页审核文本，后续再补充分节。</p>
        </div>
      )}
    </aside>
  )
}

function EvidencePane({ textbook, initialPage }: { textbook: Textbook; initialPage: number }) {
  const requestSequence = useRef(0)
  const [pageNumber, setPageNumber] = useState(initialPage)
  const [jumpPage, setJumpPage] = useState(String(initialPage))
  const [page, setPage] = useState<PageText | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const loadPage = useCallback(async (nextPage: number) => {
    const sequence = ++requestSequence.current
    setLoading(true)
    setError('')
    try {
      const result = await getTextbookPage(textbook.id, nextPage)
      if (sequence !== requestSequence.current) return
      setPage(result)
    } catch (pageError) {
      if (sequence !== requestSequence.current) return
      setPage(null)
      setError(readableError(pageError, '这一页暂时无法读取。'))
    } finally {
      if (sequence === requestSequence.current) setLoading(false)
    }
  }, [textbook.id])

  useEffect(() => {
    setJumpPage(String(pageNumber))
    void loadPage(pageNumber)
  }, [loadPage, pageNumber])

  useEffect(() => {
    setPageNumber(initialPage)
  }, [initialPage])

  const goToPage = (nextPage: number) => {
    const safePage = Math.min(textbook.page_count, Math.max(1, nextPage))
    setPageNumber(safePage)
  }

  const submitJump = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (loading) return
    const parsed = Number.parseInt(jumpPage, 10)
    if (Number.isFinite(parsed)) goToPage(parsed)
  }

  return (
    <section className="workspace-panel evidence-panel" aria-labelledby="evidence-heading">
      <div className="evidence-heading-row">
        <div>
          <p className="eyebrow">原文证据</p>
          <h2 id="evidence-heading">第 {pageNumber} 页</h2>
        </div>
        <span className="evidence-count">{page ? `${formatNumber(page.char_count)} 字符` : '分页文本'}</span>
      </div>

      <div className="page-controls" aria-label="页码切换">
        <button
          className="secondary-button icon-only"
          type="button"
          onClick={() => goToPage(pageNumber - 1)}
          disabled={pageNumber <= 1 || loading}
          aria-label="上一页"
        >
          <ChevronLeftIcon />
        </button>
        <span className="page-position">第 <strong>{pageNumber}</strong> / {textbook.page_count} 页</span>
        <button
          className="secondary-button icon-only"
          type="button"
          onClick={() => goToPage(pageNumber + 1)}
          disabled={pageNumber >= textbook.page_count || loading}
          aria-label="下一页"
        >
          <ChevronRightIcon />
        </button>
        <form className="page-jump" onSubmit={submitJump}>
          <label htmlFor="jump-page">跳转页码</label>
          <input
            id="jump-page"
            type="number"
            min="1"
            max={textbook.page_count}
            value={jumpPage}
            onChange={(event) => setJumpPage(event.target.value)}
            disabled={loading}
          />
          <button className="secondary-button" type="submit" disabled={loading}>前往</button>
        </form>
      </div>

      <article className="page-paper" aria-live="polite" aria-busy={loading}>
        {loading ? (
          <div className="page-loading">
            <SpinnerIcon className="is-spinning" />
            <span>正在读取分页文本…</span>
          </div>
        ) : error ? (
          <div className="page-error" role="alert">
            <AlertIcon />
            <strong>页文本读取失败</strong>
            <p>{error}</p>
            <button className="secondary-button" type="button" onClick={() => void loadPage(pageNumber)}>重试</button>
          </div>
        ) : page?.text.trim() ? (
          <pre>{page.text}</pre>
        ) : (
          <div className="page-error is-muted">
            <FileTextIcon />
            <strong>这一页没有可提取文本</strong>
            <p>{textbook.requires_ocr ? ocrMessage(textbook.ocr_reason) : '可能是插图页、空白页或目录切分边界。'}</p>
          </div>
        )}
      </article>
    </section>
  )
}

function PendingReviewPanel({
  kind,
  title,
  description,
}: {
  kind: 'cards' | 'graph'
  title: string
  description: string
}) {
  const Icon = kind === 'cards' ? LayersIcon : NetworkIcon
  return (
    <section className="pending-panel" aria-labelledby={`pending-${kind}`}>
      <div className="pending-topline">
        <span className="pending-icon"><Icon /></span>
        <span className="pending-badge"><ClockIcon />待处理</span>
      </div>
      <h3 id={`pending-${kind}`}>{title}</h3>
      <p>{description}</p>
      <div className="pending-rule"><span /><i /><span /></div>
      <small>当前阶段不生成未经审核的内容</small>
    </section>
  )
}

function WorkspaceView({ detail, onBack }: { detail: TextbookDetail; onBack: () => void }) {
  const firstSection = detail.sections[0] || null
  const [selectedSection, setSelectedSection] = useState<Section | null>(firstSection)
  const [evidenceStartPage, setEvidenceStartPage] = useState(firstSection?.start_page || 1)

  const selectSection = (section: Section) => {
    setSelectedSection(section)
    setEvidenceStartPage(section.start_page)
    window.requestAnimationFrame(() => document.getElementById('evidence-heading')?.scrollIntoView({ block: 'start' }))
  }

  const textbook = detail.textbook

  return (
    <div className="workspace-shell">
      <section className="workspace-titlebar">
        <button className="secondary-button back-button" type="button" onClick={onBack}>
          <ArrowLeftIcon />
          返回教材库
        </button>
        <div className="workspace-titlecopy">
          <p className="eyebrow">教材审核工作区</p>
          <h1>{textbook.title}</h1>
          <p>{[textbook.subject, textbook.grade, `${textbook.page_count} 页`].filter(Boolean).join(' · ')}</p>
        </div>
        <TextbookStatus textbook={textbook} />
      </section>

      {textbook.requires_ocr && (
        <div className="ocr-banner" role="status">
          <AlertIcon />
          <div><strong>这本教材需要 OCR</strong><p>{ocrMessage(textbook.ocr_reason)}现有页文本仍可逐页检查。</p></div>
        </div>
      )}

      <div className="workspace-grid">
        <TableOfContents
          sections={detail.sections}
          selectedId={selectedSection?.id || null}
          onSelect={selectSection}
        />
        <EvidencePane
          key={`${textbook.id}-${evidenceStartPage}`}
          textbook={textbook}
          initialPage={evidenceStartPage}
        />
        <aside className="review-column" aria-label="后续审核队列">
          <div className="review-column-heading">
            <p className="eyebrow">审核队列</p>
            <h2>结构化结果</h2>
          </div>
          <PendingReviewPanel
            kind="cards"
            title="知识卡片"
            description="待页文本和目录核对后，再提取概念、原理、公式与例题。"
          />
          <PendingReviewPanel
            kind="graph"
            title="关系图谱"
            description="待知识卡片审核后，再建立前置、解释、例证与易混淆关系。"
          />
        </aside>
      </div>
    </div>
  )
}

export default function App() {
  const booksRequestSequence = useRef(0)
  const openRequestSequence = useRef(0)
  const [serviceState, setServiceState] = useState<ServiceState>('checking')
  const [serviceStatus, setServiceStatus] = useState<ServiceStatus | null>(null)
  const [checkingService, setCheckingService] = useState(true)
  const [books, setBooks] = useState<Textbook[]>([])
  const [loadingBooks, setLoadingBooks] = useState(true)
  const [booksError, setBooksError] = useState('')
  const [openingId, setOpeningId] = useState<string | null>(null)
  const [openError, setOpenError] = useState('')
  const [activeDetail, setActiveDetail] = useState<TextbookDetail | null>(null)

  const refreshSystem = useCallback(async () => {
    setCheckingService(true)
    try {
      const result = await checkSystem()
      setServiceStatus(result)
      setServiceState(result.status === 'ok' ? 'online' : 'offline')
    } catch {
      setServiceStatus(null)
      setServiceState('offline')
    } finally {
      setCheckingService(false)
    }
  }, [])

  const refreshBooks = useCallback(async () => {
    const sequence = ++booksRequestSequence.current
    setLoadingBooks(true)
    setBooksError('')
    try {
      const result = await listTextbooks()
      if (sequence !== booksRequestSequence.current) return
      setBooks((current) => {
        const merged = new Map(result.items.map((book) => [book.id, book]))
        current.forEach((book) => {
          if (!merged.has(book.id)) merged.set(book.id, book)
        })
        return Array.from(merged.values())
      })
    } catch (error) {
      if (sequence !== booksRequestSequence.current) return
      setBooksError(readableError(error, '教材列表暂时无法加载。'))
    } finally {
      if (sequence === booksRequestSequence.current) setLoadingBooks(false)
    }
  }, [])

  useEffect(() => {
    void refreshSystem()
    void refreshBooks()
    const timer = window.setInterval(() => void refreshSystem(), 30_000)
    return () => window.clearInterval(timer)
  }, [refreshBooks, refreshSystem])

  const addUploadedBook = (detail: TextbookDetail) => {
    booksRequestSequence.current += 1
    setLoadingBooks(false)
    setBooks((current) => [detail.textbook, ...current.filter((book) => book.id !== detail.textbook.id)])
  }

  const openBook = async (textbook: Textbook) => {
    const sequence = ++openRequestSequence.current
    setOpeningId(textbook.id)
    setOpenError('')
    try {
      const detail = await getTextbook(textbook.id)
      if (sequence !== openRequestSequence.current) return
      setActiveDetail(detail)
      focusMain()
    } catch (error) {
      if (sequence !== openRequestSequence.current) return
      setOpenError(readableError(error, '教材详情暂时无法打开。'))
    } finally {
      if (sequence === openRequestSequence.current) setOpeningId(null)
    }
  }

  const returnToLibrary = () => {
    setActiveDetail(null)
    focusMain()
  }

  return (
    <div className="app-shell">
      <a className="skip-link" href="#main-content">跳到主要内容</a>
      <header className="app-header">
        <Brand />
        <ServiceIndicator
          state={serviceState}
          status={serviceStatus}
          checking={checkingService}
          onRefresh={() => void refreshSystem()}
        />
      </header>

      {openError && (
        <div className="global-message" role="alert">
          <AlertIcon />
          <span>{openError}</span>
          <button type="button" onClick={() => setOpenError('')}>关闭</button>
        </div>
      )}

      <main id="main-content" tabIndex={-1}>
        {activeDetail ? (
          <WorkspaceView key={activeDetail.textbook.id} detail={activeDetail} onBack={returnToLibrary} />
        ) : (
          <LibraryView
            books={books}
            loading={loadingBooks}
            error={booksError}
            openingId={openingId}
            serviceOnline={serviceState === 'online'}
            onRefresh={() => void refreshBooks()}
            onUploaded={addUploadedBook}
            onOpen={(book) => void openBook(book)}
          />
        )}
      </main>

      <footer className="app-footer">
        <span><DatabaseIcon />本地优先</span>
        <span>ZhiWeave 0.1.0</span>
      </footer>
    </div>
  )
}
