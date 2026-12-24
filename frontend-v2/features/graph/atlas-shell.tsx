"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  ArrowLeft,
  BookOpen,
  CircleHelp,
  Home,
  Network,
  Search,
} from "lucide-react";
import { citationHref } from "../../lib/citation-link";
import { AtlasGraph } from "./atlas-graph";

import { BrandLogo } from "../../components/brand-logo";
import { api, ApiError, type Identity } from "../../lib/api";
import type { Workspace } from "../home/home-controller";

import styles from "./atlas-shell.module.css";

export type AtlasSource = {
  document_id: string;
  filename: string;
  chunk_id: string;
  source_chunk_id: string;
  heading: string | null;
  page_number: number | null;
  text: string;
};

export type AtlasNode = {
  id: string;
  name: string;
  type: string;
  sources: AtlasSource[];
};

export type AtlasEdge = {
  id: string;
  source: string;
  target: string;
  type: string;
  sources: AtlasSource[];
};

export type AtlasGraphData = {
  nodes: AtlasNode[];
  edges: AtlasEdge[];
};

export function AtlasShell() {
  const router = useRouter();

  const [workspace, setWorkspace] = useState<Workspace | null>(null);
  const [graph, setGraph] = useState<AtlasGraphData>({
    nodes: [],
    edges: [],
  });

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [selectedEdgeId, setSelectedEdgeId] = useState<string | null>(null);

  useEffect(() => {
    let active = true;

    async function loadAtlas() {
      const workspaceId = sessionStorage.getItem(
        "knowsphere-workspace-id",
      );

      if (!workspaceId) {
        router.replace("/workspaces");
        return;
      }

      try {
        await api<Identity>("/auth/me");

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

        const graphResult = await api<AtlasGraphData>(
          "/graph",
          {},
          null,
          workspaceId,
        );

        if (!active) return;

        setWorkspace(selected);
        setGraph(graphResult);
      } catch (caught) {
        if (!active) return;

        if (caught instanceof ApiError && caught.status === 401) {
          router.replace("/login");
          return;
        }

        setError("The Living Atlas could not be loaded.");
      } finally {
        if (active) setLoading(false);
      }
    }

    void loadAtlas();

    return () => {
      active = false;
    };
  }, [router]);
  const selectedNode =
    graph.nodes.find((node) => node.id === selectedNodeId) ?? null;

  const selectedEdge =
    graph.edges.find((edge) => edge.id === selectedEdgeId) ?? null;

  const selectedSources = selectedEdge?.sources ?? selectedNode?.sources ?? [];

  function nodeName(id: string) {
    return graph.nodes.find((node) => node.id === id)?.name ?? "Unknown";
  }

  function clearSelection() {
    setSelectedNodeId(null);
    setSelectedEdgeId(null);
  }

  if (loading) {
    return <main className={styles.loading}>Opening your atlas...</main>;
  }

  if (!workspace) {
    return (
      <main className={styles.loading}>
        <p role="alert">{error || "Could not load your workspace."}</p>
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

        <p className={styles.sidebarLabel}>YOUR WORKSPACE</p>
        <p className={styles.workspaceName}>{workspace.name}</p>

        <nav className={styles.navigation} aria-label="Workspace">
          <Link href="/home">
            <Home size={17} /> Home
          </Link>

          <Link href="/library">
            <BookOpen size={17} /> My Library
          </Link>

          <Link href="/chat">
            <CircleHelp size={17} /> Ask KnowSphere
          </Link>

          <Link href="/graph" aria-current="page">
            <Network size={17} /> The Living Atlas
          </Link>
        </nav>

        <Link href="/workspaces" className={styles.switchWorkspace}>
          Switch workspace
        </Link>
      </aside>

      <main className={styles.main}>
        <header className={styles.header}>
          <div>
            <p className={styles.eyebrow}>
              {workspace.name} / KNOWLEDGE GRAPH
            </p>

            <h1>The Living Atlas</h1>

            <p className={styles.subtitle}>
              A living map of everything you know.
            </p>
          </div>

          <Link href="/home" className={styles.backLink}>
            <ArrowLeft size={15} />
            Workspace
          </Link>
        </header>

        <section
          className={styles.atlas}
          aria-labelledby="atlas-heading"
        >
          <div className={styles.atlasHeader}>
            <div>
              <p className={styles.atlasEyebrow}>YOUR KNOWLEDGE</p>
              <h2 id="atlas-heading">Explore your connections.</h2>
            </div>

            <span className={styles.count}>
              {graph.nodes.length} nodes · {graph.edges.length} connections
            </span>
          </div>

          <div className={styles.canvas}>
            {graph.nodes.length === 0 ? (
              <div className={styles.empty}>
                <span className={styles.emptyIcon}>
                  <Network size={22} />
                </span>

                <h3>Your atlas is ready to grow.</h3>

                <p>
                  Relationships extracted from your documents will appear
                  here.
                </p>
              </div>
            ) : (
              <AtlasGraph
                nodes={graph.nodes}
                edges={graph.edges}
                selectedNodeId={selectedNodeId}
                selectedEdgeId={selectedEdgeId}
                onSelectNode={(id) => {
                  setSelectedEdgeId(null);
                  setSelectedNodeId(id);
                }}
                onSelectEdge={(id) => {
                  setSelectedNodeId(null);
                  setSelectedEdgeId(id);
                }}
              />
            )}
          </div>

          <footer className={styles.atlasFooter}>
            <span>
              <Search size={14} />
              Explore the ideas within your documents
            </span>

            <span>KNOWSPHERE · THE LIVING ATLAS</span>
          </footer>
        </section>
        {(selectedNode || selectedEdge) && (
          <aside
            className={styles.inspector}
            aria-label="Selected graph details"
          >
            <div className={styles.inspectorHeader}>
              <div>
                <p className={styles.atlasEyebrow}>
                  {selectedEdge ? "RELATIONSHIP" : "CONCEPT"}
                </p>

                <h3>
                  {selectedEdge ? "Connection" : selectedNode?.name}
                </h3>

                {selectedNode && (
                  <p className={styles.inspectorMeta}>{selectedNode.type}</p>
                )}
              </div>

              <button
                type="button"
                onClick={clearSelection}
                aria-label="Close graph details"
              >
                ×
              </button>
            </div>

            {selectedEdge && (
              <p className={styles.relationship}>
                {nodeName(selectedEdge.source)}{" "}
                <span>{selectedEdge.type.replaceAll("_", " ")}</span>{" "}
                {nodeName(selectedEdge.target)}
              </p>
            )}

            <h4>Source passages</h4>

            {selectedSources.length === 0 && (
              <p className={styles.inspectorMeta}>No source passages available.</p>
            )}

            {selectedSources.map((source, index) => {
              const href = citationHref({
                filename: source.filename,
                document_id: source.document_id,
                // Reader links use source_chunk_id, not the database chunk UUID.
                chunk_id: source.source_chunk_id,
              });

              return (
                <article
                  className={styles.source}
                  key={`${source.chunk_id}-${index}`}
                >
                  <strong>{source.filename}</strong>

                  <small>
                    {source.heading ?? "Passage"}
                    {source.page_number ? ` · Page ${source.page_number}` : ""}
                  </small>

                  <p>{source.text}</p>

                  {href && <Link href={href}>Open passage →</Link>}
                </article>
              );
            })}
          </aside>
        )}
      </main>
    </div>
  );
}