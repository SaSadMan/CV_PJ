import { useEffect, useRef, useState, useCallback } from 'react'
import api from '../services/api'
import { Detection } from '../types'

const CLASS_COLORS = [
  '#3b82f6', '#ef4444', '#f59e0b', '#10b981',
  '#8b5cf6', '#ec4899', '#06b6d4', '#f97316',
]

function getClassColor(classId: number): string {
  return CLASS_COLORS[classId % CLASS_COLORS.length]
}

interface EditorBox {
  id: string
  class_id: number
  conf: number
  bbox: [number, number, number, number]
  source: 'model' | 'expert'
}

interface AnnotationEditorProps {
  taskId: number
  taskTitle: string
  classNames: string[]
  photos: TaskPhoto[]
  annotatedCount: number
  onBack: () => void
  onComplete: () => void
}

interface TaskPhoto {
  id: number
  task_id: number
  file_path: string
  original_name: string
  auto_detections: Detection[] | null
  expert_detections: Detection[] | null
  inference_time_sec: number | null
}

type ResizeHandle = 'tl' | 'tr' | 'bl' | 'br' | 'l' | 'r' | 't' | 'b'

function modelToBoxes(detections: Detection[] | null): EditorBox[] {
  if (!detections) return []
  return detections.map((d, i) => ({
    id: `model-${i}`,
    class_id: d.class_id,
    conf: d.conf,
    bbox: d.bbox,
    source: 'model',
  }))
}

function expertToBoxes(detections: Detection[] | null): EditorBox[] {
  if (!detections) return []
  return detections.map((d, i) => ({
    id: `expert-${i}`,
    class_id: d.class_id,
    conf: d.conf,
    bbox: d.bbox,
    source: 'expert',
  }))
}

function boxesToDetections(boxes: EditorBox[]): Detection[] {
  return boxes.map(b => ({
    class_id: b.class_id,
    conf: b.conf,
    bbox: b.bbox,
  }))
}

function uid(): string {
  return `new-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
}

export default function AnnotationEditor({
  taskId,
  taskTitle,
  classNames,
  photos,
  annotatedCount,
  onBack,
  onComplete,
}: AnnotationEditorProps) {
  const [photoIndex, setPhotoIndex] = useState(0)
  const [boxes, setBoxes] = useState<EditorBox[]>([])
  const [selectedBoxId, setSelectedBoxId] = useState<string | null>(null)
  const [selectedClassIndex, setSelectedClassIndex] = useState(0)
  const [isDrawing, setIsDrawing] = useState(false)
  const [isResizing, setIsResizing] = useState<ResizeHandle | null>(null)
  const [isDragging, setIsDragging] = useState(false)
  const [drawPreview, setDrawPreview] = useState<[number, number, number, number] | null>(null)
  const [isDirty, setIsDirty] = useState(false)
  const [isSaving, setIsSaving] = useState(false)
  const [blobUrl, setBlobUrl] = useState<string | null>(null)
  const [displayDims, setDisplayDims] = useState({ width: 0, height: 0 })
  const [showSaveModal, setShowSaveModal] = useState(false)
  const [pendingNav, setPendingNav] = useState<number | null>(null)

  const containerRef = useRef<HTMLDivElement>(null)
  const imageRef = useRef<HTMLImageElement>(null)

  const currentPhoto = photos[photoIndex]

  // Load photo blob
  const loadPhoto = useCallback(async (photo: TaskPhoto) => {
    if (blobUrl) URL.revokeObjectURL(blobUrl)
    const token = localStorage.getItem('token')
    try {
      const res = await fetch(`/api/v1/expert/tasks/${taskId}/photos/${photo.id}/download`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      })
      if (!res.ok) throw new Error()
      const blob = await res.blob()
      const url = URL.createObjectURL(blob)
      setBlobUrl(url)
    } catch {
      setBlobUrl(null)
    }
  }, [blobUrl, taskId])

  // Load boxes for current photo
  const loadBoxes = useCallback((photo: TaskPhoto) => {
    const model = modelToBoxes(photo.auto_detections)
    const expert = expertToBoxes(photo.expert_detections)
    setBoxes([...model, ...expert])
    setSelectedBoxId(null)
  }, [])

  // Initial load
  useEffect(() => {
    if (photos.length === 0) return
    const idx = Math.min(photoIndex, photos.length - 1)
    setPhotoIndex(idx)
    loadPhoto(photos[idx])
    loadBoxes(photos[idx])
    setIsDirty(false)
  }, [])

  // Measure displayed image dimensions after render
  useEffect(() => {
    const img = imageRef.current
    const container = containerRef.current
    if (!img || !container || !blobUrl) return

    const measure = () => {
      const rect = img.getBoundingClientRect()
      if (rect.width > 0 && rect.height > 0) {
        setDisplayDims({ width: rect.width, height: rect.height })
      }
    }

    const timeout = setTimeout(measure, 100)
    const ro = new ResizeObserver(measure)
    ro.observe(container)

    return () => {
      clearTimeout(timeout)
      ro.disconnect()
    }
  }, [blobUrl])

  // Coordinate conversion
  const toPixel = (norm: number, dimension: number) => norm * dimension
  const toNorm = (pixel: number, dimension: number) =>
    Math.max(0, Math.min(1, pixel / dimension))

  // Mouse handlers for drawing
  const handleOverlayMouseDown = (e: React.MouseEvent) => {
    if (e.button !== 0) return
    const rect = (e.target as HTMLElement).getBoundingClientRect()
    const x = e.clientX - rect.left
    const y = e.clientY - rect.top
    setIsDrawing(true)
    setDrawPreview([x / displayDims.width, y / displayDims.height, x / displayDims.width, y / displayDims.height])
  }

  const handleOverlayMouseMove = (e: React.MouseEvent) => {
    if (!isDrawing && !isResizing && !isDragging) return
    const rect = (e.target as HTMLElement).getBoundingClientRect()
    const x = toNorm(e.clientX - rect.left, displayDims.width)
    const y = toNorm(e.clientY - rect.top, displayDims.height)

    if (isDrawing) {
      const [sx, sy] = drawPreview || [0, 0]
      setDrawPreview([Math.min(sx, x), Math.min(sy, y), Math.max(sx, x), Math.max(sy, y)])
      return
    }

    if (isResizing && selectedBoxId) {
      setBoxes(prev => prev.map(b => {
        if (b.id !== selectedBoxId || b.source === 'model') return b
        return { ...b, bbox: resizeBox(b.bbox, isResizing, x, y) }
      }))
      setIsDirty(true)
      return
    }

    if (isDragging && selectedBoxId) {
      setBoxes(prev => prev.map(b => {
        if (b.id !== selectedBoxId || b.source === 'model') return b
        const dx = x - (dragStartX.current ?? 0)
        const dy = y - (dragStartY.current ?? 0)
        return { ...b, bbox: moveBox(b.bbox, dx, dy) }
      }))
      setIsDirty(true)
    }
  }

  const handleOverlayMouseUp = () => {
    if (isDrawing && drawPreview) {
      const [x1, y1, x2, y2] = drawPreview
      if (Math.abs(x2 - x1) > 0.01 && Math.abs(y2 - y1) > 0.01) {
        const newBox: EditorBox = {
          id: uid(),
          class_id: selectedClassIndex,
          conf: 1.0,
          bbox: [x1, y1, x2, y2],
          source: 'expert',
        }
        setBoxes(prev => [...prev, newBox])
        setSelectedBoxId(newBox.id)
        setIsDirty(true)
      }
    }
    setIsDrawing(false)
    setIsResizing(null)
    setIsDragging(false)
    setDrawPreview(null)
  }

  const dragStartX = useRef<number>(0)
  const dragStartY = useRef<number>(0)

  const handleBoxMouseDown = (e: React.MouseEvent, box: EditorBox) => {
    e.stopPropagation()
    if (box.source === 'model') return
    setSelectedBoxId(box.id)
    setIsDragging(true)
    dragStartX.current = toNorm(
      e.clientX - (e.currentTarget as HTMLElement).parentElement!.getBoundingClientRect().left,
      displayDims.width
    )
    dragStartY.current = toNorm(
      e.clientY - (e.currentTarget as HTMLElement).parentElement!.getBoundingClientRect().top,
      displayDims.height
    )
  }

  const handleHandleMouseDown = (e: React.MouseEvent, boxId: string, handle: ResizeHandle) => {
    e.stopPropagation()
    setSelectedBoxId(boxId)
    setIsResizing(handle)
  }

  // Keyboard shortcuts
  useEffect(() => {
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === 'Delete' && selectedBoxId) {
        const box = boxes.find(b => b.id === selectedBoxId)
        if (box && box.source !== 'model') {
          setBoxes(prev => prev.filter(b => b.id !== selectedBoxId))
          setSelectedBoxId(null)
          setIsDirty(true)
        }
      }
      if (e.key === 'Escape') {
        if (isDrawing) {
          setIsDrawing(false)
          setDrawPreview(null)
        } else {
          setSelectedBoxId(null)
        }
      }
      if ((e.key === 'ArrowLeft' || e.key === 'ArrowRight') && !isDrawing) {
        e.preventDefault()
        const dir = e.key === 'ArrowLeft' ? -1 : 1
        navigatePhoto(dir)
      }
    }
    window.addEventListener('keydown', handleKey)
    return () => window.removeEventListener('keydown', handleKey)
  }, [selectedBoxId, boxes, isDrawing, photoIndex, isDirty])

  // Navigation
  const navigatePhoto = (dir: number) => {
    if (isDirty) {
      setShowSaveModal(true)
      setPendingNav(photoIndex + dir)
      return
    }
    goToPhoto(photoIndex + dir)
  }

  const goToPhoto = (idx: number) => {
    if (idx < 0 || idx >= photos.length) return
    loadPhoto(photos[idx])
    loadBoxes(photos[idx])
    setPhotoIndex(idx)
    setIsDirty(false)
  }

  // Save
  const saveCurrentPhoto = async () => {
    if (!currentPhoto || !isDirty) return
    const expertBoxes = boxes.filter(b => b.source === 'expert')
    const detections = boxesToDetections(expertBoxes)
    setIsSaving(true)
    try {
      await api.post(`/expert/tasks/${taskId}/photos/${currentPhoto.id}/annotate`, {
        detections,
      })
      // Update local photo to reflect saved expert_detections
      const updatedPhotos = [...photos]
      updatedPhotos[photoIndex] = {
        ...currentPhoto,
        expert_detections: detections,
      }
      // Reload current photo boxes with saved expert_detections
      loadBoxes({ ...currentPhoto, expert_detections: detections })
      setIsDirty(false)
    } catch {
      alert('Не удалось сохранить аннотации')
    } finally {
      setIsSaving(false)
    }
  }

  const handleSaveModal = async (shouldSave: boolean) => {
    setShowSaveModal(false)
    if (shouldSave) {
      await saveCurrentPhoto()
    }
    if (pendingNav !== null) {
      goToPhoto(pendingNav)
      setPendingNav(null)
    }
  }

  // Complete task
  const handleComplete = async () => {
    if (isDirty) {
      await saveCurrentPhoto()
    }
    if (confirm('Завершить задачу?')) {
      try {
        await api.post(`/expert/tasks/${taskId}/complete`)
        onComplete()
      } catch {
        alert('Не удалось завершить задачу')
      }
    }
  }

  // Resize helpers
  function resizeBox(
    bbox: [number, number, number, number],
    handle: ResizeHandle,
    mx: number,
    my: number
  ): [number, number, number, number] {
    const [x1, y1, x2, y2] = bbox
    const nx = Math.max(0, Math.min(1, mx))
    const ny = Math.max(0, Math.min(1, my))
    let [nx1, ny1, nx2, ny2] = [x1, y1, x2, y2]

    if (handle.includes('l')) nx1 = nx
    if (handle.includes('r')) nx2 = nx
    if (handle.includes('t')) ny1 = ny
    if (handle.includes('b')) ny2 = ny

    // Ensure positive dimensions
    if (nx1 >= nx2) { [nx1, nx2] = [nx2, nx1] }
    if (ny1 >= ny2) { [ny1, ny2] = [ny2, ny1] }

    return [nx1, ny1, nx2, ny2]
  }

  function moveBox(
    bbox: [number, number, number, number],
    dx: number,
    dy: number
  ): [number, number, number, number] {
    const w = bbox[2] - bbox[0]
    const h = bbox[3] - bbox[1]
    let nx1 = Math.max(0, Math.min(1 - w, bbox[0] + dx))
    let ny1 = Math.max(0, Math.min(1 - h, bbox[1] + dy))
    return [nx1, ny1, nx1 + w, ny1 + h]
  }

  const handleCursors: Record<ResizeHandle, string> = {
    tl: 'nwse-resize', tr: 'nesw-resize', bl: 'nesw-resize', br: 'nwse-resize',
    l: 'ew-resize', r: 'ew-resize', t: 'ns-resize', b: 'ns-resize',
  }

  const HANDLE_SIZE = 8

  const renderHandles = (boxId: string) => {
    const box = boxes.find(b => b.id === boxId)
    if (!box) return null
    const [x1, y1, x2, y2] = box.bbox
    const lx = toPixel(x1, displayDims.width)
    const ty = toPixel(y1, displayDims.height)
    const rx = toPixel(x2, displayDims.width)
    const by = toPixel(y2, displayDims.height)
    const mx = (lx + rx) / 2
    const my = (ty + by) / 2

    const handles: { key: ResizeHandle; left: number; top: number }[] = [
      { key: 'tl', left: lx, top: ty },
      { key: 'tr', left: rx, top: ty },
      { key: 'bl', left: lx, top: by },
      { key: 'br', left: rx, top: by },
      { key: 'l', left: lx, top: my },
      { key: 'r', left: rx, top: my },
      { key: 't', left: mx, top: ty },
      { key: 'b', left: mx, top: by },
    ]

    return handles.map(({ key, left, top }) => (
      <div
        key={key}
        onMouseDown={e => handleHandleMouseDown(e, boxId, key)}
        style={{
          position: 'absolute',
          left: left - HANDLE_SIZE / 2,
          top: top - HANDLE_SIZE / 2,
          width: HANDLE_SIZE,
          height: HANDLE_SIZE,
          backgroundColor: 'white',
          border: '2px solid #333',
          cursor: handleCursors[key],
          zIndex: 30,
        }}
      />
    ))
  }

  if (photos.length === 0) {
    return (
      <div className="p-8">
        <button onClick={onBack} className="mb-4 px-3 py-1.5 text-sm text-gray-600 hover:text-gray-900 border border-gray-300 rounded-lg">
          ← Назад к задачам
        </button>
        <div className="text-center text-gray-400 py-12">В задаче нет фото</div>
      </div>
    )
  }

  return (
    <div className="p-4 flex flex-col h-full" onMouseUp={handleOverlayMouseUp}>
      {/* Header */}
      <div className="flex items-center justify-between mb-3">
        <div className="flex items-center gap-3">
          <button onClick={onBack} className="px-3 py-1.5 text-sm text-gray-600 hover:text-gray-900 border border-gray-300 rounded-lg">
            ← Назад
          </button>
          <h2 className="text-lg font-bold text-gray-900">{taskTitle}</h2>
        </div>
        <div className="flex gap-2">
          <button
            onClick={saveCurrentPhoto}
            disabled={!isDirty || isSaving}
            className={`px-4 py-1.5 rounded-lg text-sm font-medium transition-colors ${
              isDirty && !isSaving
                ? 'bg-brand-600 hover:bg-brand-700 text-white'
                : 'bg-gray-200 text-gray-400 cursor-not-allowed'
            }`}
          >
            {isSaving ? 'Сохранение...' : 'Сохранить'}
          </button>
          <button
            onClick={handleComplete}
            className="px-4 py-1.5 bg-green-600 hover:bg-green-700 text-white rounded-lg text-sm font-medium"
          >
            Завершить задачу
          </button>
        </div>
      </div>

      {/* Toolbar */}
      <div className="flex items-center gap-4 mb-3 bg-gray-50 rounded-lg px-4 py-2">
        <label className="text-sm font-medium text-gray-700">
          Класс:{' '}
          <select
            value={selectedClassIndex}
            onChange={e => {
              const idx = Number(e.target.value)
              setSelectedClassIndex(idx)
              // If a box is selected, change its class
              if (selectedBoxId) {
                const box = boxes.find(b => b.id === selectedBoxId)
                if (box && box.source !== 'model') {
                  setBoxes(prev => prev.map(b =>
                    b.id === selectedBoxId ? { ...b, class_id: idx } : b
                  ))
                  setIsDirty(true)
                }
              }
            }}
            className="ml-2 px-2 py-1 border border-gray-300 rounded-md text-sm"
          >
            {classNames.map((name, i) => (
              <option key={i} value={i}>{name}</option>
            ))}
          </select>
        </label>

        <div className="flex items-center gap-3 text-xs text-gray-500">
          <span className="flex items-center gap-1">
            <span className="inline-block w-4 h-0 border-2 border-dashed border-green-400"></span> Предсказания
          </span>
          <span className="flex items-center gap-1">
            <span className="inline-block w-4 h-0 border-2 border-blue-500"></span> Коррекции
          </span>
        </div>

        <div className="ml-auto text-sm text-gray-500">
          Фото {photoIndex + 1}/{photos.length}
          {annotatedCount > 0 && ` · ${annotatedCount}/${photos.length} размечено`}
        </div>
      </div>

      {/* Canvas */}
      <div
        ref={containerRef}
        className="relative flex-1 bg-gray-900 rounded-xl overflow-hidden flex items-center justify-center mb-3"
        style={{ minHeight: 400 }}
      >
        {blobUrl ? (
          <div className="relative inline-block">
            <img
              ref={imageRef}
              src={blobUrl}
              alt={currentPhoto.original_name}
              className="max-w-full max-h-[70vh] object-contain select-none"
              draggable={false}
              onLoad={() => {
                if (imageRef.current) {
                  const rect = imageRef.current.getBoundingClientRect()
                  setDisplayDims({ width: rect.width, height: rect.height })
                }
              }}
            />
            {/* Overlay — positioned exactly over the image */}
            {displayDims.width > 0 && (
              <div
                className="absolute inset-0 cursor-crosshair"
                style={{
                  width: displayDims.width,
                  height: displayDims.height,
                }}
                onMouseDown={handleOverlayMouseDown}
                onMouseMove={handleOverlayMouseMove}
              >
                {/* Model prediction boxes */}
                {boxes.filter(b => b.source === 'model').map(box => {
                  const [x1, y1, x2, y2] = box.bbox
                  return (
                    <div
                      key={box.id}
                      className="absolute pointer-events-none"
                      style={{
                        left: `${x1 * 100}%`,
                        top: `${y1 * 100}%`,
                        width: `${(x2 - x1) * 100}%`,
                        height: `${(y2 - y1) * 100}%`,
                        border: '2px dashed #22c55e',
                      }}
                    >
                      <div className="absolute -top-5 left-0 bg-green-600 text-white text-xs px-1 rounded whitespace-nowrap">
                        {classNames[box.class_id] ?? `class:${box.class_id}`}
                        {box.conf != null ? ` ${box.conf.toFixed(2)}` : ''}
                      </div>
                    </div>
                  )
                })}

                {/* Expert boxes */}
                {boxes.filter(b => b.source === 'expert').map(box => {
                  const [x1, y1, x2, y2] = box.bbox
                  const isSelected = box.id === selectedBoxId
                  const color = getClassColor(box.class_id)
                  return (
                    <div
                      key={box.id}
                      className="absolute cursor-move"
                      style={{
                        left: `${x1 * 100}%`,
                        top: `${y1 * 100}%`,
                        width: `${(x2 - x1) * 100}%`,
                        height: `${(y2 - y1) * 100}%`,
                        border: `${isSelected ? '3px' : '2px'} solid ${color}`,
                        zIndex: isSelected ? 20 : 10,
                      }}
                      onMouseDown={e => handleBoxMouseDown(e, box)}
                    >
                      <div
                        className="absolute -top-5 left-0 text-xs px-1 rounded whitespace-nowrap text-white"
                        style={{ backgroundColor: color }}
                      >
                        {classNames[box.class_id] ?? `class:${box.class_id}`}
                      </div>
                      {isSelected && renderHandles(box.id)}
                    </div>
                  )
                })}

                {/* Draw preview */}
                {drawPreview && (
                  <div
                    className="absolute pointer-events-none"
                    style={{
                      left: `${drawPreview[0] * 100}%`,
                      top: `${drawPreview[1] * 100}%`,
                      width: `${(drawPreview[2] - drawPreview[0]) * 100}%`,
                      height: `${(drawPreview[3] - drawPreview[1]) * 100}%`,
                      border: `2px solid ${getClassColor(selectedClassIndex)}`,
                      backgroundColor: `${getClassColor(selectedClassIndex)}33`,
                      zIndex: 25,
                    }}
                  />
                )}
              </div>
            )}
          </div>
        ) : (
          <div className="text-gray-400">Загрузка фото...</div>
        )}
      </div>

      {/* Photo navigation */}
      <div className="flex items-center justify-between">
        <button
          onClick={() => navigatePhoto(-1)}
          disabled={photoIndex === 0}
          className="px-3 py-1.5 text-sm border border-gray-300 rounded-lg disabled:opacity-40 hover:bg-gray-50"
        >
          ← Пред.
        </button>

        <div className="flex gap-1 flex-wrap justify-center max-w-md">
          {photos.map((_, i) => (
            <button
              key={i}
              onClick={() => { if (i !== photoIndex) navigatePhoto(i - photoIndex) }}
              className={`w-7 h-7 text-xs rounded-md font-medium ${
                i === photoIndex
                  ? 'bg-brand-600 text-white'
                  : 'bg-gray-100 text-gray-600 hover:bg-gray-200'
              }`}
            >
              {i + 1}
            </button>
          ))}
        </div>

        <button
          onClick={() => navigatePhoto(1)}
          disabled={photoIndex === photos.length - 1}
          className="px-3 py-1.5 text-sm border border-gray-300 rounded-lg disabled:opacity-40 hover:bg-gray-50"
        >
          След. →
        </button>
      </div>

      {/* Save confirmation modal */}
      {showSaveModal && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
          <div className="bg-white rounded-xl p-6 max-w-sm w-full shadow-xl">
            <h3 className="text-lg font-bold text-gray-900 mb-2">Несохранённые изменения</h3>
            <p className="text-sm text-gray-600 mb-4">
              Сохранить аннотации перед переходом к следующему фото?
            </p>
            <div className="flex gap-2 justify-end">
              <button
                onClick={() => handleSaveModal(false)}
                className="px-4 py-2 text-sm text-gray-600 border border-gray-300 rounded-lg hover:bg-gray-50"
              >
                Не сохранять
              </button>
              <button
                onClick={() => handleSaveModal(true)}
                className="px-4 py-2 text-sm bg-brand-600 text-white rounded-lg hover:bg-brand-700"
              >
                Сохранить
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
