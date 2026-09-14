/** 功能：封装浏览器会话存储；关闭标签页后自动清除 Token。 */
import type { AuthSession } from '../types/api'
const AUTH_STORAGE_KEY = 'interview-compass-auth-session'
export function saveAuthSession(session: AuthSession): void { sessionStorage.setItem(AUTH_STORAGE_KEY, JSON.stringify(session)) }
export function loadAuthSession(): AuthSession | null { const raw = sessionStorage.getItem(AUTH_STORAGE_KEY); if (!raw) return null; try { const value = JSON.parse(raw) as Partial<AuthSession>; return value.accessToken && value.user ? value as AuthSession : null } catch { clearAuthSession(); return null } }
export function clearAuthSession(): void { sessionStorage.removeItem(AUTH_STORAGE_KEY) }
