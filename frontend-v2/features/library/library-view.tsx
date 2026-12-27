"use client";

import { useMemo, useRef, useState, type DragEvent } from "react";
import Link from "next/link";
import {
  FileText,
  FolderOpen,
  Grid2X2,
  Home,
  List,
  LogOut,
  Search,
  Share2,
  Upload,
  X,
} from "lucide-react";

import { BrandLogo } from "../../components/brand-logo";
import type { Identity } from "../../lib/api";
import type {
  DocumentPreview,
  LibraryDocument,
} from "./library-controller";
import { GraphReview } from "./graph-review";
import styles from "./library-view.module.css";

type Props = {
  identity: Identity;
  workspace: { id: string; name: string };
  documents: LibraryDocument[];
  preview: DocumentPreview | null;
  busy: boolean;
  error: string;
  notice: string;
  file: File | null;
  uploadState: string;
  uploadMessage: string;
  onChooseFile: (file: File) => void;
  onUpload: () => void;
  onRefresh: () => void;
  onPreview: (filename: string) => void;
  onClosePreview: () => void;
  onDelete: (filename: string) => void;
  onDismissUpload: () => void;
  onSwitch: () => void;
  onSignOut: () => void;
};

function documentType(document: LibraryDocument) {
  if (document.file_type === "markdown") return "Markdown";
  if (document.file_type === "text") return "TXT";
  if (document.file_type === "pdf") return "PDF";
  return document.file_type || "Document";
}

function addedDate(value: string | null) {
  if (!value) return "Unknown";

  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "Unknown" : date.toLocaleDateString();
}

export function LibraryView(props: Props) {
  const {
    identity,
    workspace,
    documents,
    preview,
    busy,
    error,
    notice,
    file,
    uploadState,
    uploadMessage,
    onChooseFile,
    onUpload,
    onRefresh,
    onPreview,
    onClosePreview,
    onDelete,
    onDismissUpload,
    onSwitch,
    onSignOut,
  } = props;

  const inputRef = useRef<HTMLInputElement>(null);
  const [search, setSearch] = useState("");
  const [type, setType] = useState("all");
  const [sort, setSort] = useState("recent");
  const [view, setView] = useState<"list" | "grid">("list");
  const [reviewFilename, setReviewFilename] = useState<string | null>(null);

  const uploadBusy = uploadState === "checking" || uploadState === "uploading";

  const visible = useMemo(() => {
    return documents
      .filter((document) => {
        const matchesSearch = document.filename
          .toLowerCase()
          .includes(search.trim().toLowerCase());

        const matchesType =
          type === "all" || documentType(document) === type;

        return matchesSearch && matchesType;
      })
      .sort((a, b) => {
        if (sort === "name") {
          return a.filename.localeCompare(b.filename);
        }

        const first = a.created_at ? Date.parse(a.created_at) : 0;
        const second = b.created_at ? Date.parse(b.created_at) : 0;

        return (Number.isFinite(second) ? second : 0)
          - (Number.isFinite(first) ? first : 0);
      });
  }, [documents, search, sort, type]);

  function drop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();

    if (uploadBusy) return;

    const files = event.dataTransfer.files;

    if (files.length !== 1) {
      window.alert("Choose one document at a time.");
      return;
    }

    onChooseFile(files[0]);
  }

  return (
    <div className={styles.shell}>
      <aside className={styles.sidebar}>
        <BrandLogo />

        <p className={styles.workspaceName}>{workspace.name}</p>

        <nav className={styles.nav} aria-label="Workspace">
          <Link href="/home"><Home size={17} /> Home</Link>
          <span className={styles.active}><FileText size={17} /> My Library</span>
          <span aria-disabled="true"><FolderOpen size={17} /> Collections</span>
          <Link href="/graph">
            <Share2 size={17} /> The Living Atlas
          </Link>
          <Link href="/chat">
            <Search size={17} /> Ask KnowSphere
          </Link>
        </nav>

        <div className={styles.account}>
          <span>{identity.email}</span>

          <div>
            <button type="button" onClick={onSwitch}>
              Switch workspace
            </button>

            <button type="button" onClick={onSignOut}>
              <LogOut size={15} /> Sign out
            </button>
          </div>
        </div>
      </aside>

      <main className={styles.main}>
        <header className={styles.header}>
          <div>
            <p className={styles.eyebrow}>YOUR KNOWLEDGE BASE</p>
            <h1>My Library</h1>
            <p>All your documents in one place.</p>
          </div>

          <button
            type="button"
            className={styles.primary}
            disabled={uploadBusy}
            onClick={() => inputRef.current?.click()}
          >
            <Upload size={16} /> Upload
          </button>

          <input
            ref={inputRef}
            type="file"
            accept=".md,.txt,.pdf,text/markdown,text/plain,application/pdf"
            hidden
            onChange={(event) => {
              const selected = event.target.files?.[0];
              event.target.value = "";
              if (selected) onChooseFile(selected);
            }}
          />
        </header>

        {error && <p className={styles.error} role="alert">{error}</p>}
        {notice && <p className={styles.notice} role="status">{notice}</p>}

        <div
          className={styles.dropzone}
          onDragOver={(event) => event.preventDefault()}
          onDrop={drop}
        >
          <Upload size={22} />
          <div>
            <strong>Drop a document here</strong>
            <p>Markdown, TXT, or text-based PDF · maximum 1 MB</p>
          </div>
          <button
            type="button"
            disabled={uploadBusy}
            onClick={() => inputRef.current?.click()}
          >
            Browse files
          </button>
        </div>

        {file && (
          <div className={styles.uploadPanel} aria-live="polite">
            <div>
              <strong>{file.name}</strong>
              <p>{uploadMessage}</p>
            </div>

            <div className={styles.actions}>
              {uploadState === "selected" && (
                <button type="button" onClick={onUpload}>
                  Upload and index
                </button>
              )}

              {uploadState === "uncertain" && (
                <button type="button" onClick={onRefresh}>
                  Refresh library
                </button>
              )}

              {!uploadBusy && (
                <button type="button" onClick={onDismissUpload}>
                  Dismiss
                </button>
              )}
            </div>
          </div>
        )}

        <div className={styles.toolbar}>
          <label className={styles.search}>
            <Search size={17} />
            <input
              aria-label="Search documents"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Search documents..."
            />
          </label>

          <select
            aria-label="Document type"
            value={type}
            onChange={(event) => setType(event.target.value)}
          >
            <option value="all">All types</option>
            <option value="Markdown">Markdown</option>
            <option value="TXT">TXT</option>
            <option value="PDF">PDF</option>
          </select>

          <select
            aria-label="Sort documents"
            value={sort}
            onChange={(event) => setSort(event.target.value)}
          >
            <option value="recent">Recently added</option>
            <option value="name">Name</option>
          </select>

          <button
            type="button"
            aria-label="List view"
            aria-pressed={view === "list"}
            onClick={() => setView("list")}
          >
            <List size={17} />
          </button>

          <button
            type="button"
            aria-label="Grid view"
            aria-pressed={view === "grid"}
            onClick={() => setView("grid")}
          >
            <Grid2X2 size={17} />
          </button>

          <button type="button" onClick={onRefresh}>
            Refresh
          </button>
        </div>

        <div className={styles.resultCount}>
          {visible.length} of {documents.length} documents
        </div>

        {visible.length === 0 ? (
          <div className={styles.empty}>
            {documents.length === 0
              ? "No documents yet. Upload one to get started."
              : "No documents match your search and filters."}
          </div>
        ) : (
          <div className={view === "grid" ? styles.grid : styles.list}>
            {visible.map((document) => (
              <article className={styles.document} key={document.filename}>
                <span className={styles.fileIcon}><FileText size={19} /></span>

                <div className={styles.documentInfo}>
                  <button
                    type="button"
                    className={styles.documentName}
                    disabled={busy}
                    onClick={() => onPreview(document.filename)}
                  >
                    {document.filename}
                  </button>

                  <small>
                    {documentType(document)} · Added {addedDate(document.created_at)}
                  </small>
                </div>

                <span className={styles.status}>
                  {document.status || "Available"}
                </span>

                <div className={styles.actions}>
                  {document.status === "ready" && (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => setReviewFilename(document.filename)}
                    >
                      Build Atlas
                    </button>
                  )}
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => onPreview(document.filename)}
                  >
                    View
                  </button>

                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => onDelete(document.filename)}
                  >
                    Delete
                  </button>
                </div>
              </article>
            ))}
          </div>
        )}
      </main>

      {preview && (
        <div className={styles.backdrop} onClick={onClosePreview}>
          <section
            className={styles.modal}
            role="dialog"
            aria-modal="true"
            aria-labelledby="document-preview-title"
            onClick={(event) => event.stopPropagation()}
          >
            <header>
              <div>
                <p className={styles.eyebrow}>DOCUMENT PREVIEW</p>
                <h2 id="document-preview-title">{preview.title}</h2>
                <p>
                  {preview.filename} · {preview.chunk_count} indexed passages
                </p>
              </div>

              <button
                type="button"
                aria-label="Close preview"
                onClick={onClosePreview}
              >
                <X size={20} />
              </button>
            </header>

            {!!preview.unextractable_pages?.length && (
              <p className={styles.warning}>
                No text could be extracted from page(s):{" "}
                {preview.unextractable_pages.join(", ")}.
              </p>
            )}
            <Link href={`/reader?${new URLSearchParams({ file: preview.filename })}`}>
              Open reader →
            </Link>
            <pre>{preview.content}</pre>
          </section>
        </div>
      )}
      {reviewFilename && (
        <GraphReview
          filename={reviewFilename}
          workspaceId={workspace.id}
          identity={identity}
          onClose={() => setReviewFilename(null)}
        />
      )}
    </div>
  );
}
