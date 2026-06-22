import { useEffect, useState, FormEvent } from 'react'
import api from '../services/api'
import { ModelVersion, DatasetBuildResponse, TrainingStartResponse } from '../types'

// Страница обучения: сбор датасета → запуск обучения → мониторинг прогресса
export default function TrainingPage() {
  const [models, setModels] = useState<ModelVersion[]>([])
  const [completedTasks, setCompletedTasks] = useState<any[]>([])
  const [loading, setLoading] = useState(true)

  // Параметры сборки датасета
  const [datasetName, setDatasetName] = useState('dataset-v1')
  const [classNames, setClassNames] = useState('["oil_spill"]')
  const [selectedTaskIds, setSelectedTaskIds] = useState<number[]>([])
  const [datasetResult, setDatasetResult] = useState<DatasetBuildResponse | null>(null)
  const [datasetError, setDatasetError] = useState('')
  const [building, setBuilding] = useState(false)

  // Параметры обучения
  const [sourceModel, setSourceModel] = useState('')
  const [newModelName, setNewModelName] = useState('')
  const [epochs, setEpochs] = useState('20')
  const [trainingResult, setTrainingResult] = useState<TrainingStartResponse | null>(null)
  const [trainingError, setTrainingError] = useState('')
  const [training, setTraining] = useState(false)

  const fetchData = () => {
    Promise.all([
      api.get('/admin/models'),
      api.get('/admin/tasks', { params: { status_filter: 'completed' } }),
    ]).then(([modelsRes, tasksRes]) => {
      setModels(modelsRes.data)
      setCompletedTasks(tasksRes.data)
      if (modelsRes.data.length > 0 && !sourceModel) {
        setSourceModel(modelsRes.data[0].name)
      }
      setLoading(false)
    })
  }

  useEffect(() => { fetchData() }, [])

  // Выбрать/снять задачу для датасета
  function toggleTask(id: number) {
    setSelectedTaskIds((prev) =>
      prev.includes(id) ? prev.filter((t) => t !== id) : [...prev, id]
    )
  }

  // Выбрать все / снять все
  function selectAll() {
    setSelectedTaskIds(completedTasks.map((t) => t.id))
  }
  function deselectAll() {
    setSelectedTaskIds([])
  }

  // Шаг 1: Собрать датасет из размеченных фото
  async function handleBuildDataset(e: FormEvent) {
    e.preventDefault()
    setDatasetError('')
    setDatasetResult(null)
    setBuilding(true)

    const formData = new FormData()
    formData.append('dataset_name', datasetName)
    formData.append('class_names', classNames)
    if (selectedTaskIds.length > 0) {
      formData.append('task_ids', JSON.stringify(selectedTaskIds))
    }

    try {
      const res = await api.post('/admin/dataset/build', formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
      })
      setDatasetResult(res.data)
    } catch (err: any) {
      setDatasetError(err.response?.data?.detail || 'Ошибка сборки датасета')
    } finally {
      setBuilding(false)
    }
  }

  // Шаг 2: Запустить обучение на собранном датасете
  async function handleTrain(e: FormEvent) {
    e.preventDefault()
    setTrainingError('')
    setTrainingResult(null)
    setTraining(true)

    const formData = new FormData()
    formData.append('source_model', sourceModel)
    formData.append('new_model_name', newModelName)
    formData.append('epochs', epochs)
    // Путь к YAML-файлу датасета
    if (datasetResult) {
      formData.append('dataset_yaml', datasetResult.dataset_yaml_path)
    }

    try {
      const res = await api.post('/admin/train', formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
      })
      setTrainingResult(res.data)
      fetchData() // Обновим список моделей
    } catch (err: any) {
      setTrainingError(err.response?.data?.detail || 'Ошибка запуска обучения')
    } finally {
      setTraining(false)
    }
  }

  if (loading) return <div className="p-8 text-gray-500">Загрузка...</div>

  return (
    <div className="p-8">
      <h2 className="text-2xl font-bold text-gray-900 mb-6">Обучение моделей</h2>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
        {/* Левая колонка: сбор датасета */}
        <div className="bg-white rounded-xl shadow-sm p-6 border border-gray-100">
          <h3 className="text-lg font-semibold text-gray-900 mb-4">
            Шаг 1: Сбор датасета
          </h3>

          <form onSubmit={handleBuildDataset} className="space-y-4">
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">
                Имя датасета
              </label>
              <input
                type="text"
                value={datasetName}
                onChange={(e) => setDatasetName(e.target.value)}
                className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-brand-500 outline-none"
                required
              />
            </div>

            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">
                Классы (JSON)
              </label>
              <input
                type="text"
                value={classNames}
                onChange={(e) => setClassNames(e.target.value)}
                className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-brand-500 outline-none font-mono text-sm"
                required
              />
            </div>

            {/* Выбор задач */}
            <div>
              <div className="flex items-center justify-between mb-2">
                <label className="text-sm font-medium text-gray-700">
                  Задачи для датасета ({selectedTaskIds.length} из {completedTasks.length})
                </label>
                <div className="space-x-2">
                  <button type="button" onClick={selectAll} className="text-xs text-brand-600 hover:underline">
                    Все
                  </button>
                  <button type="button" onClick={deselectAll} className="text-xs text-gray-500 hover:underline">
                    Снять
                  </button>
                </div>
              </div>
              <div className="max-h-40 overflow-y-auto border border-gray-200 rounded-lg">
                {completedTasks.length === 0 ? (
                  <div className="p-3 text-sm text-gray-400">Нет завершённых задач</div>
                ) : (
                  completedTasks.map((task) => (
                    <label
                      key={task.id}
                      className="flex items-center gap-3 px-4 py-2 hover:bg-gray-50 cursor-pointer"
                    >
                      <input
                        type="checkbox"
                        checked={selectedTaskIds.includes(task.id)}
                        onChange={() => toggleTask(task.id)}
                        className="rounded text-brand-600 focus:ring-brand-500"
                      />
                      <span className="text-sm text-gray-700">#{task.id} — {task.title}</span>
                    </label>
                  ))
                )}
              </div>
            </div>

            <button
              type="submit"
              disabled={building}
              className="w-full py-2.5 bg-brand-600 hover:bg-brand-700 disabled:bg-gray-400 text-white rounded-lg transition-colors"
            >
              {building ? 'Сбор...' : 'Собрать датасет'}
            </button>
          </form>

          {datasetError && (
            <div className="mt-4 p-3 bg-red-50 border border-red-200 rounded-lg text-red-700 text-sm">
              {datasetError}
            </div>
          )}

          {datasetResult && (
            <div className="mt-4 p-3 bg-green-50 border border-green-200 rounded-lg text-green-700 text-sm space-y-1">
              <p><strong>Датасет собран!</strong></p>
              <p>Изображений: {datasetResult.total_images} (train: {datasetResult.train_count}, val: {datasetResult.val_count})</p>
              <p className="font-mono text-xs truncate">YAML: {datasetResult.dataset_yaml_path}</p>
            </div>
          )}
        </div>

        {/* Правая колонка: запуск обучения */}
        <div className="bg-white rounded-xl shadow-sm p-6 border border-gray-100">
          <h3 className="text-lg font-semibold text-gray-900 mb-4">
            Шаг 2: Запуск обучения
          </h3>

          <form onSubmit={handleTrain} className="space-y-4">
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">
                Исходная модель
              </label>
              <select
                value={sourceModel}
                onChange={(e) => setSourceModel(e.target.value)}
                className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-brand-500 outline-none"
                required
              >
                {models.filter((m) => m.status === 'ready').map((m) => (
                  <option key={m.id} value={m.name}>{m.name}{m.is_active ? ' (активна)' : ''}</option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">
                Имя новой модели
              </label>
              <input
                type="text"
                value={newModelName}
                onChange={(e) => setNewModelName(e.target.value)}
                placeholder="yolo8_v2_finetuned"
                className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-brand-500 outline-none"
                required
              />
            </div>

            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">
                Количество эпох
              </label>
              <input
                type="number"
                value={epochs}
                onChange={(e) => setEpochs(e.target.value)}
                min={1}
                max={500}
                className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-brand-500 outline-none"
                required
              />
            </div>

            <button
              type="submit"
              disabled={training || !datasetResult}
              className="w-full py-2.5 bg-green-600 hover:bg-green-700 disabled:bg-gray-400 text-white rounded-lg transition-colors"
            >
              {training ? 'Запуск...' : 'Запустить обучение'}
            </button>
          </form>

          {trainingError && (
            <div className="mt-4 p-3 bg-red-50 border border-red-200 rounded-lg text-red-700 text-sm">
              {trainingError}
            </div>
          )}

          {trainingResult && (
            <div className="mt-4 p-3 bg-green-50 border border-green-200 rounded-lg text-green-700 text-sm space-y-1">
              <p><strong>Обучение запущено!</strong></p>
              <p>Модель: {trainingResult.new_model_name} (на основе {trainingResult.source_model})</p>
              <p>Эпох: {trainingResult.epochs}</p>
              <p className="text-xs text-gray-500 mt-2">
                Статус обновится автоматически. Проверьте раздел «Модели».
              </p>
            </div>
          )}

          {!datasetResult && (
            <div className="mt-4 p-3 bg-yellow-50 border border-yellow-200 rounded-lg text-yellow-700 text-sm">
              Сначала соберите датасет на шаге 1.
            </div>
          )}
        </div>
      </div>

      {/* Список моделей в обучении */}
      <div className="mt-8">
        <h3 className="text-lg font-semibold text-gray-900 mb-4">Прогресс обучения</h3>
        {models.filter((m) => m.status === 'training').length === 0 ? (
          <div className="text-gray-400 text-sm">Нет активных обучений</div>
        ) : (
          <div className="space-y-3">
            {models.filter((m) => m.status === 'training').map((m) => (
              <div key={m.id} className="bg-white rounded-xl shadow-sm p-4 border border-gray-100 flex items-center justify-between">
                <div>
                  <span className="font-medium text-gray-900">{m.name}</span>
                  <span className="ml-3 px-2 py-0.5 bg-yellow-100 text-yellow-700 text-xs rounded-full animate-pulse">
                    Обучение...
                  </span>
                </div>
                <button
                  onClick={fetchData}
                  className="text-xs text-brand-600 hover:underline"
                >
                  Обновить
                </button>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
