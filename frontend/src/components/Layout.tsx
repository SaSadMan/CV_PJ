import { Outlet, Link, useLocation } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'

// Основной макет: боковая панель + контентная область
export default function Layout() {
  const { user, logout } = useAuth()
  const location = useLocation()

  // Навигационные ссылки — фильтруются по роли
  const allNavItems: Array<{ path: string; label: string; roles?: string[] }> = [
    { path: '/dashboard', label: 'Дашборд', roles: ['admin', 'expert', 'user'] },
    { path: '/tasks', label: 'Задачи', roles: ['admin'] },
    { path: '/expert', label: 'Мои задачи', roles: ['expert', 'admin'] },
    { path: '/models', label: 'Модели', roles: ['admin'] },
    { path: '/training', label: 'Обучение', roles: ['admin'] },
    { path: '/inference', label: 'Инференс', roles: ['admin', 'expert', 'user'] },
  ]

  const navItems = allNavItems.filter(
    (item) => user == null || !item.roles || item.roles.some((r) => r === user?.role)
  )

  return (
    <div className="flex min-h-screen bg-gray-50">
      {/* Боковая панель */}
      <aside className="w-64 bg-gray-900 text-white flex flex-col">
        <div className="p-6 border-b border-gray-700">
          <h1 className="text-xl font-bold">PetroCV</h1>
          <p className="text-sm text-gray-400 mt-1">Платформа компьютерного зрения</p>
        </div>

        <nav className="flex-1 p-4 space-y-1">
          {navItems.map((item) => {
            const isActive = location.pathname === item.path
            return (
              <Link
                key={item.path}
                to={item.path}
                className={`block px-4 py-2 rounded-lg transition-colors ${
                  isActive
                    ? 'bg-brand-600 text-white'
                    : 'text-gray-300 hover:bg-gray-800 hover:text-white'
                }`}
              >
                {item.label}
              </Link>
            )
          })}
        </nav>

        {/* Информация о пользователе */}
        <div className="p-4 border-t border-gray-700">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-sm font-medium">{user?.username}</p>
              <p className="text-xs text-gray-400">{user?.role}</p>
            </div>
            <button
              onClick={logout}
              className="text-xs text-gray-400 hover:text-white transition-colors"
            >
              Выход
            </button>
          </div>
        </div>
      </aside>

      {/* Основной контент */}
      <main className="flex-1 overflow-auto">
        <Outlet />
      </main>
    </div>
  )
}
