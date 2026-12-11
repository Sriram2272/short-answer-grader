import { Suspense, lazy } from 'react';
import { Navigate, Route, Routes } from 'react-router-dom';
import { homePath, useAuth } from './auth/AuthContext';
import { RequireRole } from './auth/RequireRole';
import { Layout } from './components/Layout';
import { Spinner } from './components/ui';
import { ADMIN_CONSOLE } from './lib/mode';
import { LoginPage } from './pages/LoginPage';
import { RegisterPage } from './pages/RegisterPage';
import { MaterialsPage } from './pages/teacher/MaterialsPage';
import { QuestionDetailPage } from './pages/teacher/QuestionDetailPage';
import { QuestionFormPage } from './pages/teacher/QuestionFormPage';
import { QuestionsPage } from './pages/teacher/QuestionsPage';
import { ReviewQueuePage } from './pages/teacher/ReviewQueuePage';
import { AnswerPage } from './pages/student/AnswerPage';
import { StudentPapersPage } from './pages/student/StudentPapersPage';
import { TakePaperPage } from './pages/student/TakePaperPage';
import { PaperDetailPage } from './pages/teacher/PaperDetailPage';
import { PapersPage } from './pages/teacher/PapersPage';
import { MySubmissionsPage } from './pages/student/MySubmissionsPage';
import { StudentQuestionsPage } from './pages/student/StudentQuestionsPage';

// Recharts is large; load the analytics page (the only chart user) on demand.
const AdminPage = lazy(() =>
  import('./pages/admin/AdminPage').then((m) => ({ default: m.AdminPage })),
);
const AnalyticsPage = lazy(() =>
  import('./pages/teacher/AnalyticsPage').then((m) => ({ default: m.AnalyticsPage })),
);

function Home() {
  const { user, loading } = useAuth();
  if (loading) return <Spinner label="Checking your session" />;
  return <Navigate to={user ? homePath(user.role) : '/login'} replace />;
}

export function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route
        path="/register"
        element={ADMIN_CONSOLE ? <Navigate to="/login" replace /> : <RegisterPage />}
      />

      <Route element={<RequireRole roles={['admin']} />}>
        <Route element={<Layout />}>
          <Route path="/admin" element={
              <Suspense fallback={<Spinner label="Loading admin dashboard" />}>
                <AdminPage />
              </Suspense>
            } />
        </Route>
      </Route>

      <Route element={<RequireRole roles={['teacher', 'admin']} />}>
        <Route element={<Layout />}>
          <Route path="/teacher/questions" element={<QuestionsPage />} />
          <Route path="/teacher/questions/new" element={<QuestionFormPage />} />
          <Route path="/teacher/questions/:id" element={<QuestionDetailPage />} />
          <Route path="/teacher/questions/:id/edit" element={<QuestionFormPage />} />
          <Route path="/teacher/papers" element={<PapersPage />} />
          <Route path="/teacher/papers/:id" element={<PaperDetailPage />} />
          <Route path="/teacher/review" element={<ReviewQueuePage />} />
          <Route path="/teacher/analytics" element={
              <Suspense fallback={<Spinner label="Loading analytics" />}>
                <AnalyticsPage />
              </Suspense>
            } />
          <Route path="/teacher/materials" element={<MaterialsPage />} />
        </Route>
      </Route>

      <Route element={<RequireRole roles={['student']} />}>
        <Route element={<Layout />}>
          <Route path="/student/questions" element={<StudentQuestionsPage />} />
          <Route path="/student/questions/:id" element={<AnswerPage />} />
          <Route path="/student/papers" element={<StudentPapersPage />} />
          <Route path="/student/papers/:id" element={<TakePaperPage />} />
          <Route path="/student/submissions" element={<MySubmissionsPage />} />
        </Route>
      </Route>

      <Route path="*" element={<Home />} />
    </Routes>
  );
}
