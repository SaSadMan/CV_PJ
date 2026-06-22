import { useEffect, useState } from 'react'
import api from '../services/api'
import { Task, ModelVersion } from '../types'

// Дашборд: сводная статистика — количество задач по статусам, активная модель
export default function Dashboard() {
  const [tasks, setTasks] = useState<Task[]>([])
  const [models, setModels] = useState<ModelVersion[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    Promise.all([
      api.get('/admin/tasks'),
      api.get('/admin/models'),
    ]).then(([tasksRes, modelsRes]) => {
      setTasks(tasksRes.data)
      setModels(modelsRes.data)
    }).finally(() => setLoading(false))
  }, [])

  // Подсчёт задач по статусам
  const statusCounts: Record<string, number> = {}
  tasks.forEach((t) => {
    statusCounts[t.status] = (statusCounts[t.status] || 0) + 1
  })

  const activeModel = models.find((m) => m.is_active)

  if (loading) return <div className="p-8 text-gray-500">Загрузка...</div>

  return (
    <div className="p-8">
      <h2 className="text-2xl font-bold text-gray-900 mb-6">Дашборд</h2>

      {/* Карточки статистики */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6 mb-8">
        <StatCard title="Всего задач" value={tasks.length} color="bg-blue-500" />
        <StatCard
          title="В авто-разметке"
          value={statusCounts['auto_annotating'] || 0}
          color="bg-yellow-500"
        />
        <StatCard
          title="Завершено"
          value={statusCounts['completed'] || 0}
          color="bg-green-500"
        />
        <StatCard
          title="Моделей"
          value={models.length}
          color="bg-purple-500"
        />
      </div>

      {/* Активная модель */}
      <div className="bg-white rounded-xl shadow-sm p-6 border border-gray-100">
        <h3 className="text-lg font-semibold text-gray-900 mb-3">Активная модель</h3>
        {activeModel ? (
          <div className="flex items-center justify-between">
            <div>
              <span className="text-gray-700 font-medium">{activeModel.name}</span>
              <span className="ml-3 px-2 py-0.5 bg-green-100 text-green-700 text-xs rounded-full">
                {activeModel.status}
              </span>
            </div>
            {activeModel.metrics && Object.keys(activeModel.metrics).length > 0 && (
              <div className="text-sm text-gray-500">
                {Object.entries(activeModel.metrics).map(([k, v]) => (
                  <span key={k} className="mr-4">
                    <strong>{k}:</strong> {typeof v === 'number' ? v.toFixed(3) : String(v)}
                  </span>
                ))}
              </div>
            )}
          </div>
        ) : (
          <p className="text-gray-400">Нет активных моделей</p>
        )}
      </div>
    </div>
  )
}

// Карточка статистики
function StatCard({ title, value, color }: { title: string; value: number; color: string }) {
  return (
    <div className="bg-white rounded-xl shadow-sm p-6 border border-gray-100">
      <div className="flex items-center justify-between">
        <div>
          <p className="text-sm text-gray-500">{title}</p>
          <p className="text-3xl font-bold text-gray-900 mt-1">{value}</p>
        </div>
        <div className={`w-3 h-3 rounded-full ${color}`} />
      </div>
    </div>
  )
}
