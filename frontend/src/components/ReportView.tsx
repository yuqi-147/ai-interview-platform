/** 功能：展示报告，并提供私有 PDF 导出、受限分享和撤销管理。 */
import { useEffect, useState } from 'react'
import { ApiError, createReportShare, downloadInterviewReport, getReportShares, revokeReportShare } from '../lib/api'
import type { InterviewReport, InterviewResponse, ReportShare, ReportShareDraft } from '../types/api'

interface Props { token?: string; interview: InterviewResponse; report: InterviewReport; onBack: () => void }
const initialDraft: ReportShareDraft = { expires_in_days: 7, show_competency_scores: true, show_strengths: true, show_improvement_plan: true }
function duration(seconds: number): string { return `${Math.floor(seconds / 60)} 分 ${seconds % 60} 秒` }
function date(value: string): string { return new Date(value).toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' }) }
function errorText(error: unknown): string { return error instanceof ApiError ? error.message : '操作失败，请稍后重试。' }

export function ReportView({ token, interview, report, onBack }: Props) {
  const [shareOpen, setShareOpen] = useState(false)
  const [draft, setDraft] = useState(initialDraft)
  const [shares, setShares] = useState<ReportShare[]>([])
  const [createdUrl, setCreatedUrl] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => { if (shareOpen && token) void getReportShares(token, interview.id).then(setShares).catch((error) => setNotice(errorText(error))) }, [shareOpen, token, interview.id])
  async function exportPdf(): Promise<void> { if (!token) return; setBusy(true); setNotice(''); try { await downloadInterviewReport(token, interview.id); setNotice('PDF 报告已开始下载') } catch (error) { setNotice(errorText(error)) } finally { setBusy(false) } }
  async function createShare(): Promise<void> { if (!token) return; setBusy(true); setNotice(''); try { const result = await createReportShare(token, interview.id, draft); const url = `${location.origin}${result.share_path}`; setCreatedUrl(url); setShares((items) => [result, ...items]); setNotice('受限分享链接已生成') } catch (error) { setNotice(errorText(error)) } finally { setBusy(false) } }
  async function copyLink(): Promise<void> { try { await navigator.clipboard.writeText(createdUrl); setNotice('链接已复制') } catch { setNotice('复制失败，请手动复制链接') } }
  async function revoke(id: number): Promise<void> { if (!token || !confirm('撤销后该链接将立即无法访问，确定继续吗？')) return; setBusy(true); try { await revokeReportShare(token, interview.id, id); setShares((items) => items.map((item) => item.id === id ? { ...item, is_active: false } : item)); setNotice('分享链接已撤销') } catch (error) { setNotice(errorText(error)) } finally { setBusy(false) } }

  return <main className="report-layout">
    <header className="report-toolbar"><button className="text-button" onClick={onBack}>← 返回上一页</button>{token && <div><button className="secondary-button" disabled={busy} onClick={() => void exportPdf()}>⇩ 导出 PDF</button><button className="primary-button" onClick={() => setShareOpen(true)}>↗ 分享报告</button></div>}</header>
    {notice && <p className="report-notice">{notice}</p>}
    <section className="report-hero"><p className="eyebrow">INTERVIEW REPORT · {interview.target_role}</p><div className="report-score">{report.overall_score}<span>综合评分</span></div><h1>你的本轮面试报告</h1><span className="report-duration">有效用时 {duration(report.elapsed_seconds)}</span><p>{report.summary}</p></section>
    {report.competency_scores.length > 0 && <section className="competency-card"><p className="eyebrow">COMPETENCY SCORES</p><h2>能力维度</h2>{report.competency_scores.map((item) => <div className="competency-row" key={item.competency}><span>{item.competency}</span><div><i style={{ width: `${item.score}%` }} /></div><b>{item.score}</b></div>)}</section>}
    <section className="report-grid"><article><p className="eyebrow">STRENGTHS</p><h2>表现优势</h2><ul>{report.strengths.map((item) => <li key={item}>{item}</li>)}</ul></article><article><p className="eyebrow">ACTION PLAN</p><h2>下一步建议</h2><ol>{report.improvement_plan.map((item) => <li key={item}>{item}</li>)}</ol></article></section>
    <p className="report-private-hint">🔒 报告和关联简历默认仅你本人可见；只有你主动创建的限时链接会开放所选内容。</p>
    {shareOpen && <div className="modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) setShareOpen(false) }}><section className="share-dialog" role="dialog" aria-modal="true" aria-label="分享面试报告">
      <header><div><p className="eyebrow">SECURE SHARE</p><h2>生成受限分享链接</h2></div><button className="icon-button" aria-label="关闭" onClick={() => setShareOpen(false)}>×</button></header>
      <p className="share-security-note">链接使用不可预测令牌，可设置有效期并随时撤销；不会分享简历、逐题回答和联系方式。</p>
      <label className="share-expiry">链接有效期<select value={draft.expires_in_days} onChange={(event) => setDraft({ ...draft, expires_in_days: Number(event.target.value) })}><option value={1}>1 天</option><option value={7}>7 天</option><option value={30}>30 天</option><option value={90}>90 天</option></select></label>
      <fieldset className="privacy-switches"><legend>公开内容</legend><label><input type="checkbox" checked={draft.show_competency_scores} onChange={(event) => setDraft({ ...draft, show_competency_scores: event.target.checked })} /><span><b>能力维度</b><small>各能力项得分</small></span></label><label><input type="checkbox" checked={draft.show_strengths} onChange={(event) => setDraft({ ...draft, show_strengths: event.target.checked })} /><span><b>表现优势</b><small>本轮优势总结</small></span></label><label><input type="checkbox" checked={draft.show_improvement_plan} onChange={(event) => setDraft({ ...draft, show_improvement_plan: event.target.checked })} /><span><b>改进建议</b><small>下一步行动计划</small></span></label></fieldset>
      <button className="primary-button share-create" disabled={busy} onClick={() => void createShare()}>{busy ? '正在生成…' : '生成新链接'}</button>
      {createdUrl && <div className="created-share"><label>本次生成的链接<input readOnly value={createdUrl} /></label><button className="secondary-button" onClick={() => void copyLink()}>复制链接</button><small>出于安全考虑，明文链接只在本次生成后显示。</small></div>}
      <div className="share-history"><h3>分享记录</h3>{shares.length === 0 ? <p>还没有生成过分享链接</p> : shares.map((item) => <article key={item.id}><div><b>{item.is_active ? '有效链接' : '已失效'}</b><span>标识 {item.token_prefix} · 到期 {date(item.expires_at)} · 已访问 {item.view_count} 次</span></div>{item.is_active && <button className="danger-text" disabled={busy} onClick={() => void revoke(item.id)}>撤销</button>}</article>)}</div>
    </section></div>}
  </main>
}
