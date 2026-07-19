import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import { useAuthStore } from './store/authStore'
import { getRoleHome } from './utils/routes'
import Login from './pages/Login'
import Register from './pages/Register'
import ForgotPassword from './pages/ForgotPassword'
import ResetPassword from './pages/ResetPassword'
import Dashboard from './pages/Dashboard'
import AccountantPanel from './pages/AccountantPanel'
import Upload from './pages/Upload'
import Documents from './pages/Documents'
import TaxSummary from './pages/TaxSummary'
import Mizan from './pages/Mizan'
import AccountantClients from './pages/AccountantClients'
import MessagesPage from './pages/MessagesPage'
import AccountantHome from './pages/AccountantHome'
import Profile from './pages/Profile'
import AccountantProfile from './pages/AccountantProfile'
import FreelancerProfile from './pages/FreelancerProfile'
import Toast from './components/Toast'

function PrivateRoute({ children, role }: { children: React.ReactNode; role?: string }) {
  const { user } = useAuthStore()
  if (!user) return <Navigate to="/login" replace />
  if (role && user.role !== role) return <Navigate to={getRoleHome(user.role)} replace />
  return <>{children}</>
}

export default function App() {
  const { user } = useAuthStore()
  const home = user ? getRoleHome(user.role) : '/login'

  return (
    <BrowserRouter>
      <Toast />
      <Routes>
        <Route path="/login" element={user ? <Navigate to={home} /> : <Login />} />
        <Route path="/register" element={user ? <Navigate to={home} /> : <Register />} />
        <Route path="/forgot-password" element={<ForgotPassword />} />
        <Route path="/reset-password" element={<ResetPassword />} />
        <Route path="/dashboard" element={<PrivateRoute role="freelancer"><Dashboard /></PrivateRoute>} />
        <Route path="/accountant/home" element={<PrivateRoute role="accountant"><AccountantHome /></PrivateRoute>} />
        <Route path="/accountant" element={<PrivateRoute role="accountant"><AccountantPanel /></PrivateRoute>} />
        <Route path="/upload" element={<PrivateRoute role="freelancer"><Upload /></PrivateRoute>} />
        <Route path="/documents" element={<PrivateRoute role="freelancer"><Documents /></PrivateRoute>} />
        <Route path="/tax" element={<PrivateRoute><TaxSummary /></PrivateRoute>} />
        <Route path="/mizan" element={<PrivateRoute role="accountant"><Mizan /></PrivateRoute>} />
        <Route path="/accountant/clients" element={<PrivateRoute role="accountant"><AccountantClients /></PrivateRoute>} />
        <Route path="/messages" element={<PrivateRoute><MessagesPage /></PrivateRoute>} />
        <Route path="/profile" element={<PrivateRoute><Profile /></PrivateRoute>} />
        <Route path="/accountant-profile" element={<PrivateRoute role="freelancer"><AccountantProfile /></PrivateRoute>} />
        <Route path="/accountant/clients/:freelancerId" element={<PrivateRoute role="accountant"><FreelancerProfile /></PrivateRoute>} />
        <Route path="*" element={<Navigate to={home} />} />
      </Routes>
    </BrowserRouter>
  )
}
