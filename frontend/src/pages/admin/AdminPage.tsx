import { useEffect, useMemo, useState } from 'react';
import type { FormEvent, ReactNode } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api, errorMessage } from '../../api/client';
import type { AdminStatsOut, HealthOut, Role, UserOut } from '../../api/types';
import { useAuth } from '../../auth/AuthContext';
import { Button, Card, ErrorAlert, Notice, Spinner, inputClass } from '../../components/ui';
import { useAsync } from '../../lib/useAsync';

const ROLES: Role[] = ['admin', 'teacher', 'student'];
const ROLE_BADGE: Record<Role, string> = {
  admin: 'bg-violet-100 text-violet-800',
  teacher: 'bg-indigo-100 text-indigo-800',
  student: 'bg-emerald-100 text-emerald-800',
};
const TABS = [
  { id: 'overview', label: 'Overview' },
  { id: 'users', label: 'Users' },
  { id: 'system', label: 'System' },
] as const;
type Tab = (typeof TABS)[number]['id'];

function timeAgo(iso: string | null | undefined): string {
  if (!iso) return 'Never';
  const s = Math.round((Date.now() - new Date(iso).getTime()) / 1000);
  if (s < 60) return 'just now';
  const m = Math.round(s / 60);
  if (m < 60) return `${m} min ago`;
  const h = Math.round(m / 60);
  if (h < 24) return `${h} h ago`;
  const d = Math.round(h / 24);
  return d < 30 ? `${d} d ago` : new Date(iso).toLocaleDateString();
}

function initials(u: UserOut): string {
  const src = u.full_name.trim() || u.email;
  const parts = src.split(/[\s.@_-]+/).filter(Boolean);
  return ((parts[0]?.[0] ?? '') + (parts[1]?.[0] ?? '')).toUpperCase() || '?';
}

// ------------------------------------------------------------------ small pieces

function StatCard({
  label,
  value,
  hint,
  accent = 'text-slate-900',
}: {
  label: string;
  value: ReactNode;
  hint?: ReactNode;
  accent?: string;
}) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <p className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</p>
      <p className={`mt-1 text-3xl font-bold tabular-nums ${accent}`}>{value}</p>
      {hint && <p className="mt-1 text-xs text-slate-600">{hint}</p>}
    </div>
  );
}

function Modal({
  title,
  onClose,
  children,
}: {
  title: string;
  onClose(): void;
  children: ReactNode;
}) {
  useEffect(() => {
    const onKey = (e: globalThis.KeyboardEvent) => e.key === 'Escape' && onClose();
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4" onClick={onClose}>
      <div
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className="w-full max-w-md rounded-2xl bg-white p-6 shadow-xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="mb-4 flex items-start justify-between">
          <h2 className="text-lg font-semibold">{title}</h2>
          <button type="button" onClick={onClose} aria-label="Close" className="text-slate-400 hover:text-slate-700">
            ✕
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}

function RoleBreakdown({ byRole, total }: { byRole: Record<Role, number>; total: number }) {
  const color: Record<Role, string> = { admin: 'bg-violet-500', teacher: 'bg-indigo-500', student: 'bg-emerald-500' };
  return (
    <div>
      <div className="flex h-3 w-full overflow-hidden rounded-full bg-slate-100">
        {ROLES.map((r) =>
          byRole[r] ? (
            <div key={r} className={color[r]} style={{ width: `${(byRole[r] / Math.max(total, 1)) * 100}%` }} />
          ) : null,
        )}
      </div>
      <ul className="mt-3 space-y-1 text-sm">
        {ROLES.map((r) => (
          <li key={r} className="flex items-center justify-between">
            <span className="flex items-center gap-2 capitalize">
              <span aria-hidden="true" className={`h-2.5 w-2.5 rounded-full ${color[r]}`} />
              {r}s
            </span>
            <span className="tabular-nums font-medium">{byRole[r] ?? 0}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

// ------------------------------------------------------------------ overview tab

function Overview({ stats }: { stats: AdminStatsOut }) {
  const trend = stats.submissions_per_day.map((d) => ({
    day: new Date(`${d.date}T00:00:00`).toLocaleDateString(undefined, { day: 'numeric', month: 'short' }),
    count: d.count,
  }));
  const last14 = stats.submissions_per_day.reduce((a, d) => a + d.count, 0);
  const reviewRate = stats.submissions ? stats.needs_review / stats.submissions : 0;
  const jobs = stats.batch_jobs;

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatCard label="Users" value={stats.users_total} hint={`${stats.users_active} active`} />
        <StatCard label="Questions" value={stats.questions} hint={`${stats.documents} course documents`} />
        <StatCard label="Submissions" value={stats.submissions} hint={`${last14} in the last 14 days`} />
        <StatCard
          label="Mean score"
          value={stats.mean_score == null ? '–' : `${Math.round(stats.mean_score * 100)}%`}
          hint="of max marks, all answers"
        />
        <StatCard
          label="Awaiting review"
          value={stats.needs_review}
          accent={stats.needs_review ? 'text-amber-600' : 'text-slate-900'}
          hint={`${Math.round(reviewRate * 100)}% of submissions`}
        />
        <StatCard label="Teacher overrides" value={stats.overridden} hint="grades changed by a teacher" />
        <StatCard
          label="Cheating attempts"
          value={stats.injection_flagged}
          accent={stats.injection_flagged ? 'text-red-600' : 'text-slate-900'}
          hint="prompt-injection flagged"
        />
        <StatCard
          label="Batch jobs"
          value={Object.values(jobs).reduce((a, b) => a + (b ?? 0), 0)}
          hint={`${jobs.succeeded ?? 0} done · ${(jobs.running ?? 0) + (jobs.queued ?? 0)} running · ${jobs.failed ?? 0} failed`}
        />
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <h2 className="mb-3 font-semibold">Submissions, last 14 days</h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={trend} margin={{ top: 5, right: 10, left: -20, bottom: 0 }}>
                <defs>
                  <linearGradient id="subFill" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#4f46e5" stopOpacity={0.35} />
                    <stop offset="100%" stopColor="#4f46e5" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid stroke="#e2e8f0" vertical={false} />
                <XAxis dataKey="day" tick={{ fontSize: 11, fill: '#475569' }} interval={1} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#475569' }} />
                <Tooltip />
                <Area type="monotone" dataKey="count" name="Submissions" stroke="#4f46e5" strokeWidth={2} fill="url(#subFill)" />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </Card>
        <Card>
          <h2 className="mb-3 font-semibold">Users by role</h2>
          <RoleBreakdown byRole={stats.users_by_role} total={stats.users_total} />
        </Card>
      </div>

      <Card>
        <h2 className="mb-3 font-semibold">Recent activity</h2>
        {stats.recent_activity.length === 0 ? (
          <p className="text-sm text-slate-600">Nothing yet.</p>
        ) : (
          <ol className="divide-y divide-slate-100">
            {stats.recent_activity.map((a, i) => (
              <li key={i} className="flex items-center gap-3 py-2.5 text-sm">
                <span
                  aria-hidden="true"
                  className={`grid h-8 w-8 shrink-0 place-items-center rounded-full text-xs font-semibold ${
                    a.kind === 'user' ? 'bg-emerald-100 text-emerald-700' : 'bg-indigo-100 text-indigo-700'
                  }`}
                >
                  {a.kind === 'user' ? '+U' : 'A'}
                </span>
                <span className="flex-1">{a.text}</span>
                {a.needs_review && (
                  <span className="rounded-full bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-800">
                    needs review
                  </span>
                )}
                <time dateTime={a.at} className="shrink-0 text-xs text-slate-500" title={new Date(a.at).toLocaleString()}>
                  {timeAgo(a.at)}
                </time>
              </li>
            ))}
          </ol>
        )}
      </Card>
    </div>
  );
}

// ------------------------------------------------------------------ users tab

function CreateUserModal({ onClose, onCreated }: { onClose(): void; onCreated(u: UserOut): void }) {
  const [form, setForm] = useState({ email: '', full_name: '', password: '', role: 'teacher' as Role });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      onCreated(await api.adminCreateUser(form));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal title="Add a user" onClose={onClose}>
      <form onSubmit={submit} className="space-y-3">
        <ErrorAlert message={error} />
        <label className="block text-sm font-medium text-slate-700">
          Full name
          <input className={`${inputClass} mt-1`} value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} />
        </label>
        <label className="block text-sm font-medium text-slate-700">
          Email
          <input type="email" required className={`${inputClass} mt-1`} value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
        </label>
        <label className="block text-sm font-medium text-slate-700">
          Temporary password
          <input type="text" required minLength={8} maxLength={72} className={`${inputClass} mt-1`} value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
        </label>
        <fieldset>
          <legend className="text-sm font-medium text-slate-700">Role</legend>
          <div className="mt-1 grid grid-cols-3 gap-2">
            {ROLES.map((r) => (
              <label
                key={r}
                className={`cursor-pointer rounded-lg border px-3 py-2 text-center text-sm capitalize ${
                  form.role === r ? 'border-indigo-600 bg-indigo-50 font-semibold text-indigo-800' : 'border-slate-300'
                }`}
              >
                <input type="radio" name="role" value={r} className="sr-only" checked={form.role === r} onChange={() => setForm({ ...form, role: r })} />
                {r}
              </label>
            ))}
          </div>
        </fieldset>
        <div className="flex justify-end gap-2 pt-2">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" disabled={busy}>
            {busy ? 'Creating…' : 'Create user'}
          </Button>
        </div>
      </form>
    </Modal>
  );
}

function ResetPasswordModal({ user, onClose, onDone }: { user: UserOut; onClose(): void; onDone(msg: string): void }) {
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  function generate() {
    const chars = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789';
    const bytes = crypto.getRandomValues(new Uint32Array(12));
    setPassword(Array.from(bytes, (b) => chars[b % chars.length]).join(''));
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.adminResetPassword(user.id, password);
      onDone(`Password for ${user.email} changed. Share it with them securely.`);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal title={`Reset password: ${user.email}`} onClose={onClose}>
      <form onSubmit={submit} className="space-y-3">
        <ErrorAlert message={error} />
        <label className="block text-sm font-medium text-slate-700">
          New password
          <div className="mt-1 flex gap-2">
            <input type="text" required minLength={8} maxLength={72} className={inputClass} value={password} onChange={(e) => setPassword(e.target.value)} />
            <Button variant="secondary" onClick={generate}>
              Generate
            </Button>
          </div>
        </label>
        <div className="flex justify-end gap-2 pt-2">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" disabled={busy}>
            {busy ? 'Saving…' : 'Set password'}
          </Button>
        </div>
      </form>
    </Modal>
  );
}

function DeleteUserModal({ user, onClose, onDeleted }: { user: UserOut; onClose(): void; onDeleted(): void }) {
  const [confirm, setConfirm] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function remove() {
    setBusy(true);
    setError(null);
    try {
      await api.adminDeleteUser(user.id);
      onDeleted();
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
    }
  }

  return (
    <Modal title="Delete user" onClose={onClose}>
      <div className="space-y-3 text-sm">
        <ErrorAlert message={error} />
        <p>
          This permanently deletes <strong>{user.email}</strong>
          {user.role === 'teacher' || user.role === 'admin'
            ? ', together with every question they created and all answers to those questions.'
            : '. Their past answers stay, without their name.'}
        </p>
        <p className="text-slate-600">Prefer deactivating if you might need the account again.</p>
        <label className="block font-medium text-slate-700">
          Type the email to confirm
          <input className={`${inputClass} mt-1`} value={confirm} onChange={(e) => setConfirm(e.target.value)} />
        </label>
        <div className="flex justify-end gap-2 pt-2">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="danger" disabled={busy || confirm.trim().toLowerCase() !== user.email} onClick={remove}>
            {busy ? 'Deleting…' : 'Delete permanently'}
          </Button>
        </div>
      </div>
    </Modal>
  );
}

function exportCsv(users: UserOut[]) {
  const esc = (v: string) => `"${v.replace(/"/g, '""')}"`;
  const rows = [
    ['id', 'email', 'full_name', 'role', 'active', 'created_at', 'last_login_at'],
    ...users.map((u) => [String(u.id), u.email, u.full_name, u.role, String(u.is_active), u.created_at, u.last_login_at ?? '']),
  ];
  const blob = new Blob([rows.map((r) => r.map(esc).join(',')).join('\n')], { type: 'text/csv' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `users-${new Date().toISOString().slice(0, 10)}.csv`;
  a.click();
  URL.revokeObjectURL(url);
}

type Dialog = { kind: 'create' } | { kind: 'password'; user: UserOut } | { kind: 'delete'; user: UserOut } | null;

function Users({ onChanged }: { onChanged(): void }) {
  const { user: me } = useAuth();
  const [search, setSearch] = useState('');
  const [q, setQ] = useState('');
  const [role, setRole] = useState<Role | ''>('');
  const [status, setStatus] = useState<'all' | 'active' | 'inactive'>('all');
  const [dialog, setDialog] = useState<Dialog>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [rowError, setRowError] = useState<string | null>(null);

  useEffect(() => {
    const t = setTimeout(() => setQ(search.trim()), 300);
    return () => clearTimeout(t);
  }, [search]);

  const users = useAsync(() => api.adminListUsers({ q: q || undefined, role: role || undefined }), [q, role]);
  const shown = useMemo(
    () =>
      (users.data ?? []).filter((u) => (status === 'all' ? true : status === 'active' ? u.is_active : !u.is_active)),
    [users.data, status],
  );

  async function update(u: UserOut, body: Parameters<typeof api.adminUpdateUser>[1], msg: string) {
    setRowError(null);
    try {
      const updated = await api.adminUpdateUser(u.id, body);
      users.setData((prev) => prev?.map((x) => (x.id === u.id ? updated : x)));
      setNotice(msg);
      onChanged();
    } catch (err) {
      setRowError(errorMessage(err));
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end gap-3">
        <label className="min-w-[14rem] flex-1 text-xs font-medium text-slate-700">
          Search
          <input
            type="search"
            placeholder="Name or email"
            className={`${inputClass} mt-1`}
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </label>
        <label className="text-xs font-medium text-slate-700">
          Role
          <select className={`${inputClass} mt-1`} value={role} onChange={(e) => setRole(e.target.value as Role | '')}>
            <option value="">All roles</option>
            {ROLES.map((r) => (
              <option key={r} value={r}>
                {r}
              </option>
            ))}
          </select>
        </label>
        <label className="text-xs font-medium text-slate-700">
          Status
          <select className={`${inputClass} mt-1`} value={status} onChange={(e) => setStatus(e.target.value as typeof status)}>
            <option value="all">All</option>
            <option value="active">Active</option>
            <option value="inactive">Deactivated</option>
          </select>
        </label>
        <Button variant="secondary" onClick={() => exportCsv(shown)} disabled={!shown.length}>
          Export CSV
        </Button>
        <Button onClick={() => setDialog({ kind: 'create' })}>+ Add user</Button>
      </div>

      {notice && <Notice>{notice}</Notice>}
      <ErrorAlert message={rowError ?? users.error} />

      <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
        <table className="min-w-full text-sm">
          <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500">
            <tr>
              <th className="px-4 py-3 font-medium">User</th>
              <th className="px-4 py-3 font-medium">Role</th>
              <th className="px-4 py-3 font-medium">Status</th>
              <th className="px-4 py-3 font-medium">Joined</th>
              <th className="px-4 py-3 font-medium">Last login</th>
              <th className="px-4 py-3 text-right font-medium">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {users.loading && !users.data ? (
              <tr>
                <td colSpan={6} className="px-4">
                  <Spinner label="Loading users" />
                </td>
              </tr>
            ) : shown.length === 0 ? (
              <tr>
                <td colSpan={6} className="px-4 py-8 text-center text-slate-500">
                  No users match.
                </td>
              </tr>
            ) : (
              shown.map((u) => {
                const self = u.id === me?.id;
                return (
                  <tr key={u.id} className={u.is_active ? '' : 'bg-slate-50 text-slate-500'}>
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-3">
                        <span aria-hidden="true" className={`grid h-9 w-9 shrink-0 place-items-center rounded-full text-xs font-bold ${ROLE_BADGE[u.role]}`}>
                          {initials(u)}
                        </span>
                        <div>
                          <p className="font-medium text-slate-900">
                            {u.full_name || '—'} {self && <span className="text-xs font-normal text-slate-500">(you)</span>}
                          </p>
                          <p className="text-xs text-slate-500">{u.email}</p>
                        </div>
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <select
                        aria-label={`Role of ${u.email}`}
                        className={`rounded-full border-0 px-2.5 py-1 text-xs font-semibold capitalize ${ROLE_BADGE[u.role]}`}
                        value={u.role}
                        disabled={self}
                        onChange={(e) =>
                          void update(u, { role: e.target.value as Role }, `${u.email} is now ${e.target.value}.`)
                        }
                      >
                        {ROLES.map((r) => (
                          <option key={r} value={r}>
                            {r}
                          </option>
                        ))}
                      </select>
                    </td>
                    <td className="px-4 py-3">
                      <button
                        type="button"
                        role="switch"
                        aria-checked={u.is_active}
                        aria-label={`${u.is_active ? 'Deactivate' : 'Activate'} ${u.email}`}
                        disabled={self}
                        onClick={() =>
                          void update(u, { is_active: !u.is_active }, `${u.email} ${u.is_active ? 'deactivated' : 'activated'}.`)
                        }
                        className="flex items-center gap-2 disabled:cursor-not-allowed disabled:opacity-60"
                      >
                        <span className={`relative h-5 w-9 rounded-full transition ${u.is_active ? 'bg-emerald-500' : 'bg-slate-300'}`}>
                          <span className={`absolute top-0.5 h-4 w-4 rounded-full bg-white shadow transition-all ${u.is_active ? 'left-[1.125rem]' : 'left-0.5'}`} />
                        </span>
                        <span className="text-xs">{u.is_active ? 'Active' : 'Deactivated'}</span>
                      </button>
                    </td>
                    <td className="px-4 py-3 text-xs" title={new Date(u.created_at).toLocaleString()}>
                      {new Date(u.created_at).toLocaleDateString()}
                    </td>
                    <td className="px-4 py-3 text-xs">{timeAgo(u.last_login_at)}</td>
                    <td className="px-4 py-3">
                      <div className="flex justify-end gap-1">
                        <Button variant="ghost" onClick={() => setDialog({ kind: 'password', user: u })}>
                          Reset password
                        </Button>
                        <Button
                          variant="ghost"
                          className="!text-red-700 hover:!bg-red-50"
                          disabled={self}
                          onClick={() => setDialog({ kind: 'delete', user: u })}
                        >
                          Delete
                        </Button>
                      </div>
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>
      <p className="text-xs text-slate-500">
        Showing {shown.length} user{shown.length === 1 ? '' : 's'}. You cannot change your own role, status or delete yourself.
      </p>

      {dialog?.kind === 'create' && (
        <CreateUserModal
          onClose={() => setDialog(null)}
          onCreated={(u) => {
            setDialog(null);
            setNotice(`Created ${u.email} as ${u.role}.`);
            users.reload();
            onChanged();
          }}
        />
      )}
      {dialog?.kind === 'password' && (
        <ResetPasswordModal
          user={dialog.user}
          onClose={() => setDialog(null)}
          onDone={(msg) => {
            setDialog(null);
            setNotice(msg);
          }}
        />
      )}
      {dialog?.kind === 'delete' && (
        <DeleteUserModal
          user={dialog.user}
          onClose={() => setDialog(null)}
          onDeleted={() => {
            setNotice(`Deleted ${dialog.user.email}.`);
            setDialog(null);
            users.reload();
            onChanged();
          }}
        />
      )}
    </div>
  );
}

// ------------------------------------------------------------------ system tab

function SystemTab() {
  const health = useAsync<HealthOut>(() => api.health(), []);
  if (health.loading) return <Spinner label="Checking system health" />;
  if (health.error || !health.data) return <ErrorAlert message={health.error ?? 'No data'} />;
  const h = health.data;
  const rows: [string, ReactNode, boolean | null][] = [
    ['Overall status', h.status === 'ok' ? 'Healthy' : 'Degraded', h.status === 'ok'],
    ['Database', h.database ? 'Connected' : 'Unreachable', h.database],
    ['Cache', h.cache, !h.cache.endsWith('down')],
    ['Embedding model', h.embedder, null],
    ['Classical model (v1 GBM)', h.classical_model ? 'Loaded' : 'Not loaded', h.classical_model],
    ['Score fusion', h.fusion === 'learned' ? 'Learned weights' : 'Fixed weights', null],
    ['LLM judge', h.llm_provider === 'none' ? 'Off (no API key configured)' : h.llm_provider, null],
    ['API version', h.version, null],
  ];
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <Card>
        <div className="mb-3 flex items-center justify-between">
          <h2 className="font-semibold">Grading engine health</h2>
          <Button variant="secondary" onClick={health.reload}>
            Refresh
          </Button>
        </div>
        <dl className="divide-y divide-slate-100 text-sm">
          {rows.map(([k, v, ok]) => (
            <div key={k} className="flex items-center justify-between py-2.5">
              <dt className="text-slate-600">{k}</dt>
              <dd className="flex items-center gap-2 font-medium">
                {ok !== null && <span aria-hidden="true" className={`h-2 w-2 rounded-full ${ok ? 'bg-emerald-500' : 'bg-red-500'}`} />}
                {v}
              </dd>
            </div>
          ))}
        </dl>
      </Card>
      <Card>
        <h2 className="mb-3 font-semibold">Resources</h2>
        <ul className="space-y-2 text-sm">
          <li>
            <a className="font-medium text-indigo-700 hover:underline" href={`${import.meta.env.VITE_API_URL || 'http://localhost:8000'}/docs`} target="_blank" rel="noreferrer">
              Interactive API documentation (Swagger) ↗
            </a>
          </li>
          <li>
            <a className="font-medium text-indigo-700 hover:underline" href="https://github.com/Sriram2272/short-answer-grader" target="_blank" rel="noreferrer">
              Source code and evaluation report ↗
            </a>
          </li>
        </ul>
        <h3 className="mb-2 mt-5 text-sm font-semibold">How a grade is made</h3>
        <ol className="list-decimal space-y-1 pl-5 text-sm text-slate-700">
          <li>Injection guard screens the answer.</li>
          <li>Classical, semantic, rubric and LLM signals score it.</li>
          <li>Learned fusion combines them into one mark.</li>
          <li>Low confidence or disagreement sends it to review.</li>
        </ol>
      </Card>
    </div>
  );
}

// ------------------------------------------------------------------ page

export function AdminPage() {
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const tab: Tab = (TABS.find((t) => t.id === params.get('tab'))?.id ?? 'overview') as Tab;
  const stats = useAsync(() => api.adminStats(), []);

  const hour = new Date().getHours();
  const greeting = hour < 12 ? 'Good morning' : hour < 17 ? 'Good afternoon' : 'Good evening';

  return (
    <>
      <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-sm text-slate-600">
            {greeting}, {user?.full_name || user?.email}
          </p>
          <h1 className="text-2xl font-bold tracking-tight">Admin dashboard</h1>
        </div>
        <Button variant="secondary" onClick={stats.reload} disabled={stats.loading}>
          {stats.loading ? 'Refreshing…' : 'Refresh'}
        </Button>
      </div>

      <div role="tablist" aria-label="Admin sections" className="mb-6 flex gap-1 border-b border-slate-200">
        {TABS.map((t) => (
          <button
            key={t.id}
            role="tab"
            type="button"
            aria-selected={tab === t.id}
            onClick={() => setParams(t.id === 'overview' ? {} : { tab: t.id })}
            className={`-mb-px border-b-2 px-4 py-2 text-sm font-medium ${
              tab === t.id ? 'border-indigo-700 text-indigo-800' : 'border-transparent text-slate-600 hover:text-slate-900'
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      <div role="tabpanel">
        {tab === 'overview' &&
          (stats.error ? (
            <ErrorAlert message={stats.error} />
          ) : !stats.data ? (
            <Spinner label="Loading dashboard" />
          ) : (
            <Overview stats={stats.data} />
          ))}
        {tab === 'users' && <Users onChanged={stats.reload} />}
        {tab === 'system' && <SystemTab />}
      </div>
    </>
  );
}
