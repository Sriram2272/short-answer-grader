import { NavLink, Outlet, useNavigate } from 'react-router-dom';
import { isStaff, useAuth } from '../auth/AuthContext';
import { Button } from './ui';

const TEACHER_LINKS = [
  { to: '/teacher/questions', label: 'Questions' },
  { to: '/teacher/papers', label: 'Question papers' },
  { to: '/teacher/review', label: 'Review queue' },
  { to: '/teacher/analytics', label: 'Analytics' },
  { to: '/teacher/materials', label: 'Course material' },
];

const ADMIN_LINKS = [{ to: '/admin', label: 'Admin' }, ...TEACHER_LINKS];

const STUDENT_LINKS = [
  { to: '/student/papers', label: 'Question papers' },
  { to: '/student/questions', label: 'Questions' },
  { to: '/student/submissions', label: 'My submissions' },
];

export function Layout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const links =
    user?.role === 'admin' ? ADMIN_LINKS : isStaff(user?.role) ? TEACHER_LINKS : STUDENT_LINKS;

  return (
    <div className="min-h-screen">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:rounded focus:bg-white focus:px-3 focus:py-2"
      >
        Skip to content
      </a>
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3">
          <span className="text-lg font-semibold text-indigo-800">Short Answer Grader</span>
          <nav aria-label="Main" className="order-3 w-full sm:order-none sm:w-auto">
            <ul className="flex flex-wrap gap-1">
              {links.map((l) => (
                <li key={l.to}>
                  <NavLink
                    to={l.to}
                    className={({ isActive }) =>
                      `block rounded-md px-3 py-1.5 text-sm font-medium ${
                        isActive ? 'bg-indigo-100 text-indigo-900' : 'text-slate-700 hover:bg-slate-100'
                      }`
                    }
                  >
                    {l.label}
                  </NavLink>
                </li>
              ))}
            </ul>
          </nav>
          <div className="ml-auto flex items-center gap-3 text-sm">
            <span className="hidden text-slate-600 md:inline">
              {user?.full_name || user?.email} ({user?.role})
            </span>
            <Button
              variant="secondary"
              onClick={() => {
                logout();
                navigate('/login');
              }}
            >
              Log out
            </Button>
          </div>
        </div>
      </header>
      <main id="main" className="mx-auto max-w-6xl px-4 py-6">
        <Outlet />
      </main>
    </div>
  );
}
