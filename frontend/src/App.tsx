import { BrowserRouter, Navigate, Route, Routes } from 'react-router'
import { AuthProvider } from './auth'
import { Layout } from './components/Layout'
import { LoginPage, RegisterPage } from './pages/AuthPages'

function HomePage() {
  return <h1 className="text-2xl font-bold">אירועים קרובים</h1>
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />
          <Route element={<Layout />}>
            <Route path="/" element={<HomePage />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  )
}
