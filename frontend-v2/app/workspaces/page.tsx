"use client";

import { useEffect, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { Check, FolderOpen, Plus } from "lucide-react";

import { BrandLogo } from "../../components/brand-logo";
import { api, ApiError, type Identity } from "../../lib/api";
import styles from "./workspaces.module.css";

type Workspace = {
  id: string;
  name: string;
};

export default function WorkspacesPage() {
  const router = useRouter();

  const [identity, setIdentity] = useState<Identity | null>(null);
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [selected, setSelected] = useState("");
  const [name, setName] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    let active = true;

    async function load() {
      try {
        const user = await api<Identity>("/auth/me");
        const result = await api<{ workspaces: Workspace[] }>(
          "/workspaces",
        );

        if (!active) return;

        setIdentity(user);
        setWorkspaces(result.workspaces);

        const saved = sessionStorage.getItem("knowsphere-workspace-id");
        if (saved && result.workspaces.some((item) => item.id === saved)) {
          setSelected(saved);
        }
      } catch (caught) {
        if (!active) return;

        if (caught instanceof ApiError && caught.status === 401) {
          router.replace("/login");
        } else {
          setError(
            caught instanceof Error
              ? caught.message
              : "Could not load workspaces.",
          );
        }
      } finally {
        if (active) setLoading(false);
      }
    }

    void load();

    return () => {
      active = false;
    };
  }, [router]);

  function selectWorkspace(workspace: Workspace) {
    sessionStorage.setItem("knowsphere-workspace-id", workspace.id);
    setSelected(workspace.id);
    setError("");
    router.push("/home");
  }
  async function createWorkspace(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    if (!identity || !name.trim() || busy) return;

    setBusy(true);
    setError("");
    setNotice("");

    try {
      const created = await api<Workspace>(
        "/workspaces",
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ name: name.trim() }),
        },
        identity,
      );

      setWorkspaces((items) => [...items, created]);
      setName("");
      selectWorkspace(created);
    } catch (caught) {
      setError(
        caught instanceof Error
          ? caught.message
          : "Could not create workspace.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function signOut() {
    if (!identity || busy) return;

    setBusy(true);
    setError("");

    try {
      await api("/auth/logout", { method: "POST" }, identity);
      sessionStorage.removeItem("knowsphere-workspace-id");
      router.replace("/login");
    } catch (caught) {
      setError(
        caught instanceof Error
          ? caught.message
          : "Could not sign out.",
      );
      setBusy(false);
    }
  }

  return (
    <main className={styles.page}>
      <header className={styles.header}>
        <BrandLogo />

        {identity && (
          <button type="button" onClick={() => void signOut()} disabled={busy}>
            Sign out
          </button>
        )}
      </header>

      <section className={styles.layout}>
        <div className={styles.content}>
          <p className={styles.eyebrow}>YOUR KNOWLEDGE SPACES</p>
          <h1>Select a workspace.</h1>
          <p className={styles.subtitle}>
            Switch between your knowledge spaces.
          </p>

          {error && <p className={styles.error} role="alert">{error}</p>}
          {notice && <p className={styles.notice} role="status">{notice}</p>}

          {loading ? (
            <p>Loading workspaces…</p>
          ) : (
            <div className={styles.list}>
              {workspaces.length === 0 && (
                <p className={styles.empty}>No workspaces yet.</p>
              )}

              {workspaces.map((workspace) => (
                <button
                  key={workspace.id}
                  type="button"
                  className={styles.workspace}
                  onClick={() => selectWorkspace(workspace)}
                >
                  <span className={styles.workspaceIcon}>
                    <FolderOpen size={18} />
                  </span>

                  <span className={styles.workspaceText}>
                    <strong>{workspace.name}</strong>
                    <small>Private workspace</small>
                  </span>

                  {selected === workspace.id && (
                    <Check size={18} aria-label="Selected" />
                  )}
                </button>
              ))}
            </div>
          )}

          <form onSubmit={createWorkspace} className={styles.createForm}>
            <label htmlFor="workspace-name">Create a new workspace</label>

            <div>
              <input
                id="workspace-name"
                value={name}
                onChange={(event) => setName(event.target.value)}
                placeholder="Workspace name"
                maxLength={100}
                required
              />

              <button type="submit" disabled={busy || !name.trim()}>
                <Plus size={17} />
                Create
              </button>
            </div>
          </form>
        </div>

        <div className={styles.art} aria-hidden="true">
          <div className={styles.planet} />
          <div className={styles.orbitOne} />
          <div className={styles.orbitTwo} />
          <span className={styles.nodeOne} />
          <span className={styles.nodeTwo} />
        </div>
      </section>
    </main>
  );
}