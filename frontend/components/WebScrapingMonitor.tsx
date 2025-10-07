'use client'
import React, { useEffect, useMemo, useState } from 'react'
import { Search, Filter, Sparkles, Newspaper, Shield, Clock, AlertTriangle, CheckCircle2, Mail } from 'lucide-react'

type ScrapingItem = {
  id: number
  url: string
  canonical_url: string
  title: string
  content: string
  published_at?: string | null
  source_name: string
  source_url: string
  hash: string
  analysis: boolean
  status: string
  error_message?: string | null
  created_at: string
  processed_at?: string | null
}

type ScrapingResponse = {
  total: number
  items: ScrapingItem[]
}

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? 'http://localhost:6969'
const STATUS_FILTERS = ['all', 'pending', 'processing', 'processed', 'failed'] as const
type StatusFilter = (typeof STATUS_FILTERS)[number]
const ANALYSIS_FILTERS = ['all', 'pending-analysis', 'analyzed'] as const
type AnalysisFilter = (typeof ANALYSIS_FILTERS)[number]

export default function WebScrapingMonitor() {
  const [query, setQuery] = useState('')
  const [status, setStatus] = useState<StatusFilter>('all')
  const [analysisFilter, setAnalysisFilter] = useState<AnalysisFilter>('all')
  const [items, setItems] = useState<ScrapingItem[]>([])
  const [loading, setLoading] = useState(false)
  const [selected, setSelected] = useState<ScrapingItem | null>(null)
  const [bulkAnalyzing, setBulkAnalyzing] = useState(false)
  const [bulkMessage, setBulkMessage] = useState<string | null>(null)
  const [total, setTotal] = useState(0)
  const [sendingTestEmail, setSendingTestEmail] = useState(false)
  const [testEmailMessage, setTestEmailMessage] = useState<string | null>(null)
  const [testEmailStatus, setTestEmailStatus] = useState<'idle' | 'success' | 'error'>('idle')

  const visibleIds = useMemo(() => items.map((item) => item.id), [items])

  const fetchItems = async () => {
    setLoading(true)
    const params = new URLSearchParams()
    params.set('limit', '100')
    if (query.trim()) params.set('search', query.trim())
    if (status !== 'all') params.set('status', status)
    if (analysisFilter === 'pending-analysis') params.set('analysis', 'false')
    if (analysisFilter === 'analyzed') params.set('analysis', 'true')
    try {
      const res = await fetch(`${API_BASE}/api/v2/web-scraping?${params.toString()}`, { cache: 'no-store' })
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      const data: ScrapingResponse = await res.json()
      setItems(data.items)
      setTotal(data.total)
      if (data.items.length) {
        setSelected((prev) => (prev ? data.items.find((item) => item.id === prev.id) ?? data.items[0] : data.items[0]))
      } else {
        setSelected(null)
      }
    } catch (error) {
      console.error('Failed to fetch scraped news:', error)
      setItems([])
      setSelected(null)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    fetchItems()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [query, status, analysisFilter])

  const handleAnalyzeVisible = async () => {
    if (!visibleIds.length) {
      setBulkMessage('ไม่มีรายการสำหรับวิเคราะห์ในมุมมองนี้')
      return
    }
    setBulkMessage(null)
    setBulkAnalyzing(true)
    try {
      const res = await fetch(`${API_BASE}/api/v2/process-scraping`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ scraping_ids: visibleIds, force_reprocess: false }),
      })
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      const data = await res.json() as { processed_count: number; success_count: number; failed_count: number; errors: string[] }
      const summary = [`Processed ${data.processed_count}`, `Success ${data.success_count}`]
      if (data.failed_count) summary.push(`Failed ${data.failed_count}`)
      if (data.errors.length) console.error('Scraping analysis errors:', data.errors)
      setBulkMessage(summary.join(' • '))
      await fetchItems()
    } catch (error) {
      console.error('Failed to analyze scraped news:', error)
      setBulkMessage('ไม่สามารถเรียก AI วิเคราะห์ได้ กรุณาลองใหม่')
    } finally {
      setBulkAnalyzing(false)
    }
  }

  const handleAnalyzeAllPending = async () => {
    setBulkMessage(null)
    setBulkAnalyzing(true)
    try {
      const res = await fetch(`${API_BASE}/api/v2/process-scraping/all`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ force_reprocess: false }),
      })
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      const data = await res.json() as { processed_count: number; success_count: number; failed_count: number; errors: string[] }
      const summary = [`Processed ${data.processed_count}`, `Success ${data.success_count}`]
      if (data.failed_count) summary.push(`Failed ${data.failed_count}`)
      if (data.errors.length) console.error('Scraping analysis errors:', data.errors)
      setBulkMessage(summary.join(' • '))
      await fetchItems()
    } catch (error) {
      console.error('Failed to analyze all scraped news:', error)
      setBulkMessage('ไม่สามารถเรียก AI วิเคราะห์ทั้งหมดได้ กรุณาลองใหม่')
    } finally {
      setBulkAnalyzing(false)
    }
  }

  const handleAnalyzeAllNews = async () => {
    setBulkMessage(null)
    setBulkAnalyzing(true)
    try {
      const res = await fetch(`${API_BASE}/api/v2/process-scraping/all-news`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ force_reprocess: false }),
      })
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      const data = await res.json() as { processed_count: number; success_count: number; failed_count: number; errors: string[] }
      const summary = [`Processed ${data.processed_count}`, `Success ${data.success_count}`]
      if (data.failed_count) summary.push(`Failed ${data.failed_count}`)
      if (data.errors.length) console.error('Scraping analysis errors:', data.errors)
      setBulkMessage(summary.join(' • '))
      await fetchItems()
    } catch (error) {
      console.error('Failed to analyze all news:', error)
      setBulkMessage('ไม่สามารถเรียก AI วิเคราะห์ข่าวทั้งหมดในระบบได้ กรุณาลองใหม่')
    } finally {
      setBulkAnalyzing(false)
    }
  }

  const handleSendTestEmail = async () => {
    setTestEmailMessage(null)
    setTestEmailStatus('idle')
    setSendingTestEmail(true)
    const fallbackSuccess = 'Test email sent successfully.'
    const fallbackError = 'Unable to send test email. Please verify email settings.'
    try {
      const res = await fetch(`${API_BASE}/api/v2/email/test`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({}),
      })
      let data: { status?: string; detail?: string } = {}
      try {
        data = await res.json()
      } catch (error) {
        data = {}
      }

      if (!res.ok) {
        setTestEmailStatus('error')
        setTestEmailMessage(data.detail ?? fallbackError)
        return
      }

      if (data.status === 'sent') {
        setTestEmailStatus('success')
        setTestEmailMessage(data.detail ?? fallbackSuccess)
      } else {
        setTestEmailStatus('error')
        setTestEmailMessage(data.detail ?? fallbackError)
      }
    } catch (error) {
      console.error('Failed to send test email:', error)
      setTestEmailStatus('error')
      setTestEmailMessage(fallbackError)
    } finally {
      setSendingTestEmail(false)
    }
  }

  const formatDate = (value?: string | null) => (value ? new Date(value).toLocaleString() : '-')

  const statusBadge = (item: ScrapingItem) => {
    const base = 'inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium'
    if (item.status === 'failed') return <span className={`${base} bg-red-100 text-red-700 dark:bg-red-500/10 dark:text-red-300`}><AlertTriangle className='w-3 h-3' /> failed</span>
    if (item.status === 'processed') return <span className={`${base} bg-emerald-100 text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-300`}><CheckCircle2 className='w-3 h-3' /> processed</span>
    if (item.status === 'processing') return <span className={`${base} bg-blue-100 text-blue-700 dark:bg-blue-500/10 dark:text-blue-300`}><Sparkles className='w-3 h-3' /> processing</span>
    return <span className={`${base} bg-zinc-200 text-zinc-800 dark:bg-zinc-700/60 dark:text-zinc-100`}>pending</span>
  }

  return (
    <div className='min-h-screen'>
      <header className='sticky top-0 z-40 backdrop-blur bg-white/70 dark:bg-zinc-950/70 border-b border-zinc-200/60 dark:border-zinc-800'>
        <div className='max-w-7xl mx-auto px-4 py-3 flex items-center gap-3'>
          <div className='flex items-center gap-2'>
            <Shield className='w-6 h-6' />
            <span className='font-bold text-lg'>Scraped News Monitor</span>
          </div>
          <div className='flex-1' />
          <div className='relative w-full max-w-xl'>
            <Search className='w-5 h-5 absolute left-3 top-1/2 -translate-y-1/2 opacity-70' />
            <input
              className='w-full pl-10 pr-12 py-2 rounded-2xl bg-zinc-100 dark:bg-zinc-900 border border-zinc-200 dark:border-zinc-800 outline-none'
              placeholder='ค้นหาจากหัวข้อหรือเนื้อหา'
              value={query}
              onChange={(event) => setQuery(event.target.value)}
            />
            <button className='absolute right-1 top-1/2 -translate-y-1/2 px-3 py-1.5 rounded-xl border border-zinc-300 dark:border-zinc-700 text-sm flex items-center gap-1'>
              <Filter className='w-4 h-4' /> Filter
            </button>
          </div>
        </div>
      </header>

      <main className='max-w-7xl mx-auto px-4 py-6 grid grid-cols-12 gap-6'>
        <div className='col-span-12 lg:col-span-8'>
          <div className='mb-4 flex flex-wrap items-center gap-3'>
            <button
              type='button'
              onClick={handleAnalyzeVisible}
              className='inline-flex items-center gap-2 rounded-xl border border-blue-500 px-3 py-1.5 text-xs font-medium text-blue-600 hover:bg-blue-50 disabled:cursor-not-allowed disabled:opacity-60'
              disabled={bulkAnalyzing || loading}
            >
              <Sparkles className='w-4 h-4' />
              {bulkAnalyzing ? 'กำลังวิเคราะห์...' : 'วิเคราะห์ข่าวที่แสดง'}
            </button>
            <button
              type='button'
              onClick={handleAnalyzeAllPending}
              className='inline-flex items-center gap-2 rounded-xl border border-emerald-500 px-3 py-1.5 text-xs font-medium text-emerald-600 hover:bg-emerald-50 disabled:cursor-not-allowed disabled:opacity-60'
              disabled={bulkAnalyzing}
            >
              <Sparkles className='w-4 h-4' />
              วิเคราะห์ข่าวที่ยังไม่วิเคราะห์ทั้งหมด
            </button>
            <button
              type='button'
              onClick={handleSendTestEmail}
              className='inline-flex items-center gap-2 rounded-xl border border-purple-500 px-3 py-1.5 text-xs font-medium text-purple-600 hover:bg-purple-50 disabled:cursor-not-allowed disabled:opacity-60'
              disabled={sendingTestEmail}
            >
              <Mail className='w-4 h-4' />
              {sendingTestEmail ? 'Sending test email...' : 'Send test email'}
            </button>
            {bulkMessage && (
              <span className={`w-full text-xs ${bulkMessage.startsWith('ไม่สามารถ') ? 'text-red-500' : 'text-green-600'}`}>
                {bulkMessage}
              </span>
            )}
            {testEmailMessage && (
              <span className={`w-full text-xs ${testEmailStatus === 'success' ? 'text-emerald-600' : 'text-red-500'}`}>
                {testEmailMessage}
              </span>
            )}
            <span className='ml-auto text-xs opacity-60'>รวมทั้งหมด {total.toLocaleString()} รายการ</span>
          </div>

          <div className='mb-3 flex flex-wrap gap-2'>
            {STATUS_FILTERS.map((value) => (
              <button
                key={value}
                type='button'
                className={`px-3 py-1 text-xs rounded-2xl border transition-colors ${status === value ? 'border-blue-500 bg-blue-500 text-white' : 'border-zinc-300 dark:border-zinc-700 hover:bg-zinc-100 dark:hover:bg-zinc-800/60'}`}
                onClick={() => setStatus(value)}
              >
                {value}
              </button>
            ))}
          </div>

          <div className='mb-3 flex flex-wrap gap-2'>
            {ANALYSIS_FILTERS.map((value) => (
              <button
                key={value}
                type='button'
                className={`px-3 py-1 text-xs rounded-2xl border transition-colors ${analysisFilter === value ? 'border-emerald-500 bg-emerald-500 text-white' : 'border-zinc-300 dark:border-zinc-700 hover:bg-zinc-100 dark:hover:bg-zinc-800/60'}`}
                onClick={() => setAnalysisFilter(value)}
              >
                {value === 'all' ? 'ทั้งหมด' : value === 'analyzed' ? 'วิเคราะห์แล้ว' : 'ยังไม่วิเคราะห์'}
              </button>
            ))}
          </div>

          <div className='grid grid-cols-1 md:grid-cols-2 gap-4'>
            {loading && (
              <div className='col-span-full text-sm opacity-60'>กำลังโหลดข้อมูล...</div>
            )}
            {!loading && items.length === 0 && (
              <div className='col-span-full text-sm opacity-60'>ไม่พบข้อมูล</div>
            )}
            {items.map((item) => {
              const isSelected = selected?.id === item.id
              return (
                <div
                  key={item.id}
                  className={`rounded-2xl border transition-shadow bg-white dark:bg-zinc-950 ${isSelected ? 'border-blue-500 shadow-lg' : 'border-zinc-200 dark:border-zinc-800 hover:shadow-md'}`}
                  onMouseEnter={() => setSelected(item)}
                  onFocus={() => setSelected(item)}
                >
                  <div className='p-4 space-y-3'>
                    <div className='flex items-center justify-between gap-3'>
                      <span className='text-xs opacity-70 flex items-center gap-1'>
                        <Newspaper className='w-3.5 h-3.5' />
                        {item.source_name || 'unknown'}
                      </span>
                      {statusBadge(item)}
                    </div>
                    <h3 className='font-semibold leading-snug line-clamp-2'>{item.title}</h3>
                    <div className='text-xs opacity-70'>สร้างเมื่อ {formatDate(item.created_at)}</div>
                    <p className='text-sm opacity-80 line-clamp-3'>{item.content || 'ไม่มีเนื้อหา'}</p>
                  </div>
                </div>
              )
            })}
          </div>
        </div>

        <div className='col-span-12 lg:col-span-4'>
          <div className='sticky top-24 space-y-4'>
            <div className='rounded-2xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-950 p-5 shadow-sm'>
              <div className='flex items-center gap-2'>
                <span className='inline-flex h-8 w-8 items-center justify-center rounded-xl bg-blue-100 text-blue-600 dark:bg-blue-500/10 dark:text-blue-200'>
                  <Sparkles className='w-4 h-4' />
                </span>
                <div>
                  <div className='font-semibold'>รายละเอียดข่าว</div>
                  <div className='text-xs opacity-70'>ดูข้อมูลล่าสุดก่อนวิเคราะห์</div>
                </div>
              </div>

              <div className='mt-4 space-y-4'>
                {selected ? (
                  <>
                    <div className='space-y-2'>
                      <div className='text-sm font-semibold leading-snug'>{selected.title}</div>
                      <div className='flex flex-wrap items-center gap-2 text-xs opacity-70'>
                        <span className='inline-flex items-center gap-1'>
                          <Newspaper className='w-3.5 h-3.5' />
                          {selected.source_name || 'unknown'}
                        </span>
                        <span className='inline-flex items-center gap-1'>
                          <Clock className='w-3.5 h-3.5' />
                          {formatDate(selected.published_at)}
                        </span>
                      </div>
                      <div className='flex flex-wrap items-center gap-2 text-xs'>
                        {statusBadge(selected)}
                        <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium ${selected.analysis ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-300' : 'bg-zinc-200 text-zinc-800 dark:bg-zinc-700/60 dark:text-zinc-100'}`}>
                          <Shield className='w-3 h-3' />
                          {selected.analysis ? 'วิเคราะห์แล้ว' : 'ยังไม่วิเคราะห์'}
                        </span>
                      </div>
                    </div>

                    <div>
                      <div className='text-xs font-semibold uppercase opacity-70 mb-1'>เนื้อหา</div>
                      <p className='text-sm leading-relaxed whitespace-pre-line'>{selected.content || 'ไม่มีเนื้อหา'}</p>
                    </div>

                    {selected.error_message && (
                      <div className='text-xs text-red-500'>ข้อผิดพลาด: {selected.error_message}</div>
                    )}

                    <div className='text-xs opacity-70 space-y-1'>
                      <div>สร้างเมื่อ: {formatDate(selected.created_at)}</div>
                      <div>ประมวลผลล่าสุด: {formatDate(selected.processed_at)}</div>
                    </div>

                    <div className='flex flex-wrap gap-2'>
                      <a
                        href={selected.url || selected.canonical_url}
                        target='_blank'
                        rel='noreferrer'
                        className='inline-flex items-center gap-2 text-xs text-blue-600 hover:text-blue-700'
                      >
                        เปิดต้นฉบับ
                      </a>
                      <a
                        href={selected.source_url}
                        target='_blank'
                        rel='noreferrer'
                        className='inline-flex items-center gap-2 text-xs text-blue-600 hover:text-blue-700'
                      >
                        แหล่งข่าว
                      </a>
                    </div>
                  </>
                ) : (
                  <p className='text-sm opacity-70'>เลือกข่าวจากรายการเพื่อดูรายละเอียด</p>
                )}
              </div>
            </div>
          </div>
        </div>
      </main>

      <button
        type='button'
        onClick={handleAnalyzeAllNews}
        className='fixed bottom-6 right-6 z-50 inline-flex items-center gap-2 rounded-full bg-purple-600 px-6 py-3 text-sm font-medium text-white shadow-lg transition-colors hover:bg-purple-700 focus:outline-none focus:ring-2 focus:ring-purple-500 focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-60'
        disabled={bulkAnalyzing}
      >
        <Sparkles className='w-5 h-5' />
        {bulkAnalyzing ? 'กำลังวิเคราะห์ข่าวทั้งหมด...' : 'วิเคราะห์ข่าวทั้งหมดในระบบ'}
      </button>
    </div>
  )
}
