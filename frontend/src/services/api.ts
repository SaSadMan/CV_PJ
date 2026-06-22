// Axios-клиент: автоматически подставляет JWT-токен в заголовок Authorization
import axios from 'axios'

const api = axios.create({
  baseURL: '/api/v1', // Vite проксирует на http://localhost:8000 в dev-режиме
  timeout: 30000,
})

// Интерцептор: добавляет токен к каждому запросу
api.interceptors.request.use((config) => {
  const token = localStorage.getItem('token')
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

// Интерцептор: при 401 удаляем токен и перенаправляем на логин
api.interceptors.response.use(
  (res) => res,
  (error) => {
    if (error.response?.status === 401) {
      localStorage.removeItem('token')
      window.location.href = '/login'
    }
    return Promise.reject(error)
  }
)

export default api
