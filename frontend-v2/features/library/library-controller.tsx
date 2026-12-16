"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { api, ApiError, type Identity } from "../../lib/api";
import { validateUpload } from "../../lib/upload-validation";
import { LibraryView } from "./library-view";

export type LibraryDocument = {
  filename: string;
  file_type: string;
  created_at: string | null;
  status: string;
  size_bytes: number | null;
};

export type DocumentPreview = {
  filename: string;
  title: string;
  content: string;
  chunk_count: number;
  unextractable_pages?: number[] | null;
};

type Workspace = {
  id: string;
  name: string;
};

type UploadState =
  | "idle"
  | "checking"
  | "selected"
  | "uploading"
  | "failed"
  | "uncertain";

export function LibraryController() {
  const router = useRouter();

  const [identity, setIdentity] = useState<Identity | null>(null);
  const [workspace, setWorkspace] = useState<Workspace | null>(null);
  const [documents, setDocuments] = useState<LibraryDocument[]>([]);
  const [preview, setPreview] = useState<DocumentPreview | null>(null);

  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const [file, setFile] = useState<File | null>(null);
  const [uploadState, setUploadState] = useState<UploadState>("idle");
  const [uploadMessage, setUploadMessage] = useState("");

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

        const library = await api<{ documents: LibraryDocument[] }>(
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
            : "Could not load your library.",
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

  async function refresh() {
    if (!workspace) return false;

    try {
      const result = await api<{ documents: LibraryDocument[] }>(
        "/documents",
        {},
        null,
        workspace.id,
      );

      setDocuments(result.documents);
      return true;
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 401) {
        router.replace("/login");
      } else {
        setError(
          caught instanceof Error
            ? caught.message
            : "Could not refresh the library.",
        );
      }

      return false;
    }
  }

  async function chooseFile(selected: File) {
    if (uploadState === "uploading" || uploadState === "checking") {
      return;
    }

    setFile(selected);
    setUploadState("checking");
    setUploadMessage("Checking the file...");
    setError("");
    setNotice("");

    const problem = await validateUpload(selected);

    if (problem) {
      setUploadState("failed");
      setUploadMessage(problem);
    } else {
      setUploadState("selected");
      setUploadMessage("Ready to upload and index.");
    }
  }

  async function upload() {
    if (!file || !identity || !workspace || uploadState !== "selected") {
      return;
    }

    setUploadState("uploading");
    setUploadMessage("Uploading and indexing your document...");

    try {
      const body = new FormData();
      body.append("file", file);

      const result = await api<{
        filename: string;
        chunks_added: number;
        unextractable_pages?: number[] | null;
      }>(
        "/documents/upload",
        { method: "POST", body },
        identity,
        workspace.id,
      );

      const refreshed = await refresh();
      const missingPages = result.unextractable_pages ?? [];

      setFile(null);
      setUploadState("idle");

      setNotice(
        `${result.filename} was indexed with ${result.chunks_added} passages.` +
          (missingPages.length
            ? ` No text could be extracted from page(s): ${missingPages.join(", ")}.`
            : "") +
          (refreshed
            ? ""
            : " The library could not refresh; try refreshing it again."),
      );
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 401) {
        router.replace("/login");
        return;
      }

      if (
        caught instanceof ApiError &&
        caught.status >= 400 &&
        caught.status < 500 &&
        caught.status !== 408
      ) {
        setUploadState("failed");
        setUploadMessage(caught.message);
      } else {
        setUploadState("uncertain");
        setUploadMessage(
          "The upload result is unknown. Refresh the library and check for the document before trying again.",
        );
      }
    }
  }

  async function openDocument(filename: string) {
    if (!workspace || busy) return;

    setBusy(true);
    setError("");

    try {
      const result = await api<DocumentPreview>(
        `/documents/${encodeURIComponent(filename)}`,
        {},
        null,
        workspace.id,
      );

      setPreview(result);
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 401) {
        router.replace("/login");
      } else {
        setError(
          caught instanceof Error
            ? caught.message
            : "Could not preview this document.",
        );
      }
    } finally {
      setBusy(false);
    }
  }

  async function removeDocument(filename: string) {
    if (!workspace || !identity || busy) return;

    if (
      !window.confirm(
        `Delete ${filename}? Existing answers remain, but its source passages will be marked as deleted.`,
      )
    ) {
      return;
    }

    setBusy(true);
    setError("");
    setNotice("");

    try {
      await api(
        `/documents/${encodeURIComponent(filename)}`,
        { method: "DELETE" },
        identity,
        workspace.id,
      );

      if (preview?.filename === filename) setPreview(null);

      const refreshed = await refresh();

      setNotice(
        refreshed
          ? `${filename} was deleted.`
          : `${filename} was deleted, but the library could not refresh.`,
      );
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 401) {
        router.replace("/login");
      } else if (
        caught instanceof ApiError &&
        caught.status >= 400 &&
        caught.status < 500 &&
        caught.status !== 408
      ) {
        setError(caught.message);
      } else {
        setError(
          "The deletion result is unknown. Refresh the library before trying again.",
        );
      }
    } finally {
      setBusy(false);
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
    return <main style={{ padding: 32 }}>Loading your library...</main>;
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
    <LibraryView
      identity={identity}
      workspace={workspace}
      documents={documents}
      preview={preview}
      busy={busy}
      error={error}
      notice={notice}
      file={file}
      uploadState={uploadState}
      uploadMessage={uploadMessage}
      onChooseFile={(selected) => void chooseFile(selected)}
      onUpload={() => void upload()}
      onRefresh={() => void refresh()}
      onPreview={(filename) => void openDocument(filename)}
      onClosePreview={() => setPreview(null)}
      onDelete={(filename) => void removeDocument(filename)}
      onDismissUpload={() => {
        setFile(null);
        setUploadState("idle");
        setUploadMessage("");
      }}
      onSwitch={() => router.push("/workspaces")}
      onSignOut={() => void signOut()}
    />
  );
}