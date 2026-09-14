/** 功能：提供简历上传、历史选择、本人文本预览、可选 AI 画像和解析成功反馈。 */
import { useEffect, useState, type ChangeEvent } from 'react'
import type { Resume, ResumePreview } from '../types/api'

interface Props {
  resumes: Resume[]
  selectedId: number | undefined
  loading: boolean
  onSelect: (id: number | undefined) => void
  onUpload: (file: File) => Promise<Resume>
  onAnalyze: (id: number) => Promise<void>
  onPreview: (id: number) => Promise<ResumePreview>
}

const labels: Record<string, string> = { queued: '等待解析', processing: '正在解析', completed: '已解析', failed: '解析失败' }
const analysisLabels: Record<string, string> = { not_requested: '尚未分析', processing: '正在生成画像', completed: '分析已完成', failed: '分析失败' }
const date = (value: string) => new Date(value).toLocaleString('zh-CN', { hour12: false, month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit' })

export function ResumeWorkspace({ resumes, selectedId, loading, onSelect, onUpload, onAnalyze, onPreview }: Props) {
  const selected = resumes.find((item) => item.id === selectedId)
  const [waitingSuccessId, setWaitingSuccessId] = useState<number | null>(null)
  const [successResume, setSuccessResume] = useState<Resume | null>(null)
  const [preview, setPreview] = useState<ResumePreview | null>(null)
  const [previewLoading, setPreviewLoading] = useState(false)
  const [previewError, setPreviewError] = useState<string | null>(null)

  useEffect(() => {
    if (waitingSuccessId === null) return
    const uploaded = resumes.find((item) => item.id === waitingSuccessId)
    if (uploaded?.parse_status === 'completed') { setSuccessResume(uploaded); setWaitingSuccessId(null) }
    if (uploaded?.parse_status === 'failed') setWaitingSuccessId(null)
  }, [resumes, waitingSuccessId])

  async function choose(event: ChangeEvent<HTMLInputElement>): Promise<void> {
    const file = event.target.files?.[0]
    if (!file) return
    const uploaded = await onUpload(file)
    setWaitingSuccessId(uploaded.id)
    onSelect(uploaded.id)
    event.target.value = ''
  }

  async function openPreview(resumeId: number): Promise<void> {
    setPreviewLoading(true); setPreviewError(null)
    try { setPreview(await onPreview(resumeId)); setSuccessResume(null) }
    catch { setPreviewError('简历预览加载失败，请稍后重试。') }
    finally { setPreviewLoading(false) }
  }

  return <>
    <div className="resume-panel">
      <div className="resume-controls">
        <label className="upload-button">上传简历<input type="file" accept=".pdf,.docx,.txt,.png,.jpg,.jpeg,.webp,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,text/plain,image/png,image/jpeg,image/webp" onChange={(event) => void choose(event)} disabled={loading} /></label>
        <select aria-label="挂载简历" value={selectedId ?? ''} onChange={(event) => onSelect(event.target.value ? Number(event.target.value) : undefined)}>
          <option value="">不挂载简历</option>
          {resumes.map((resume) => <option key={resume.id} value={resume.id}>{resume.original_filename} · {labels[resume.parse_status] ?? resume.parse_status} · {date(resume.created_at)} · #{resume.id}</option>)}
        </select>
        {selected && <button className="secondary-button" disabled={previewLoading || selected.parse_status !== 'completed'} onClick={() => void openPreview(selected.id)}>{previewLoading ? '加载预览…' : '预览简历'}</button>}
        {selected && <button className="secondary-button" disabled={loading || selected.parse_status !== 'completed' || selected.analysis_status === 'processing' || selected.analysis_status === 'completed'} onClick={() => void onAnalyze(selected.id)}>{selected.analysis_status === 'processing' ? '正在生成画像…' : selected.analysis_status === 'completed' ? 'AI 画像已完成' : 'AI 画像（可选）'}</button>}
      </div>
      {selected && <div className="resume-analysis"><div><strong>{selected.original_filename}<small>上传于 {date(selected.created_at)} · 编号 #{selected.id}{selected.parse_method ? ` · ${selected.parse_method === 'ocr' ? 'OCR 识别' : '文本解析'}` : ''}</small></strong><span className={`status status-${selected.analysis_status}`}>{analysisLabels[selected.analysis_status] ?? selected.analysis_status}</span></div>{selected.error_message && <p className="form-error">{selected.error_message}</p>}{selected.analysis_error_message && <p className="form-error">{selected.analysis_error_message}</p>}{selected.analysis && <><p>{selected.analysis.candidate_summary}</p><div><b>技能：</b>{selected.analysis.skills.map((item) => <span className="tag" key={item}>{item}</span>)}</div><ul><li><b>项目亮点：</b>{selected.analysis.project_highlights.join('；')}</li><li><b>优化建议：</b>{selected.analysis.improvement_suggestions.join('；')}</li><li><b>推荐岗位：</b>{selected.analysis.recommended_profile_codes.join('、') || '暂未推荐'}</li></ul></>}</div>}
    </div>

    {successResume && <div className="modal-backdrop" role="presentation" onMouseDown={() => setSuccessResume(null)}><section className="feedback-modal" role="dialog" aria-modal="true" aria-labelledby="parse-success-title" onMouseDown={(event) => event.stopPropagation()}><span className="success-mark">✓</span><p className="eyebrow">RESUME READY</p><h2 id="parse-success-title">简历解析成功</h2><p>已通过{successResume.parse_method === 'ocr' ? '本地 OCR' : '文本解析'}从“{successResume.original_filename}”中提取内容，现在可以预览、选择面试官，或按需生成 AI 画像。</p><div className="modal-actions"><button className="secondary-button" onClick={() => setSuccessResume(null)}>稍后处理</button><button className="primary-button" onClick={() => void openPreview(successResume.id)}>预览简历</button></div></section></div>}

    {(preview || previewError) && <div className="modal-backdrop" role="presentation" onMouseDown={() => { setPreview(null); setPreviewError(null) }}><section className="preview-modal" role="dialog" aria-modal="true" aria-labelledby="resume-preview-title" onMouseDown={(event) => event.stopPropagation()}><header><div><p className="eyebrow">PRIVATE PREVIEW</p><h2 id="resume-preview-title">{preview?.original_filename ?? '简历预览'}</h2></div><button className="text-button" aria-label="关闭预览" onClick={() => { setPreview(null); setPreviewError(null) }}>关闭 ×</button></header>{previewError ? <p className="form-error">{previewError}</p> : <><pre>{preview?.text || '暂未提取到可预览文本。'}</pre>{preview?.truncated && <p className="preview-tip">内容较长，当前展示前 50,000 个字符。</p>}</>}</section></div>}
  </>
}
