import { AlertTriangle, ArrowUpRight, Package } from 'lucide-react';
import type { TaskResourceRequirement } from '../../types/domain';

export function parseUtcIso(iso: string): Date {
  const trimmed = (iso || '').trim();
  const hasTz = /Z$|[+-]\d{2}:?\d{2}$/i.test(trimmed);
  return new Date(hasTz ? trimmed : `${trimmed}Z`);
}

export function formatCountdown(targetIso: string, nowMs: number): string {
  const diffMs = parseUtcIso(targetIso).getTime() - nowMs;
  if (diffMs <= 0) return 'Klar nå';
  const totalMins = Math.ceil(diffMs / 60000);
  if (totalMins < 60) return `klar om ${totalMins} min`;
  const hours = Math.floor(totalMins / 60);
  const mins = totalMins % 60;
  if (hours < 24) return mins > 0 ? `klar om ${hours}t ${mins}m` : `klar om ${hours}t`;
  const days = Math.floor(hours / 24);
  const remHours = hours % 24;
  return remHours > 0 ? `klar om ${days}d ${remHours}t` : `klar om ${days}d`;
}

export function formatDueText(dueIso?: string | null): string | null {
  if (!dueIso) return null;
  const dt = parseUtcIso(dueIso);
  if (Number.isNaN(dt.getTime())) return null;
  const diffMs = dt.getTime() - Date.now();
  const diffMins = Math.round(diffMs / 60000);
  if (diffMins < 0) return `Forfalt (${Math.abs(diffMins)} min siden)`;
  if (diffMins < 60) return `Frist om ${diffMins} min`;
  const hours = Math.round(diffMins / 60);
  if (hours < 48) return `Frist om ${hours} t`;
  return `Frist ${dt.toLocaleDateString(undefined, { month: 'short', day: 'numeric' })}`;
}

export function renderTaskLocationPill(
  entity: {
    id: string;
    container_id?: string | null;
    container_name?: string | null;
    container_path?: string | null;
    asset_id?: string | null;
    asset_name?: string | null;
    asset_container_id?: string | null;
  },
  onNavigateToInventory?: (containerId: string, itemId?: string | null) => void
) {
  const targetCid = entity.container_id || entity.asset_container_id || null;
  const primaryLoc =
    entity.container_name ||
    (entity.container_path ? entity.container_path.split(' > ').pop() || null : null);
  const label = [primaryLoc, entity.asset_name].filter(Boolean).join(' • ');
  if (!label) return null;

  const fullPath = entity.container_path
    ? `${entity.container_path}${entity.asset_name ? ` • ${entity.asset_name}` : ''}`
    : label;

  if (targetCid && onNavigateToInventory) {
    return (
      <button
        type="button"
        onClick={(e) => {
          e.stopPropagation();
          onNavigateToInventory(targetCid, entity.asset_id || null);
        }}
        onDoubleClick={(e) => e.stopPropagation()}
        data-testid={`task-location-link-${entity.id}`}
        title={`Åpne i Lager & Bokser: ${fullPath}`}
        className="inline-flex items-center gap-1 px-2 py-0.5 text-[11px] font-medium rounded-md bg-sky-50 dark:bg-sky-950/50 text-sky-700 dark:text-sky-300 border border-sky-200 dark:border-sky-800 hover:bg-sky-100 dark:hover:bg-sky-900/70 transition-colors"
      >
        <Package className="w-3 h-3" />
        <span>{label}</span>
        <ArrowUpRight className="w-3 h-3 opacity-75" />
      </button>
    );
  }

  return (
    <span
      title={fullPath}
      className="inline-flex items-center gap-1 px-2 py-0.5 text-[11px] font-medium rounded-md bg-sky-50 dark:bg-sky-950/50 text-sky-700 dark:text-sky-300 border border-sky-200 dark:border-sky-800"
    >
      <Package className="w-3 h-3" />
      {label}
    </span>
  );
}

export function renderTaskLowStockBadge(entity: {
  id: string;
  has_low_stock_resources?: boolean;
  low_stock_resource_count?: number;
  resource_requirements?: TaskResourceRequirement[];
}) {
  const lowCount =
    entity.low_stock_resource_count ??
    (entity.resource_requirements || []).filter((r) => r.is_low_stock).length;
  if (!entity.has_low_stock_resources && lowCount === 0) return null;

  return (
    <span
      data-testid={`task-low-stock-badge-${entity.id}`}
      className="inline-flex items-center gap-1 px-2 py-0.5 text-[11px] font-semibold rounded-md bg-rose-50 dark:bg-rose-950/60 text-rose-700 dark:text-rose-300 border border-rose-200 dark:border-rose-800"
      title="Minst én påkrevd forbruksvare har lav beholdning eller er tom"
    >
      <AlertTriangle className="w-3 h-3" />
      <span>Lav beholdning ({lowCount})</span>
    </span>
  );
}

export function renderTaskLowStockChips(
  entity: {
    id: string;
    resource_requirements?: TaskResourceRequirement[];
  },
  onNavigateToInventory?: (containerId: string, itemId?: string | null) => void
) {
  const lowReqs = (entity.resource_requirements || []).filter((r) => r.is_low_stock);
  if (lowReqs.length === 0) return null;

  return (
    <div className="flex flex-wrap items-center gap-1.5 pt-1">
      {lowReqs.map((req) => {
        const availText =
          req.available_quantity !== null && req.available_quantity !== undefined
            ? req.available_quantity
            : 0;
        const chipLabel = `${req.resource_name || 'Forbruksvare'}: ${availText} / ${req.quantity_needed} ${req.unit || 'stk'}`;

        if (req.container_id && onNavigateToInventory) {
          return (
            <button
              key={req.id}
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                if (req.container_id) {
                  onNavigateToInventory(req.container_id, req.resource_id);
                }
              }}
              onDoubleClick={(e) => e.stopPropagation()}
              data-testid={`task-low-stock-item-${req.resource_id}`}
              title={`Vis beholdning i ${req.container_name || 'lager'}`}
              className="inline-flex items-center gap-1 px-2 py-0.5 text-[11px] font-medium rounded-md bg-amber-50 dark:bg-amber-950/60 text-amber-800 dark:text-amber-200 border border-amber-200 dark:border-amber-800 hover:bg-amber-100 dark:hover:bg-amber-900/60 transition-colors"
            >
              <AlertTriangle className="w-3 h-3 text-amber-600 dark:text-amber-400" />
              <span>{chipLabel}</span>
              <ArrowUpRight className="w-3 h-3 opacity-75" />
            </button>
          );
        }

        return (
          <span
            key={req.id}
            className="inline-flex items-center gap-1 px-2 py-0.5 text-[11px] font-medium rounded-md bg-amber-50 dark:bg-amber-950/60 text-amber-800 dark:text-amber-200 border border-amber-200 dark:border-amber-800"
          >
            <AlertTriangle className="w-3 h-3 text-amber-600 dark:text-amber-400" />
            <span>{chipLabel}</span>
          </span>
        );
      })}
    </div>
  );
}
