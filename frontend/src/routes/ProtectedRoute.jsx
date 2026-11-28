import { Navigate, Outlet, useLocation } from 'react-router-dom'
import { useAuth } from '../context/AuthContext.jsx'
import { Loading } from '../components/Feedback.jsx'

// Only lets the user in if they are logged in AND have the right role.
// The backend checks permissions again on every request; this just keeps the UI tidy.
export default function ProtectedRoute({ role }) {
  const { user, loading } = useAuth()
  const location = useLocation()

  if (loading) return <Loading />
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />
  if (role && user.role !== role) return <Navigate to={homeFor(user)} replace />
  return <Outlet />
}

export function homeFor(user) {
  return user?.role === 'recruiter' ? '/recruiter' : '/candidate'
}
