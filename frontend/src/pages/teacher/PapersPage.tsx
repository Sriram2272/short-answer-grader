import { useState } from 'react';
import type { FormEvent } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api, errorMessage } from '../../api/client';
import { SubjectBadge, SubjectSelect, SubjectTabs } from '../../components/SubjectSelect';
import { Button, Card, ErrorAlert, Field, Notice, PageHeader, Spinner, formatScore, inputClass } from '../../components/ui';
import { useAsync } from '../../lib/useAsync';

const SAMPLE = `Title: Data Structures Mid Term
Subject: CSE205 - Data Structures
Instructions: Answer all questions.

Q1. What is a stack? [4 marks]
Answer: A stack is a last in first out structure. Elements are pushed and popped at the top.
Points:
- A stack is last in first out (2)
- Push and pop happen at the top (2)

Q2. What is a queue? [4 marks]
Answer: A queue is first in first out. Elements join at the rear and leave from the front.

Q3. What is binary search? [2 marks]
Answer: Binary search repeatedly halves a sorted array until the target is found.
`;

function downloadSample() {
  const url = URL.createObjectURL(new Blob([SAMPLE], { type: 'text/plain' }));
  const a = document.createElement('a');
  a.href = url;
  a.download = 'sample_question_paper.txt';
  a.click();
  URL.revokeObjectURL(url);
}

function AddSubject({ onAdded }: { onAdded(): void }) {
  const [code, setCode] = useState('');
  const [name, setName] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setDone(null);
    try {
      const s = await api.createSubject(code.trim(), name.trim());
      setDone(`Added ${s.code} · ${s.name}`);
      setCode('');
      setName('');
      onAdded();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  return (
    <Card>
      <h2 className="mb-3 font-semibold">Add a subject</h2>
      <form onSubmit={submit} className="space-y-3">
        <ErrorAlert message={error} />
        {done && <Notice>{done}</Notice>}
        <Field label="Subject code" htmlFor="subject-code">
          <input id="subject-code" required maxLength={30} placeholder="CSB306" className={inputClass} value={code} onChange={(e) => setCode(e.target.value)} />
        </Field>
        <Field label="Subject name" htmlFor="subject-name">
          <input id="subject-name" required maxLength={200} placeholder="Natural Language Processing" className={inputClass} value={name} onChange={(e) => setName(e.target.value)} />
        </Field>
        <Button type="submit" variant="secondary">
          Add subject
        </Button>
      </form>
    </Card>
  );
}

export function PapersPage() {
  const navigate = useNavigate();
  const papers = useAsync(() => api.listPapers(), []);
  const [filter, setFilter] = useState<number | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [subjectId, setSubjectId] = useState('');
  const [title, setTitle] = useState('');
  const [reloadKey, setReloadKey] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const shown = papers.data?.filter((p) => filter === null || p.subject?.id === filter);

  async function upload(e: FormEvent) {
    e.preventDefault();
    if (!file) return;
    setBusy(true);
    setError(null);
    try {
      const paper = await api.uploadPaper(file, subjectId ? Number(subjectId) : undefined, title.trim() || undefined);
      navigate(`/teacher/papers/${paper.id}`);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader title="Question papers" />
      <div className="mb-6 grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <h2 className="mb-1 font-semibold">Upload a question paper</h2>
          <p className="mb-3 text-sm text-slate-600">
            Word, PDF or text file. Start each question with Q1., Q2. …, give the marks like [5 marks] and add a line
            starting “Answer:” with the model answer.{' '}
            <button type="button" onClick={downloadSample} className="font-medium text-indigo-700 underline">
              Download a sample paper
            </button>
          </p>
          <form onSubmit={upload} className="space-y-3">
            <ErrorAlert message={error} />
            <Field label="Question paper file" htmlFor="paper-file">
              <input id="paper-file" type="file" required accept=".txt,.md,.pdf,.docx" className={inputClass} onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
            </Field>
            <div className="grid gap-3 sm:grid-cols-2">
              <SubjectSelect value={subjectId} onChange={setSubjectId} reloadKey={reloadKey} />
              <Field label="Title (optional)" htmlFor="paper-title">
                <input id="paper-title" maxLength={200} placeholder="Taken from the file" className={inputClass} value={title} onChange={(e) => setTitle(e.target.value)} />
              </Field>
            </div>
            <Button type="submit" disabled={!file || busy}>
              {busy ? 'Reading the paper…' : 'Upload paper'}
            </Button>
          </form>
        </Card>
        <AddSubject onAdded={() => setReloadKey((k) => k + 1)} />
      </div>

      <SubjectTabs items={(papers.data ?? []).map((p) => p.subject)} value={filter} onChange={setFilter} />
      <ErrorAlert message={papers.error} />
      {papers.loading && <Spinner label="Loading papers" />}
      {shown && shown.length === 0 && (
        <Card>
          <p className="text-sm text-slate-700">No question papers yet.</p>
        </Card>
      )}
      {shown && shown.length > 0 && (
        <ul className="grid gap-3 md:grid-cols-2">
          {shown.map((p) => (
            <li key={p.id}>
              <Link to={`/teacher/papers/${p.id}`} className="block h-full rounded-lg border border-slate-200 bg-white p-4 shadow-sm hover:border-indigo-400">
                <div className="flex items-start justify-between gap-3">
                  <h2 className="font-semibold text-indigo-900">{p.title}</h2>
                  <span className={`shrink-0 rounded-full px-2 py-0.5 text-xs font-medium ${p.is_published ? 'bg-emerald-100 text-emerald-800' : 'bg-slate-200 text-slate-700'}`}>
                    {p.is_published ? 'Published' : 'Draft'}
                  </span>
                </div>
                <SubjectBadge subject={p.subject} />
                <p className="mt-2 text-xs text-slate-600">
                  {p.question_count} question{p.question_count === 1 ? '' : 's'} · {formatScore(p.total_marks)} marks
                </p>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
