"use client";

import type { FormEvent } from "react";
import {
  ArrowRight,
  BookOpen,
  CircleHelp,
  FileText,
  FolderOpen,
  Home,
  LogOut,
  Search,
  Share2,
  Sparkles,
} from "lucide-react";

import { BrandLogo } from "../../components/brand-logo";
import type { Identity } from "../../lib/api";
import type {
  DocumentItem,
  Message,
  Workspace,
} from "./home-controller";
import styles from "./workspace-home.module.css";
import Link from "next/link";
import { AnswerWithCitations } from "./answer-with-citations";
import { citationHref } from "../../lib/citation-link";


type Props = {
  identity: Identity;
  workspace: Workspace;
  documents: DocumentItem[];
  question: string;
  messages: Message[];
  asking: boolean;
  error: string;
  onQuestionChange: (value: string) => void;
  onAsk: (event: FormEvent<HTMLFormElement>) => void;
  onSwitch: () => void;
  onSignOut: () => void;
};

function displayName(filename: string) {
  return filename
    .replace(/^\d+_/, "")
    .replace(/\.(md|txt|pdf)$/i, "")
    .replace(/_/g, " ");
}

function greeting() {
  const hour = new Date().getHours();

  if (hour < 12) return "Good morning.";
  if (hour < 18) return "Good afternoon.";
  return "Good evening.";
}

export function WorkspaceHome({
  identity,
  workspace,
  documents,
  question,
  messages,
  asking,
  error,
  onQuestionChange,
  onAsk,
  onSwitch,
  onSignOut,
}: Props) {
  const recent = [...documents]
    .sort((a, b) => {
      const first = a.created_at ? Date.parse(a.created_at) : 0;
      const second = b.created_at ? Date.parse(b.created_at) : 0;
      return (Number.isFinite(second) ? second : 0)
        - (Number.isFinite(first) ? first : 0);
    })
    .slice(0, 3);

  return (
    <div className={styles.shell}>
      <aside className={styles.sidebar}>
        <div className={styles.brand}>
          <BrandLogo />
        </div>

        <div className={styles.workspaceLabel}>
          WORKSPACE
          <strong>{workspace.name}</strong>
        </div>

        <nav className={styles.navigation} aria-label="Workspace">
          <div className={`${styles.navItem} ${styles.active}`}>
            <Home size={17} /> Home
          </div>

          <Link className={styles.navItem} href="/library">
            <FileText size={17} /> My Library
          </Link>

          <div className={styles.navItem} aria-disabled="true">
            <FolderOpen size={17} /> Collections
          </div>

          <div className={styles.navItem} aria-disabled="true">
            <Share2 size={17} /> Knowledge Graph
          </div>

          <Link className={styles.navItem} href="/chat">
            <CircleHelp size={17} /> Ask KnowSphere
          </Link>
        </nav>

        <div className={styles.sidebarBottom}>
          <div className={styles.avatar}>
            {identity.email.charAt(0).toUpperCase()}
          </div>

          <div className={styles.account}>
            <strong>{identity.email}</strong>
            <button type="button" onClick={onSwitch}>
              Switch workspace
            </button>
          </div>

          <button
            type="button"
            className={styles.iconButton}
            aria-label="Sign out"
            onClick={onSignOut}
          >
            <LogOut size={17} />
          </button>
        </div>
      </aside>

      <main className={styles.main}>
        <div className={styles.topbar}>
          <span>{workspace.name}</span>
          <button type="button" onClick={onSwitch}>
            Switch workspace
          </button>
        </div>

        <div className={styles.content}>
          <div className={styles.mobileBrand}>
            <BrandLogo />
          </div>

          <section className={styles.heading}>
            <span className={styles.eyebrow}>YOUR KNOWLEDGE WORKSPACE</span>
            <h1>
              {greeting()}
              <br />
              <em>What are we exploring today?</em>
            </h1>
          </section>

          {error && (
            <div className={styles.error} role="alert">
              {error}
            </div>
          )}

          <form id="ask" className={styles.askBox} onSubmit={onAsk}>
            <div className={styles.askInput}>
              <span className={styles.askIcon}>
                <Search size={18} />
              </span>

              <input
                aria-label="Ask anything about your knowledge"
                value={question}
                onChange={(event) => onQuestionChange(event.target.value)}
                placeholder="Ask anything about your knowledge..."
                maxLength={2000}
              />

              <button
                type="submit"
                aria-label="Send question"
                disabled={asking || !question.trim()}
              >
                <ArrowRight size={18} />
              </button>
            </div>

            <div className={styles.askFooter}>
              <span><Sparkles size={13} /> Ask your documents</span>
              {asking && <span role="status">Finding an answer...</span>}
            </div>
          </form>

          {messages.length > 0 && (
            <section className={styles.answers}>
              {messages.map((message, index) => (
                <article className={styles.answerCard} key={index}>
                  <p className={styles.question}>{message.question}</p>
                  <p className={styles.answer}>
                    <AnswerWithCitations
                      answer={message.answer.answer}
                      sources={message.answer.sources}
                    />
                  </p>

                  {message.answer.citation_warning && (
                    <p className={styles.warning}>
                      {message.answer.citation_warning}
                    </p>
                  )}

                  {message.answer.sources.length > 0 && (
                    <details>
                      <summary>
                        Sources ({message.answer.sources.length})
                      </summary>

                      {message.answer.sources.map((source) => (
                        <div
                          className={styles.source}
                          key={`${source.label}-${source.filename}`}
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
                          {citationHref(source) && (
                            <Link href={citationHref(source)!}>Open passage →</Link>
                          )}
                        </div>
                      ))}
                    </details>
                  )}
                </article>
              ))}
            </section>
          )}

          <section className={styles.section}>
            <div className={styles.sectionHeader}>
              <div>
                <h2>Recently added</h2>
                <p>Your latest documents in this workspace.</p>
              </div>

              <span>{documents.length} documents</span>
            </div>

            {recent.length === 0 ? (
              <div className={styles.empty}>
                No documents yet. Your library will appear here once you
                upload them.
              </div>
            ) : (
              <div className={styles.documentGrid}>
                {recent.map((document) => (
                  <article className={styles.documentCard} key={document.filename}>
                    <span className={styles.documentIcon}>
                      <FileText size={18} />
                    </span>

                    <div>
                      <strong>{displayName(document.filename)}</strong>
                      <small>{document.filename}</small>
                      <small>
                        {document.file_type || "Document"}
                        {document.status ? ` · ${document.status}` : ""}
                      </small>
                    </div>
                  </article>
                ))}
              </div>
            )}
          </section>

          <section className={styles.section}>
            <div className={styles.sectionHeader}>
              <div>
                <h2>Your collections</h2>
                <p>Bring related knowledge together.</p>
              </div>
            </div>

            <div className={styles.collectionEmpty}>
              <BookOpen size={20} />
              <div>
                <strong>Collections are being built</strong>
                <p>They’ll appear here when the feature is available.</p>
              </div>
            </div>
          </section>
        </div>
      </main>

      <nav className={styles.mobileNav} aria-label="Mobile navigation">
        <a href="#top"><Home size={18} /><span>Home</span></a>
        <Link href="/library">
          <FileText size={18} /><span>Library</span>
        </Link>
        <span aria-disabled="true"><Share2 size={18} /><span>Graph</span></span>
        <a href="#ask"><CircleHelp size={18} /><span>Ask</span></a>
      </nav>
    </div>
  );
}