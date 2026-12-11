import { useEffect, useRef, useState } from 'react';
import type { FormEvent, KeyboardEvent } from 'react';
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom';
import { api, errorMessage } from '../api/client';
import { homePath, roleAreas, useAuth } from '../auth/AuthContext';
import { ErrorAlert, inputClass } from '../components/ui';
import { ADMIN_CONSOLE } from '../lib/mode';
import { TURNSTILE_SITE_KEY, Turnstile } from '../components/Turnstile';
import type { TurnstileHandle } from '../components/Turnstile';
import { ImageCaptcha } from '../components/ImageCaptcha';
import type { CaptchaValue, ImageCaptchaHandle } from '../components/ImageCaptcha';

const REMEMBER_KEY = 'sag.rememberEmail';

/** Demo accounts shown on the login page for evaluators. */
const DEMO_ACCOUNTS = [
  { label: 'Teacher demo', email: 'demo.teacher@example.edu' },
  { label: 'Student demo', email: 'demo.student@example.edu' },
];
const DEMO_PASSWORD = 'Demo-pass-2026';

const FEATURES = [
  {
    title: 'Four independent signals',
    text: 'Classical ML, sentence embeddings, rubric coverage and an optional LLM judge.',
  },
  {
    title: 'Explains every mark',
    text: 'Each rubric point is marked covered, partial or missing, with feedback.',
  },
  {
    title: 'Humans stay in charge',
    text: 'Low-confidence and suspicious answers go to a teacher review queue.',
  },
];

type ServerState = 'checking' | 'online' | 'waking' | 'offline';

/** Pings /health so users know when a free-tier server is still waking up. */
function useServerStatus(): ServerState {
  const [state, setState] = useState<ServerState>('checking');
  useEffect(() => {
    let cancelled = false;
    const slow = setTimeout(() => !cancelled && setState('waking'), 2500);
    const ping = (attempt: number) => {
      api
        .health()
        .then(() => !cancelled && setState('online'))
        .catch(() => {
          if (cancelled) return;
          if (attempt < 6) setTimeout(() => ping(attempt + 1), 5000);
          else setState('offline');
        })
        .finally(() => clearTimeout(slow));
    };
    ping(0);
    return () => {
      cancelled = true;
      clearTimeout(slow);
    };
  }, []);
  return state;
}

function ServerBadge({ state }: { state: ServerState }) {
  const map: Record<ServerState, { dot: string; text: string }> = {
    checking: { dot: 'bg-slate-400', text: 'Checking server…' },
    online: { dot: 'bg-emerald-500', text: 'Server online' },
    waking: { dot: 'bg-amber-500 animate-pulse', text: 'Server is waking up (up to a minute)…' },
    offline: { dot: 'bg-red-500', text: 'Server unreachable' },
  };
  const { dot, text } = map[state];
  return (
    <p role="status" className="flex items-center gap-2 text-xs text-slate-600">
      <span aria-hidden="true" className={`h-2 w-2 rounded-full ${dot}`} />
      {text}
    </p>
  );
}

function EyeIcon({ open }: { open: boolean }) {
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="1.8">
      <path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12Z" />
      <circle cx="12" cy="12" r="3" />
      {!open && <path d="M4 4l16 16" />}
    </svg>
  );
}

export function LoginPage() {
  const { user, login, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const state = location.state as { from?: string; registeredEmail?: string } | null;
  const from = state?.from;
  const registered = state?.registeredEmail;
  const server = useServerStatus();

  const [email, setEmail] = useState(() => registered ?? localStorage.getItem(REMEMBER_KEY) ?? '');
  const [password, setPassword] = useState('');
  const [remember, setRemember] = useState(() => localStorage.getItem(REMEMBER_KEY) !== null);
  const [showPassword, setShowPassword] = useState(false);
  const [capsLock, setCapsLock] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [captcha, setCaptcha] = useState('');
  const captchaRef = useRef<TurnstileHandle>(null);
  const [imgCaptcha, setImgCaptcha] = useState<CaptchaValue>({ enabled: false, id: '', answer: '' });
  const imgCaptchaRef = useRef<ImageCaptchaHandle>(null);
  const check = {
    turnstileToken: captcha || undefined,
    captchaId: imgCaptcha.enabled ? imgCaptcha.id : undefined,
    captchaAnswer: imgCaptcha.enabled ? imgCaptcha.answer : undefined,
  };
  const checkReady = (!TURNSTILE_SITE_KEY || !!captcha) && (!imgCaptcha.enabled || imgCaptcha.answer.length === 5);

  if (user) return <Navigate to={homePath(user.role)} replace />;

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const me = await login(email.trim(), password, check);
      if (ADMIN_CONSOLE && me.role !== 'admin') {
        logout();
        setError('This console is for administrators only. Teachers and students use the main site.');
        captchaRef.current?.reset();
      imgCaptchaRef.current?.reset();
        return;
      }
      if (remember) localStorage.setItem(REMEMBER_KEY, email.trim());
      else localStorage.removeItem(REMEMBER_KEY);
      // Only return to the previous page if it belongs to this role's area.
      const allowed = from && roleAreas(me.role).some((a) => from.startsWith(a));
      navigate(allowed ? from : homePath(me.role), { replace: true });
    } catch (err) {
      setError(errorMessage(err));
      captchaRef.current?.reset();
      imgCaptchaRef.current?.reset();
    } finally {
      setBusy(false);
    }
  }

  function onKey(e: KeyboardEvent<HTMLInputElement>) {
    setCapsLock(e.getModifierState?.('CapsLock') ?? false);
  }

  return (
    <main className="grid min-h-screen lg:grid-cols-2">
      {/* Brand panel */}
      <section className="relative hidden overflow-hidden bg-gradient-to-br from-indigo-800 via-indigo-700 to-violet-700 p-12 text-white lg:flex lg:flex-col lg:justify-between">
        <div aria-hidden="true" className="absolute -right-24 -top-24 h-72 w-72 rounded-full bg-white/10" />
        <div aria-hidden="true" className="absolute -bottom-32 -left-16 h-80 w-80 rounded-full bg-white/5" />
        <div className="relative flex items-center gap-3">
          <span className="grid h-10 w-10 place-items-center rounded-lg bg-white/15 text-lg font-bold">SG</span>
          <span className="text-lg font-semibold">Short Answer Grader</span>
        </div>
        <div className="relative max-w-md">
          <h2 className="text-4xl font-bold leading-tight">Grade short answers like a teacher, in seconds.</h2>
          <ul className="mt-8 space-y-5">
            {FEATURES.map((f) => (
              <li key={f.title} className="flex gap-3">
                <span aria-hidden="true" className="mt-1 grid h-6 w-6 shrink-0 place-items-center rounded-full bg-white/20 text-sm">
                  ✓
                </span>
                <div>
                  <p className="font-semibold">{f.title}</p>
                  <p className="text-sm text-indigo-100">{f.text}</p>
                </div>
              </li>
            ))}
          </ul>
        </div>
        <dl className="relative grid grid-cols-3 gap-4 border-t border-white/20 pt-6 text-center">
          <div>
            <dt className="text-xs uppercase tracking-wide text-indigo-200">Agreement (QWK)</dt>
            <dd className="text-2xl font-bold">0.79</dd>
          </div>
          <div>
            <dt className="text-xs uppercase tracking-wide text-indigo-200">Answers evaluated</dt>
            <dd className="text-2xl font-bold">2,264</dd>
          </div>
          <div>
            <dt className="text-xs uppercase tracking-wide text-indigo-200">Cheating caught</dt>
            <dd className="text-2xl font-bold">29/30</dd>
          </div>
        </dl>
      </section>

      {/* Form panel */}
      <section className="flex items-center justify-center bg-slate-50 px-4 py-10">
        <div className="w-full max-w-md">
          <div className="mb-6 flex items-center gap-3 lg:hidden">
            <span className="grid h-10 w-10 place-items-center rounded-lg bg-indigo-700 font-bold text-white">SG</span>
            <span className="text-lg font-semibold text-indigo-900">Short Answer Grader</span>
          </div>
          <div className="rounded-2xl border border-slate-200 bg-white p-8 shadow-lg">
            {ADMIN_CONSOLE && (
              <span className="mb-3 inline-block rounded-full bg-violet-100 px-3 py-1 text-xs font-semibold uppercase tracking-wide text-violet-800">
                Admin console
              </span>
            )}
            <h1 className="text-2xl font-bold tracking-tight">
              {ADMIN_CONSOLE ? 'Administrator login' : 'Welcome back'}
            </h1>
            <p className="mt-1 text-sm text-slate-600">
              {ADMIN_CONSOLE
                ? 'Manage users, monitor grading and check system health.'
                : 'Log in as a teacher, student or administrator.'}
            </p>
            <div className="mt-3">
              <ServerBadge state={server} />
            </div>

            <form onSubmit={onSubmit} className="mt-6 space-y-4">
              {registered && !error && (
                <p role="status" className="rounded-md border border-emerald-300 bg-emerald-50 px-3 py-2 text-sm text-emerald-800">
                  Account created. Log in to continue.
                </p>
              )}
              <ErrorAlert message={error} />
              <div className="space-y-1">
                <label htmlFor="email" className="block text-sm font-medium text-slate-700">
                  Email
                </label>
                <input
                  id="email"
                  type="email"
                  autoComplete="email"
                  required
                  placeholder="you@college.edu"
                  className={inputClass}
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                />
              </div>
              <div className="space-y-1">
                <label htmlFor="password" className="block text-sm font-medium text-slate-700">
                  Password
                </label>
                <div className="relative">
                  <input
                    id="password"
                    type={showPassword ? 'text' : 'password'}
                    autoComplete="current-password"
                    required
                    className={`${inputClass} pr-11`}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    onKeyUp={onKey}
                    onKeyDown={onKey}
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((v) => !v)}
                    className="absolute inset-y-0 right-0 flex items-center px-3 text-slate-500 hover:text-slate-800"
                    aria-label={showPassword ? 'Hide password' : 'Show password'}
                    aria-pressed={showPassword}
                  >
                    <EyeIcon open={showPassword} />
                  </button>
                </div>
                {capsLock && (
                  <p role="status" className="text-xs font-medium text-amber-700">
                    Caps Lock is on
                  </p>
                )}
              </div>
              <div className="flex items-center justify-between text-sm">
                <label className="flex items-center gap-2 text-slate-700">
                  <input
                    type="checkbox"
                    checked={remember}
                    onChange={(e) => setRemember(e.target.checked)}
                    className="h-4 w-4 rounded border-slate-300 text-indigo-700"
                  />
                  Remember my email
                </label>
                <span className="text-xs text-slate-500" title="Ask your administrator to reset your password">
                  Forgot password? Ask your admin.
                </span>
              </div>
              <ImageCaptcha ref={imgCaptchaRef} onChange={setImgCaptcha} />
        <Turnstile ref={captchaRef} onToken={setCaptcha} onError={setError} />
              <button
                type="submit"
                disabled={busy || !checkReady}
                className="flex w-full items-center justify-center gap-2 rounded-lg bg-indigo-700 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-indigo-800 disabled:cursor-not-allowed disabled:bg-indigo-300"
              >
                {busy && (
                  <span aria-hidden="true" className="h-4 w-4 animate-spin rounded-full border-2 border-white/40 border-t-white" />
                )}
                {busy ? 'Logging in…' : 'Log in'}
              </button>
            </form>

            {!ADMIN_CONSOLE && (
            <>
            <div className="mt-6">
              <div className="relative text-center text-xs text-slate-500">
                <span className="relative z-10 bg-white px-2">or try a demo account</span>
                <span aria-hidden="true" className="absolute inset-x-0 top-1/2 border-t border-slate-200" />
              </div>
              <div className="mt-3 grid grid-cols-2 gap-2">
                {DEMO_ACCOUNTS.map((d) => (
                  <button
                    key={d.email}
                    type="button"
                    onClick={() => {
                      setEmail(d.email);
                      setPassword(DEMO_PASSWORD);
                      setError(null);
                    }}
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-medium text-slate-700 transition hover:border-indigo-400 hover:bg-indigo-50"
                  >
                    {d.label}
                  </button>
                ))}
              </div>
            </div>

            <p className="mt-6 text-center text-sm text-slate-600">
              No account?{' '}
              <Link to="/register" className="font-semibold text-indigo-700 hover:underline">
                Create one
              </Link>
            </p>
            </>
            )}
          </div>
          <p className="mt-4 text-center text-xs text-slate-500">
            {ADMIN_CONSOLE
              ? 'Authorised administrators only.'
              : 'Admin accounts are created by an existing administrator.'}
          </p>
        </div>
      </section>
    </main>
  );
}
