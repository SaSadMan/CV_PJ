import { useEffect, useState } from 'react'
import api from '../services/api'
import { Task } from '../types'
import AnnotationEditor from '../components/AnnotationEditor'

interface PhotoItem {
  id: number
  task_id: number
  file_path: string
  original_name: string
  auto_detections: Array<{
    class_id: number
    conf: number
    bbox: [number, number, number, number]
  }> | null
  expert_detections: Array<{
    class_id: number
    conf: number
    bbox: [number, number, number, number]
  }> | null
  inference_time_sec: number | null
}

interface PhotosResponse {
  task_id: number
  task_title: string
  status: string
  class_names: string[]
  total_photos: number
  annotated_photos: number
  photos: PhotoItem[]
}

type Tab = 'available' | 'my'

export default function ExpertTasksPage() {
  const [activeTab, setActiveTab] = useState<Tab>('available')
  const [tasks, setTasks] = useState<Task[]>([])
  const [loading, setLoading] = useState(true)
  const [editorData, setEditorData] = useState<{
    taskId: number
    taskTitle: string
    classNames: string[]
    photos: PhotoItem[]
    annotatedCount: number
  } | null>(null)

  const fetchTasks = async (tab: Tab) => {
    setActiveTab(tab)
    setEditorData(null)
    setLoading(true)
    try {
      let endpoint = '/expert/available'
      if (tab === 'my') endpoint = '/expert/my'
      const res = await api.get(endpoint)
      setTasks(res.data)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { fetchTasks(activeTab) }, [activeTab])

  async function takeTask(taskId: number) {
    try {
      await api.post(`/expert/tasks/${taskId}/take`)
      fetchTasks(activeTab)
    } catch (e: unknown) {
      const err = e as { response?: { data?: { detail?: string } } }
      alert(err.response?.data?.detail || 'Не удалось взять задачу')
    }
  }

  async function openEditor(task: Task) {
    setEditorData(null)
    setLoading(true)
    try {
      const res = await api.get<PhotosResponse>(`/expert/tasks/${task.id}/photos`)
      setEditorData({
        taskId: task.id,
        taskTitle: res.data.task_title,
        classNames: res.data.class_names,
        photos: res.data.photos,
        annotatedCount: res.data.annotated_photos,
      })
    } catch (e: unknown) {
      const err = e as { response?: { data?: { detail?: string }; status?: number } }
      alert(err.response?.data?.detail || `Не удалось загрузить задачу (статус ${err.response?.status})`)
    } finally {
      setLoading(false)
    }
  }

  async function completeTask(taskId: number) {
    if (!confirm('Завершить задачу?')) return
    try {
      await api.post(`/expert/tasks/${taskId}/complete`)
      setEditorData(null)
      fetchTasks(activeTab)
    } catch (e: unknown) {
      const err = e as { response?: { data?: { detail?: string } } }
      alert(err.response?.data?.detail || 'Не удалось завершить задачу')
    }
  }

  function goBack() {
    setEditorData(null)
  }

  function statusColor(status: string) {
    const colors: Record<string, string> = {
      available: 'bg-blue-100 text-blue-700',
      in_progress: 'bg-indigo-100 text-indigo-700',
      annotated: 'bg-teal-100 text-teal-700',
      completed: 'bg-green-100 text-green-700',
    }
    return colors[status] || 'bg-gray-100 text-gray-700'
  }

  function statusLabel(status: string) {
    const labels: Record<string, string> = {
      available: 'Доступна',
      in_progress: 'В работе',
      annotated: 'Размечена',
      completed: 'Завершена',
    }
    return labels[status] || status
  }

  // --- Режим аннотатора ---
  if (editorData) {
    return (
      <AnnotationEditor
        taskId={editorData.taskId}
        taskTitle={editorData.taskTitle}
        classNames={editorData.classNames}
        photos={editorData.photos}
        annotatedCount={editorData.annotatedCount}
        onBack={goBack}
        onComplete={() => {
          setEditorData(null)
          fetchTasks(activeTab)
        }}
      />
    )
  }

  // --- Режим списка задач ---
  return (
    <div className="p-8">
      <h2 className="text-2xl font-bold text-gray-900 mb-6">Мои задачи</h2>

      {/* Табы */}
      <div className="flex gap-1 mb-6 bg-gray-100 rounded-lg p-1">
        {([
          { key: 'available' as Tab, label: 'Доступные' },
          { key: 'my' as Tab, label: 'В работе' },
        ]).map((tab) => (
          <button
            key={tab.key}
            onClick={() => fetchTasks(tab.key)}
            className={`flex-1 px-4 py-2 rounded-md text-sm font-medium transition-colors ${
              activeTab === tab.key
                ? 'bg-white text-gray-900 shadow-sm'
                : 'text-gray-600 hover:text-gray-900'
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* Список задач */}
      {loading ? (
        <div className="text-gray-500">Загрузка...</div>
      ) : (
        <div className="bg-white rounded-xl shadow-sm border border-gray-100 overflow-hidden">
          <table className="w-full text-sm">
            <thead className="bg-gray-50 border-b border-gray-200">
              <tr>
                <th className="text-left px-6 py-3 font-medium text-gray-600">ID</th>
                <th className="text-left px-6 py-3 font-medium text-gray-600">Название</th>
                <th className="text-left px-6 py-3 font-medium text-gray-600">Статус</th>
                <th className="text-left px-6 py-3 font-medium text-gray-600">Фото</th>
                <th className="text-left px-6 py-3 font-medium text-gray-600">Действия</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {tasks.map((task) => (
                <tr key={task.id} className="hover:bg-gray-50">
                  <td className="px-6 py-3 text-gray-500">#{task.id}</td>
                  <td className="px-6 py-3 font-medium text-gray-900">{task.title}</td>
                  <td className="px-6 py-3">
                    <span className={`px-2 py-0.5 rounded-full text-xs ${statusColor(task.status)}`}>
                      {statusLabel(task.status)}
                    </span>
                  </td>
                  <td className="px-6 py-3 text-gray-500">{task.task_size}</td>
                  <td className="px-6 py-3">
                    <div className="flex gap-2">
                      {task.status === 'available' && (
                        <button
                          onClick={() => takeTask(task.id)}
                          className="px-3 py-1 bg-brand-100 text-brand-700 rounded hover:bg-brand-200 text-xs"
                        >
                          Взять в работу
                        </button>
                      )}
                      {task.status === 'in_progress' && (
                        <>
                          <button
                            onClick={() => openEditor(task)}
                            className="px-3 py-1 bg-indigo-100 text-indigo-700 rounded hover:bg-indigo-200 text-xs"
                          >
                            Разметить
                          </button>
                          <button
                            onClick={() => completeTask(task.id)}
                            className="px-3 py-1 bg-green-100 text-green-700 rounded hover:bg-green-200 text-xs"
                          >
                            Завершить
                          </button>
                        </>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
              {tasks.length === 0 && (
                <tr>
                  <td colSpan={5} className="px-6 py-8 text-center text-gray-400">
                    {activeTab === 'available'
                      ? 'Нет доступных задач. Ожидайте создания задач администратором.'
                      : 'У вас нет задач в работе.'}
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
