"use client";

import { useEffect, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";

import { api, ApiError, type Identity } from "../../lib/api";
import { WorkspaceHome } from "./workspace-home";

export type Workspace = {
  id: string;
  name: string;
};

export type DocumentItem = {
  filename: string;
  file_type?: string;
  created_at?: string | null;
  status?: string;
};

export type Source = {
  label: string;
  filename: string;
  document_id?: string | null;
  chunk_id?: string | null;
  heading?: string | null;
  page_number?: number | null;
  text: string;
  deleted?: boolean;
};

export type Answer = {
  answer: string;
  status?: string;
  sources: Source[];
  citation_warning?: string | null;
};

export type Message = {
  question: string;
  answer: Answer;
};

export function HomeController() {
  const router = useRouter();

  const [identity, setIdentity] = useState<Identity | null>(null);
  const [workspace, setWorkspace] = useState<Workspace | null>(null);
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(true);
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
        const result = await api<{ workspaces: Workspace[] }>(
          "/workspaces",
        );

        const selected = result.workspaces.find(
          (item) => item.id === workspaceId,
        );

        if (!selected) {
          sessionStorage.removeItem("knowsphere-workspace-id");
          router.replace("/workspaces");
          return;
        }

        const library = await api<{ documents: DocumentItem[] }>(
          "/documents",
          {},
          null,
          workspaceId,
        );

        if (!active) return;

        setIdentity(user);
        setWorkspace(selected);
        setDocuments(library.documents);
      } catch (caught) {
        if (!active) return;

        if (caught instanceof ApiError && caught.status === 401) {
          router.replace("/login");
          return;
        }

        setError(
          caught instanceof Error
            ? caught.message
            : "Could not load your workspace.",
        );
      } finally {
        if (active) setLoading(false);
      }
    }

    void load();

    return () => {
      active = false;
    };
  }, [router]);

  async function ask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    if (!identity || !workspace || !question.trim() || asking) return;

    const submittedQuestion = question.trim();
    setAsking(true);
    setError("");

    try {
      let id = conversationId;

      if (!id) {
        const created = await api<{ id: string }>(
          "/conversations",
          { method: "POST" },
          identity,
          workspace.id,
        );

        id = created.id;
        setConversationId(id);
      }

      const answer = await api<Answer>(
        `/conversations/${id}/ask`,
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

      setMessages((items) => [
        ...items,
        { question: submittedQuestion, answer },
      ]);
      setQuestion("");
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 401) {
        router.replace("/login");
        return;
      }

      setError(
        caught instanceof Error
          ? caught.message
          : "Could not get an answer.",
      );
    } finally {
      setAsking(false);
    }
  }

  async function signOut() {
    if (!identity) return;

    try {
      await api("/auth/logout", { method: "POST" }, identity);
      sessionStorage.removeItem("knowsphere-workspace-id");
      router.replace("/login");
    } catch (caught) {
      setError(
        caught instanceof Error ? caught.message : "Could not sign out.",
      );
    }
  }

  if (loading) {
    return <main style={{ padding: 32 }}>Loading workspace…</main>;
  }

  if (!identity || !workspace) {
    return (
      <main style={{ padding: 32 }}>
        <p role="alert">{error || "Workspace unavailable."}</p>
        <button onClick={() => router.push("/workspaces")}>
          Choose a workspace
        </button>
      </main>
    );
  }

  return (
    <WorkspaceHome
      identity={identity}
      workspace={workspace}
      documents={documents}
      question={question}
      messages={messages}
      asking={asking}
      error={error}
      onQuestionChange={setQuestion}
      onAsk={ask}
      onSwitch={() => router.push("/workspaces")}
      onSignOut={() => void signOut()}
    />
  );
}