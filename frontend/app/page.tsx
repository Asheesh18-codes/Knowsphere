'use client';
import { useEffect, useRef, useState } from 'react';
import { loadWorkspace } from '../lib/workspace-refresh';
import { validateUpload } from '../lib/upload-validation';
import { authErrorMessage } from '../lib/auth-error';
import { getSupabase } from '../lib/supabase-auth';
import { completeGoogleHandoff } from '../lib/google-handoff';
import {
  ArrowUp,
  BookOpen,
  CheckCircle2,
  ChevronRight,
  CircleHelp,
  FileText,
  FolderOpen,
  LayoutGrid,
  LoaderCircle,
  MessageSquareText,
  Plus,
  RefreshCw,
  Search,
  ShieldCheck,
  Sparkles,
  Trash2,
  Upload,
  X,
} from 'lucide-react';
import { LoginScreen } from '../components/login-screen';

type Doc = {
  filename: string;
  size_bytes: number | null;
  status?: string;
  file_type?: string;
  created_at?: string;
};
type Source = {
  label: string;
  filename: string;
  heading: string;
  page_number?: number | null;
  text: string;
  score: number;
  deleted?: boolean;
};
type Answer = {
  answer: string;
  sources: Source[];
  citation_warning: string | null;
  message_id?: string;
  status?: 'answered' | 'clarification_needed' | 'insufficient_evidence' | null;
};
type ChatMessage = {
  id?: string;
  role: 'user' | 'assistant';
  content: string;
  sources: Source[] | null;
  citation_warning: string | null;
  status?: 'answered' | 'clarification_needed' | 'insufficient_evidence' | null;
};
type Chat = { id: string; title: string };
type Health = {
  healthy: boolean;
  document_count: number;
  chunk_count: number;
  documents_without_chunks: string[];
  missing_documents: string[];
  duplicate_chunk_ids: string[];
  invalid_chunks: unknown[];
};
type Preview = {
  filename: string;
  title: string;
  content: string;
  chunk_count: number;
  indexed_headings: string[];
  unextractable_pages?: number[] | null;
};
class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
  ) {
    super(message);
  }
}
type Identity = { id: string; email: string; csrf_token: string };
type Workspace = { id: string; name: string };
async function request<T>(
  path: string,
  options?: RequestInit,
  identity?: Identity | null,
  workspace?: Workspace | null,
): Promise<T> {
  const headers = new Headers(options?.headers);
  if (identity) headers.set('X-CSRF-Token', identity.csrf_token);
  if (workspace) headers.set('X-Workspace-ID', workspace.id);
  const r = await fetch('/api' + path, {
    cache: 'no-store',
    ...options,
    headers,
  });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) {
    const d = data.detail;
    throw new ApiError(
      typeof d === 'string'
        ? d
        : typeof d?.message === 'string'
          ? `${d.message} ${(d.filenames || []).join(', ')}`
          : `Request failed (${r.status}).`,
      r.status,
    );
  }
  return data as T;
}
let authInitialisation: Promise<{
  identity: Identity | null;
  error: string;
}> | null = null;
async function initialiseAuth() {
  let identity: Identity | null = null;
  let error = '';
  try {
    identity = await request<Identity>('/auth/me');
  } catch (e) {
    if (!(e instanceof ApiError && e.status === 401)) throw e;
  }
  const supabase = getSupabase();
  const intent = sessionStorage.getItem('knowsphere-google-intent');
  if (supabase) {
    const result = await supabase.auth.getSession();
    if (result.error) throw result.error;
    if (result.data.session) {
      try {
        identity = await completeGoogleHandoff(
          identity,
          intent,
          result.data.session.access_token,
          {
            exchange: (token) =>
              request<Identity>('/auth/supabase', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ access_token: token }),
              }),
            link: (local, token) =>
              request(
                '/auth/supabase/link',
                {
                  method: 'POST',
                  headers: { 'Content-Type': 'application/json' },
                  body: JSON.stringify({ access_token: token }),
                },
                local,
              ),
          },
        );
      } catch (e) {
        error = e instanceof Error ? e.message : 'Google sign-in failed.';
      } finally {
        sessionStorage.removeItem('knowsphere-google-intent');
        await supabase.auth.signOut({ scope: 'local' });
      }
    } else if (intent) {
      sessionStorage.removeItem('knowsphere-google-intent');
      error = 'Google sign-in did not complete. Please try again.';
    }
  }
  return { identity, error };
}
function initialiseAuthOnce() {
  if (!authInitialisation)
    authInitialisation = initialiseAuth().finally(() => {
      authInitialisation = null;
    });
  return authInitialisation;
}
const googleEnabled = Boolean(
  process.env.NEXT_PUBLIC_SUPABASE_URL &&
  process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY,
);
const extractionWarning = (pages?: number[] | null) =>
  pages?.length
    ? ` No text could be extracted from page${pages.length === 1 ? '' : 's'} ${pages.join(', ')}; these pages may be blank or image-only.`
    : '';
const documentDetails = (d: Doc) => {
  const type =
    d.file_type === 'markdown'
      ? 'Markdown'
      : d.file_type === 'text'
        ? 'TXT'
        : d.file_type === 'pdf'
          ? 'PDF'
          : null;
  const date = d.created_at ? new Date(d.created_at) : null;
  return [
    type,
    date && !Number.isNaN(date.getTime())
      ? `Added ${date.toLocaleDateString()}`
      : null,
  ]
    .filter(Boolean)
    .join(' · ');
};
const display = (s: string) =>
  s
    .replace(/^\d+_/, '')
    .replace(/\.(md|txt|pdf)$/i, '')
    .replace(/_/g, ' ');
function WorkspaceView({
  identity,
  workspace,
  onSwitch,
  onSignOut,
  onExpired,
}: {
  identity: Identity;
  workspace: Workspace;
  onSwitch: () => void;
  onSignOut: () => Promise<void>;
  onExpired: () => void;
}) {
  const api = <T,>(path: string, options?: RequestInit) =>
    request<T>(path, options, identity, workspace).catch((error) => {
      if (error instanceof ApiError && error.status === 401) onExpired();
      throw error;
    });
  const [conversations, setConversations] = useState<Chat[]>([]);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [view, setView] = useState<'ask' | 'documents'>('ask');
  const [docs, setDocs] = useState<Doc[]>([]);
  const [docsAvailable, setDocsAvailable] = useState(false);
  const [health, setHealth] = useState<Health | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [query, setQuery] = useState('');
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [asked, setAsked] = useState('');
  const [asking, setAsking] = useState(false);
  const [selected, setSelected] = useState<string[]>([]);
  const [scope, setScope] = useState<'all' | 'selected'>('all');
  const [source, setSource] = useState<string | null>(null);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [action, setAction] = useState('');
  const [filter, setFilter] = useState('');
  const fileRef = useRef<HTMLInputElement>(null);
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [uploadState, setUploadState] = useState<
    | 'idle'
    | 'validating'
    | 'selected'
    | 'uploading'
    | 'failed'
    | 'uncertain'
    | 'ready'
  >('idle');
  const [uploadMessage, setUploadMessage] = useState('');
  async function refresh() {
    setLoading(true);
    setError('');
    const result = await loadWorkspace(
      () => api<{ documents: Doc[] }>('/documents'),
      () => api<Health>('/index/health'),
    );
    if (result.documents.status === 'fulfilled') {
      setDocs(result.documents.value.documents);
      setDocsAvailable(true);
    } else {
      setDocsAvailable(false);
    }
    if (result.health.status === 'fulfilled') setHealth(result.health.value);
    else setHealth(null);
    if (result.failures.length) setError(result.failures.join(' '));
    setLoading(false);
    return result.failures.length === 0;
  }
  useEffect(() => {
    void refresh();
    void loadConversations();
  }, []);
  async function loadConversations() {
    try {
      const data = await api<{ conversations: Chat[] }>('/conversations');
      setConversations(data.conversations);
    } catch (e) {
      setError(
        e instanceof Error ? e.message : 'Could not load conversations.',
      );
    }
  }
  function newConversation() {
    if (asking) return;
    setConversationId(null);
    setMessages([]);
    setAnswer(null);
    setAsked('');
    setSource(null);
    setQuery('');
    setError('');
    setView('ask');
  }
  async function openConversation(id: string) {
    if (asking) return;
    setError('');
    try {
      const data = await api<{
        messages: ChatMessage[];
        draft_question: string | null;
      }>(`/conversations/${id}`);
      setConversationId(id);
      setMessages(data.messages);
      const last = [...data.messages]
        .reverse()
        .find((m) => m.role === 'assistant');
      const a = last
        ? {
            answer: last.content,
            sources: last.sources || [],
            citation_warning: last.citation_warning,
            status: last.status,
          }
        : null;
      setAnswer(a);
      setSource(a?.sources[0]?.label || null);
      setAsked('');
      setQuery(data.draft_question || '');
      setView('ask');
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not load conversation.');
    }
  }
  async function ask(q = query) {
    if (!q.trim() || asking) return;
    if (scope === 'selected' && !selected.length) {
      setError('Select at least one document to search.');
      return;
    }
    const missing = selected.filter((n) => !docs.some((d) => d.filename === n));
    if (scope === 'selected' && missing.length) {
      setError(
        `Remove unavailable documents from your selection: ${missing.join(', ')}`,
      );
      return;
    }
    setError('');
    setAsking(true);
    setAsked(q.trim());
    try {
      let id = conversationId;
      if (!id) {
        const created = await api<Chat>('/conversations', { method: 'POST' });
        id = created.id;
        setConversationId(id);
        setConversations((items) => [created, ...items]);
      }
      const body: {
        question: string;
        top_k: number;
        document_filenames?: string[];
      } = { question: q.trim(), top_k: 5 };
      if (scope === 'selected') body.document_filenames = selected;
      const a = await api<Answer>(`/conversations/${id}/ask`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      setMessages((items) => [
        ...items,
        {
          role: 'user',
          content: q.trim(),
          sources: null,
          citation_warning: null,
        },
        {
          id: a.message_id,
          role: 'assistant',
          content: a.answer,
          sources: a.sources,
          citation_warning: a.citation_warning,
          status: a.status,
        },
      ]);
      setAnswer(a);
      setSource(a.sources[0]?.label || null);
      setQuery('');
      setAsked('');
      void loadConversations();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not get an answer.');
      setAsked('');
      setQuery(q);
    } finally {
      setAsking(false);
    }
  }
  async function chooseUpload(file: File) {
    setUploadFile(file);
    setUploadState('validating');
    setUploadMessage('Checking file…');
    if (fileRef.current) fileRef.current.value = '';
    const problem = await validateUpload(file);
    if (problem) {
      setUploadState('failed');
      setUploadMessage(problem);
    } else {
      setUploadState('selected');
      setUploadMessage(
        'Ready to upload. Your document will be indexed before it becomes available.',
      );
    }
  }
  async function upload() {
    if (!uploadFile || uploadState === 'uploading') return;
    const file = uploadFile;
    setUploadState('uploading');
    setUploadMessage('Uploading and indexing…');
    setError('');
    try {
      const data = new FormData();
      data.append('file', file);
      const result = await api<{
        filename: string;
        status: string;
        chunks_added: number;
        unextractable_pages?: number[] | null;
      }>('/documents/upload', { method: 'POST', body: data });
      const refreshed = await refresh();
      setUploadState('ready');
      setUploadMessage(
        `${result.filename} is ready · ${result.chunks_added} indexed ${result.chunks_added === 1 ? 'passage' : 'passages'}.${refreshed ? '' : ' The workspace refresh was incomplete; use Refresh to update the library.'}${extractionWarning(result.unextractable_pages)}`,
      );
    } catch (e) {
      if (
        e instanceof ApiError &&
        e.status >= 400 &&
        e.status < 500 &&
        e.status !== 408
      ) {
        setUploadState('failed');
        setUploadMessage(e.message);
      } else {
        setUploadState('uncertain');
        setUploadMessage(
          'The upload result is unknown. It may have completed. Refresh the library and check the document before trying again.',
        );
      }
    }
  }
  function resetUpload() {
    setUploadFile(null);
    setUploadState('idle');
    setUploadMessage('');
  }
  async function viewDoc(name: string) {
    setError('');
    try {
      setPreview(await api<Preview>('/documents/' + encodeURIComponent(name)));
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not load document.');
    }
  }
  async function removeDoc(name: string) {
    if (asking) return;
    if (
      !window.confirm(
        `Delete ${name}? Answers will remain, but its source passages will be marked as deleted.`,
      )
    )
      return;
    setError('');
    try {
      await api('/documents/' + encodeURIComponent(name), { method: 'DELETE' });
      setSelected((s) => s.filter((x) => x !== name));
      if (preview?.filename === name) setPreview(null);
      setAnswer(null);
      setSource(null);
      let historyFailed = false;
      if (conversationId) {
        setMessages([]);
        try {
          const detail = await api<{ messages: ChatMessage[] }>(
            `/conversations/${conversationId}`,
          );
          setMessages(detail.messages);
        } catch {
          historyFailed = true;
        }
      }
      const refreshed = await refresh();
      if (historyFailed)
        setError(
          'Document deleted, but conversation history could not be refreshed.',
        );
      setAction(
        refreshed
          ? `${name} deleted.`
          : `${name} deleted, but workspace refresh was incomplete.`,
      );
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not delete document.');
    }
  }
  async function removeAnswer(message: ChatMessage) {
    if (!conversationId || !message.id || asking) return;
    if (!window.confirm('Remove this answer from the conversation?')) return;
    try {
      await api(`/conversations/${conversationId}/answers/${message.id}`, {
        method: 'DELETE',
      });
      setMessages((items) =>
        items.map((m) =>
          m.id === message.id
            ? {
                ...m,
                content: 'This answer was removed.',
                sources: [],
                citation_warning: null,
                status: null,
              }
            : m,
        ),
      );
      setAnswer(null);
      setSource(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not remove answer.');
    }
  }
  async function copyAnswer(text: string) {
    try {
      await navigator.clipboard.writeText(text);
      setError('');
      setAction('Answer copied.');
    } catch {
      setError('Could not copy the answer. Check clipboard permissions.');
    }
  }
  function renderAnswer(text: string, response: Answer) {
    return text.split(/(\[\s*S\d+(?:\s*,\s*S\d+)*\s*\])/g).map((part, i) => {
      if (!/^\[\s*S\d/.test(part)) return <span key={i}>{part}</span>;
      return (
        <span className='citations' key={i}>
          {part
            .slice(1, -1)
            .split(',')
            .map((label) => {
              const l = label.trim();
              return response.sources.some((s) => s.label === l) ? (
                <button
                  key={l}
                  onClick={() => {
                    setAnswer(response);
                    setSource(l);
                  }}
                  className='citation'
                >
                  {l}
                </button>
              ) : (
                <span key={l}>[{l}]</span>
              );
            })}
        </span>
      );
    });
  }
  const active = answer?.sources.find((s) => s.label === source);
  const visible = docs.filter((d) =>
    d.filename.toLowerCase().includes(filter.toLowerCase()),
  );
  return (
    <div className='shell'>
      <aside className='sidebar'>
        <div className='brand'>
          <div className='brand-icon'>
            <span>✳</span>
          </div>
          <div>
            <strong>KnowSphere</strong>
            <small>KNOWLEDGE WORKSPACE</small>
          </div>
        </div>
        <div className='side-label'>WORKSPACE</div>
        <button
          className={`nav ${view === 'ask' ? 'active' : ''}`}
          onClick={() => setView('ask')}
        >
          <MessageSquareText size={18} /> Ask your knowledge{' '}
          <ChevronRight size={15} className='nav-arrow' />
        </button>
        <button
          className={`nav ${view === 'documents' ? 'active' : ''}`}
          onClick={() => setView('documents')}
        >
          <FolderOpen size={18} /> Documents{' '}
          <span className='nav-count'>{docs.length}</span>
        </button>
        <div className='side-label library-label'>CONVERSATIONS</div>
        <button className='nav' onClick={newConversation} disabled={asking}>
          <Plus size={16} /> New conversation
        </button>
        <div className='conversation-list'>
          {conversations.map((c) => (
            <button
              key={c.id}
              disabled={asking}
              onClick={() => void openConversation(c.id)}
              aria-current={conversationId === c.id ? 'true' : undefined}
            >
              <MessageSquareText size={14} />
              <span>{c.title}</span>
            </button>
          ))}
        </div>
        <div className='side-label library-label'>YOUR LIBRARY</div>
        <div className='library-title'>
          <BookOpen size={16} /> All documents <span>{docs.length}</span>
        </div>
        <div className='side-docs'>
          {docs.slice(0, 7).map((d) => (
            <button
              key={d.filename}
              onClick={() => {
                setView('documents');
                void viewDoc(d.filename);
              }}
            >
              <FileText size={14} />
              <span>{display(d.filename)}</span>
            </button>
          ))}
        </div>
        <div className='sidebar-bottom'>
          <div className='status-dot' /> {workspace.name} <span>PRIVATE</span>
        </div>
      </aside>
      <main className='main'>
        <header className='topbar'>
          <div className='breadcrumbs'>
            <LayoutGrid size={16} />
            <span>Workspace</span>
            <ChevronRight size={14} />
            <strong>{view === 'ask' ? 'Ask' : 'Documents'}</strong>
          </div>
          <div className='top-right'>
            <span className='environment'>
              <span className='status-dot' /> {workspace.name}
            </span>
            <button className='workspace-switch' onClick={onSwitch}>
              Switch workspace
            </button>
            <button
              className='workspace-switch'
              onClick={() => void onSignOut()}
            >
              Sign out
            </button>
            <button
              className='icon-button'
              onClick={() => void refresh()}
              title='Refresh'
              aria-label='Refresh workspace'
            >
              <RefreshCw size={16} />
            </button>
            <div className='avatar'>K</div>
          </div>
        </header>
        {error && (
          <div className='notice error' role='alert'>
            {error}
            <button onClick={() => setError('')} aria-label='Dismiss error'>
              <X size={16} />
            </button>
          </div>
        )}
        {action && (
          <div className='notice' role='status'>
            {action}
            <button onClick={() => setAction('')} aria-label='Dismiss notice'>
              <X size={16} />
            </button>
          </div>
        )}
        {view === 'ask' ? (
          <div className='ask-page'>
            <div className='page-heading'>
              <div>
                <div className='eyebrow'>
                  <span className='eyebrow-dot' /> YOUR KNOWLEDGE ASSISTANT
                </div>
                <h1>
                  Find clarity in
                  <br />
                  <span>what you know.</span>
                </h1>
                <p>
                  Ask a question and explore answers grounded in your documents.
                </p>
              </div>
              <div className='heading-glyph'>
                <Sparkles size={29} />
              </div>
            </div>
            <div className='scope-row'>
              <div>
                <span className='section-kicker'>SEARCH SCOPE</span>
                <strong>
                  {scope === 'all'
                    ? 'All documents'
                    : `${selected.length} selected`}
                </strong>
              </div>
              <select
                aria-label='Search scope'
                value={scope}
                onChange={(e) => setScope(e.target.value as 'all' | 'selected')}
              >
                <option value='all'>All documents</option>
                <option value='selected'>Selected documents</option>
              </select>
            </div>
            {scope === 'selected' && (
              <div className='scope-options'>
                {docs.length === 0 ? (
                  <span>No documents available.</span>
                ) : (
                  docs.map((d) => (
                    <label key={d.filename}>
                      <input
                        type='checkbox'
                        checked={selected.includes(d.filename)}
                        onChange={(e) =>
                          setSelected((s) =>
                            e.target.checked
                              ? [...s, d.filename]
                              : s.filter((x) => x !== d.filename),
                          )
                        }
                      />
                      {display(d.filename)}
                    </label>
                  ))
                )}
                {selected
                  .filter((n) => !docs.some((d) => d.filename === n))
                  .map((n) => (
                    <label key={n}>
                      <input
                        type='checkbox'
                        checked
                        onChange={() =>
                          setSelected((s) => s.filter((x) => x !== n))
                        }
                      />
                      {n} (unavailable)
                    </label>
                  ))}
              </div>
            )}
            <div className='conversation'>
              {messages.length === 0 && !asking ? (
                <div className='welcome'>
                  <div className='sparkle-box'>
                    <Sparkles size={24} />
                  </div>
                  <h2>A little curiosity goes a long way.</h2>
                  <p>Your documents have answers. Let’s find them together.</p>
                  <div className='suggestions'>
                    <button
                      onClick={() =>
                        void ask(
                          'What trade-offs do database indexes introduce?',
                        )
                      }
                    >
                      What are the trade-offs of indexes? <ArrowUp size={15} />
                    </button>
                    <button
                      onClick={() =>
                        void ask(
                          'How do keyword and vector search complement each other?',
                        )
                      }
                    >
                      Explain hybrid search <ArrowUp size={15} />
                    </button>
                    <button
                      onClick={() =>
                        void ask(
                          'Which Redis structure supports ranking by score?',
                        )
                      }
                    >
                      How does Redis support ranking? <ArrowUp size={15} />
                    </button>
                  </div>
                </div>
              ) : (
                <div className='messages'>
                  {messages.map((message, index) =>
                    message.role === 'user' ? (
                      <div className='user-message' key={index}>
                        {message.content}
                      </div>
                    ) : (
                      <div key={index}>
                        <div className='assistant-label'>
                          <span className='assistant-icon'>✳</span> KNOWSPHERE{' '}
                          <span>·</span> ANSWER
                        </div>
                        <div className='answer-text'>
                          {renderAnswer(message.content, {
                            answer: message.content,
                            sources: message.sources || [],
                            citation_warning: message.citation_warning,
                            status: message.status,
                          })}
                        </div>
                        {message.status === 'insufficient_evidence' && (
                          <p className='evidence-notice' role='status'>
                            Not enough evidence in the selected documents. Try
                            another question or add relevant documents.
                          </p>
                        )}
                        {message.status === 'clarification_needed' && (
                          <p className='evidence-notice' role='status'>
                            More context needed to answer.
                          </p>
                        )}
                        {message.sources?.some((source) => source.deleted) && (
                          <p className='warning' role='status'>
                            This answer uses a deleted source; the source
                            passage is no longer available.
                          </p>
                        )}
                        {message.citation_warning && (
                          <p className='warning'>{message.citation_warning}</p>
                        )}
                        {message.content !== 'This answer was removed.' && (
                          <button
                            className='text-link'
                            onClick={() => void copyAnswer(message.content)}
                          >
                            Copy answer
                          </button>
                        )}
                        {message.id &&
                          message.content !== 'This answer was removed.' && (
                            <button
                              className='text-link'
                              disabled={asking}
                              onClick={() => void removeAnswer(message)}
                            >
                              Remove answer
                            </button>
                          )}
                        <p className='answer-foot'>
                          Review the sources to verify the answer.
                        </p>
                      </div>
                    ),
                  )}
                  {asking && (
                    <>
                      <div className='user-message'>{asked}</div>
                      <div className='assistant-label'>
                        <span className='assistant-icon'>✳</span> KNOWSPHERE{' '}
                        <span>·</span> ANSWER
                      </div>
                      <div className='thinking'>
                        <LoaderCircle className='spin' size={17} /> Searching
                        your documents…
                      </div>
                    </>
                  )}
                </div>
              )}
            </div>
            <form
              className='composer'
              onSubmit={(e) => {
                e.preventDefault();
                void ask();
              }}
            >
              <textarea
                aria-label='Ask a question'
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder='Ask anything about your documents…'
                rows={2}
                maxLength={2000}
              />
              <div className='composer-bottom'>
                <span>
                  <Sparkles size={14} /> Grounded in your knowledge base
                </span>
                <button
                  disabled={asking || !query.trim()}
                  aria-label='Send question'
                >
                  <ArrowUp size={18} />
                </button>
              </div>
            </form>
            <p className='disclaimer'>
              Questions, recent conversation messages, and retrieved passages
              are sent to Groq. Answers can be incomplete; check the cited
              sources.
            </p>
          </div>
        ) : (
          <div className='documents-page'>
            <div className='doc-header'>
              <div>
                <div className='eyebrow'>
                  <span className='eyebrow-dot' /> YOUR KNOWLEDGE BASE
                </div>
                <h1>
                  Your documents<span>.</span>
                </h1>
                <p>Keep your knowledge organized and ready to explore.</p>
              </div>
              <button
                className='primary'
                disabled={
                  uploadState === 'uploading' || uploadState === 'validating'
                }
                onClick={() => fileRef.current?.click()}
              >
                <Plus size={17} /> Add document
              </button>
              <input
                ref={fileRef}
                type='file'
                accept='.md,.txt,.pdf,text/markdown,text/plain,application/pdf'
                hidden
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) void chooseUpload(f);
                }}
              />
            </div>
            <div className='stats'>
              <div>
                <div className='stat-icon purple'>
                  <FileText size={18} />
                </div>
                <span>Documents</span>
                <strong>{loading ? '—' : docs.length}</strong>
                <small>In your library</small>
              </div>
              <div>
                <div className='stat-icon green'>
                  <LayoutGrid size={18} />
                </div>
                <span>Indexed passages</span>
                <strong>{health?.chunk_count ?? '—'}</strong>
                <small>Ready for retrieval</small>
              </div>
              <div>
                <div className='stat-icon blue'>
                  <ShieldCheck size={18} />
                </div>
                <span>Index health</span>
                <strong className='stat-health'>
                  {health
                    ? health.healthy
                      ? 'Healthy'
                      : 'Needs attention'
                    : 'Unknown'}
                </strong>
                <small>Current search index</small>
              </div>
            </div>
            <div className='table-card'>
              <div className='table-heading'>
                <div>
                  <h2>Document library</h2>
                  <p>Browse and manage your knowledge.</p>
                </div>
                <label className='search-box'>
                  <Search size={16} />
                  <input
                    placeholder='Search documents'
                    value={filter}
                    onChange={(e) => setFilter(e.target.value)}
                  />
                </label>
              </div>
              <div className='table-label'>
                <span>NAME</span>
                <span>STATUS</span>
                <span>ACTIONS</span>
              </div>
              {loading ? (
                <p className='empty'>Loading documents…</p>
              ) : visible.length === 0 ? (
                <p className='empty'>
                  {!docsAvailable
                    ? 'Document list unavailable. Refresh to try again.'
                    : filter
                      ? 'No documents match your search.'
                      : 'No documents yet. Add a document to get started.'}
                </p>
              ) : (
                visible.map((d) => (
                  <div className='doc-row' key={d.filename}>
                    <button
                      className='doc-name'
                      onClick={() => void viewDoc(d.filename)}
                    >
                      <span className='file-icon'>
                        <FileText size={17} />
                      </span>
                      <span>
                        <strong>{display(d.filename)}</strong>
                        <small>{d.filename}</small>
                        {documentDetails(d) && (
                          <small>{documentDetails(d)}</small>
                        )}
                      </span>
                    </button>
                    <span className='badge'>
                      <span className='status-dot' />
                      {d.status || 'Available'}
                    </span>
                    <div className='doc-actions'>
                      <button onClick={() => void viewDoc(d.filename)}>
                        View
                      </button>
                      <button
                        className='delete'
                        disabled={asking}
                        aria-label={`Delete ${d.filename}`}
                        onClick={() => void removeDoc(d.filename)}
                      >
                        <Trash2 size={16} />
                      </button>
                    </div>
                  </div>
                ))
              )}
            </div>
            <div className='upload-hint'>
              <Upload size={18} />
              <span>
                <strong>Bring your knowledge together</strong>
                <small>
                  Upload a Markdown, TXT, or text-based PDF file (max 1 MB).
                  Markdown files need a name like 09_my_notes.md, a title, and
                  section headings.
                </small>
              </span>
              <button
                disabled={
                  uploadState === 'uploading' || uploadState === 'validating'
                }
                onClick={() => fileRef.current?.click()}
              >
                Choose file <ChevronRight size={15} />
              </button>
            </div>
            {uploadFile && (
              <div className={`upload-panel ${uploadState}`} aria-live='polite'>
                <div className='upload-panel-title'>
                  <FileText size={18} />
                  <div>
                    <strong>{uploadFile.name}</strong>
                    <small>
                      {(uploadFile.size / 1000).toFixed(1)} KB ·{' '}
                      {uploadState === 'uploading'
                        ? 'Uploading and indexing'
                        : uploadState === 'ready'
                          ? 'Ready'
                          : uploadState === 'failed'
                            ? 'Needs attention'
                            : uploadState === 'uncertain'
                              ? 'Result unknown'
                              : uploadState === 'validating'
                                ? 'Checking'
                                : 'Selected'}
                    </small>
                  </div>
                </div>
                <p>{uploadMessage}</p>
                <div className='upload-panel-actions'>
                  {uploadState === 'selected' && (
                    <button className='primary' onClick={() => void upload()}>
                      Upload and index
                    </button>
                  )}
                  {uploadState === 'failed' && (
                    <button onClick={() => void chooseUpload(uploadFile)}>
                      Check again
                    </button>
                  )}
                  {uploadState === 'uncertain' && (
                    <button onClick={() => void refresh()}>
                      Refresh library
                    </button>
                  )}
                  {uploadState !== 'uploading' &&
                    uploadState !== 'validating' && (
                      <button onClick={resetUpload}>Dismiss</button>
                    )}
                </div>
              </div>
            )}
          </div>
        )}
      </main>
      <aside className='rightbar'>
        <div className='right-heading'>
          <div>
            <div className='eyebrow'>THE DETAILS</div>
            <h2>
              {view === 'ask' ? 'Sources & evidence' : 'Workspace overview'}
            </h2>
            <p>
              {view === 'ask'
                ? 'See where your answers come from.'
                : 'A snapshot of your knowledge base.'}
            </p>
          </div>
          <span className='right-symbol'>
            <BookOpen size={17} />
          </span>
        </div>
        {view === 'ask' ? (
          <>
            {active ? (
              <div className='source-card'>
                <div className='source-top'>
                  <span className='source-number'>{active.label}</span>
                  <span className='source-type'>SOURCE PASSAGE</span>
                </div>
                <h3>{display(active.filename)}</h3>
                <p className='source-file'>
                  {active.filename}
                  {active.page_number ? ` · Page ${active.page_number}` : ''}
                </p>
                <div className='source-section'>
                  <span>SECTION</span>
                  <strong>{active.heading || 'Untitled section'}</strong>
                </div>
                <div className='passage'>
                  {active.deleted
                    ? 'This source passage was deleted.'
                    : active.text}
                </div>
                {!active.deleted && (
                  <button
                    className='text-link'
                    onClick={() => {
                      setView('documents');
                      void viewDoc(active.filename);
                    }}
                  >
                    Open document <ChevronRight size={14} />
                  </button>
                )}
              </div>
            ) : (
              <div className='source-empty'>
                <div className='empty-icon'>
                  <BookOpen size={22} />
                </div>
                <h3>Your sources live here</h3>
                <p>
                  Ask a question to see the passages used to build your answer.
                </p>
              </div>
            )}
            {answer && answer.sources.length > 0 && (
              <div className='source-list'>
                <div className='small-heading'>
                  RETRIEVED PASSAGES <span>{answer.sources.length}</span>
                </div>
                {answer.sources.map((s) => (
                  <button
                    className={source === s.label ? 'chosen' : ''}
                    key={s.label}
                    onClick={() => setSource(s.label)}
                  >
                    <span>{s.label}</span>
                    <div>
                      <strong>{display(s.filename)}</strong>
                      <small>
                        {s.heading}
                        {s.page_number && s.heading !== `Page ${s.page_number}`
                          ? ` · Page ${s.page_number}`
                          : ''}
                      </small>
                    </div>
                    <ChevronRight size={15} />
                  </button>
                ))}
              </div>
            )}
          </>
        ) : (
          <>
            <div className='overview-card'>
              <span className='overview-icon'>
                <ShieldCheck size={18} />
              </span>
              <h3>
                {health
                  ? health.healthy
                    ? 'Your index is healthy'
                    : 'Your index needs attention'
                  : 'Index status unavailable'}
              </h3>
              <p>
                {health
                  ? `${health.document_count} documents and ${health.chunk_count} passages in the active index.`
                  : 'Refresh to check your index status.'}
              </p>
              <button onClick={() => void refresh()}>
                Refresh status <RefreshCw size={14} />
              </button>
            </div>
            <div className='tip'>
              <CircleHelp size={17} />
              <div>
                <strong>Good to know</strong>
                <p>
                  This workspace is private to your account. Search scope
                  narrows the documents used for an answer.
                </p>
              </div>
            </div>
          </>
        )}
      </aside>
      {preview && (
        <div className='modal-backdrop' onClick={() => setPreview(null)}>
          <section
            className='modal'
            role='dialog'
            aria-modal='true'
            aria-labelledby='preview-title'
            onClick={(e) => e.stopPropagation()}
          >
            <div className='modal-head'>
              <div>
                <div className='eyebrow'>DOCUMENT PREVIEW</div>
                <h2 id='preview-title'>{preview.title}</h2>
                <p>
                  {preview.filename} · {preview.chunk_count} indexed passages
                </p>
              </div>
              <button
                className='icon-button'
                onClick={() => setPreview(null)}
                aria-label='Close preview'
              >
                <X size={18} />
              </button>
            </div>
            {extractionWarning(preview.unextractable_pages) && (
              <p className='warning' role='status'>
                {extractionWarning(preview.unextractable_pages)}
              </p>
            )}
            <div className='preview-headings'>
              {preview.indexed_headings.map((h, i) => (
                <span key={i}>{h}</span>
              ))}
            </div>
            <pre>{preview.content}</pre>
          </section>
        </div>
      )}
    </div>
  );
}

export default function Home() {
  const [identity, setIdentity] = useState<Identity | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [recovery, setRecovery] = useState<
    'none' | 'forgot' | 'reset' | 'verify'
  >('none');
  const [resetToken, setResetToken] = useState('');
  const [recoveryNotice, setRecoveryNotice] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [workspacesLoading, setWorkspacesLoading] = useState(true);
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [workspace, setWorkspace] = useState<Workspace | null>(null);
  const [name, setName] = useState('');
  useEffect(() => {
    const readResetLink = () => {
      const match = window.location.hash.match(
        /^#(reset|verify)=([A-Za-z0-9_-]+)$/,
      );
      if (match) {
        setResetToken(match[2]);
        setRecovery(match[1] === 'verify' ? 'verify' : 'reset');
        window.history.replaceState(
          null,
          '',
          window.location.pathname + window.location.search,
        );
      }
    };
    readResetLink();
    window.addEventListener('hashchange', readResetLink);
    return () => window.removeEventListener('hashchange', readResetLink);
  }, []);
  useEffect(() => {
    let active = true;
    initialiseAuthOnce()
      .then((result) => {
        if (active) {
          setIdentity(result.identity);
          if (result.error) setError(result.error);
        }
      })
      .catch((e) => {
        if (active)
          setError(e instanceof Error ? e.message : 'Could not connect.');
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);
  useEffect(() => {
    if (!identity) return;
    let active = true;
    setWorkspacesLoading(true);
    request<{ workspaces: Workspace[] }>('/workspaces', undefined, identity)
      .then((data) => {
        if (active) setWorkspaces(data.workspaces);
      })
      .catch((e) => {
        if (!active) return;
        if (e instanceof ApiError && e.status === 401) {
          setIdentity(null);
          setWorkspace(null);
        } else
          setError(
            e instanceof Error ? e.message : 'Could not load workspaces.',
          );
      })
      .finally(() => {
        if (active) setWorkspacesLoading(false);
      });
    return () => {
      active = false;
    };
  }, [identity]);
  async function authenticate(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      if (mode === 'register') {
        await request('/auth/register', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ email }),
        });
        setMode('login');
        setRecoveryNotice(
          'If this address can be registered, a verification email will be sent. Open its link to set your password.',
        );
      } else {
        const user = await request<Identity>('/auth/login', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ email, password }),
        });
        setIdentity(user);
        setPassword('');
        setWorkspace(null);
      }
    } catch (e) {
      setError(
        authErrorMessage(
          mode,
          e instanceof ApiError ? e.status : null,
          e instanceof Error ? e.message : 'Could not sign in.',
        ),
      );
    } finally {
      setBusy(false);
    }
  }
  async function submitRecovery(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError('');
    setRecoveryNotice('');
    try {
      if (recovery === 'forgot') {
        await request('/auth/forgot-password', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ email }),
        });
        setRecoveryNotice(
          'If a local account exists for that address, a reset email will be sent.',
        );
      } else {
        await request(
          recovery === 'verify'
            ? '/auth/verify-registration'
            : '/auth/reset-password',
          {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ token: resetToken, password }),
          },
        );
        setResetToken('');
        setPassword('');
        setIdentity(null);
        setWorkspace(null);
        setWorkspaces([]);
        setRecovery('none');
        setMode('login');
        setRecoveryNotice(
          recovery === 'verify'
            ? 'Email verified. Sign in with your new password.'
            : 'Password updated. Sign in with your new password.',
        );
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Password recovery failed.');
    } finally {
      setBusy(false);
    }
  }
  async function googleSignIn(intent: 'signin' | 'link') {
    const supabase = getSupabase();
    if (!supabase) {
      setError('Google sign-in is not configured.');
      return;
    }
    setBusy(true);
    setError('');
    sessionStorage.setItem('knowsphere-google-intent', intent);
    try {
      const { error } = await supabase.auth.signInWithOAuth({
        provider: 'google',
        options: { redirectTo: window.location.origin + '/' },
      });
      if (error) throw error;
    } catch (e) {
      sessionStorage.removeItem('knowsphere-google-intent');
      setError(
        e instanceof Error ? e.message : 'Google sign-in could not be started.',
      );
      setBusy(false);
    }
  }
  async function createWorkspace(e: React.FormEvent) {
    e.preventDefault();
    if (!identity || workspacesLoading || !name.trim()) return;
    setBusy(true);
    setError('');
    try {
      const created = await request<Workspace>(
        '/workspaces',
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ name: name.trim() }),
        },
        identity,
      );
      setWorkspaces((items) => [...items, created]);
      setName('');
      setWorkspace(created);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not create workspace.');
    } finally {
      setBusy(false);
    }
  }
  async function removeWorkspace(w: Workspace) {
    if (!identity || busy) return;
    if (
      !window.confirm(
        `Permanently delete workspace “${w.name}”, including its documents and conversations? This cannot be undone.`,
      )
    )
      return;
    setBusy(true);
    setError('');
    try {
      await request(`/workspaces/${w.id}`, { method: 'DELETE' }, identity);
      setWorkspaces((items) => items.filter((item) => item.id !== w.id));
      if (workspace?.id === w.id) setWorkspace(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not delete workspace.');
    } finally {
      setBusy(false);
    }
  }
  async function removeAccount() {
    if (!identity || busy) return;
    const confirmation = window.prompt(
      'Permanently delete your KnowSphere account and ALL its workspaces, documents and conversations? This cannot be undone. Your Google/Supabase identity and legacy local files are not deleted. Type DELETE to continue.',
    );
    if (confirmation !== 'DELETE') return;
    setBusy(true);
    setError('');
    try {
      await request('/auth/account', { method: 'DELETE' }, identity);
      setIdentity(null);
      setWorkspace(null);
      setWorkspaces([]);
      setPassword('');
      setMode('login');
      setRecoveryNotice('Your KnowSphere account was deleted.');
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not delete account.');
    } finally {
      setBusy(false);
    }
  }
  async function signOut() {
    if (!identity) return;
    setError('');
    try {
      await request('/auth/logout', { method: 'POST' }, identity);
      setIdentity(null);
      setWorkspace(null);
      setWorkspaces([]);
      setPassword('');
      setMode('login');
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) {
        setIdentity(null);
        setWorkspace(null);
        setWorkspaces([]);
        setMode('login');
      } else setError(e instanceof Error ? e.message : 'Could not sign out.');
    }
  }
  if (loading)
    return (
      <main className='auth-shell'>
        <div className='auth-card'>
          <p>Loading your workspace…</p>
        </div>
      </main>
    );
  if (!identity && recovery === "none" && mode === "login") {
    return (
        <LoginScreen
        email={email}
        password={password}
        busy={busy}
        error={error}
        notice={recoveryNotice}
        googleEnabled={googleEnabled}
        onEmailChange={setEmail}
        onPasswordChange={setPassword}
        onSubmit={authenticate}
        onGoogle={() => void googleSignIn("signin")}
        onForgot={() => {
            setError("");
            setRecoveryNotice("");
            setRecovery("forgot");
        }}
        onRegister={() => {
            setError("");
            setRecoveryNotice("");
            setMode("register");
        }}
        />
    );
  }
  if (recovery !== 'none')
    return (
      <main className='auth-shell'>
        <section className='auth-card'>
          <div className='auth-brand'>
            <span>✳</span> KnowSphere
          </div>
          <h1>
            {recovery === 'forgot'
              ? 'Reset your password.'
              : recovery === 'verify'
                ? 'Verify your email.'
                : 'Choose a new password.'}
          </h1>
          <p>
            {recovery === 'forgot'
              ? 'Enter the email for your local KnowSphere account.'
              : 'Use at least 12 characters.'}
          </p>
          {error && (
            <div className='notice error' role='alert'>
              {error}
            </div>
          )}
          {recoveryNotice && (
            <div className='notice' role='status'>
              {recoveryNotice}
            </div>
          )}
          <form onSubmit={submitRecovery} className='auth-form'>
            {recovery === 'forgot' ? (
              <label>
                Email
                <input
                  aria-label='Email'
                  type='email'
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  required
                  maxLength={254}
                />
              </label>
            ) : (
              <label>
                New password
                <input
                  aria-label='New password'
                  type='password'
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  autoComplete='new-password'
                  minLength={12}
                  maxLength={128}
                  required
                />
              </label>
            )}
            <button className='primary' disabled={busy}>
              {busy
                ? 'Please wait…'
                : recovery === 'forgot'
                  ? 'Send reset link'
                  : recovery === 'verify'
                    ? 'Verify and create account'
                    : 'Reset password'}
            </button>
          </form>
          <button
            className='auth-toggle'
            onClick={() => {
              setRecovery('none');
              setResetToken('');
              setError('');
              setRecoveryNotice('');
            }}
          >
            Back to sign in
          </button>
        </section>
      </main>
    );
  if (!identity)
    return (
      <main className='auth-shell'>
        <section className='auth-card'>
          <div className='auth-brand'>
            <span>✳</span> KnowSphere
          </div>
          <div className='eyebrow'>YOUR KNOWLEDGE, IN CONTEXT</div>
          <h1>{mode === 'login' ? 'Welcome back.' : 'Create your account.'}</h1>
          <p>Sign in to access your private knowledge workspaces.</p>
          {error && (
            <div className='notice error' role='alert'>
              {error}
            </div>
          )}
          {recoveryNotice && (
            <div className='notice' role='status'>
              {recoveryNotice}
            </div>
          )}
          <form onSubmit={authenticate} className='auth-form'>
            <label>
              Email
              <input
                aria-label='Email'
                type='email'
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                autoComplete='email'
                required
                maxLength={254}
              />
            </label>
            {mode === 'login' && (
              <>
                <label>
                  Password
                  <input
                    aria-label='Password'
                    type='password'
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    autoComplete='current-password'
                    minLength={12}
                    maxLength={128}
                    required
                  />
                </label>
                <small>Use at least 12 characters.</small>
              </>
            )}
            <button className='primary' disabled={busy}>
              {busy
                ? 'Please wait…'
                : mode === 'login'
                  ? 'Sign in'
                  : 'Create account'}
            </button>
          </form>
          {mode === 'login' && (
            <button
              className='auth-toggle'
              onClick={() => {
                setError('');
                setRecoveryNotice('');
                setRecovery('forgot');
              }}
            >
              Forgot password?
            </button>
          )}
          {googleEnabled && (
            <button
              className='auth-toggle'
              disabled={busy}
              onClick={() => void googleSignIn('signin')}
            >
              Continue with Google
            </button>
          )}
          <button
            className='auth-toggle'
            onClick={() => {
              setError('');
              setMode(mode === 'login' ? 'register' : 'login');
            }}
          >
            {mode === 'login'
              ? 'New to KnowSphere? Create an account'
              : 'Already have an account? Sign in'}
          </button>
        </section>
      </main>
    );
  if (!workspace)
    return (
      <main className='auth-shell'>
        <section className='auth-card workspace-picker'>
          <div className='auth-brand'>
            <span>✳</span> KnowSphere
          </div>
          <div className='eyebrow'>YOUR PRIVATE SPACE</div>
          <h1>Choose a workspace.</h1>
          <p>Signed in as {identity.email}</p>
          {error && (
            <div className='notice error' role='alert'>
              {error}
            </div>
          )}
          <div className='workspace-list'>
            {workspacesLoading ? (
              <p>Loading workspaces…</p>
            ) : workspaces.length === 0 ? (
              <p>No workspaces yet. Create one to get started.</p>
            ) : (
              workspaces.map((w) => (
                <div className='workspace-row' key={w.id}>
                  <button
                    className='workspace-open'
                    onClick={() => {
                      setError('');
                      setWorkspace(w);
                    }}
                  >
                    <FolderOpen size={18} />
                    <span>{w.name}</span>
                    <ChevronRight size={16} />
                  </button>
                  <button
                    className='workspace-delete'
                    disabled={busy}
                    aria-label={`Delete workspace ${w.name}`}
                    onClick={() => void removeWorkspace(w)}
                  >
                    <Trash2 size={16} />
                  </button>
                </div>
              ))
            )}
          </div>
          <form onSubmit={createWorkspace} className='auth-form'>
            <label>
              New workspace name
              <input
                aria-label='New workspace name'
                value={name}
                onChange={(e) => setName(e.target.value)}
                maxLength={100}
                required
              />
            </label>
            <button
              className='primary'
              disabled={busy || workspacesLoading || !name.trim()}
            >
              {busy ? 'Creating…' : 'Create workspace'}
            </button>
          </form>
          {googleEnabled && (
            <button
              className='auth-toggle'
              disabled={busy}
              onClick={() => void googleSignIn('link')}
            >
              Connect Google account
            </button>
          )}
          <button className='auth-toggle' onClick={() => void signOut()}>
            Sign out
          </button>
          <button
            className='auth-toggle account-delete'
            disabled={busy}
            onClick={() => void removeAccount()}
          >
            Delete account
          </button>
        </section>
      </main>
    );
  return (
    <>
      {error && (
        <div className='notice error' role='alert'>
          {error}
          <button onClick={() => setError('')} aria-label='Dismiss error'>
            <X size={16} />
          </button>
        </div>
      )}
      <WorkspaceView
        key={workspace.id}
        identity={identity}
        workspace={workspace}
        onSwitch={() => {
          setError('');
          setWorkspace(null);
        }}
        onSignOut={signOut}
        onExpired={() => {
          setIdentity(null);
          setWorkspace(null);
          setWorkspaces([]);
          setMode('login');
          setError('Your session has expired. Please sign in again.');
        }}
      />
    </>
  );
}
