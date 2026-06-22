import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App'
import './index.css'

// Точка входа: монтируем корневой компонент App в <div id="root">
ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
)
