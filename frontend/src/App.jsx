import { Navigate, Route, Routes } from 'react-router-dom'
import Layout from './components/Layout.jsx'
import ProtectedRoute from './routes/ProtectedRoute.jsx'
import LandingPage from './pages/LandingPage.jsx'
import Login from './pages/Login.jsx'
import Register from './pages/Register.jsx'
import CandidateDashboard from './pages/candidate/CandidateDashboard.jsx'
import BrowseJobs from './pages/candidate/BrowseJobs.jsx'
import JobDetails from './pages/candidate/JobDetails.jsx'
import MyApplications from './pages/candidate/MyApplications.jsx'
import MyInterviews from './pages/candidate/MyInterviews.jsx'
import RecruiterDashboard from './pages/recruiter/RecruiterDashboard.jsx'
import ManageJobs from './pages/recruiter/ManageJobs.jsx'
import Applications from './pages/recruiter/Applications.jsx'
import CandidateReview from './pages/recruiter/CandidateReview.jsx'
import InterviewManagement from './pages/recruiter/InterviewManagement.jsx'
import AvailabilityManagement from './pages/recruiter/AvailabilityManagement.jsx'
import Notifications from './pages/shared/Notifications.jsx'

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        {/* Public */}
        <Route path="/" element={<LandingPage />} />
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />
        <Route path="/jobs" element={<BrowseJobs />} />
        <Route path="/jobs/:jobId" element={<JobDetails />} />

        {/* Candidate only */}
        <Route element={<ProtectedRoute role="candidate" />}>
          <Route path="/candidate" element={<CandidateDashboard />} />
          <Route path="/candidate/applications" element={<MyApplications />} />
          <Route path="/candidate/interviews" element={<MyInterviews />} />
        </Route>

        {/* Recruiter only */}
        <Route element={<ProtectedRoute role="recruiter" />}>
          <Route path="/recruiter" element={<RecruiterDashboard />} />
          <Route path="/recruiter/jobs" element={<ManageJobs />} />
          <Route path="/recruiter/applications" element={<Applications />} />
          <Route path="/recruiter/applications/:applicationId" element={<CandidateReview />} />
          <Route path="/recruiter/interviews" element={<InterviewManagement />} />
          <Route path="/recruiter/availability" element={<AvailabilityManagement />} />
        </Route>

        {/* Any logged-in user */}
        <Route element={<ProtectedRoute />}>
          <Route path="/notifications" element={<Notifications />} />
        </Route>

        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  )
}
