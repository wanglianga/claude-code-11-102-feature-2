import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AuthProvider, useAuth } from './auth'
import { ToastProvider } from './ui'
import { LoginPage } from './pages/Login'
import { DispatchPage } from './pages/Dispatch'
import { DisputesPage } from './pages/Disputes'
import { QualificationsPage } from './pages/Qualifications'
import { ReviewerPage } from './pages/Reviewer'
import { ReviewTaskPage } from './pages/ReviewTask'
import { AdjudicatePage, AdjudicateDetailPage } from './pages/Adjudicate'
import { PublishPage } from './pages/Publish'
import { ResultsPage } from './pages/Results'
import { CustodianPage } from './pages/Custodian'
import { ScannerPage } from './pages/Scanner'
import { SupplementReviewPage } from './pages/SupplementReview'

function Guard({ role, children }: { role: string; children: React.ReactNode }) {
  const { user, loading } = useAuth()
  if (loading) return <div className="empty">加载中…</div>
  if (!user) return <Navigate to="/login" replace />
  if (user.role !== role) return <Navigate to="/" replace />
  return <>{children}</>
}

function Landing() {
  const { user } = useAuth()
  if (!user) return <Navigate to="/login" replace />
  const map: Record<string, string> = {
    DISPATCHER: '/dispatch',
    REVIEWER: '/review',
    ADJUDICATOR: '/adjudicate',
    PUBLICATION_REVIEWER: '/publish',
    CANDIDATE: '/results',
    CUSTODIAN: '/custody',
    SCANNER: '/scan',
    SUPPLEMENT_REVIEWER: '/supplement',
  }
  return <Navigate to={map[user.role] ?? '/login'} replace />
}

export default function App() {
  return (
    <AuthProvider>
      <ToastProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/" element={<Landing />} />
            <Route path="/login" element={<LoginPage />} />
            <Route path="/dispatch" element={<Guard role="DISPATCHER"><DispatchPage /></Guard>} />
            <Route path="/dispatch/qualifications" element={<Guard role="DISPATCHER"><QualificationsPage /></Guard>} />
            <Route path="/dispatch/disputes" element={<Guard role="DISPATCHER"><DisputesPage /></Guard>} />
            <Route path="/review" element={<Guard role="REVIEWER"><ReviewerPage /></Guard>} />
            <Route path="/review/:taskId" element={<Guard role="REVIEWER"><ReviewTaskPage /></Guard>} />
            <Route path="/adjudicate" element={<Guard role="ADJUDICATOR"><AdjudicatePage /></Guard>} />
            <Route path="/adjudicate/:disputeId" element={<Guard role="ADJUDICATOR"><AdjudicateDetailPage /></Guard>} />
            <Route path="/publish" element={<Guard role="PUBLICATION_REVIEWER"><PublishPage /></Guard>} />
            <Route path="/results" element={<Guard role="CANDIDATE"><ResultsPage /></Guard>} />
            <Route path="/custody" element={<Guard role="CUSTODIAN"><CustodianPage /></Guard>} />
            <Route path="/scan" element={<Guard role="SCANNER"><ScannerPage /></Guard>} />
            <Route path="/supplement" element={<Guard role="SUPPLEMENT_REVIEWER"><SupplementReviewPage /></Guard>} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </BrowserRouter>
      </ToastProvider>
    </AuthProvider>
  )
}
