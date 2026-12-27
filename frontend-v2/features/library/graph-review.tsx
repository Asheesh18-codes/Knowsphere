"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";

import { api, type Identity } from "../../lib/api";
import styles from "./graph-review.module.css";

type Passage = {
  id: string;
  order: number;
  heading: string | null;
  page_number: number | null;
};

type Candidate = {
  id: string;
  chunk_id: string;
  passage: string;
  heading: string | null;
  page_number: number | null;
  stale: boolean;
  relationship: {
    source_name: string;
    relation_type: string;
    target_name: string;
    evidence: string;
  };
};

type DocumentInfo = {
  document_id: string;
  filename: string;
  passages: Passage[];
};

type Props = {
  filename: string;
  workspaceId: string;
  identity: Identity;
  onClose: () => void;
};

export function GraphReview({ filename, workspaceId, identity, onClose }: Props) {
  const [document, setDocument] = useState<DocumentInfo | null>(null);
  const [candidates, setCandidates] = useState<Candidate[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [results, setResults] = useState<Record<string, string>>({});
  const active = useRef(true);

  const refresh = useCallback(async (id: string) => {
    const data = await api<{ candidates: Candidate[] }>(
      `/graph/review/documents/${id}/candidates`,
      {},
      null,
      workspaceId,
    );

    if (active.current) setCandidates(data.candidates);
  }, [workspaceId]);

  useEffect(() => {
    active.current = true;

    async function load() {
      try {
        const data = await api<DocumentInfo>(
          `/graph/review/documents/${encodeURIComponent(filename)}`,
          {},
          null,
          workspaceId,
        );

        if (!active.current) return;
        setDocument(data);
        await refresh(data.document_id);
      } catch (caught) {
        if (active.current) {
          setError(
            caught instanceof Error
              ? caught.message
              : "Could not load document passages.",
          );
        }
      }
    }

    void load();

    return () => {
      active.current = false;
    };
  }, [filename, workspaceId, refresh]);

  async function extract(passages: Passage[]) {
    if (!document || busy) return;

    setBusy(true);
    setError("");
    setMessage("");
    let completed = 0;

    try {
      for (const passage of passages) {
        if (!active.current) break;

        setMessage(`Extracting passage ${completed + 1} of ${passages.length}…`);

        try {
          const result = await api<{
            extracted: number;
            new_candidates: number;
          }>(
            "/graph/review/extract",
            {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({
                document_id: document.document_id,
                chunk_id: passage.id,
              }),
            },
            identity,
            workspaceId,
          );

          if (!active.current) break;

          setResults((old) => ({
            ...old,
            [passage.id]: `${result.extracted} extracted · ${result.new_candidates} new`,
          }));
          completed += 1;
        } catch (caught) {
          if (!active.current) break;

          const detail =
            caught instanceof Error ? caught.message : "Extraction failed.";

          setResults((old) => ({ ...old, [passage.id]: `Failed: ${detail}` }));
          setError(
            `Stopped after ${completed} passage(s). Retry the failed passage when ready.`,
          );
          break;
        }
      }

      if (active.current) {
        await refresh(document.document_id);
        setMessage(
          `${completed} of ${passages.length} passage(s) processed. Review candidates below.`,
        );
      }
    } catch (caught) {
      if (active.current) {
        setError(
          caught instanceof Error ? caught.message : "Could not refresh candidates.",
        );
      }
    } finally {
      if (active.current) setBusy(false);
    }
  }

  async function decide(candidate: Candidate, decision: "approved" | "rejected") {
    if (!document || busy) return;

    setBusy(true);
    setError("");

    try {
      await api(
        `/graph/review/candidates/${candidate.id}/decision`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ decision }),
        },
        identity,
        workspaceId,
      );
      await refresh(document.document_id);
      setMessage(
        decision === "approved"
          ? "Relationship added to your atlas."
          : "Candidate dismissed.",
      );
    } catch (caught) {
      setError(
        caught instanceof Error ? caught.message : "Could not save your decision.",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className={styles.backdrop}>
      <section
        className={styles.dialog}
        role="dialog"
        aria-modal="true"
        aria-labelledby="graph-review-title"
      >
        <header className={styles.header}>
          <div>
            <p>THE LIVING ATLAS</p>
            <h2 id="graph-review-title">Review connections</h2>
            <span>{filename}</span>
          </div>

          <button
            type="button"
            onClick={onClose}
            disabled={busy}
            aria-label="Close graph review"
          >
            ×
          </button>
        </header>

        <p className={styles.intro}>
          Extracted passages are sent to Groq. Review each proposed connection
          against its source before adding it to your atlas.
        </p>

        {error && <p className={styles.error} role="alert">{error}</p>}
        {message && <p className={styles.message} role="status">{message}</p>}

        {!document ? (
          <p>Loading passages…</p>
        ) : (
          <>
            <div className={styles.row}>
              <h3>Document passages</h3>
              <button
                type="button"
                disabled={
                  busy ||
                  !document.passages.some(
                    (passage) =>
                      !results[passage.id] ||
                      results[passage.id].startsWith("Failed"),
                  )
                }
                onClick={() =>
                  void extract(
                    document.passages.filter(
                      (passage) =>
                        !results[passage.id] ||
                        results[passage.id].startsWith("Failed"),
                    ),
                  )
                }
              >
                Extract remaining passages
              </button>
            </div>

            <ul className={styles.passages}>
              {document.passages.map((passage) => (
                <li key={passage.id}>
                  <div>
                    <strong>
                      {passage.order}. {passage.heading || "Passage"}
                    </strong>
                    {passage.page_number && <span> · Page {passage.page_number}</span>}
                    {results[passage.id] && <small>{results[passage.id]}</small>}
                  </div>

                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void extract([passage])}
                  >
                    {results[passage.id]?.startsWith("Failed") ? "Retry" : "Extract"}
                  </button>
                </li>
              ))}
            </ul>

            <h3>Awaiting review ({candidates.length})</h3>
            {!candidates.length && (
              <p className={styles.muted}>No candidates awaiting review.</p>
            )}

            {candidates.map((item) => (
              <article className={styles.candidate} key={item.id}>
                <strong>
                  {item.relationship.source_name}{" "}
                  <span>{item.relationship.relation_type.replaceAll("_", " ")}</span>{" "}
                  {item.relationship.target_name}
                </strong>

                <p className={styles.muted}>
                  {item.heading || "Passage"}
                  {item.page_number ? ` · Page ${item.page_number}` : ""}
                </p>

                <p>Extracted evidence: “{item.relationship.evidence}”</p>
                <details>
                  <summary>Read full passage</summary>
                  <p className={styles.passage}>{item.passage}</p>
                </details>

                {item.stale && (
                  <p className={styles.error}>
                    The passage changed. Dismiss this candidate and extract again.
                  </p>
                )}

                <div className={styles.actions}>
                  <button
                    type="button"
                    disabled={busy || item.stale}
                    onClick={() => void decide(item, "approved")}
                  >
                    Add to Atlas
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void decide(item, "rejected")}
                  >
                    Dismiss
                  </button>
                </div>
              </article>
            ))}
          </>
        )}

        <footer>
          <Link href="/graph">Open the Living Atlas →</Link>
        </footer>
      </section>
    </div>
  );
}
