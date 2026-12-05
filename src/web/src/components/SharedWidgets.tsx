import { useState } from "react";
import { EngineApiError } from "../api";
import { EnvelopeMeta, WarningItem } from "../types";

export function ConventionChip({
  templateName,
  verified,
}: {
  templateName: string | null | undefined;
  verified: boolean | null | undefined;
}) {
  if (!templateName) {
    return <span className="chip chip-neutral">Custom conventions (no template)</span>;
  }
  return (
    <span className={`chip ${verified ? "chip-ok" : "chip-warn"}`}>
      Template: <strong>{templateName}</strong> ·{" "}
      {verified ? "VERIFIED" : "UNVERIFIED (placeholder)"}
    </span>
  );
}

export function HashChip({
  meta,
  onCopyPermalink,
}: {
  meta: Pick<EnvelopeMeta, "input_hash" | "output_hash" | "engine_version"> | null;
  onCopyPermalink: () => string;
}) {
  const [copied, setCopied] = useState(false);

  const handleCopy = () => {
    const url = onCopyPermalink();
    navigator.clipboard?.writeText(url).catch(() => {});
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  return (
    <div className="hash-bar">
      {meta && (
        <span className="mono small-text">
          in:{meta.input_hash.slice(0, 10)} · out:{meta.output_hash.slice(0, 10)} · v
          {meta.engine_version}
        </span>
      )}
      <button type="button" className="btn-secondary btn-sm" onClick={handleCopy}>
        {copied ? "Permalink copied" : "Copy Permalink"}
      </button>
    </div>
  );
}

export function AlertsPanel({
  error,
  warnings,
}: {
  error: EngineApiError | null;
  warnings: WarningItem[];
}) {
  if (!error && warnings.length === 0) return null;
  return (
    <div className="alerts-stack">
      {error && (
        <div className="alert alert-error" role="alert">
          <span className="code-tag">{error.code}</span>
          <span>{error.message}</span>
        </div>
      )}
      {warnings.map((w, idx) => (
        <div key={`${w.code}-${idx}`} className="alert alert-warn">
          <span className="code-tag">{w.code}</span>
          <span>{w.message}</span>
        </div>
      ))}
    </div>
  );
}

export interface ChartPoint {
  x: number;
  y: number;
}

export function SvgLineChart({
  title,
  xLabel,
  yLabel,
  points,
  marker,
  stroke = "#1d4ed8",
}: {
  title: string;
  xLabel: string;
  yLabel: string;
  points: ChartPoint[];
  marker?: { x: number; y: number; label: string } | null;
  stroke?: string;
}) {
  if (points.length < 2) {
    return (
      <div className="chart-box">
        <div className="chart-title">{title}</div>
        <div className="muted">Not enough points to plot.</div>
      </div>
    );
  }

  const width = 460;
  const height = 210;
  const padL = 54;
  const padR = 16;
  const padT = 16;
  const padB = 34;

  const xs = points.map((p) => p.x);
  const ys = points.map((p) => p.y);
  const minX = Math.min(...xs);
  const maxX = Math.max(...xs);
  const minY = Math.min(...ys);
  const maxY = Math.max(...ys);
  const spanX = maxX - minX || 1;
  const spanY = maxY - minY || 1;

  const sx = (x: number) => padL + ((x - minX) / spanX) * (width - padL - padR);
  const sy = (y: number) => height - padB - ((y - minY) / spanY) * (height - padT - padB);

  const dPath = points
    .map((p, idx) => `${idx === 0 ? "M" : "L"}${sx(p.x).toFixed(1)},${sy(p.y).toFixed(1)}`)
    .join(" ");

  return (
    <div className="chart-box">
      <div className="chart-title">{title}</div>
      <svg viewBox={`0 0 ${width} ${height}`} className="chart-svg" role="img" aria-label={title}>
        <line x1={padL} y1={padT} x2={padL} y2={height - padB} stroke="#cbd5e1" />
        <line x1={padL} y1={height - padB} x2={width - padR} y2={height - padB} stroke="#cbd5e1" />
        <path d={dPath} fill="none" stroke={stroke} strokeWidth={2.2} />
        {marker && (
          <g>
            <circle cx={sx(marker.x)} cy={sy(marker.y)} r={4.5} fill="#dc2626" />
            <text
              x={Math.min(sx(marker.x) + 6, width - 95)}
              y={Math.max(sy(marker.y) - 6, 14)}
              fontSize="10"
              fill="#b91c1c"
            >
              {marker.label}
            </text>
          </g>
        )}
        <text x={padL - 4} y={padT + 8} textAnchor="end" fontSize="10" fill="#475569">
          {maxY.toPrecision(4)}
        </text>
        <text x={padL - 4} y={height - padB} textAnchor="end" fontSize="10" fill="#475569">
          {minY.toPrecision(4)}
        </text>
        <text x={padL} y={height - 14} textAnchor="start" fontSize="10" fill="#475569">
          {minX.toPrecision(4)}
        </text>
        <text x={width - padR} y={height - 14} textAnchor="end" fontSize="10" fill="#475569">
          {maxX.toPrecision(4)}
        </text>
        <text x={(padL + width - padR) / 2} y={height - 2} textAnchor="middle" fontSize="10" fill="#64748b">
          {xLabel} vs {yLabel}
        </text>
      </svg>
    </div>
  );
}
