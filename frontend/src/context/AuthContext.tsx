import React, { createContext, useContext, useState, useEffect } from 'react'
import { User } from '../types'
import api from '../services/api'

// Контекст авторизации: хранит токен, данные пользователя, методы входа/выхода
interface AuthContextType {
  user: User | null
  token: string | null
  isAuthenticated: boolean
  isLoading: boolean
  login: (username: string, password: string) => Promise<void>
  logout: () => void
}

const AuthContext = createContext<AuthContextType | null>(null)

// Хук для доступа к контексту авторизации
export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used within AuthProvider')
  return ctx
}

// Провайдер оборачивает приложение в src/App.tsx
export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [token, setToken] = useState<string | null>(localStorage.getItem('token'))
  const [isLoading, setIsLoading] = useState(true)

  // При загрузке страницы: если есть токен — получаем данные пользователя
  useEffect(() => {
    if (token) {
      api.get('/auth/me').then((res) => {
        setUser(res.data)
      }).catch(() => {
        // Токен невалидный — удаляем
        localStorage.removeItem('token')
        setToken(null)
      }).finally(() => {
        setIsLoading(false)
      })
    } else {
      setIsLoading(false)
    }
  }, [token])

  // Вход по логину/паролю: отправляем POST /auth/login
  const login = async (username: string, password: string) => {
    const res = await api.post('/auth/login', { username, password })
    const newToken = res.data.access_token
    setToken(newToken)
    localStorage.setItem('token', newToken)
    // После получения токена автоматически загрузим /auth/me
    const userRes = await api.get('/auth/me')
    setUser(userRes.data)
  }

  // Выход: удаляем токен из localStorage и сбрасываем состояние
  const logout = () => {
    localStorage.removeItem('token')
    setToken(null)
    setUser(null)
  }

  return (
    <AuthContext.Provider value={{ user, token, isAuthenticated: !!user, isLoading, login, logout }}>
      {children}
    </AuthContext.Provider>
  )
}
