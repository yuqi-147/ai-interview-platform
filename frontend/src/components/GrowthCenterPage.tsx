/** 功能：展示个人面试分数趋势、能力变化、薄弱项、练习建议和历史报告对比。 */
import { useEffect, useMemo, useState } from 'react'
import { getGrowthCenter } from '../lib/api'
import type { GrowthCenter, GrowthRecommendation, GrowthReportSnapshot, GrowthScorePoint } from '../types/api'

interface Props {
  token: string
  onPractice: (recommendation: GrowthRecommendation) => void
  onReport: (interviewId: number) => void
  onStartFirst: () => void
}

const difficultyText: Record<string, string> = { junior: '初级', middle: '中级', senior: '高级' }
const typeText: Record<string, string> = { fundamentals: '基础知识', project: '项目深挖', scenario: '场景设计', behavioral: '行为面试' }
const dateFormatter = new Intl.DateTimeFormat('zh-CN', { month: 'numeric', day: 'numeric' })
const longDateFormatter = new Intl.DateTimeFormat('zh-CN', { year: 'numeric', month: '2-digit', day: '2-digit' })

function message(error: unknown): string { return error instanceof Error ? error.message : '成长数据加载失败，请稍后重试。' }
function deltaText(value: number | null): string { if (value === null) return '暂无对比'; if (value > 0) return `提升 ${value} 分`; if (value < 0) return `下降 ${Math.abs(value)} 分`; return '保持稳定' }
function deltaClass(value: number | null): string { return value === null || value === 0 ? 'neutral' : value > 0 ? 'positive' : 'negative' }

function ScoreTrendChart({ points }: { points: GrowthScorePoint[] }) {
  if (points.length === 0) return <div className="growth-chart-empty">完成面试并生成报告后，这里会形成分数趋势。</div>
  const width = 720; const height = 230; const padX = 42; const padY = 24
  const x = (index: number) => points.length === 1 ? width / 2 : padX + index * (width - padX * 2) / (points.length - 1)
  const y = (score: number) => padY + (100 - score) * (height - padY * 2) / 100
  const coordinates = points.map((point, index) => `${x(index)},${y(point.score)}`).join(' ')
  return <div className="growth-chart-wrap">
    <svg className="growth-trend-svg" viewBox={`0 0 ${width} ${height}`} role="img" aria-label="历史面试综合得分趋势图">
      <defs><linearGradient id="growthLine" x1="0" x2="1"><stop offset="0" stopColor="#2e6bd0"/><stop offset="1" stopColor="#2b9b8f"/></linearGradient><linearGradient id="growthArea" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#4a8dde" stopOpacity=".25"/><stop offset="1" stopColor="#4a8dde" stopOpacity="0"/></linearGradient></defs>
      {[0, 25, 50, 75, 100].map((score) => <g key={score}><line x1={padX} x2={width - padX} y1={y(score)} y2={y(score)} className="growth-grid-line"/><text x="5" y={y(score) + 4}>{score}</text></g>)}
      {points.length > 1 && <polygon points={`${x(0)},${height - padY} ${coordinates} ${x(points.length - 1)},${height - padY}`} fill="url(#growthArea)" />}
      {points.length > 1 && <polyline points={coordinates} fill="none" stroke="url(#growthLine)" strokeWidth="4" strokeLinecap="round" strokeLinejoin="round" />}
      {points.map((point, index) => <g key={point.interview_id}><circle cx={x(index)} cy={y(point.score)} r="7"/><text className="growth-point-score" x={x(index)} y={y(point.score) - 13} textAnchor="middle">{point.score}</text><title>{point.target_role} · {point.score} 分</title></g>)}
    </svg>
    <div className="growth-chart-labels">{points.map((point) => <span key={point.interview_id}><b>{dateFormatter.format(new Date(point.completed_at))}</b><small>{point.target_role}</small></span>)}</div>
  </div>
}

function reportLabel(report: GrowthReportSnapshot): string { return `${longDateFormatter.format(new Date(report.completed_at))} · ${report.target_role} · ${report.overall_score}分` }
function competencyScore(report: GrowthReportSnapshot | undefined, name: string): number | null { return report?.competency_scores.find((item) => item.competency === name)?.score ?? null }

function ReportComparison({ reports, onReport }: { reports: GrowthReportSnapshot[]; onReport: (id: number) => void }) {
  const [leftId, setLeftId] = useState<number | null>(null)
  const [rightId, setRightId] = useState<number | null>(null)
  useEffect(() => {
    setLeftId(reports[1]?.interview_id ?? reports[0]?.interview_id ?? null)
    setRightId(reports[0]?.interview_id ?? null)
  }, [reports])
  const left = reports.find((item) => item.interview_id === leftId)
  const right = reports.find((item) => item.interview_id === rightId)
  const competencies = useMemo(() => Array.from(new Set([...(left?.competency_scores ?? []), ...(right?.competency_scores ?? [])].map((item) => item.competency))), [left, right])

  if (reports.length < 2) return <div className="comparison-empty"><span>⇄</span><strong>至少需要两份面试报告</strong><p>再完成一场面试，就能横向比较综合分和各能力维度。</p></div>
  const difference = left && right ? right.overall_score - left.overall_score : null
  return <div className="report-comparison">
    <div className="comparison-selectors">
      <label><span>基准报告</span><select value={leftId ?? ''} onChange={(event) => setLeftId(Number(event.target.value))}>{reports.map((item) => <option key={item.interview_id} value={item.interview_id}>{reportLabel(item)}</option>)}</select></label>
      <span className="comparison-vs">VS</span>
      <label><span>对比报告</span><select value={rightId ?? ''} onChange={(event) => setRightId(Number(event.target.value))}>{reports.map((item) => <option key={item.interview_id} value={item.interview_id}>{reportLabel(item)}</option>)}</select></label>
    </div>
    {left && right && <><div className="comparison-score-row"><article><span>基准得分</span><b>{left.overall_score}</b><small>{left.target_role}</small></article><div className={deltaClass(difference)}><b>{difference !== null && difference > 0 ? '+' : ''}{difference ?? '—'}</b><span>综合分变化</span></div><article><span>对比得分</span><b>{right.overall_score}</b><small>{right.target_role}</small></article></div>
      <div className="comparison-dimensions"><header><span>能力维度</span><span>基准</span><span>变化</span><span>对比</span></header>{competencies.map((name) => { const before = competencyScore(left, name); const after = competencyScore(right, name); const change = before !== null && after !== null ? after - before : null; return <div key={name}><b>{name}</b><span>{before ?? '—'}</span><i className={deltaClass(change)}>{change === null ? '—' : `${change > 0 ? '+' : ''}${change}`}</i><span>{after ?? '—'}</span></div> })}</div>
      <footer><button className="secondary-button" onClick={() => onReport(left.interview_id)}>查看基准报告</button><button className="primary-button" onClick={() => onReport(right.interview_id)}>查看对比报告</button></footer></>}
  </div>
}

export function GrowthCenterPage({ token, onPractice, onReport, onStartFirst }: Props) {
  const [growth, setGrowth] = useState<GrowthCenter | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => { let active = true; setLoading(true); setError(null); void getGrowthCenter(token).then((next) => { if (active) setGrowth(next) }).catch((caught) => { if (active) setError(message(caught)) }).finally(() => { if (active) setLoading(false) }); return () => { active = false } }, [token])

  if (loading) return <main className="workspace page-content growth-center"><div className="growth-loading"><span>↗</span><p>正在计算你的能力成长轨迹…</p></div></main>
  if (error || !growth) return <main className="workspace page-content growth-center"><p className="workspace-error">{error ?? '成长数据暂不可用'}</p></main>
  const overview = growth.overview

  return <main className="workspace page-content growth-center">
    <section className="growth-hero"><div><p className="eyebrow">GROWTH ANALYTICS</p><h1>面试能力成长中心</h1><p>把每次练习沉淀为可观察的进步：看见分数趋势、能力变化与下一步最值得投入的方向。</p></div><div className="growth-hero-score"><span>最新综合分</span><b>{overview.latest_score ?? '—'}</b><small className={deltaClass(overview.score_change)}>{deltaText(overview.score_change)}</small></div></section>

    {overview.completed_interviews === 0 ? <section className="growth-first-empty"><span>↗</span><h2>完成第一场面试，建立成长基线</h2><p>生成报告后，系统会自动整理综合分趋势、能力维度和个性化练习建议。</p><button className="primary-button" onClick={onStartFirst}>开始第一次面试</button></section> : <>
      <section className="growth-metrics"><article><span>已完成面试</span><b>{overview.completed_interviews}</b><small>份有效报告</small></article><article><span>历史平均分</span><b>{overview.average_score ?? '—'}</b><small>综合表现基线</small></article><article><span>历史最佳</span><b>{overview.best_score ?? '—'}</b><small>当前最高记录</small></article><article><span>最近变化</span><b className={deltaClass(overview.score_change)}>{overview.score_change === null ? '—' : `${overview.score_change > 0 ? '+' : ''}${overview.score_change}`}</b><small>{deltaText(overview.score_change)}</small></article></section>

      <section className="growth-panel growth-score-panel"><header><div><p className="eyebrow">SCORE TREND</p><h2>不同面试的分数趋势</h2></div><span>按报告生成时间排序</span></header><ScoreTrendChart points={growth.score_trend} /></section>

      <section className="growth-two-column"><article className="growth-panel competency-evolution"><header><div><p className="eyebrow">COMPETENCY CHANGE</p><h2>各能力维度变化</h2></div></header><div>{growth.competency_trends.map((item) => <div className="competency-evolution-row" key={item.competency}><div><b>{item.competency}</b><small>{item.sample_count} 次评分 · 均分 {item.average_score}</small></div><div className="evolution-bar"><i style={{ width: `${item.latest_score}%` }} /></div><strong>{item.latest_score}</strong><span className={deltaClass(item.change)}>{item.change === null ? 'NEW' : `${item.change > 0 ? '+' : ''}${item.change}`}</span></div>)}</div></article>
        <article className="growth-panel weakness-panel"><header><div><p className="eyebrow">WEAK SPOTS</p><h2>高频薄弱项</h2></div></header><div className="weakness-list">{growth.weaknesses.map((item, index) => <article key={item.competency}><span>{index + 1}</span><div><b>{item.competency}</b><small>{item.target_role} · 出现 {item.occurrences} 次</small><p>{item.suggestion}</p></div><strong>{item.average_score}<small>均分</small></strong></article>)}</div></article></section>

      <section className="growth-recommendation"><div className="recommendation-mark">NEXT</div><div><p className="eyebrow">NEXT PRACTICE</p><h2>下一次建议练习：{growth.recommendation.target_role}</h2><p>{growth.recommendation.reason}</p><div><span>重点能力 <b>{growth.recommendation.competency}</b></span><span>推荐题型 <b>{typeText[growth.recommendation.question_type]}</b></span><span>推荐难度 <b>{difficultyText[growth.recommendation.difficulty]}</b></span></div></div><button className="primary-button" onClick={() => onPractice(growth.recommendation)}>按建议找题 →</button></section>

      <section className="growth-panel comparison-panel"><header><div><p className="eyebrow">REPORT COMPARISON</p><h2>历史报告对比</h2></div><span>选择任意两场已完成面试</span></header><ReportComparison reports={growth.reports} onReport={onReport} /></section>
    </>}
  </main>
}
