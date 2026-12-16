"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";

import { api, ApiError } from "../../lib/api";
import {
  findPassage,
  type CitationPassage,
} from "./find-passage";
import styles from "./reader.module.css";

type DocumentPreview = {
  filename: string;
  title: string;
  content: string;
  chunk_count?: number;
  unextractable_pages?: number[] | null;
};

type CitationResponse = DocumentPreview & {
  citation: CitationPassage;
};

export function Reader() {
  const searchParams = useSearchParams();

  const filename = searchParams.get("file") ?? "";
  const documentId = searchParams.get("documentId");
  const chunkId = searchParams.get("chunk");

  const [document, setDocument] = useState<DocumentPreview | null>(null);
  const [citation, setCitation] = useState<CitationPassage | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const highlightRef = useRef<HTMLElement | null>(null);

  const match = useMemo(() => {
    if (!document || !citation) return null;

    return findPassage(document.content, document.filename, citation);
  }, [document, citation]);

  useEffect(() => {
    let active = true;

    async function loadDocument() {
      setLoading(true);
      setError("");
      setDocument(null);
      setCitation(null);

      const workspaceId = sessionStorage.getItem(
        "knowsphere-workspace-id",
      );

      if (!filename) {
        setError("No document was selected.");
        setLoading(false);
        return;
      }

      if (!workspaceId) {
        setError("Select a workspace before opening a document.");
        setLoading(false);
        return;
      }

      if ((documentId && !chunkId) || (!documentId && chunkId)) {
        setError("This citation link is incomplete.");
        setLoading(false);
        return;
      }

      try {
        if (documentId && chunkId) {
          const params = new URLSearchParams({
            document_id: documentId,
          });

          const result = await api<CitationResponse>(
            `/documents/${encodeURIComponent(filename)}/citation/${encodeURIComponent(chunkId)}?${params}`,
            {},
            null,
            workspaceId,
          );

          if (active) {
            setDocument(result);
            setCitation(result.citation);
          }
        } else {
          const result = await api<DocumentPreview>(
            `/documents/${encodeURIComponent(filename)}`,
            {},
            null,
            workspaceId,
          );

          if (active) {
            setDocument(result);
          }
        }
      } catch (caught) {
        if (!active) return;

        if (caught instanceof ApiError && caught.status === 401) {
          setError("Your session has expired. Please sign in again.");
        } else if (caught instanceof ApiError && caught.status === 404) {
          setError(
            documentId
              ? "This citation source is no longer available."
              : "This document is no longer available in this workspace.",
          );
        } else {
          setError("Could not load this document. Please try again.");
        }
      } finally {
        if (active) {
          setLoading(false);
        }
      }
    }

    void loadDocument();

    return () => {
      active = false;
    };
  }, [filename, documentId, chunkId]);

  useEffect(() => {
    if (!match || !highlightRef.current) return;

    const reduceMotion = window.matchMedia(
      "(prefers-reduced-motion: reduce)",
    ).matches;

    highlightRef.current.scrollIntoView({
      behavior: reduceMotion ? "auto" : "smooth",
      block: "center",
    });
  }, [match]);

  return (
    <main className={styles.reader}>
      <header className={styles.topbar}>
        <Link href="/library" className={styles.back}>
          ← Back to library
        </Link>
        <span className={styles.brand}>KnowSphere</span>
      </header>

      <div className={styles.layout}>
        <article className={styles.paper}>
          {loading && <p>Loading document...</p>}

          {error && (
            <p className={styles.error} role="alert">
              {error}
            </p>
          )}

          {document && (
            <>
              <p className={styles.eyebrow}>DOCUMENT READER</p>
              <h1>{document.title}</h1>

              <p className={styles.metadata}>
                {document.filename}
                {document.chunk_count !== undefined &&
                  ` · ${document.chunk_count} indexed passages`}
              </p>

              {!!document.unextractable_pages?.length && (
                <p className={styles.warning}>
                  Text could not be extracted from page(s):{" "}
                  {document.unextractable_pages.join(", ")}.
                </p>
              )}

              {citation && !match && (
                <p className={styles.warning} role="status">
                  The cited passage could not be located uniquely in the
                  document. You can still read the passage in the source
                  panel.
                </p>
              )}

              <div className={styles.divider} />

              <pre className={styles.content}>
                {match ? (
                  <>
                    {document.content.slice(0, match.start)}
                    <mark ref={highlightRef} className={styles.highlight}>
                      {document.content.slice(match.start, match.end)}
                    </mark>
                    {document.content.slice(match.end)}
                  </>
                ) : (
                  document.content
                )}
              </pre>
            </>
          )}
        </article>

        <aside className={styles.sidebar}>
          <p className={styles.eyebrow}>SOURCE</p>

          {citation ? (
            <>
              <h2>Cited passage</h2>

              {citation.heading && <p>{citation.heading}</p>}

              {citation.page_number && (
                <p>Page {citation.page_number}</p>
              )}

              <p>{citation.text}</p>
            </>
          ) : (
            <>
              <h2>Read with context.</h2>
              <p>
                Open a source from a KnowSphere answer to explore the
                passage behind it.
              </p>
            </>
          )}
        </aside>
      </div>
    </main>
  );
}