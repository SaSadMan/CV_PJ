// TypeScript-типы, соответствующие Pydantic-схемам бэкенда

// --- Пользователь ---
export interface User {
  id: number
  username: string
  email: string
  role: 'admin' | 'expert' | 'user'
  is_active: boolean
}

// --- Задача ---
export type TaskStatus =
  | 'pending'
  | 'available'
  | 'auto_annotating'
  | 'in_progress'
  | 'annotated'
  | 'completed'

export interface Task {
  id: number
  title: string
  description: string | null
  status: TaskStatus
  task_size: number
  assigned_to: number | null
  model_version_id: number | null
  class_names: string[] | null
  created_at: string
  updated_at: string
}

// --- Фото задачи ---
export interface Detection {
  class_id: number
  conf: number
  bbox: [number, number, number, number]
}

export interface TaskPhoto {
  id: number
  task_id: number
  file_path: string
  original_name: string
  auto_detections: Detection[] | null
  expert_detections: Detection[] | null
  inference_time_sec: number | null
}

// --- Модель ---
export type ModelStatus = 'training' | 'ready' | 'failed'

export interface ModelVersion {
  id: number
  name: string
  weights_path: string
  source_model: string | null
  status: ModelStatus
  metrics: Record<string, unknown> | null
  is_active: boolean
  created_at: string
}

// --- Ответы API ---
export interface LoginResponse {
  access_token: string
  token_type: string
}

export interface UploadResponse {
  task_ids: number[]
  total_photos: number
  num_tasks: number
  model_used: string | null
  batch_id: string
}

export interface DatasetBuildResponse {
  status: string
  dataset_name: string
  dataset_yaml_path: string
  total_images: number
  train_count: number
  val_count: number
  class_names: string[]
}

export interface TrainingStartResponse {
  status: string
  new_model_name: string
  source_model: string
  epochs: number
}
