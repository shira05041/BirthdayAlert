import { BrowserRouter, Navigate, Route, Routes } from 'react-router'
import { AuthProvider } from './auth'
import { Layout } from './components/Layout'
import { LoginPage, RegisterPage } from './pages/AuthPages'
import { ContactFormPage } from './pages/ContactFormPage'
import { ContactsPage } from './pages/ContactsPage'
import { EventFormPage } from './pages/EventFormPage'
import { SettingsPage } from './pages/SettingsPage'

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
            <Route path="/contacts" element={<ContactsPage />} />
            <Route path="/contacts/new" element={<ContactFormPage key="new" />} />
            <Route path="/contacts/:id/edit" element={<ContactFormPage key="edit" />} />
            <Route path="/contacts/:contactId/events/new" element={<EventFormPage key="new" />} />
            <Route path="/events/:id/edit" element={<EventFormPage key="edit" />} />
            <Route path="/settings" element={<SettingsPage />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  )
}
