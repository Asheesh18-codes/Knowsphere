"use client";

import Link from "next/link";
import { useEffect, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";

import { BrandLogo } from "../../components/brand-logo";
import { AnswerWithCitations } from "../home/answer-with-citations";
import type { Source, Workspace } from "../home/home-controller";
import { api, ApiError, type Identity } from "../../lib/api";
import { citationHref } from "../../lib/citation-link";

import styles from "./chat.module.css";

type Conversation = {
  id: string;
  title: string;
};

type ChatMessage = {
  id: string;
  role: "user" | "assistant";
  content: string;
  sources: Source[] | null;
  citation_warning: string | null;
  status: string | null;
};

type ConversationDetail = Conversation & {
  draft_question: string | null;
  messages: ChatMessage[];
};

export function ChatController() {
  const router = useRouter();

  const [identity, setIdentity] = useState<Identity | null>(null);
  const [workspace, setWorkspace] = useState<Workspace | null>(null);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [selected, setSelected] = useState<ConversationDetail | null>(null);
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(true);
  const [opening, setOpening] = useState(false);
  const [asking, setAsking] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;

    async function load() {
      const workspaceId = sessionStorage.getItem(
        "knowsphere-workspace-id",
      );

      if (!workspaceId) {
        router.replace("/workspaces");
        return;
      }

      try {
        const user = await api<Identity>("/auth/me");

        const workspaceResult = await api<{ workspaces: Workspace[] }>(
          "/workspaces",
        );

        const currentWorkspace = workspaceResult.workspaces.find(
          (item) => item.id === workspaceId,
        );

        if (!currentWorkspace) {
          sessionStorage.removeItem("knowsphere-workspace-id");
          router.replace("/workspaces");
          return;
        }

        const history = await api<{ conversations: Conversation[] }>(
          "/conversations",
          {},
          null,
          workspaceId,
        );

        if (!active) return;

        setIdentity(user);
        setWorkspace(currentWorkspace);
        setConversations(history.conversations);
      } catch (caught) {
        if (!active) return;

        if (caught instanceof ApiError && caught.status === 401) {
          router.replace("/login");
          return;
        }

        setError("Could not load your conversations.");
      } finally {
        if (active) setLoading(false);
      }
    }

    void load();

    return () => {
      active = false;
    };
  }, [router]);

  async function refreshList(workspaceId: string) {
    const result = await api<{ conversations: Conversation[] }>(
      "/conversations",
      {},
      null,
      workspaceId,
    );

    setConversations(result.conversations);
  }

  async function openConversation(id: string) {
    if (!workspace || asking || opening) return;

    setOpening(true);
    setError("");

    try {
      const detail = await api<ConversationDetail>(
        `/conversations/${id}`,
        {},
        null,
        workspace.id,
      );

      setSelected(detail);
      setQuestion(detail.draft_question ?? "");
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 401) {
        router.replace("/login");
        return;
      }

      setError("Could not open this conversation.");
    } finally {
      setOpening(false);
    }
  }

  function startNewConversation() {
    if (asking || opening) return;

    setSelected(null);
    setQuestion("");
    setError("");
  }

  async function ask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    if (!identity || !workspace || asking || opening) return;

    const submittedQuestion = question.trim();

    if (!submittedQuestion) return;

    setAsking(true);
    setError("");

    let conversationId = selected?.id;

    try {
      if (!conversationId) {
        const created = await api<Conversation>(
          "/conversations",
          { method: "POST" },
          identity,
          workspace.id,
        );

        conversationId = created.id;

        setSelected({
          ...created,
          draft_question: null,
          messages: [],
        });
      }

      await api(
        `/conversations/${conversationId}/ask`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            question: submittedQuestion,
            top_k: 5,
          }),
        },
        identity,
        workspace.id,
      );

      // The answer was saved. Clear the composer before refreshing so a
      // refresh failure doesn't look like the question failed to send.
      setQuestion("");

      try {
        const detail = await api<ConversationDetail>(
          `/conversations/${conversationId}`,
          {},
          null,
          workspace.id,
        );

        setSelected(detail);
        await refreshList(workspace.id);
      } catch {
        setError(
          "Your answer was saved, but the conversation could not refresh. Open it again from the sidebar.",
        );

        try {
          await refreshList(workspace.id);
        } catch {
          // The existing conversation remains selected.
        }
      }
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 401) {
        router.replace("/login");
        return;
      }

      // Keep the question in the composer so it can be recovered.
      if (caught instanceof ApiError && caught.status === 409) {
        setError(
          "This conversation or a source changed. Reopen the conversation and check its latest state before retrying.",
        );
      } else {
        setError(
          caught instanceof Error
            ? caught.message
            : "Could not get an answer. Your question is still in the composer.",
        );
      }

      try {
        await refreshList(workspace.id);
      } catch {
        // Preserve the original error and the question.
      }
    } finally {
      setAsking(false);
    }
  }

  if (loading) {
    return <main className={styles.loading}>Loading your workspace...</main>;
  }

  if (!workspace || !identity) {
    return (
      <main className={styles.loading}>
        <p role="alert">{error || "Could not load the workspace."}</p>
        <Link href="/workspaces">Choose a workspace</Link>
      </main>
    );
  }

  return (
    <div className={styles.shell}>
      <aside className={styles.sidebar}>
        <div className={styles.logo}>
          <BrandLogo />
        </div>

        <p className={styles.workspaceLabel}>WORKSPACE</p>
        <strong className={styles.workspaceName}>{workspace.name}</strong>

        <nav className={styles.navigation} aria-label="Workspace">
          <Link href="/home">Home</Link>
          <Link href="/library">My Library</Link>
          <Link href="/chat" aria-current="page">
            Ask KnowSphere
          </Link>
        </nav>

        <button
          type="button"
          className={styles.newChat}
          onClick={startNewConversation}
          disabled={asking || opening}
        >
          + New conversation
        </button>

        <p className={styles.historyHeading}>CONVERSATIONS</p>

        <div className={styles.history}>
          {conversations.length === 0 && (
            <p className={styles.muted}>No conversations yet.</p>
          )}

          {conversations.map((conversation) => (
            <button
              key={conversation.id}
              type="button"
              className={
                selected?.id === conversation.id
                  ? styles.selectedConversation
                  : styles.conversation
              }
              onClick={() => void openConversation(conversation.id)}
              disabled={asking || opening}
            >
              {conversation.title}
            </button>
          ))}
        </div>

        <Link href="/workspaces" className={styles.switchWorkspace}>
          Switch workspace
        </Link>
      </aside>

      <main className={styles.main}>
        <header className={styles.header}>
          <div>
            <p className={styles.eyebrow}>YOUR KNOWLEDGE, CONNECTED</p>
            <h1>Ask KnowSphere</h1>
          </div>

          <span className={styles.workspaceBadge}>{workspace.name}</span>
        </header>

        <section className={styles.conversationArea} aria-live="polite">
          {!selected && !asking && (
            <div className={styles.empty}>
              <span className={styles.sparkle}>✦</span>
              <h2>What are you curious about?</h2>
              <p>
                Ask a question about the documents in your workspace.
              </p>
            </div>
          )}

          {selected?.messages.map((message) => {
            const sources = message.sources ?? [];

            return (
              <article
                key={message.id}
                className={
                  message.role === "user"
                    ? styles.userMessage
                    : styles.assistantMessage
                }
              >
                <p className={styles.messageLabel}>
                  {message.role === "user" ? "You" : "KnowSphere"}
                </p>

                <div className={styles.messageText}>
                  {message.role === "assistant" ? (
                    <AnswerWithCitations
                      answer={message.content}
                      sources={sources}
                    />
                  ) : (
                    message.content
                  )}
                </div>

                {message.status === "insufficient_evidence" && (
                  <p className={styles.notice}>
                    There wasn’t enough evidence in the selected documents.
                  </p>
                )}

                {message.status === "clarification_needed" && (
                  <p className={styles.notice}>
                    Add more detail to help narrow down your question.
                  </p>
                )}

                {message.citation_warning && (
                  <p className={styles.notice}>
                    {message.citation_warning}
                  </p>
                )}

                {sources.length > 0 && (
                  <details className={styles.sources}>
                    <summary>Sources ({sources.length})</summary>

                    {sources.map((source, index) => {
                      const href = citationHref(source);

                      return (
                        <div
                          className={styles.source}
                          key={`${source.label}-${index}`}
                        >
                          <strong>
                            {source.label} · {source.filename}
                            {source.page_number
                              ? ` · Page ${source.page_number}`
                              : ""}
                          </strong>

                          {source.heading && <small>{source.heading}</small>}

                          <p>
                            {source.deleted
                              ? "This source passage was deleted."
                              : source.text}
                          </p>

                          {href && <Link href={href}>Open passage →</Link>}
                        </div>
                      );
                    })}
                  </details>
                )}
              </article>
            );
          })}

          {opening && <p role="status">Opening conversation...</p>}
          {asking && <p role="status">Finding an answer...</p>}
        </section>

        <div className={styles.composerArea}>
          {error && (
            <p className={styles.error} role="alert">
              {error}
            </p>
          )}

          <form className={styles.composer} onSubmit={ask}>
            <label htmlFor="chat-question" className={styles.visuallyHidden}>
              Ask a question
            </label>

            <textarea
              id="chat-question"
              value={question}
              onChange={(event) => setQuestion(event.target.value)}
              placeholder="Ask anything about your knowledge..."
              maxLength={2000}
              rows={2}
              disabled={asking || opening}
            />

            <button
              type="submit"
              disabled={!question.trim() || asking || opening}
            >
              {asking ? "Thinking..." : "Ask →"}
            </button>
          </form>

          <p className={styles.composerHint}>
            Answers are based on the documents in this workspace.
          </p>
        </div>
      </main>
    </div>
  );
}