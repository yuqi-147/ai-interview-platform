/** 功能：上传、选择简历，并让用户按需触发 AI 画像分析与查看结果。 */
import type { ChangeEvent } from 'react'
import type { Resume } from '../types/api'

interface Props {
  resumes: Resume[]
  selectedId: number | undefined
  loading: boolean
  onSelect: (id: number | undefined) => void
  onUpload: (file: File) => Promise<Resume>
  onAnalyze: (id: number) => Promise<void>
}

const labels: Record<string, string> = { queued: '等待解析', processing: '正在解析', completed: '已解析', failed: '解析失败' }
const analysisLabels: Record<string, string> = { not_requested: '尚未分析', processing: '正在生成画像', completed: '分析已完成', failed: '分析失败' }

export function ResumePanel({ resumes, selectedId, loading, onSelect, onUpload, onAnalyze }: Props) {
  const selected = resumes.find((item) => item.id === selectedId)
  async function choose(event: ChangeEvent<HTMLInputElement>): Promise<void> {
    const file = event.target.files?.[0]
    if (!file) return
    const uploaded = await onUpload(file)
    onSelect(uploaded.id)
    event.target.value = ''
  }

  return <div className="resume-panel"><div className="resume-controls"><label className="upload-button">上传简历<input type="file" accept=".pdf,.docx,.txt,.png,.jpg,.jpeg,.webp,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,text/plain,image/png,image/jpeg,image/webp" onChange={(event) => void choose(event)} disabled={loading} /></label><select aria-label="挂载简历" value={selectedId ?? ''} onChange={(event) => onSelect(event.target.value ? Number(event.target.value) : undefined)}><option value="">不挂载简历</option>{resumes.map((resume) => <option key={resume.id} value={resume.id} disabled={resume.parse_status !== 'completed'}>{resume.original_filename} · {labels[resume.parse_status] ?? resume.parse_status}</option>)}</select>{selected && <button className="secondary-button" disabled={loading || selected.parse_status !== 'completed' || selected.analysis_status === 'processing' || selected.analysis_status === 'completed'} onClick={() => void onAnalyze(selected.id)}>{selected.analysis_status === 'processing' ? '正在分析…' : selected.analysis_status === 'completed' ? '分析已完成' : 'AI 分析简历'}</button>}</div>{selected && <div className="resume-analysis"><div><strong>{selected.original_filename}{selected.parse_method === 'ocr' ? ' · OCR' : ''}</strong><span className={`status status-${selected.analysis_status}`}>{analysisLabels[selected.analysis_status] ?? selected.analysis_status}</span></div>{selected.analysis_error_message && <p className="form-error">{selected.analysis_error_message}</p>}{selected.analysis && <><p>{selected.analysis.candidate_summary}</p><div><b>技能：</b>{selected.analysis.skills.map((item) => <span className="tag" key={item}>{item}</span>)}</div><ul><li><b>项目亮点：</b>{selected.analysis.project_highlights.join('；')}</li><li><b>优化建议：</b>{selected.analysis.improvement_suggestions.join('；')}</li><li><b>推荐岗位：</b>{selected.analysis.recommended_profile_codes.join('、') || '暂未推荐'}</li></ul></>}</div>}</div>
}
