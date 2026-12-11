import { forwardRef, useCallback, useEffect, useImperativeHandle, useState } from 'react';
import { api } from '../api/client';
import { inputClass } from './ui';

export interface CaptchaValue {
  /** False when the server has the captcha turned off: nothing to show or send. */
  enabled: boolean;
  id: string;
  answer: string;
}

export interface ImageCaptchaHandle {
  /** Each image works once: load a new one after every attempt. */
  reset(): void;
}

/** The server's own image captcha: shows the image, a refresh button and an input. */
export const ImageCaptcha = forwardRef<ImageCaptchaHandle, { onChange(v: CaptchaValue): void }>(
  function ImageCaptcha({ onChange }, ref) {
    const [enabled, setEnabled] = useState(false);
    const [id, setId] = useState('');
    const [image, setImage] = useState('');
    const [answer, setAnswer] = useState('');
    const [loading, setLoading] = useState(false);

    const load = useCallback(() => {
      setLoading(true);
      setAnswer('');
      api
        .captcha()
        .then((c) => {
          setEnabled(c.enabled);
          setId(c.captcha_id);
          setImage(c.image);
        })
        .catch(() => setEnabled(false)) // server unreachable: login shows its own error
        .finally(() => setLoading(false));
    }, []);

    useEffect(load, [load]);
    useEffect(() => onChange({ enabled, id, answer }), [enabled, id, answer, onChange]);
    useImperativeHandle(ref, () => ({ reset: load }), [load]);

    if (!enabled) return null;
    return (
      <div className="space-y-1">
        <label htmlFor="captcha" className="block text-sm font-medium text-slate-700">
          Security check
        </label>
        <div className="flex items-center gap-2">
          <img
            src={image}
            alt="Security check: type the characters in this image"
            width={150}
            height={52}
            className={`h-[52px] w-[150px] rounded-md border border-slate-300 ${loading ? 'opacity-40' : ''}`}
          />
          <button
            type="button"
            onClick={load}
            disabled={loading}
            aria-label="Show a new image"
            title="New image"
            className="grid h-10 w-10 place-items-center rounded-md border border-slate-300 text-lg text-slate-600 hover:bg-slate-100"
          >
            ↻
          </button>
          <input
            id="captcha"
            required
            autoComplete="off"
            spellCheck={false}
            maxLength={5}
            placeholder="ABCDE"
            className={`${inputClass} font-mono uppercase tracking-widest`}
            value={answer}
            onChange={(e) => setAnswer(e.target.value.toUpperCase())}
          />
        </div>
        <p className="text-xs text-slate-500">Type the 5 characters. Not case sensitive.</p>
      </div>
    );
  },
);
