import { useEffect, useState } from 'react'
import api from '../services/api'
import { ModelVersion } from '../types'

// Страница моделей: список всех версий, регистрация новой, просмотр метрик
export default function ModelsPage() {
  const [models, setModels] = useState<ModelVersion[]>([])
  const [loading, setLoading] = useState(true)
  // Форма регистрации новой модели
  const [showForm, setShowForm] = useState(false)
  const [name, setName] = useState('')
  const [weightsPath, setWeightsPath] = useState('')

  const fetchModels = () => {
    api.get('/admin/models').then((res) => {
      setModels(res.data)
      setLoading(false)
    })
  }

  useEffect(() => { fetchModels() }, [])

  // Регистрация модели
  async function handleRegister(e: React.FormEvent) {
    e.preventDefault()
    await api.post('/admin/models/', {
      name,
      weights_path: weightsPath,
      status: 'ready',
      is_active: true,
    })
    setName('')
    setWeightsPath('')
    setShowForm(false)
    fetchModels()
  }

  if (loading) return <div className="p-8 text-gray-500">Загрузка...</div>

  return (
    <div className="p-8">
      <div className="flex items-center justify-between mb-6">
        <h2 className="text-2xl font-bold text-gray-900">Модели</h2>
        <button
          onClick={() => setShowForm(!showForm)}
          className="px-4 py-2 bg-brand-600 hover:bg-brand-700 text-white rounded-lg transition-colors text-sm"
        >
          {showForm ? 'Отмена' : '+ Зарегистрировать модель'}
        </button>
      </div>

      {/* Форма регистрации */}
      {showForm && (
        <form onSubmit={handleRegister} className="bg-white rounded-xl shadow-sm p-6 border border-gray-100 mb-8 space-y-4">
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">Имя модели</label>
            <input
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="yolo8_nano_v2"
              className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-brand-500 outline-none"
              required
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">Путь к весам</label>
            <input
              type="text"
              value={weightsPath}
              onChange={(e) => setWeightsPath(e.target.value)}
              placeholder="/app/models/yolo8_nano/best.pt"
              className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-brand-500 outline-none"
              required
            />
          </div>
          <button
            type="submit"
            className="px-6 py-2 bg-green-600 hover:bg-green-700 text-white rounded-lg transition-colors text-sm"
          >
            Зарегистрировать
          </button>
        </form>
      )}

      {/* Карточки моделей */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        {models.map((model) => (
          <div
            key={model.id}
            className="bg-white rounded-xl shadow-sm p-6 border border-gray-100 hover:shadow-md transition-shadow"
          >
            <div className="flex items-start justify-between mb-3">
              <div>
                <h3 className="font-semibold text-gray-900">{model.name}</h3>
                {model.source_model && (
                  <p className="text-xs text-gray-400 mt-0.5">На основе: {model.source_model}</p>
                )}
              </div>
              <div className="flex gap-2">
                <span className={`px-2 py-0.5 rounded-full text-xs ${
                  model.status === 'ready' ? 'bg-green-100 text-green-700' :
                  model.status === 'training' ? 'bg-yellow-100 text-yellow-700' :
                  'bg-red-100 text-red-700'
                }`}>
                  {model.status}
                </span>
                {model.is_active && (
                  <span className="px-2 py-0.5 rounded-full text-xs bg-brand-100 text-brand-700">
                    Активна
                  </span>
                )}
              </div>
            </div>

            {/* Метрики */}
            {model.metrics && Object.keys(model.metrics).length > 0 && (
              <div className="mt-4 pt-4 border-t border-gray-100">
                {model.metrics.error ? (
                  <p className="text-sm text-red-600">Ошибка: {String(model.metrics.error)}</p>
                ) : (
                  <div className="grid grid-cols-2 gap-2">
                    {Object.entries(model.metrics).map(([k, v]) => (
                      <div key={k} className="text-sm">
                        <span className="text-gray-500">{k}:</span>
                        <span className="ml-2 font-medium text-gray-900">
                          {typeof v === 'number' ? v.toFixed(4) : String(v)}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            <p className="text-xs text-gray-400 mt-3 truncate" title={model.weights_path}>
              {model.weights_path}
            </p>
          </div>
        ))}
      </div>

      {models.length === 0 && (
        <div className="text-center py-16 text-gray-400">
          Моделей пока нет. Зарегистрируйте базовую модель или запустите обучение.
        </div>
      )}
    </div>
  )
}
