import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError, api, errorMessage, onUnauthorized, tokenStore } from './client';

function jsonResponse(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

describe('api client', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    onUnauthorized(null);
  });

  it('attaches the bearer token', async () => {
    tokenStore.set('abc123', 3600);
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse(200, { id: 1, email: 'a@b.c', full_name: '', role: 'teacher', is_active: true, created_at: '' }),
    );
    vi.stubGlobal('fetch', fetchMock);

    const me = await api.me();

    expect(me.role).toBe('teacher');
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toMatch(/\/api\/v1\/auth\/me$/);
    expect((init.headers as Record<string, string>).Authorization).toBe('Bearer abc123');
  });

  it('logs in with a form-encoded body and no token', async () => {
    tokenStore.set('stale', 3600);
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(200, { access_token: 't', expires_in: 60 }));
    vi.stubGlobal('fetch', fetchMock);

    await api.login('me@uni.edu', 'secret123');

    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    const headers = init.headers as Record<string, string>;
    expect(headers['Content-Type']).toBe('application/x-www-form-urlencoded');
    expect(headers.Authorization).toBeUndefined();
    expect(String(init.body)).toBe('username=me%40uni.edu&password=secret123');
  });

  it('parses the error envelope, including 422 validation details', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        jsonResponse(422, {
          error: {
            code: 'validation_failed',
            message: 'request validation failed',
            details: { errors: [{ loc: ['body', 'max_marks'], msg: 'must be > 0', type: 'x' }] },
            request_id: 'req-1',
          },
        }),
      ),
    );

    const err = await api.createQuestion({ title: 't', prompt: 'p', reference_answer: 'r' }).catch((e: unknown) => e);

    expect(err).toBeInstanceOf(ApiError);
    const apiErr = err as ApiError;
    expect(apiErr.status).toBe(422);
    expect(apiErr.code).toBe('validation_failed');
    expect(apiErr.requestId).toBe('req-1');
    expect(errorMessage(apiErr)).toBe('request validation failed: max_marks: must be > 0');
  });

  it('clears the token and notifies on 401', async () => {
    tokenStore.set('expired', 3600);
    const handler = vi.fn();
    onUnauthorized(handler);
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(jsonResponse(401, { error: { code: 'unauthorized', message: 'invalid token' } })),
    );

    await expect(api.listQuestions()).rejects.toThrow('invalid token');
    expect(handler).toHaveBeenCalledOnce();
    expect(tokenStore.get()).toBeNull();
  });

  it('drops expired tokens', () => {
    tokenStore.set('old', -1);
    expect(tokenStore.get()).toBeNull();
  });
});
