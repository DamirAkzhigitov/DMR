import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router'
import { SessionProvider } from '@/shared/session'
import { ThemeProvider } from '@/shared/theme'
import '@/shared/styles/tokens.css'
import '@/shared/styles/base.css'
import { App } from './App'

createRoot(document.getElementById('root')!).render(
  <BrowserRouter>
    <ThemeProvider>
      <SessionProvider>
        <App />
      </SessionProvider>
    </ThemeProvider>
  </BrowserRouter>
)
