import { BrowserRouter, Navigate, Route, Routes } from 'react-router'
import { AuthProvider } from './auth'
import { Layout } from './components/Layout'
import {
  ForgotPasswordPage,
  LoginPage,
  RegisterPage,
  ResetPasswordPage,
  VerifyEmailPage,
} from './pages/AuthPages'
import { AdminPage } from './pages/AdminPage'
import { ContactFormPage } from './pages/ContactFormPage'
import { ContactsPage } from './pages/ContactsPage'
import { EventFormPage } from './pages/EventFormPage'
import { SettingsPage } from './pages/SettingsPage'
import { UpcomingPage } from './pages/UpcomingPage'
import { ToastProvider } from './toast'

export default function App() {
  return (
    <ToastProvider>
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route path="/register" element={<RegisterPage />} />
            <Route path="/verify-email" element={<VerifyEmailPage />} />
            <Route path="/forgot-password" element={<ForgotPasswordPage />} />
            <Route path="/reset-password" element={<ResetPasswordPage />} />
            <Route element={<Layout />}>
              <Route path="/" element={<UpcomingPage />} />
              <Route path="/contacts" element={<ContactsPage />} />
              <Route path="/contacts/new" element={<ContactFormPage key="new" />} />
              <Route path="/contacts/:id/edit" element={<ContactFormPage key="edit" />} />
              <Route path="/contacts/:contactId/events/new" element={<EventFormPage key="new" />} />
              <Route path="/events/:id/edit" element={<EventFormPage key="edit" />} />
              <Route path="/settings" element={<SettingsPage />} />
              <Route path="/admin" element={<AdminPage />} />
            </Route>
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </ToastProvider>
  )
}
