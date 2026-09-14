/** 功能：登录后的面试工作台，负责发起练习和选择简历上下文。 */
import { useState } from 'react'
import { ResumeWorkspace } from './ResumeWorkspace'
import type { Entitlement, InterviewerProfile, Resume, ResumePreview } from '../types/api'

interface Props { profiles: InterviewerProfile[]; entitlements: Entitlement[]; resumes: Resume[]; loading: boolean; error: string | null; onStart: (code: string, difficulty: 'junior' | 'middle' | 'senior', limit: number, resumeId?: number) => Promise<void>; onUploadResume: (file: File) => Promise<Resume>; onAnalyzeResume: (id: number) => Promise<void>; onPreviewResume: (id: number) => Promise<ResumePreview> }
const names = { junior: '初级', middle: '中级', senior: '高级' }

export function HomePage({ profiles, entitlements, resumes, loading, error, onStart, onUploadResume, onAnalyzeResume, onPreviewResume }: Props) {
  const [code, setCode] = useState('')
  const [difficulty, setDifficulty] = useState<'junior' | 'middle' | 'senior'>('middle')
  const [limit, setLimit] = useState(5)
  const [resumeId, setResumeId] = useState<number | undefined>()
  const interviewBenefit = entitlements.find((item) => item.benefit_code === 'trial_interview')
  const credit = interviewBenefit?.remaining_credits ?? 0
  const unlimited = interviewBenefit?.unlimited ?? false
  const selectedProfile = profiles.find((item) => item.code === code)
  const selectedResume = resumes.find((item) => item.id === resumeId)
  const resumeReady = !selectedResume || selectedResume.parse_status === 'completed'
  const steps = [
    { label: '上传简历', note: '简历可选', done: Boolean(selectedResume), active: !selectedResume },
    { label: '文本解析', note: selectedResume ? (selectedResume.parse_status === 'completed' ? '已完成' : '处理中') : '等待上传', done: selectedResume?.parse_status === 'completed', active: Boolean(selectedResume && ['queued', 'processing'].includes(selectedResume.parse_status)) },
    { label: 'AI 画像', note: '可跳过', done: selectedResume?.analysis_status === 'completed', active: selectedResume?.parse_status === 'completed' && selectedResume.analysis_status !== 'completed' },
    { label: '选择面试官', note: selectedProfile?.name ?? '未选择', done: Boolean(selectedProfile), active: resumeReady && !selectedProfile },
    { label: '生成题目', note: '手动触发', done: false, active: Boolean(selectedProfile && resumeReady) },
  ]

  return <main className="workspace page-content"><section className="dashboard-hero"><div className="hero-copy"><p className="eyebrow">PERSONAL PRACTICE SPACE</p><h1>为下一场面试，<br />准备得更有把握。</h1><p>从真实岗位视角出题、追问和评分，将练习转化为可执行的提升计划。</p><div className="hero-stats"><span><b>{unlimited ? '∞' : credit}</b>{unlimited ? '管理员无限次数' : '可用面试次数'}</span><span><b>{profiles.length}</b>位专业面试官</span></div></div><div className="hero-orbit"><span>AI</span><i>能力评估</i><i>岗位追问</i><i>成长报告</i></div></section>
    {error && <p className="workspace-error">{error}</p>}
    <section className="launch-panel"><div className="section-heading"><p className="eyebrow">GENERATE ON DEMAND</p><h2>准备好后，手动生成面试题</h2><p>{selectedProfile ? `已选择 ${selectedProfile.name}。上传、解析和 AI 画像都不会自动生成题目。` : '先完成下方准备步骤，再由你手动触发题目生成。'}</p></div><div className="launch-controls"><label>面试难度<select value={difficulty} onChange={(event) => setDifficulty(event.target.value as typeof difficulty)}>{Object.entries(names).map(([value, label]) => <option key={value} value={value}>{label}难度</option>)}</select></label><label>题目数量<select value={limit} onChange={(event) => setLimit(Number(event.target.value))}>{[3, 5, 8, 10].map((value) => <option key={value} value={value}>{value} 题</option>)}</select></label><button className="primary-button launch-button" disabled={!code || !resumeReady || loading} onClick={() => void onStart(code, difficulty, limit, resumeId)}>{loading ? '正在生成首题…' : '生成面试题 →'}</button></div></section>
    <section className="workflow-card" aria-label="面试准备进度"><div className="workflow-heading"><div><p className="eyebrow">PREPARATION FLOW</p><h2>面试准备进度</h2></div><span>AI 画像为可选步骤</span></div><ol>{steps.map((step, index) => <li key={step.label} className={`${step.done ? 'done' : ''} ${step.active ? 'active' : ''}`}><i>{step.done ? '✓' : index + 1}</i><div><strong>{step.label}</strong><small>{step.note}</small></div></li>)}</ol></section>
    <section><div className="section-heading"><p className="eyebrow">RESUME CONTEXT</p><h2>让问题贴近你的经历</h2><p>选择历史简历时可查看上传时间与编号，并可预览已提取文本。AI 画像由你按需触发。</p></div><ResumeWorkspace resumes={resumes} selectedId={resumeId} loading={loading} onSelect={setResumeId} onUpload={onUploadResume} onAnalyze={onAnalyzeResume} onPreview={onPreviewResume} /></section>
    <section><div className="section-heading"><p className="eyebrow">CHOOSE AN INTERVIEWER</p><h2>选择你的专业面试官</h2><p>岗位角色决定考察重点、提问角度与最终报告维度。</p></div><div className="profile-grid">{profiles.map((profile, index) => <button key={profile.code} className={`profile-card ${code === profile.code ? 'selected' : ''}`} onClick={() => setCode(profile.code)}><span className="profile-index">0{index + 1}</span><span className="profile-icon">◈</span><strong>{profile.name}</strong><p>{profile.description}</p><div>{profile.competencies.map((item) => <span className="tag" key={item}>{item}</span>)}</div><span className="select-profile">{code === profile.code ? '已选择' : '选择该面试官'} →</span></button>)}</div></section>
  </main>
}
