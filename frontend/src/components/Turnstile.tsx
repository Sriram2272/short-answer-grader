import { forwardRef, useEffect, useImperativeHandle, useRef } from 'react';

/** Cloudflare Turnstile site key. When unset (local dev, tests) the widget is not shown. */
export const TURNSTILE_SITE_KEY: string = import.meta.env.VITE_TURNSTILE_SITE_KEY ?? '';

const SCRIPT_SRC = 'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit';

interface TurnstileApi {
  render(
    el: HTMLElement,
    opts: {
      sitekey: string;
      callback(token: string): void;
      'expired-callback'(): void;
      'error-callback'(): void;
      theme?: 'light' | 'dark' | 'auto';
      size?: 'normal' | 'flexible' | 'compact';
    },
  ): string;
  reset(id: string): void;
  remove(id: string): void;
}

declare global {
  interface Window {
    turnstile?: TurnstileApi;
  }
}

let scriptPromise: Promise<TurnstileApi> | null = null;

function loadScript(): Promise<TurnstileApi> {
  if (window.turnstile) return Promise.resolve(window.turnstile);
  scriptPromise ??= new Promise<TurnstileApi>((resolve, reject) => {
    const s = document.createElement('script');
    s.src = SCRIPT_SRC;
    s.async = true;
    s.defer = true;
    s.onload = () => (window.turnstile ? resolve(window.turnstile) : reject(new Error('Turnstile failed')));
    s.onerror = () => {
      scriptPromise = null;
      reject(new Error('Could not load the security check'));
    };
    document.head.appendChild(s);
  });
  return scriptPromise;
}

export interface TurnstileHandle {
  /** Turnstile tokens are single use: call after every submit. */
  reset(): void;
}

/** The Cloudflare Turnstile "verify you are human" widget. Calls onToken with '' when the token expires. */
export const Turnstile = forwardRef<TurnstileHandle, { onToken(token: string): void; onError?(msg: string): void }>(
  function Turnstile({ onToken, onError }, ref) {
    const el = useRef<HTMLDivElement>(null);
    const widgetId = useRef<string | null>(null);
    const handlers = useRef({ onToken, onError });
    handlers.current = { onToken, onError };

    useImperativeHandle(ref, () => ({
      reset() {
        if (widgetId.current && window.turnstile) window.turnstile.reset(widgetId.current);
        handlers.current.onToken('');
      },
    }));

    useEffect(() => {
      if (!TURNSTILE_SITE_KEY) return;
      let cancelled = false;
      loadScript()
        .then((ts) => {
          if (cancelled || !el.current) return;
          widgetId.current = ts.render(el.current, {
            sitekey: TURNSTILE_SITE_KEY,
            size: 'flexible',
            theme: 'light',
            callback: (t) => handlers.current.onToken(t),
            'expired-callback': () => handlers.current.onToken(''),
            'error-callback': () => {
              handlers.current.onToken('');
              handlers.current.onError?.('The security check failed. Please refresh the page and try again.');
            },
          });
        })
        .catch((e: unknown) => handlers.current.onError?.(e instanceof Error ? e.message : String(e)));
      return () => {
        cancelled = true;
        if (widgetId.current && window.turnstile) window.turnstile.remove(widgetId.current);
        widgetId.current = null;
      };
    }, []);

    if (!TURNSTILE_SITE_KEY) return null;
    return <div ref={el} className="min-h-[65px]" aria-label="Security check" />;
  },
);
