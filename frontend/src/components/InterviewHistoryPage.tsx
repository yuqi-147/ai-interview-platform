/** 功能：面试历史中心，提供筛选分页、答题明细、报告入口、重新练习和删除。 */
import { useEffect, useMemo, useState } from 'react'
import type { FormEvent } from 'react'
import { deleteInterview, getInterviewHistoryDetail, getInterviewHistoryPage } from '../lib/api'
import type { InterviewAnswerDetail, InterviewHistoryDetail, InterviewHistoryItem, InterviewHistoryPage as HistoryPage } from '../types/api'

interface Props {
  token: string
  unlimited: boolean
  onContinue: (item: InterviewHistoryItem) => void
  onReport: (id: number) => void
  onRetry: (item: InterviewHistoryItem) => Promise<void>
  onPracticeWrong: (interviewId: number, questionId: number) => Promise<void>
}

type Confirmation =
  | { action: 'retry' | 'delete'; item: InterviewHistoryItem }
  | { action: 'wrong'; interviewId: number; question: InterviewAnswerDetail }

const difficulties: Record<string, string> = { junior: '初级', middle: '中级', senior: '高级' }
const statusText: Record<string, string> = { generating: '生成中', completed: '已完成', in_progress: '进行中', paused: '已暂停', ready_to_complete: '待生成报告', failed: '生成失败' }
const resumable = new Set(['in_progress', 'paused', 'ready_to_complete'])
const PAGE_SIZE = 8

function formatDate(value: string): string { return new Date(value).toLocaleString('zh-CN', { year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' }) }
function formatDuration(value: number): string { const minutes = Math.floor(value / 60); const seconds = value % 60; return `${minutes} 分 ${String(seconds).padStart(2, '0')} 秒` }
function message(error: unknown): string { return error instanceof Error ? error.message : '请求失败，请稍后重试。' }

export function InterviewHistoryPage({ token, unlimited, onContinue, onReport, onRetry, onPracticeWrong }: Props) {
  const [page, setPage] = useState<HistoryPage>({ items: [], total: 0, offset: 0, limit: PAGE_SIZE })
  const [keywordInput, setKeywordInput] = useState('')
  const [filters, setFilters] = useState({ keyword: '', status: '', difficulty: '' })
  const [offset, setOffset] = useState(0)
  const [detail, setDetail] = useState<InterviewHistoryDetail | null>(null)
  const [confirm, setConfirm] = useState<Confirmation | null>(null)
  const [loading, setLoading] = useState(true)
  const [actionLoading, setActionLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [reloadKey, setReloadKey] = useState(0)

  useEffect(() => {
    let active = true
    setLoading(true)
    setError(null)
    void getInterviewHistoryPage(token, { offset, limit: PAGE_SIZE, ...filters })
      .then((next) => { if (active) setPage(next) })
      .catch((caught) => { if (active) setError(message(caught)) })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [token, offset, filters, reloadKey])

  const pageNumber = Math.floor(page.offset / page.limit) + 1
  const pageCount = Math.max(1, Math.ceil(page.total / page.limit))
  const pageAverage = useMemo(() => { const scores = page.items.flatMap((item) => item.overall_score === null ? [] : [item.overall_score]); return scores.length ? Math.round(scores.reduce((sum, score) => sum + score, 0) / scores.length) : null }, [page.items])

  function applyFilters(event: FormEvent): void { event.preventDefault(); setOffset(0); setFilters((current) => ({ ...current, keyword: keywordInput.trim() })); setReloadKey((value) => value + 1) }
  function resetFilters(): void { setKeywordInput(''); setOffset(0); setFilters({ keyword: '', status: '', difficulty: '' }) }

  async function openDetail(id: number): Promise<void> {
    setActionLoading(true); setError(null)
    try { setDetail(await getInterviewHistoryDetail(token, id)) } catch (caught) { setError(message(caught)) } finally { setActionLoading(false) }
  }

  async function executeConfirmed(): Promise<void> {
    if (!confirm) return
    setActionLoading(true); setError(null)
    try {
      if (confirm.action === 'retry') await onRetry(confirm.item)
      else if (confirm.action === 'wrong') await onPracticeWrong(confirm.interviewId, confirm.question.question_id)
      else { await deleteInterview(token, confirm.item.id); setDetail(null); setConfirm(null); if (page.items.length === 1 && offset > 0) setOffset(Math.max(0, offset - PAGE_SIZE)); else setReloadKey((value) => value + 1) }
    } catch (caught) { setError(message(caught)); setConfirm(null) } finally { setActionLoading(false) }
  }

  return <main className="workspace page-content history-center">
    <section className="page-intro history-intro"><div><p className="eyebrow">PRACTICE ARCHIVE</p><h1>面试历史中心</h1><p>回看每一道回答与评分，继续未完成的练习，或按相同配置再练一次。</p></div><div className="history-overview"><span><b>{page.total}</b>筛选结果</span><span><b>{pageAverage ?? '—'}</b>本页均分</span></div></section>

    <form className="history-filters" onSubmit={applyFilters}>
      <label><span>岗位关键词</span><input value={keywordInput} onChange={(event) => setKeywordInput(event.target.value)} placeholder="例如：Python、产品经理" /></label>
      <label><span>面试状态</span><select value={filters.status} onChange={(event) => { setOffset(0); setFilters({ ...filters, status: event.target.value }) }}><option value="">全部状态</option><option value="completed">已完成</option><option value="in_progress">进行中</option><option value="paused">已暂停</option><option value="ready_to_complete">待生成报告</option><option value="failed">生成失败</option></select></label>
      <label><span>面试难度</span><select value={filters.difficulty} onChange={(event) => { setOffset(0); setFilters({ ...filters, difficulty: event.target.value }) }}><option value="">全部难度</option><option value="junior">初级</option><option value="middle">中级</option><option value="senior">高级</option></select></label>
      <div className="history-filter-actions"><button className="primary-button" type="submit">查询</button><button className="secondary-button" type="button" onClick={resetFilters}>重置</button></div>
    </form>

    {error && <p className="workspace-error">{error}</p>}
    {loading ? <div className="history-loading">正在整理你的面试记录…</div> : page.items.length === 0 ? <div className="empty-state history-empty"><strong>没有找到符合条件的记录</strong><span>调整筛选条件，或者前往工作台开始一次新的模拟面试。</span></div> : <section className="history-card-list">{page.items.map((item) => <article className="history-record" key={item.id}>
      <div className="history-record-score"><b>{item.overall_score ?? '—'}</b><span>{item.overall_score === null ? '暂无总分' : '综合得分'}</span></div>
      <div className="history-record-main"><div className="history-record-title"><span className={`status-pill status-${item.status}`}>{statusText[item.status] ?? item.status}</span><h2>{item.target_role}</h2></div><p>{difficulties[item.difficulty] ?? item.difficulty}难度 · 已答 {item.answered_question_count}/{item.question_limit} 题 · {formatDate(item.created_at)}</p><div className="history-record-progress"><i style={{ width: `${Math.min(100, item.question_limit ? item.answered_question_count / item.question_limit * 100 : 0)}%` }} /></div></div>
      <div className="history-record-actions"><button className="secondary-button" onClick={() => void openDetail(item.id)} disabled={actionLoading}>答题明细</button>{item.status === 'completed' && <button className="primary-button" onClick={() => onReport(item.id)}>查看报告</button>}{resumable.has(item.status) && <button className="primary-button" onClick={() => onContinue(item)}>继续面试</button>}<button className="text-action" onClick={() => setConfirm({ action: 'retry', item })}>重新练习</button><button className="danger-action" onClick={() => setConfirm({ action: 'delete', item })}>删除</button></div>
    </article>)}</section>}

    {page.total > page.limit && <nav className="history-pagination" aria-label="历史记录分页"><button className="secondary-button" disabled={pageNumber <= 1 || loading} onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}>上一页</button><span>第 {pageNumber} / {pageCount} 页</span><button className="secondary-button" disabled={pageNumber >= pageCount || loading} onClick={() => setOffset(offset + PAGE_SIZE)}>下一页</button></nav>}

    {detail && <div className="modal-backdrop" role="presentation" onMouseDown={() => setDetail(null)}><section className="history-detail-modal" role="dialog" aria-modal="true" aria-label="面试答题明细" onMouseDown={(event) => event.stopPropagation()}><header><div><p className="eyebrow">ANSWER REVIEW</p><h2>{detail.target_role}</h2><p>{difficulties[detail.difficulty]}难度 · 有效用时 {formatDuration(detail.elapsed_seconds)}{detail.resume_filename ? ` · 简历：${detail.resume_filename}` : ''}</p></div><button className="modal-close" aria-label="关闭" onClick={() => setDetail(null)}>×</button></header><div className="detail-summary"><span>完成题数 <b>{detail.answered_question_count}/{detail.question_limit}</b></span><span>综合得分 <b>{detail.overall_score ?? '—'}</b></span><span>状态 <b>{statusText[detail.status] ?? detail.status}</b></span></div><div className="answer-detail-list">{detail.questions.map((question) => <article key={question.question_id}><div className="answer-detail-heading"><span>第 {question.sequence_no} 题 · {question.competency} · {difficulties[question.difficulty]}</span>{question.score !== null && <b>{question.score} 分</b>}</div><h3>{question.question}</h3>{question.answer === null ? <p className="unanswered-copy">该题尚未作答</p> : <><div className="answer-copy"><strong>你的回答</strong><p>{question.answer}</p></div><div className="feedback-copy"><strong>AI 点评</strong><p>{question.feedback}</p>{question.review_status === 'reviewed' && <small className="review-audit">评分复核：初评 {question.initial_score} 分 → 复核 {question.review_score} 分</small>}</div>{question.is_wrong && <div className="wrong-practice-row"><span>{question.mastered ? `已通过 ${question.practice_count} 次重练掌握，最佳 ${question.best_practice_score} 分` : question.practice_count ? `已重练 ${question.practice_count} 次，最佳 ${question.best_practice_score} 分` : '已加入错题重练'}</span>{question.mastered ? <b>已掌握</b> : <button className="secondary-button" onClick={() => setConfirm({ action: 'wrong', interviewId: detail.id, question })}>专项重练</button>}</div>}</>}</article>)}</div><footer>{detail.has_report && <button className="primary-button" onClick={() => onReport(detail.id)}>查看完整报告</button>}<button className="secondary-button" onClick={() => setDetail(null)}>关闭</button></footer></section></div>}

    {confirm && <div className="modal-backdrop"><section className="confirm-modal" role="dialog" aria-modal="true"><span className={confirm.action === 'delete' ? 'confirm-icon danger' : 'confirm-icon'}>{confirm.action === 'delete' ? '!' : '↻'}</span><h2>{confirm.action === 'delete' ? '删除这条面试记录？' : confirm.action === 'wrong' ? '开始错题专项重练？' : '按相同配置重新练习？'}</h2><p>{confirm.action === 'delete' ? '题目、回答、评分和报告将一并删除，且不会返还已消耗的面试次数。' : confirm.action === 'wrong' ? `${unlimited ? '管理员账号不扣减次数。' : '将消耗 1 次可用面试次数。'}系统会把“${confirm.question.question}”作为首题，并根据后续表现自适应调整难度。` : unlimited ? `将重新创建一场“${confirm.item.target_role}”面试，管理员账号不扣减次数。` : `将重新创建一场“${confirm.item.target_role}”面试，并消耗 1 次可用面试次数。`}</p><div><button className="secondary-button" onClick={() => setConfirm(null)} disabled={actionLoading}>取消</button><button className={confirm.action === 'delete' ? 'danger-button' : 'primary-button'} onClick={() => void executeConfirmed()} disabled={actionLoading}>{actionLoading ? '处理中…' : confirm.action === 'delete' ? '确认删除' : confirm.action === 'wrong' ? '开始专项重练' : '开始重新练习'}</button></div></section></div>}
  </main>
}
