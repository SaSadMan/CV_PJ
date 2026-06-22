import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import { AuthProvider, useAuth } from './context/AuthContext'
import Login from './pages/Login'
import Dashboard from './pages/Dashboard'
import TasksPage from './pages/TasksPage'
import ExpertTasksPage from './pages/ExpertTasksPage'
import ModelsPage from './pages/ModelsPage'
import TrainingPage from './pages/TrainingPage'
import InferencePage from './pages/InferencePage'
import Layout from './components/Layout'

// Защищённый маршрут: если пользователь не авторизован — редирект на /login
function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const { isAuthenticated, isLoading } = useAuth()
  if (isLoading) return <div className="flex items-center justify-center h-screen">Загрузка...</div>
  if (!isAuthenticated) return <Navigate to="/login" replace />
  return <>{children}</>
}

// Корневой компонент приложения
export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          {/* Страница входа — публичная */}
          <Route path="/login" element={<Login />} />

          {/* Все остальные маршруты — защищены */}
          <Route
            path="/"
            element={
              <ProtectedRoute>
                <Layout />
              </ProtectedRoute>
            }
          >
            <Route index element={<Navigate to="/dashboard" replace />} />
            <Route path="dashboard" element={<Dashboard />} />
            <Route path="tasks" element={<TasksPage />} />
            <Route path="expert" element={<ExpertTasksPage />} />
            <Route path="models" element={<ModelsPage />} />
            <Route path="training" element={<TrainingPage />} />
            <Route path="inference" element={<InferencePage />} />
          </Route>

          {/* Фоллбэк: неизвестный маршрут → дашборд */}
          <Route path="*" element={<Navigate to="/dashboard" replace />} />
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  )
}
