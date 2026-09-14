/** 功能：在纯题库学习与题库模拟面试之间提供清晰、持久化的 URL 导航。 */
import { NavLink } from 'react-router'

export function QuestionBankModeNav() {
  return <nav className="question-bank-mode-nav" aria-label="题库模式">
    <NavLink to="/question-bank/study">
      <span className="mode-icon">阅</span>
      <span><b>免费刷题</b><small>看题与参考答案，不消耗次数</small></span>
    </NavLink>
    <NavLink to="/question-bank/mock">
      <span className="mode-icon">练</span>
      <span><b>AI 题库面试</b><small>题库首题 + AI 评分追问</small></span>
    </NavLink>
  </nav>
}
