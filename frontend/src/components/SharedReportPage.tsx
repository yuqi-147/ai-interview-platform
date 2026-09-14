import { useEffect, useState } from 'react'
import { useParams } from 'react-router'
import { ApiError, downloadSharedReport, getSharedReport } from '../lib/api'
import type { SharedReport } from '../types/api'

function duration(seconds: number): string { return `${Math.floor(seconds / 60)} 分 ${seconds % 60} 秒` }
export function SharedReportPage() {
  const { token = '' } = useParams()
  const [report, setReport] = useState<SharedReport | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => { void getSharedReport(token).then(setReport).catch((caught) => setError(caught instanceof ApiError ? caught.message : '分享报告加载失败')) }, [token])
  if (error) return <main className="shared-report-state"><span>⌁</span><h1>无法查看这份报告</h1><p>{error}</p><small>链接可能已过期或被报告所有者撤销。</small></main>
  if (!report) return <main className="shared-report-state"><span className="loading-mark">◈</span><p>正在安全加载报告…</p></main>
  return <main className="shared-report-page"><header className="shared-brand"><div><b>面试罗盘</b><small>INTERVIEW COMPASS</small></div><button className="secondary-button" disabled={busy} onClick={async () => { setBusy(true); try { await downloadSharedReport(token) } finally { setBusy(false) } }}>⇩ 下载分享版 PDF</button></header>
    <section className="shared-report-hero"><p className="eyebrow">LIMITED REPORT SHARE</p><div className="shared-score">{report.overall_score}<small>综合评分</small></div><h1>{report.target_role} 面试报告</h1><p>{report.summary}</p><div><span>难度 {report.difficulty}</span><span>有效用时 {duration(report.elapsed_seconds)}</span><span>有效期至 {new Date(report.expires_at).toLocaleString('zh-CN')}</span></div></section>
    {report.competency_scores && <section className="shared-section"><p className="eyebrow">COMPETENCY</p><h2>能力维度</h2>{report.competency_scores.map((item) => <div className="competency-row" key={item.competency}><span>{item.competency}</span><div><i style={{ width: `${item.score}%` }} /></div><b>{item.score}</b></div>)}</section>}
    <section className="shared-columns">{report.strengths && <article><p className="eyebrow">STRENGTHS</p><h2>表现优势</h2><ul>{report.strengths.map((item) => <li key={item}>{item}</li>)}</ul></article>}{report.improvement_plan && <article><p className="eyebrow">ACTION PLAN</p><h2>下一步建议</h2><ol>{report.improvement_plan.map((item) => <li key={item}>{item}</li>)}</ol></article>}</section>
    <footer>🔒 本页面不展示简历、联系方式和逐题回答。分享链接可由报告所有者随时撤销。</footer>
  </main>
}
