import React from 'react'
import { createRoot } from 'react-dom/client'
import App from './App.jsx'
import './styles.css'
import './messaging.css'
import './learning-goals.css'
import './dashboard-goals.css'
import './learning-progress.css'
import './learning-groups.css'
import './sidebar-compact.css'

createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
)