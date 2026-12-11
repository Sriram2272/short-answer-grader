import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { AuthProvider } from '../auth/AuthContext';
import { LoginPage } from './LoginPage';

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });
}

function renderPage() {
  return render(
    <MemoryRouter>
      <AuthProvider>
        <LoginPage />
      </AuthProvider>
    </MemoryRouter>,
  );
}

describe('LoginPage', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('shows the server as online once /health answers', async () => {
    vi.stubGlobal('fetch', vi.fn(() => Promise.resolve(json({ status: 'ok' }))));
    renderPage();
    expect(await screen.findByText('Server online')).toBeInTheDocument();
  });

  it('fills a demo account and toggles password visibility', async () => {
    vi.stubGlobal('fetch', vi.fn(() => Promise.resolve(json({ status: 'ok' }))));
    renderPage();
    await userEvent.click(screen.getByRole('button', { name: 'Teacher demo' }));
    expect(screen.getByLabelText('Email')).toHaveValue('demo.teacher@example.edu');
    const pw = screen.getByLabelText('Password');
    expect(pw).toHaveAttribute('type', 'password');
    await userEvent.click(screen.getByRole('button', { name: 'Show password' }));
    expect(pw).toHaveAttribute('type', 'text');
  });

  it('shows the API error on a failed login', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn((url: string) =>
        Promise.resolve(
          url.endsWith('/health')
            ? json({ status: 'ok' })
            : json({ error: { code: 'authentication_failed', message: 'incorrect email or password' } }, 401),
        ),
      ),
    );
    renderPage();
    await userEvent.type(screen.getByLabelText('Email'), 'x@example.com');
    await userEvent.type(screen.getByLabelText('Password'), 'wrongpass');
    await userEvent.click(screen.getByRole('button', { name: 'Log in' }));
    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('incorrect email or password'));
  });
});
