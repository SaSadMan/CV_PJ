# PetroCV Platform

Платформа для управления жизненным циклом моделей компьютерного зрения: разметка данных, обучение моделей, запуск инференса и экспертная валидация результатов.

## О проекте

**PetroCV Platform** — это веб-платформа для организации процесса работы с задачами компьютерного зрения. Система объединяет инструменты управления датасетами, взаимодействия экспертов и администраторов, хранения результатов инференса и интеграции с моделями глубокого обучения.

Проект построен на микросервисной архитектуре и включает:

* Backend на FastAPI
* Frontend на React + TypeScript
* PostgreSQL для хранения данных
* Redis и Celery для фоновых задач
* Inference-сервис для запуска моделей компьютерного зрения
* Docker Compose для развертывания всей инфраструктуры

---

## Основные возможности

### Администрирование

* управление пользователями;
* распределение задач между экспертами;
* контроль процесса разметки и проверки данных;
* управление датасетами и конфигурациями обучения.

### Работа экспертов

* получение назначенных задач;
* просмотр результатов детекции;
* валидация и корректировка предсказаний моделей;
* сохранение экспертных аннотаций.

### Работа с моделями

* запуск инференса через отдельный сервис;
* хранение результатов предсказаний;
* поддержка нескольких моделей;
* подготовка данных для последующего обучения.

### Инфраструктура

* JWT-аутентификация;
* ролевая модель доступа;
* асинхронный backend;
* миграции базы данных через Alembic;
* очереди фоновых задач на Celery.

---

## Архитектура

```text
┌─────────────┐
│   Frontend  │
│ React + TS  │
└──────┬──────┘
       │ HTTP
       ▼
┌─────────────┐
│   FastAPI   │
│   Backend   │
└──────┬──────┘
       │
 ┌─────┼──────────────┐
 ▼     ▼              ▼
PostgreSQL         Redis
                     │
                     ▼
                  Celery
                     │
                     ▼
              Inference Service
                     │
                     ▼
              CV Models (YOLO)
```

---

## Технологический стек

### Backend

* Python 3.11+
* FastAPI
* SQLAlchemy
* Alembic
* Pydantic
* JWT Authentication
* Celery
* Redis

### Frontend

* React 18
* TypeScript
* Vite
* React Router
* Axios
* Tailwind CSS

### Infrastructure

* Docker
* Docker Compose
* PostgreSQL
* Redis
* Nginx

### Computer Vision

* YOLO-based models
* Custom inference service

---

## Структура проекта

```text
petrocv-platform/
│
├── backend/
│   ├── alembic/
│   ├── app/
│   │   ├── api/
│   │   ├── core/
│   │   ├── db/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── services/
│   │   └── worker/
│   └── Dockerfile
│
├── frontend/
│   ├── src/
│   ├── public/
│   └── Dockerfile
│
├── inference/
│   ├── models/
│   ├── app/
│   └── Dockerfile
│
├── data/
│
├── docker-compose.yml
└── README.md
```

---

## Быстрый запуск

### Требования

* Docker
* Docker Compose

### Клонирование репозитория

```bash
git clone https://github.com/SaSadMan/CV_PJ.git
cd CV_PJ
```

### Настройка переменных окружения

Создайте файл `.env`:

```env
SECRET_KEY=your_secret_key

POSTGRES_DB=petrocv_dev
POSTGRES_USER=petrocv_user
POSTGRES_PASSWORD=your_password

REDIS_URL=redis://redis:6379/0
```

### Запуск системы

```bash
docker compose up --build
```

После запуска сервисы будут доступны по адресам:

| Сервис            | Адрес                      |
| ----------------- | -------------------------- |
| Frontend          | http://localhost:3000      |
| Backend API       | http://localhost:8000      |
| Swagger UI        | http://localhost:8000/docs |
| Inference Service | http://localhost:8905      |
| PostgreSQL        | localhost:5432             |
| Redis             | localhost:6379             |

---

## API

### Проверка работоспособности

```http
GET /health
```

Пример ответа:

```json
{
  "status": "ok",
  "service": "petrocv-platform"
}
```

### Основные группы эндпоинтов

```text
/api/v1/auth
/api/v1/user
/api/v1/admin
/api/v1/expert
/api/v1/tasks
```

---

## База данных

В проекте используется PostgreSQL.

Для управления схемой базы данных применяются миграции Alembic.

Создание новой миграции:

```bash
alembic revision --autogenerate -m "migration_name"
```

Применение миграций:

```bash
alembic upgrade head
```

---

## Фоновые задачи

Для выполнения длительных операций используется Celery.

Запуск worker:

```bash
celery -A app.worker.celery_app worker --loglevel=info
```

Примеры задач:

* запуск инференса;
* обработка изображений;
* подготовка датасетов;
* обучение моделей.

---

## Inference Service

Inference-сервис отвечает за запуск моделей компьютерного зрения и выдачу результатов через HTTP API.

Поддерживаются:

* загрузка нескольких моделей;
* хранение весов в отдельной директории;
* масштабирование независимо от backend;
* возможность переноса вычислений на GPU-сервер.

Структура:

```text
inference/
└── models/
    └── model_name/
        └── best.pt
```

---

## Планируемые улучшения

* интеграция обучения моделей через веб-интерфейс;
* автоматический Active Learning;
* интеграция с CVAT;
* мониторинг экспериментов;
* поддержка нескольких типов задач CV;
* управление версиями моделей;
* GPU orchestration.

---

# CV_PJ
