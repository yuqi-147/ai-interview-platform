/** 功能：纯题库学习页，仅浏览题目和答案，不创建面试、不消耗面试次数。 */
import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { getQuestionBank } from '../lib/api'
import type { InterviewerProfile, QuestionBankPage as BankPage } from '../types/api'
import { QuestionBankModeNav } from './QuestionBankModeNav'

interface Props { token: string; profiles: InterviewerProfile[] }
type FilterName = 'profile_code' | 'difficulty' | 'question_type'

const PAGE_SIZE = 12
const difficultyText: Record<string, string> = { junior: '初级', middle: '中级', senior: '高级' }
const typeText: Record<string, string> = { fundamentals: '基础知识', project: '项目深挖', scenario: '场景设计', behavioral: '行为面试' }

function message(error: unknown): string { return error instanceof Error ? error.message : '题库加载失败，请稍后重试。' }

export function QuestionBankStudyPage({ token, profiles }: Props) {
  const [page, setPage] = useState<BankPage>({ items: [], total: 0, offset: 0, limit: PAGE_SIZE })
  const [keywordInput, setKeywordInput] = useState('')
  const [filters, setFilters] = useState({ keyword: '', profile_code: '', difficulty: '', question_type: '' })
  const [offset, setOffset] = useState(0)
  const [expanded, setExpanded] = useState<Set<number>>(new Set())
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let active = true
    setLoading(true); setError(null)
    void getQuestionBank(token, { offset, limit: PAGE_SIZE, ...filters })
      .then((next) => { if (active) { setPage(next); setExpanded(new Set()) } })
      .catch((caught) => { if (active) setError(message(caught)) })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [token, offset, filters])

  const pageNumber = Math.floor(page.offset / page.limit) + 1
  const pageCount = Math.max(1, Math.ceil(page.total / page.limit))

  function applyKeyword(event: FormEvent): void { event.preventDefault(); setOffset(0); setFilters((current) => ({ ...current, keyword: keywordInput.trim() })) }
  function setFilter(name: FilterName, value: string): void { setOffset(0); setFilters((current) => ({ ...current, [name]: value })) }
  function reset(): void { setKeywordInput(''); setOffset(0); setFilters({ keyword: '', profile_code: '', difficulty: '', question_type: '' }) }
  function chooseProfile(value: string): void { setFilter('profile_code', value) }
  function toggle(id: number): void { setExpanded((current) => { const next = new Set(current); if (next.has(id)) next.delete(id); else next.add(id); return next }) }
  function toggleAll(): void { setExpanded((current) => current.size === page.items.length ? new Set() : new Set(page.items.map((item) => item.id))) }

  return <main className="workspace page-content question-bank-page study-bank-page">
    <QuestionBankModeNav />
    <section className="study-hero">
      <div><p className="eyebrow">SELF-PACED LEARNING</p><h1>纯题库学习</h1><p>按岗位、难度和题型系统刷题，展开即可查看答题框架。整个过程不会创建面试记录，也不会消耗面试次数。</p></div>
      <div className="study-free-badge"><span>FREE</span><b>免费学习</b><small>不限浏览次数</small></div>
    </section>

    <section className="study-bank-layout">
      <aside className="study-categories">
        <p>岗位分类</p>
        <button className={filters.profile_code === '' ? 'active' : ''} onClick={() => chooseProfile('')}><span>全部岗位</span><i>›</i></button>
        {profiles.map((profile) => <button key={profile.code} className={filters.profile_code === profile.code ? 'active' : ''} onClick={() => chooseProfile(profile.code)}><span>{profile.name}</span><i>›</i></button>)}
        <div><b>学习建议</b><span>先独立构思，再展开答案对照。参考要点用于补漏，不建议机械背诵。</span></div>
      </aside>

      <div className="study-content">
        <form className="study-filterbar" onSubmit={applyKeyword}>
          <label className="study-search"><span>搜索</span><input value={keywordInput} onChange={(event) => setKeywordInput(event.target.value)} placeholder="搜索题目或能力点" /></label>
          <label><span>难度</span><select value={filters.difficulty} onChange={(event) => setFilter('difficulty', event.target.value)}><option value="">全部难度</option><option value="junior">初级</option><option value="middle">中级</option><option value="senior">高级</option></select></label>
          <label><span>题型</span><select value={filters.question_type} onChange={(event) => setFilter('question_type', event.target.value)}><option value="">全部题型</option><option value="fundamentals">基础知识</option><option value="project">项目深挖</option><option value="scenario">场景设计</option><option value="behavioral">行为面试</option></select></label>
          <div><button className="primary-button" type="submit">搜索</button><button className="secondary-button" type="button" onClick={reset}>重置</button></div>
        </form>

        <header className="study-list-heading"><div><h2>{filters.profile_code ? profiles.find((item) => item.code === filters.profile_code)?.name : '全部精选题目'}</h2><span>共找到 {page.total} 道题</span></div>{page.items.length > 0 && <button className="text-action" onClick={toggleAll}>{expanded.size === page.items.length ? '收起本页答案' : '展开本页答案'}</button>}</header>

        {error && <p className="workspace-error">{error}</p>}
        {loading ? <div className="bank-loading">正在加载题目…</div> : page.items.length === 0 ? <div className="empty-state bank-empty"><strong>没有符合条件的题目</strong><span>可以减少筛选条件后再试。</span></div> : <div className="study-question-list">{page.items.map((item, index) => {
          const isOpen = expanded.has(item.id)
          return <article className={`study-question-item${isOpen ? ' expanded' : ''}`} key={item.id}>
            <button className="study-question-trigger" aria-expanded={isOpen} aria-controls={`answer-${item.id}`} onClick={() => toggle(item.id)}>
              <span className="study-question-number">{String(page.offset + index + 1).padStart(2, '0')}</span>
              <span className="study-question-copy"><span className="study-question-tags"><i>{item.target_role}</i><i>{difficultyText[item.difficulty]}</i><i>{typeText[item.question_type]}</i></span><b>{item.content}</b><small>考察能力：{item.competency}</small></span>
              <span className="study-expand-label">{isOpen ? '收起答案' : '查看答案'} <i>⌄</i></span>
            </button>
            {isOpen && <div className="study-answer-panel" id={`answer-${item.id}`}><header><span>参考答题框架</span><small>结合真实项目和经历组织表达</small></header><ol>{item.answer_outline.map((point) => <li key={point}>{point}</li>)}</ol></div>}
          </article>
        })}</div>}

        {page.total > page.limit && <nav className="bank-pagination" aria-label="题库分页"><button className="secondary-button" disabled={pageNumber <= 1 || loading} onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}>上一页</button><span>第 {pageNumber} / {pageCount} 页</span><button className="secondary-button" disabled={pageNumber >= pageCount || loading} onClick={() => setOffset(offset + PAGE_SIZE)}>下一页</button></nav>}
      </div>
    </section>
  </main>
}
