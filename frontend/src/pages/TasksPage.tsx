import { useEffect, useState, useRef, FormEvent } from 'react'
import api from '../services/api'
import { Task, UploadResponse } from '../types'

export default function TasksPage() {
  const [tasks, setTasks] = useState<Task[]>([])
  const [loading, setLoading] = useState(true)
  const [uploading, setUploading] = useState(false)
  const [uploadResult, setUploadResult] = useState<UploadResponse | null>(null)
  const [statusFilter, setStatusFilter] = useState<string>('')
  const fileInputRef = useRef<HTMLInputElement>(null)
  const [selectedFiles, setSelectedFiles] = useState<File[]>([])
  const [taskTitle, setTaskTitle] = useState('')
  const [classNamesInput, setClassNamesInput] = useState('')
  const [skipAutoAnnotation, setSkipAutoAnnotation] = useState(false)

  const fetchTasks = () => {
    const params = statusFilter ? { status_filter: statusFilter } : {}
    api.get('/admin/tasks', { params }).then((res) => {
      setTasks(res.data)
      setLoading(false)
    })
  }

  useEffect(() => { fetchTasks() }, [statusFilter])

  async function handleUpload(e: FormEvent) {
    e.preventDefault()
    if (selectedFiles.length === 0) return

    setUploading(true)
    const formData = new FormData()
    formData.append('task_title', taskTitle || 'Задача без названия')
    formData.append('skip_auto_annotation', String(skipAutoAnnotation))
    const classList = classNamesInput
      .split(',')
      .map(s => s.trim())
      .filter(Boolean)
    formData.append('class_names', JSON.stringify(classList))
    selectedFiles.forEach((file) => formData.append('files', file))

    try {
      const res = await api.post('/admin/upload-photos', formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
      })
      setUploadResult(res.data)
      setSelectedFiles([])
      setTaskTitle('')
      setClassNamesInput('')
      fetchTasks()
    } finally {
      setUploading(false)
    }
  }

  function statusColor(status: string) {
    const colors: Record<string, string> = {
      pending: 'bg-gray-100 text-gray-700',
      available: 'bg-blue-100 text-blue-700',
      auto_annotating: 'bg-yellow-100 text-yellow-700',
      in_progress: 'bg-indigo-100 text-indigo-700',
      annotated: 'bg-teal-100 text-teal-700',
      completed: 'bg-green-100 text-green-700',
    }
    return colors[status] || 'bg-gray-100 text-gray-700'
  }

  function statusLabel(status: string) {
    const labels: Record<string, string> = {
      pending: 'Ожидание',
      available: 'Доступна',
      auto_annotating: 'Авто-разметка',
      in_progress: 'В работе',
      annotated: 'Размечена',
      completed: 'Завершена',
    }
    return labels[status] || status
  }

  return (
    <div className="p-8">
      <h2 className="text-2xl font-bold text-gray-900 mb-6">Задачи</h2>

      {/* Форма загрузки фотографий */}
      <div className="bg-white rounded-xl shadow-sm p-6 border border-gray-100 mb-8">
        <h3 className="text-lg font-semibold text-gray-900 mb-4">Загрузить фотографии</h3>
        <form onSubmit={handleUpload} className="space-y-4">
          <input
            type="text"
            value={taskTitle}
            onChange={(e) => setTaskTitle(e.target.value)}
            placeholder="Название задачи"
            className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-brand-500 outline-none"
          />
          <input
            type="text"
            value={classNamesInput}
            onChange={(e) => setClassNamesInput(e.target.value)}
            placeholder="Классы через запятую: пожар, дым, платформа"
            className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-brand-500 outline-none"
          />
          <div className="flex items-center gap-3">
            <input
              type="checkbox"
              id="skipAutoAnnotation"
              checked={skipAutoAnnotation}
              onChange={(e) => setSkipAutoAnnotation(e.target.checked)}
              className="w-4 h-4 text-brand-600 border-gray-300 rounded focus:ring-brand-500"
            />
            <label htmlFor="skipAutoAnnotation" className="text-sm text-gray-700">
              Пропустить авторазметку (сразу для экспертов)
            </label>
          </div>
          <div className="flex items-center gap-4">
            <input
              ref={fileInputRef}
              type="file"
              multiple
              accept="image/*"
              onChange={(e) => setSelectedFiles(Array.from(e.target.files || []))}
              className="flex-1 text-sm text-gray-500 file:mr-4 file:py-2 file:px-4 file:rounded-lg file:border-0 file:bg-brand-50 file:text-brand-700 hover:file:bg-brand-100"
            />
            <button
              type="submit"
              disabled={uploading || selectedFiles.length === 0}
              className="px-6 py-2 bg-brand-600 hover:bg-brand-700 disabled:bg-gray-400 text-white rounded-lg transition-colors"
            >
              {uploading ? 'Загрузка...' : `Загрузить (${selectedFiles.length})`}
            </button>
          </div>
          {uploadResult && (
            <div className="p-3 bg-green-50 border border-green-200 rounded-lg text-green-700 text-sm">
              Загружено {uploadResult.total_photos} фото в {uploadResult.num_tasks} задачу(и).
              Батч: {uploadResult.batch_id}
              {uploadResult.model_used && ` | Модель: ${uploadResult.model_used}`}
            </div>
          )}
        </form>
      </div>

      {/* Фильтр по статусу */}
      <div className="flex items-center gap-3 mb-4">
        <label className="text-sm text-gray-600">Фильтр:</label>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="px-3 py-1.5 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-brand-500 outline-none"
        >
          <option value="">Все</option>
          <option value="pending">Ожидание</option>
          <option value="available">Доступна</option>
          <option value="auto_annotating">Авто-разметка</option>
          <option value="in_progress">В работе</option>
          <option value="annotated">Размечена</option>
          <option value="completed">Завершена</option>
        </select>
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
                <th className="text-left px-6 py-3 font-medium text-gray-600">Классы</th>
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
                  <td className="px-6 py-3 text-gray-500">
                    {task.class_names?.length ? task.class_names.join(', ') : '—'}
                  </td>
                </tr>
              ))}
              {tasks.length === 0 && (
                <tr>
                  <td colSpan={5} className="px-6 py-8 text-center text-gray-400">
                    Задач пока нет. Загрузите фотографии выше.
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
