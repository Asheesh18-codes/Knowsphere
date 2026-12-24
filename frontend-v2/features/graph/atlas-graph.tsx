"use client";

import { useEffect, useMemo, useRef, useState } from "react";

import type { AtlasEdge, AtlasNode } from "./atlas-shell";
import styles from "./atlas-shell.module.css";
import { ZoomIn, ZoomOut } from "lucide-react";

type Point = {
  x: number;
  y: number;
};

type Props = {
  nodes: AtlasNode[];
  edges: AtlasEdge[];
  selectedNodeId: string | null;
  selectedEdgeId: string | null;
  onSelectNode: (id: string) => void;
  onSelectEdge: (id: string) => void;
};

const WIDTH = 800;
const HEIGHT = 500;

function createLayout(nodes: AtlasNode[], edges: AtlasEdge[]) {
  const points = new Map<string, Point>();

  if (nodes.length === 0) return points;

  // Keep the same starting positions when the graph is re-rendered.
  const ordered = [...nodes].sort((a, b) => a.id.localeCompare(b.id));

  ordered.forEach((node, index) => {
    const angle = index * 2.399963;
    const radius = nodes.length === 1
      ? 0
      : Math.min(190, 85 + Math.sqrt(index) * 45);

    points.set(node.id, {
      x: WIDTH / 2 + Math.cos(angle) * radius,
      y: HEIGHT / 2 + Math.sin(angle) * radius,
    });
  });

  for (let iteration = 0; iteration < 140; iteration += 1) {
    const forces = new Map<string, Point>();

    ordered.forEach((node) => {
      forces.set(node.id, { x: 0, y: 0 });
    });

    // Separate nearby nodes.
    for (let i = 0; i < ordered.length; i += 1) {
      for (let j = i + 1; j < ordered.length; j += 1) {
        const first = points.get(ordered[i].id)!;
        const second = points.get(ordered[j].id)!;

        const dx = first.x - second.x;
        const dy = first.y - second.y;
        const distance = Math.max(1, Math.hypot(dx, dy));
        const strength = Math.min(5, 2400 / (distance * distance));

        const fx = (dx / distance) * strength;
        const fy = (dy / distance) * strength;

        forces.get(ordered[i].id)!.x += fx;
        forces.get(ordered[i].id)!.y += fy;
        forces.get(ordered[j].id)!.x -= fx;
        forces.get(ordered[j].id)!.y -= fy;
      }
    }

    // Pull connected nodes toward a comfortable distance.
    edges.forEach((edge) => {
      const source = points.get(edge.source);
      const target = points.get(edge.target);

      if (!source || !target) return;

      const dx = target.x - source.x;
      const dy = target.y - source.y;
      const distance = Math.max(1, Math.hypot(dx, dy));
      const strength = (distance - 200) * 0.012;

      const fx = (dx / distance) * strength;
      const fy = (dy / distance) * strength;

      forces.get(edge.source)!.x += fx;
      forces.get(edge.source)!.y += fy;
      forces.get(edge.target)!.x -= fx;
      forces.get(edge.target)!.y -= fy;
    });

    ordered.forEach((node) => {
      const point = points.get(node.id)!;
      const force = forces.get(node.id)!;

      point.x = Math.max(
        75,
        Math.min(
          WIDTH - 75,
          point.x + force.x + (WIDTH / 2 - point.x) * 0.002,
        ),
      );

      point.y = Math.max(
        60,
        Math.min(
          HEIGHT - 60,
          point.y + force.y + (HEIGHT / 2 - point.y) * 0.002,
        ),
      );
    });
  }

  return points;
}

function nodeColor(type: string) {
  switch (type.toLowerCase()) {
    case "technology":
      return "#a995f5";
    case "concept":
      return "#d2c6ff";
    case "person":
      return "#e3b58c";
    case "organization":
      return "#a8c7c2";
    case "process":
      return "#b5b8f0";
    default:
      return "#c6b9e8";
  }
}

export function AtlasGraph({
  nodes,
  edges,
  selectedNodeId,
  selectedEdgeId,
  onSelectNode,
  onSelectEdge,
}: Props) {
  const [zoom, setZoom] = useState(1);
  const [viewMode, setViewMode] = useState<"global" | "local">("global");

  const svgRef = useRef<SVGSVGElement | null>(null);
  const [pan, setPan] = useState<Point>({ x: 0, y: 0 });
  const [draggedPositions, setDraggedPositions] = useState<
    Record<string, Point>
  >({});

  const interaction = useRef<{
    kind: "pan" | "node";
    nodeId?: string;
    startClientX: number;
    startClientY: number;
    startSvg: Point;
    initial: Point;
    moved: boolean;
  } | null>(null);

  const suppressNodeClick = useRef(false);

  useEffect(() => {
    const svg = svgRef.current;
    if (!svg) return;

    function handleWheel(event: WheelEvent) {
      event.preventDefault();

      setZoom((current) => {
        const factor = event.deltaY < 0 ? 1.12 : 1 / 1.12;
        return Math.max(0.6, Math.min(2.5, current * factor));
      });
    }

    svg.addEventListener("wheel", handleWheel, { passive: false });

    return () => svg.removeEventListener("wheel", handleWheel);
  }, []);

  const layoutPositions = useMemo(
    () => createLayout(nodes, edges),
    [nodes, edges],
  );

  const positions = useMemo(() => {
    const result = new Map(layoutPositions);

    for (const [id, point] of Object.entries(draggedPositions)) {
      if (result.has(id)) {
        result.set(id, point);
      }
    }

    return result;
  }, [layoutPositions, draggedPositions]);

  const connectedIds = useMemo(() => {
    const ids = new Set<string>();

    if (!selectedNodeId) return ids;

    ids.add(selectedNodeId);

    edges.forEach((edge) => {
      if (edge.source === selectedNodeId) ids.add(edge.target);
      if (edge.target === selectedNodeId) ids.add(edge.source);
    });

    return ids;
  }, [edges, selectedNodeId]);

  const visibleNodes = useMemo(() => {
    if (viewMode !== "local" || !selectedNodeId) return nodes;

    return nodes.filter((node) => connectedIds.has(node.id));
  }, [nodes, connectedIds, selectedNodeId, viewMode]);

  const visibleIds = useMemo(
    () => new Set(visibleNodes.map((node) => node.id)),
    [visibleNodes],
  );

  const visibleEdges = useMemo(
    () =>
      edges.filter(
        (edge) =>
          visibleIds.has(edge.source) && visibleIds.has(edge.target),
      ),
    [edges, visibleIds],
  );

  function toSvgPoint(clientX: number, clientY: number): Point | null {
    const svg = svgRef.current;
    const matrix = svg?.getScreenCTM();

    if (!svg || !matrix) return null;

    const point = svg.createSVGPoint();
    point.x = clientX;
    point.y = clientY;

    const transformed = point.matrixTransform(matrix.inverse());

    return {
      x: transformed.x,
      y: transformed.y,
    };
  }

  function centerNode(id: string) {
    const point = positions.get(id);
    if (!point) return;

    setPan({
      x: (WIDTH / 2 - point.x) * zoom,
      y: (HEIGHT / 2 - point.y) * zoom,
    });
  }

  function nodeName(id: string) {
    return nodes.find((node) => node.id === id)?.name ?? "Unknown";
  }

  return (
    <div className={styles.graphSurface}>
      <svg
        ref={svgRef}
        className={styles.graphSvg}
        viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
        aria-label="Interactive knowledge graph"
        onPointerDown={(event) => {
          // Only pan from empty canvas space.
          if (event.target !== event.currentTarget || event.button !== 0) {
            return;
          }

          const startSvg = toSvgPoint(event.clientX, event.clientY);
          if (!startSvg) return;

          interaction.current = {
            kind: "pan",
            startClientX: event.clientX,
            startClientY: event.clientY,
            startSvg,
            initial: pan,
            moved: false,
          };

          event.currentTarget.setPointerCapture(event.pointerId);
        }}
        onPointerMove={(event) => {
          const current = interaction.current;
          if (!current) return;

          const point = toSvgPoint(event.clientX, event.clientY);
          if (!point) return;

          const screenDistance = Math.hypot(
            event.clientX - current.startClientX,
            event.clientY - current.startClientY,
          );

          if (screenDistance > 4) {
            current.moved = true;
          }

          if (!current.moved) return;

          const dx = point.x - current.startSvg.x;
          const dy = point.y - current.startSvg.y;

          if (current.kind === "pan") {
            setPan({
              x: current.initial.x + dx,
              y: current.initial.y + dy,
            });
          } else if (current.nodeId) {
            setDraggedPositions((previous) => ({
              ...previous,
              [current.nodeId!]: {
                x: current.initial.x + dx / zoom,
                y: current.initial.y + dy / zoom,
              },
            }));
          }
        }}
        onPointerUp={() => {
          if (interaction.current?.kind === "node") {
            suppressNodeClick.current = interaction.current.moved;
          }

          interaction.current = null;
        }}
        onPointerCancel={() => {
          interaction.current = null;
          suppressNodeClick.current = false;
        }}
      >
        <g
          transform={`translate(${pan.x} ${pan.y}) translate(${WIDTH / 2} ${HEIGHT / 2}) scale(${zoom}) translate(${-WIDTH / 2} ${-HEIGHT / 2})`}
        >
          {visibleEdges.map((edge) => {
            const source = positions.get(edge.source);
            const target = positions.get(edge.target);

            if (!source || !target) return null;

            const active =
              selectedEdgeId === edge.id ||
              selectedNodeId === edge.source ||
              selectedNodeId === edge.target;

            return (
              <g
                key={edge.id}
                role="button"
                tabIndex={0}
                aria-label={`Select connection ${edge.type.replaceAll("_", " ")} between ${nodeName(edge.source)} and ${nodeName(edge.target)}`}
                aria-pressed={selectedEdgeId === edge.id}
                className={styles.graphEdgeButton}
                onClick={() => onSelectEdge(edge.id)}
                onKeyDown={(event) => {
                  if (event.key === "Enter" || event.key === " ") {
                    event.preventDefault();
                    onSelectEdge(edge.id);
                  }
                }}
              >
                <line
                  x1={source.x}
                  y1={source.y}
                  x2={target.x}
                  y2={target.y}
                  className={styles.edgeTarget}
                />

                <line
                  x1={source.x}
                  y1={source.y}
                  x2={target.x}
                  y2={target.y}
                  className={
                    active ? styles.graphEdgeActive : styles.graphEdge
                  }
                />

                {active && (
                  <text
                    x={(source.x + target.x) / 2}
                    y={(source.y + target.y) / 2 - 9}
                    textAnchor="middle"
                    className={styles.graphEdgeLabel}
                  >
                    {edge.type.replaceAll("_", " ")}
                  </text>
                )}
              </g>
            );
          })}

          {visibleNodes.map((node) => {
            const point = positions.get(node.id);

            if (!point) return null;

            const selected = node.id === selectedNodeId;
            const dimmed =
              selectedNodeId !== null && !connectedIds.has(node.id);

            return (
              <g
                key={node.id}
                role="button"
                tabIndex={0}
                aria-label={`Select ${node.name}`}
                aria-pressed={selected}
                className={styles.graphNodeButton}
                opacity={dimmed ? 0.3 : 1}
                onPointerDown={(event) => {
                  if (event.button !== 0) return;

                  event.stopPropagation();
                  suppressNodeClick.current = false;

                  const startSvg = toSvgPoint(event.clientX, event.clientY);
                  if (!startSvg) return;

                  interaction.current = {
                    kind: "node",
                    nodeId: node.id,
                    startClientX: event.clientX,
                    startClientY: event.clientY,
                    startSvg,
                    initial: point,
                    moved: false,
                  };

                  event.currentTarget.setPointerCapture(event.pointerId);
                }}
                onClick={() => {
                  if (suppressNodeClick.current) {
                    suppressNodeClick.current = false;
                    return;
                  }

                  onSelectNode(node.id);

                  if (viewMode === "local") {
                    centerNode(node.id);
                  }
                }}
                onKeyDown={(event) => {
                  if (event.key === "Enter" || event.key === " ") {
                    event.preventDefault();
                    onSelectNode(node.id);
                  }
                }}
              >
                <circle
                  cx={point.x}
                  cy={point.y}
                  r={selected ? 13 : 10}
                  style={{ fill: nodeColor(node.type) }}
                  className={
                    selected ? styles.graphNodeSelected : styles.graphNode
                  }
                />

                <text
                  x={point.x}
                  y={point.y + 30}
                  textAnchor="middle"
                  className={styles.graphNodeLabel}
                >
                  {node.name}
                </text>
              </g>
            );
          })}
        </g>
      </svg>

      <div className={styles.graphControls}>
        <button
          type="button"
          aria-label="Zoom out"
          title="Zoom out"
          onClick={() => setZoom((value) => Math.max(0.6, value - 0.2))}
        >
          <ZoomOut size={15} strokeWidth={1.5} />
        </button>

        <button
          type="button"
          aria-label="Zoom in"
          title="Zoom in"
          onClick={() => setZoom((value) => Math.min(2.5, value + 0.2))}
        >
          <ZoomIn size={15} strokeWidth={1.5} />
        </button>
      </div>

      <div className={styles.viewControls} aria-label="Graph view">
        <button
          type="button"
          aria-pressed={viewMode === "global"}
          onClick={() => {
            setViewMode("global");
            setPan({ x: 0, y: 0 });
          }}
        >
          Global
        </button>

        <button
          type="button"
          aria-pressed={viewMode === "local"}
          disabled={!selectedNodeId}
          onClick={() => {
            if (!selectedNodeId) return;

            setViewMode("local");
            centerNode(selectedNodeId);
          }}
        >
          Local
        </button>
      </div>
    </div>
  );
}