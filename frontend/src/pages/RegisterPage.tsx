import { useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { Link, Navigate, useNavigate } from 'react-router-dom';
import { errorMessage } from '../api/client';
import { homePath, useAuth } from '../auth/AuthContext';
import { Button, ErrorAlert, Field, inputClass } from '../components/ui';
import { TURNSTILE_SITE_KEY, Turnstile } from '../components/Turnstile';
import type { TurnstileHandle } from '../components/Turnstile';
import { ImageCaptcha } from '../components/ImageCaptcha';
import type { CaptchaValue, ImageCaptchaHandle } from '../components/ImageCaptcha';
import { AuthShell } from './AuthShell';

export function RegisterPage() {
  const { user, register } = useAuth();
  const navigate = useNavigate();
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [role, setRole] = useState<'teacher' | 'student'>('student');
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
      const me = await register({ email, password, full_name: fullName.trim(), role }, check);
      if (me) navigate(homePath(me.role), { replace: true });
      else navigate('/login', { replace: true, state: { registeredEmail: email.trim() } });
    } catch (err) {
      setError(errorMessage(err));
      captchaRef.current?.reset();
      imgCaptchaRef.current?.reset();
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell title="Create an account">
      <form onSubmit={onSubmit} className="space-y-4">
        <ErrorAlert message={error} />
        <Field label="Full name" htmlFor="full_name">
          <input
            id="full_name"
            autoComplete="name"
            maxLength={200}
            className={inputClass}
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
          />
        </Field>
        <Field label="Email" htmlFor="email">
          <input
            id="email"
            type="email"
            autoComplete="email"
            required
            className={inputClass}
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
        </Field>
        <Field label="Password" htmlFor="password" hint="8 to 72 characters.">
          <input
            id="password"
            type="password"
            autoComplete="new-password"
            required
            minLength={8}
            maxLength={72}
            className={inputClass}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </Field>
        <fieldset>
          <legend className="mb-1 text-sm font-medium text-slate-700">I am a</legend>
          <div className="flex gap-4">
            {(['student', 'teacher'] as const).map((r) => (
              <label key={r} className="flex items-center gap-2 text-sm capitalize">
                <input
                  type="radio"
                  name="role"
                  value={r}
                  checked={role === r}
                  onChange={() => setRole(r)}
                />
                {r}
              </label>
            ))}
          </div>
        </fieldset>
        <ImageCaptcha ref={imgCaptchaRef} onChange={setImgCaptcha} />
        <Turnstile ref={captchaRef} onToken={setCaptcha} onError={setError} />
        <Button type="submit" className="w-full" disabled={busy || !checkReady}>
          {busy ? 'Creating account…' : 'Register'}
        </Button>
      </form>
      <p className="mt-4 text-center text-sm text-slate-600">
        Already registered?{' '}
        <Link to="/login" className="font-medium text-indigo-700 underline">
          Log in
        </Link>
      </p>
    </AuthShell>
  );
}
