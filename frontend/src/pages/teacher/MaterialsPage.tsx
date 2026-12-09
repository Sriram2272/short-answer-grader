import { useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { api, errorMessage } from '../../api/client';
import { Button, Card, ErrorAlert, Field, PageHeader, Spinner, formatDate, inputClass } from '../../components/ui';
import { useAsync } from '../../lib/useAsync';

export function MaterialsPage() {
  const docs = useAsync(() => api.listMaterials(), []);
  const fileRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onUpload(e: FormEvent) {
    e.preventDefault();
    if (!file) return;
    setBusy(true);
    setError(null);
    try {
      const doc = await api.uploadMaterial(file);
      docs.setData((prev) => [doc, ...(prev ?? [])]);
      setFile(null);
      if (fileRef.current) fileRef.current.value = '';
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function onDelete(id: number, filename: string) {
    if (!window.confirm(`Delete "${filename}"?`)) return;
    setError(null);
    try {
      await api.deleteMaterial(id);
      docs.setData((prev) => prev?.filter((d) => d.id !== id));
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  return (
    <>
      <PageHeader title="Course material" />
      <div className="space-y-5">
        <Card>
          <form onSubmit={onUpload} className="flex flex-col gap-3 sm:flex-row sm:items-end">
            <div className="flex-1">
              <Field
                label="Upload notes"
                htmlFor="material-file"
                hint="Plain text, Markdown or PDF. Used to draft model answers and, optionally, when grading."
              >
                <input
                  id="material-file"
                  ref={fileRef}
                  type="file"
                  accept=".txt,.md,.pdf,text/plain,text/markdown,application/pdf"
                  className={`${inputClass} file:mr-3 file:rounded file:border-0 file:bg-slate-100 file:px-2 file:py-1`}
                  onChange={(e) => setFile(e.target.files?.[0] ?? null)}
                />
              </Field>
            </div>
            <Button type="submit" disabled={!file || busy}>
              {busy ? 'Uploading…' : 'Upload'}
            </Button>
          </form>
        </Card>
        <ErrorAlert message={error ?? docs.error} />
        {docs.loading && <Spinner label="Loading material" />}
        {docs.data && (
          <Card>
            {docs.data.length === 0 ? (
              <p className="text-sm text-slate-700">No material uploaded yet.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[32rem] text-left text-sm">
                  <thead className="border-b border-slate-200 text-xs uppercase text-slate-600">
                    <tr>
                      <th scope="col" className="py-2 pr-3">File</th>
                      <th scope="col" className="py-2 pr-3 text-right">Chunks</th>
                      <th scope="col" className="py-2 pr-3">Embedder</th>
                      <th scope="col" className="py-2 pr-3">Uploaded</th>
                      <th scope="col" className="py-2"><span className="sr-only">Actions</span></th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {docs.data.map((d) => (
                      <tr key={d.id}>
                        <td className="py-2 pr-3 font-medium">{d.filename}</td>
                        <td className="py-2 pr-3 text-right tabular-nums">{d.n_chunks}</td>
                        <td className="py-2 pr-3 text-slate-700">{d.embedder}</td>
                        <td className="py-2 pr-3 text-slate-700">{formatDate(d.created_at)}</td>
                        <td className="py-2 text-right">
                          <Button variant="ghost" onClick={() => void onDelete(d.id, d.filename)} aria-label={`Delete ${d.filename}`}>
                            Delete
                          </Button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        )}
      </div>
    </>
  );
}
