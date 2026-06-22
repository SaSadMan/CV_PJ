import { useEffect, useState, useRef } from 'react'
import api from '../services/api'
import { useAuth } from '../context/AuthContext'

interface Model {
  id: number
  name: string
  status: string
  is_active: boolean
}

interface Detection {
  label: string
  confidence: number
  bbox: [number, number, number, number]
}

interface PredictResult {
  model_name: string
  detections: Detection[]
  inference_time_sec: number | null
  detection_count: number
}

export default function InferencePage() {
  const { user } = useAuth()
  const [models, setModels] = useState<Model[]>([])
  const [selectedModel, setSelectedModel] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [previewUrl, setPreviewUrl] = useState('')
  const [result, setResult] = useState<PredictResult | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [isDragOver, setIsDragOver] = useState(false)
  const canvasRef = useRef<HTMLCanvasElement>(null)

  useEffect(() => {
    api.get('/user/models').then((res) => {
      const m = res.data
      setModels(m)
      if (m.length > 0) setSelectedModel(m[0].name)
    }).catch(() => setError('Не удалось загрузить список моделей'))
  }, [])

  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl)
    }
  }, [previewUrl])

  // Draw detections on canvas when result changes
  useEffect(() => {
    if (!result || !canvasRef.current || !previewUrl) return
    const canvas = canvasRef.current
    const ctx = canvas.getContext('2d')
    if (!ctx) return

    const img = new Image()
    img.onload = () => {
      canvas.width = img.width
      canvas.height = img.height
      ctx.drawImage(img, 0, 0)

      for (const det of result.detections) {
        drawBox(ctx, det, img.width, img.height)
      }
    }
    img.src = previewUrl
  }, [result, previewUrl])

  function drawBox(
    ctx: CanvasRenderingContext2D,
    det: Detection,
    imgW: number,
    imgH: number,
  ) {
    const [x1, y1, x2, y2] = det.bbox
    // bbox can be normalized [0..1] or pixel coords
    const left = x1 < 1 ? x1 * imgW : x1
    const top = y1 < 1 ? y1 * imgH : y1
    const right = x2 < 1 ? x2 * imgW : x2
    const bottom = y2 < 1 ? y2 * imgH : y2
    const w = right - left
    const h = bottom - top

    const color = getClassColor(det.label)
    ctx.strokeStyle = color
    ctx.lineWidth = Math.max(2, Math.min(imgW, imgH) * 0.005)
    ctx.strokeRect(left, top, w, h)

    // Label background
    const fontSize = Math.max(12, Math.min(imgW, imgH) * 0.03)
    const label = `${det.label} ${det.confidence.toFixed(2)}`
    ctx.font = `bold ${fontSize}px sans-serif`
    const metrics = ctx.measureText(label)
    const lh = fontSize * 1.2
    ctx.fillStyle = color
    ctx.fillRect(left, top - lh - 4, metrics.width + 8, lh + 4)
    ctx.fillStyle = '#fff'
    ctx.fillText(label, left + 4, top - 4)
  }

  function handleFile(e: File) {
    setFile(e)
    setResult(null)
    setError('')
    setPreviewUrl(URL.createObjectURL(e))
  }

  async function handleSubmit() {
    if (!selectedModel || !file) {
      setError('Выберите модель и файл')
      return
    }

    setLoading(true)
    setError('')
    setResult(null)

    const formData = new FormData()
    formData.append('model_name', selectedModel)
    formData.append('file', file)

    try {
      const res = await api.post('/user/predict', formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
        timeout: 120000,
      })
      setResult(res.data)
    } catch (err: unknown) {
      const msg = err instanceof Error && err.message ? err.message : 'Ошибка инференса'
      setError(msg)
    } finally {
      setLoading(false)
    }
  }

  if (user?.role === 'expert') {
    return (
      <div className="p-8">
        <div className="bg-yellow-50 border border-yellow-200 rounded-xl p-6 text-yellow-800">
          У экспертов нет доступа к инференсу. Войдите как <strong>user</strong> или <strong>admin</strong>.
        </div>
      </div>
    )
  }

  return (
    <div className="p-8">
      <h2 className="text-2xl font-bold text-gray-900 mb-6">Инференс модели</h2>

      {/* Controls */}
      <div className="bg-white rounded-xl shadow-sm p-6 border border-gray-100 mb-6">
        <div className="flex flex-col md:flex-row gap-4">
          {/* Model selector */}
          <div className="flex-1">
            <label className="block text-sm font-medium text-gray-700 mb-1">Модель</label>
            <select
              value={selectedModel}
              onChange={(e) => setSelectedModel(e.target.value)}
              className="w-full rounded-lg border border-gray-300 px-3 py-2 focus:ring-2 focus:ring-brand-500 focus:border-brand-500"
            >
              {models.map((m) => (
                <option key={m.id} value={m.name}>{m.name}</option>
              ))}
            </select>
          </div>

          {/* File picker */}
          <div className="flex-1">
            <label className="block text-sm font-medium text-gray-700 mb-1">Изображение</label>
            <label className="flex items-center justify-center cursor-pointer rounded-lg border-2 border-dashed border-gray-300 hover:border-brand-400 transition-colors px-3 py-2">
              <span className="text-sm text-gray-600">
                {file ? file.name : 'Выбрать файл...'}
              </span>
              <input
                type="file"
                accept="image/*"
                className="hidden"
                onChange={(e) => e.target.files?.[0] && handleFile(e.target.files[0])}
              />
            </label>
          </div>

          {/* Submit */}
          <div className="flex items-end">
            <button
              onClick={handleSubmit}
              disabled={loading || !file || !selectedModel}
              className="px-6 py-2 bg-brand-600 text-white rounded-lg hover:bg-brand-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
            >
              {loading ? 'Обработка...' : 'Найти объекты'}
            </button>
          </div>
        </div>
      </div>

      {/* Error */}
      {error && (
        <div className="bg-red-50 border border-red-200 rounded-xl p-4 mb-6 text-red-700 text-sm">
          {error}
        </div>
      )}

      {/* Result area */}
      {(previewUrl || result) && (
        <div className="bg-white rounded-xl shadow-sm p-6 border border-gray-100">
          <div className="flex items-center justify-between mb-4">
            <h3 className="text-lg font-semibold text-gray-900">Результат</h3>
            {result && (
              <div className="text-sm text-gray-500 space-x-4">
                <span>Найдено: <strong className="text-gray-700">{result.detection_count}</strong></span>
                {result.inference_time_sec && (
                  <span>Время: <strong className="text-gray-700">{(result.inference_time_sec * 1000).toFixed(0)} мс</strong></span>
                )}
              </div>
            )}
          </div>

          {/* Image with detection overlay */}
          <div
            className="relative inline-block max-w-full"
            onDragOver={(e) => { e.preventDefault(); setIsDragOver(true) }}
            onDragLeave={() => setIsDragOver(false)}
            onDrop={(e) => { e.preventDefault(); setIsDragOver(false); e.dataTransfer.files?.[0] && handleFile(e.dataTransfer.files[0]) }}
          >
            {isDragOver && (
              <div className="absolute inset-0 z-10 bg-brand-500 bg-opacity-20 border-2 border-dashed border-brand-500 rounded-lg flex items-center justify-center">
                <span className="text-brand-700 font-medium">Бросьте изображение сюда</span>
              </div>
            )}
            <canvas
              ref={canvasRef}
              className="max-w-full rounded-lg"
              style={{ display: result ? 'block' : 'none' }}
            />
            {!result && previewUrl && (
              <img src={previewUrl} alt="Preview" className="max-w-full rounded-lg" />
            )}
          </div>

          {/* Detection table */}
          {result && result.detections.length > 0 && (
            <div className="mt-6 overflow-x-auto">
              <table className="min-w-full text-sm">
                <thead>
                  <tr className="border-b border-gray-200">
                    <th className="text-left py-2 px-3 text-gray-600 font-medium">Класс</th>
                    <th className="text-left py-2 px-3 text-gray-600 font-medium">Уверенность</th>
                    <th className="text-left py-2 px-3 text-gray-600 font-medium">BBox [x1, y1, x2, y2]</th>
                  </tr>
                </thead>
                <tbody>
                  {result.detections.map((det, i) => (
                    <tr key={i} className="border-b border-gray-100">
                      <td className="py-2 px-3">
                        <span className="px-2 py-0.5 rounded-full text-xs font-medium" style={{ backgroundColor: getClassColor(det.label) + '22', color: getClassColor(det.label) }}>
                          {det.label}
                        </span>
                      </td>
                      <td className="py-2 px-3 text-gray-700">{det.confidence.toFixed(3)}</td>
                      <td className="py-2 px-3 text-gray-500 font-mono text-xs">
                        [{det.bbox.map(v => v.toFixed(1)).join(', ')}]
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </div>
  )
}

function getClassColor(className: string): string {
  const colors: Record<string, string> = {
    fire: '#ef4444',
    smoke: '#6b7280',
  }
  return colors[className.toLowerCase()] ?? '#2563eb'
}
