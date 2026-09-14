/** 功能：题库中心，支持岗位、难度、题型筛选、查看答题要点并从固定首题开始 AI 面试。 */
import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { useSearchParams } from 'react-router'
import { getQuestionBank } from '../lib/api'
import type { InterviewerProfile, QuestionBankItem, QuestionBankPage as BankPage } from '../types/api'
import { QuestionBankModeNav } from './QuestionBankModeNav'

interface Props {
  token: string
  profiles: InterviewerProfile[]
  unlimited: boolean
  onStart: (item: QuestionBankItem, questionLimit: number) => Promise<void>
  onOpenAiMode: () => void
}

const PAGE_SIZE = 12
const difficultyText: Record<string, string> = { junior: '初级', middle: '中级', senior: '高级' }
const typeText: Record<string, string> = { fundamentals: '基础知识', project: '项目深挖', scenario: '场景设计', behavioral: '行为面试' }

function message(error: unknown): string { return error instanceof Error ? error.message : '题库加载失败，请稍后重试。' }

export function QuestionBankPage({ token, profiles, unlimited, onStart, onOpenAiMode }: Props) {
  const [searchParams, setSearchParams] = useSearchParams()
  const recommendedKeyword = searchParams.get('keyword') ?? ''
  const [page, setPage] = useState<BankPage>({ items: [], total: 0, offset: 0, limit: PAGE_SIZE })
  const [keywordInput, setKeywordInput] = useState(recommendedKeyword)
  const [filters, setFilters] = useState({ keyword: recommendedKeyword, profile_code: searchParams.get('profile_code') ?? '', difficulty: searchParams.get('difficulty') ?? '', question_type: searchParams.get('question_type') ?? '' })
  const [offset, setOffset] = useState(0)
  const [detail, setDetail] = useState<QuestionBankItem | null>(null)
  const [practice, setPractice] = useState<QuestionBankItem | null>(null)
  const [questionLimit, setQuestionLimit] = useState(3)
  const [loading, setLoading] = useState(true)
  const [actionLoading, setActionLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [reloadKey, setReloadKey] = useState(0)

  useEffect(() => {
    let active = true
    setLoading(true); setError(null)
    void getQuestionBank(token, { offset, limit: PAGE_SIZE, ...filters })
      .then((next) => { if (active) setPage(next) })
      .catch((caught) => { if (active) setError(message(caught)) })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [token, offset, filters, reloadKey])

  const pageNumber = Math.floor(page.offset / page.limit) + 1
  const pageCount = Math.max(1, Math.ceil(page.total / page.limit))

  function applyKeyword(event: FormEvent): void { event.preventDefault(); setOffset(0); setFilters((current) => ({ ...current, keyword: keywordInput.trim() })); setReloadKey((value) => value + 1) }
  function reset(): void { setSearchParams({}, { replace: true }); setKeywordInput(''); setOffset(0); setFilters({ keyword: '', profile_code: '', difficulty: '', question_type: '' }) }
  function setFilter(name: 'profile_code' | 'difficulty' | 'question_type', value: string): void { setOffset(0); setFilters({ ...filters, [name]: value }) }
  function prepare(item: QuestionBankItem): void { setDetail(null); setQuestionLimit(3); setPractice(item); setError(null) }

  async function startPractice(): Promise<void> {
    if (!practice) return
    setActionLoading(true); setError(null)
    try { await onStart(practice, questionLimit) } catch (caught) { setError(message(caught)); setPractice(null) } finally { setActionLoading(false) }
  }

  return <main className="workspace page-content question-bank-page">
    <QuestionBankModeNav />
    <section className="bank-hero"><div><p className="eyebrow">QUESTION BANK + AI</p><h1>题库模拟面试</h1><p>选择一道题作为本场固定首题，后续由 AI 根据你的回答继续评分、追问并生成面试报告。</p><div className="bank-mode-notes"><span><b>题库首题</b>题目固定，便于针对性训练</span><span><b>AI 续问</b>动态评分与追问，普通用户消耗 1 次</span></div></div><div className="bank-hero-count"><b>{page.total}</b><span>道可练题目</span><button className="secondary-button" onClick={onOpenAiMode}>切换纯 AI 出题 →</button></div></section>

    <form className="bank-filters" onSubmit={applyKeyword}>
      <label><span>搜索题目</span><input value={keywordInput} onChange={(event) => setKeywordInput(event.target.value)} placeholder="搜索题目、能力点或岗位" /></label>
      <label><span>目标岗位</span><select value={filters.profile_code} onChange={(event) => setFilter('profile_code', event.target.value)}><option value="">全部岗位</option>{profiles.map((profile) => <option key={profile.code} value={profile.code}>{profile.name}</option>)}</select></label>
      <label><span>难度</span><select value={filters.difficulty} onChange={(event) => setFilter('difficulty', event.target.value)}><option value="">全部难度</option><option value="junior">初级</option><option value="middle">中级</option><option value="senior">高级</option></select></label>
      <label><span>题型</span><select value={filters.question_type} onChange={(event) => setFilter('question_type', event.target.value)}><option value="">全部题型</option><option value="fundamentals">基础知识</option><option value="project">项目深挖</option><option value="scenario">场景设计</option><option value="behavioral">行为面试</option></select></label>
      <div><button className="primary-button" type="submit">搜索</button><button className="secondary-button" type="button" onClick={reset}>重置</button></div>
    </form>

    {error && <p className="workspace-error">{error}</p>}
    {loading ? <div className="bank-loading">正在加载精选题目…</div> : page.items.length === 0 ? <div className="empty-state bank-empty"><strong>没有符合条件的题目</strong><span>可以减少筛选条件，或者切换到 AI 动态出题模式。</span></div> : <section className="question-grid">{page.items.map((item, index) => <article className="question-card" key={item.id}><header><span className={`difficulty-tag difficulty-${item.difficulty}`}>{difficultyText[item.difficulty]}</span><span className="question-type-tag">{typeText[item.question_type]}</span><i>{String(page.offset + index + 1).padStart(2, '0')}</i></header><p className="question-role">{item.target_role} · {item.competency}</p><h2>{item.content}</h2><footer><button className="text-action" onClick={() => setDetail(item)}>查看答题要点</button><button className="primary-button" onClick={() => prepare(item)}>从此题开始</button></footer></article>)}</section>}

    {page.total > page.limit && <nav className="bank-pagination" aria-label="题库分页"><button className="secondary-button" disabled={pageNumber <= 1 || loading} onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}>上一页</button><span>第 {pageNumber} / {pageCount} 页</span><button className="secondary-button" disabled={pageNumber >= pageCount || loading} onClick={() => setOffset(offset + PAGE_SIZE)}>下一页</button></nav>}

    {detail && <div className="modal-backdrop" role="presentation" onMouseDown={() => setDetail(null)}><section className="bank-detail-modal" role="dialog" aria-modal="true" aria-label="题目答题要点" onMouseDown={(event) => event.stopPropagation()}><header><div><p className="eyebrow">ANSWER FRAMEWORK</p><h2>{detail.target_role}</h2><span>{difficultyText[detail.difficulty]} · {typeText[detail.question_type]} · {detail.competency}</span></div><button className="modal-close" aria-label="关闭" onClick={() => setDetail(null)}>×</button></header><div className="bank-question-copy"><small>QUESTION</small><h3>{detail.content}</h3></div><div className="answer-outline"><small>REFERENCE POINTS</small><h3>参考答题要点</h3><ol>{detail.answer_outline.map((point) => <li key={point}>{point}</li>)}</ol><p>答题时请结合自己的真实经历组织表达，不必机械背诵。</p></div><footer><button className="secondary-button" onClick={() => setDetail(null)}>关闭</button><button className="primary-button" onClick={() => prepare(detail)}>用这道题开始练习</button></footer></section></div>}

    {practice && <div className="modal-backdrop"><section className="bank-practice-modal" role="dialog" aria-modal="true"><span className="practice-mark">Q</span><p className="eyebrow">QUESTION BANK + AI</p><h2>以这道题开始模拟面试</h2><p className="practice-question">{practice.content}</p><label><span>本场题目数量</span><select value={questionLimit} onChange={(event) => setQuestionLimit(Number(event.target.value))}><option value={1}>1 题专项练习</option><option value={3}>3 题快速练习</option><option value={5}>5 题完整练习</option></select></label><p className="practice-tip">首题来自题库；后续题目、评分、追问和报告继续由 AI 动态生成。{unlimited ? '管理员账号不扣减面试次数。' : '本操作消耗 1 次面试次数。'}</p><div><button className="secondary-button" onClick={() => setPractice(null)} disabled={actionLoading}>取消</button><button className="primary-button" onClick={() => void startPractice()} disabled={actionLoading}>{actionLoading ? '正在创建面试…' : '确认开始'}</button></div></section></div>}
  </main>
}
