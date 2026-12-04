import React, { useEffect, useState, useCallback } from 'react';
import {
  Activity,
  Box,
  Package,
  ArrowRightLeft,
  Edit3,
  PlusCircle,
  RefreshCw,
  Layers,
  Globe,
  Clock,
  Home,
  ShieldCheck,
  ChevronLeft,
  ChevronRight,
  X,
  ListChecks,
  CheckCircle2,
  Award,
  GitBranch,
  SkipForward,
  UserCheck,
  ShoppingCart,
  PackageCheck,
  Sparkles,
  Camera,
} from 'lucide-react';
import { ActivityEvent, Container, Item } from '../types/domain';
import { fetchEvents } from '../api/containers';
import { useI18n } from '../i18n/I18nContext';

export type ActivityScope = 'root' | 'container' | 'item';

interface ActivityFeedProps {
  spaceId: string;
  selectedContainer: Container | null;
  selectedItem: Item | null;
  onClearSelectedItem: () => void;
  onSelectContainerById?: (containerId: string) => void;
  allContainers: Container[];
  refreshTrigger: number;
  onClose?: () => void;
}

function parseUtcDate(iso: string): Date {
  const trimmed = (iso || '').trim();
  // Database stores UTC timestamps; if an ISO string lacks 'Z' or a +/-HH:MM offset, treat it as UTC
  const hasTimezone = /Z$|[+-]\d{2}:?\d{2}$/i.test(trimmed);
  return new Date(hasTimezone ? trimmed : `${trimmed}Z`);
}

function formatEventTimestamp(iso: string): string {
  try {
    const date = parseUtcDate(iso);
    const now = new Date();
    const diffSec = Math.max(0, Math.floor((now.getTime() - date.getTime()) / 1000));
    if (diffSec < 60) return 'Just now';
    if (diffSec < 3600) return `${Math.floor(diffSec / 60)}m ago`;
    if (diffSec < 86400) return `${Math.floor(diffSec / 3600)}h ago`;
    return date.toLocaleString(undefined, {
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    });
  } catch {
    return iso;
  }
}

function getEventVisuals(eventType: string) {
  switch (eventType) {
    case 'CONTAINER_CREATED':
      return {
        icon: <PlusCircle className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400" />,
        badgeBg:
          'bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 border-emerald-200 dark:border-emerald-800/70',
        label: 'Container Created',
      };
    case 'CONTAINER_UPDATED':
      return {
        icon: <Edit3 className="w-3.5 h-3.5 text-amber-600 dark:text-amber-400" />,
        badgeBg:
          'bg-amber-50 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300 border-amber-200 dark:border-amber-800/70',
        label: 'Container Updated',
      };
    case 'CONTAINER_MOVED':
      return {
        icon: <ArrowRightLeft className="w-3.5 h-3.5 text-indigo-600 dark:text-indigo-400" />,
        badgeBg:
          'bg-indigo-50 dark:bg-indigo-950/60 text-indigo-700 dark:text-indigo-300 border-indigo-200 dark:border-indigo-800/70',
        label: 'Container Moved',
      };
    case 'ITEM_CREATED':
      return {
        icon: <Package className="w-3.5 h-3.5 text-blue-600 dark:text-blue-400" />,
        badgeBg:
          'bg-blue-50 dark:bg-blue-950/60 text-blue-700 dark:text-blue-300 border-blue-200 dark:border-blue-800/70',
        label: 'Item Added',
      };
    case 'ITEM_UPDATED':
      return {
        icon: <Edit3 className="w-3.5 h-3.5 text-sky-600 dark:text-sky-400" />,
        badgeBg:
          'bg-sky-50 dark:bg-sky-950/60 text-sky-700 dark:text-sky-300 border-sky-200 dark:border-sky-800/70',
        label: 'Item Edited',
      };
    case 'ITEM_MOVED':
      return {
        icon: <ArrowRightLeft className="w-3.5 h-3.5 text-purple-600 dark:text-purple-400" />,
        badgeBg:
          'bg-purple-50 dark:bg-purple-950/60 text-purple-700 dark:text-purple-300 border-purple-200 dark:border-purple-800/70',
        label: 'Item Moved',
      };
    case 'HA_IMPORT_COMPLETED':
      return {
        icon: <Home className="w-3.5 h-3.5 text-teal-600 dark:text-teal-400" />,
        badgeBg:
          'bg-teal-50 dark:bg-teal-950/60 text-teal-700 dark:text-teal-300 border-teal-200 dark:border-teal-800/70',
        label: 'HA Import',
      };
    case 'SPACE_OWNERSHIP_INITIALIZED':
    case 'SPACE_OWNERSHIP_TRANSFERRED':
      return {
        icon: <ShieldCheck className="w-3.5 h-3.5 text-slate-600 dark:text-slate-400" />,
        badgeBg:
          'bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300 border-slate-200 dark:border-slate-700',
        label: 'Space Access',
      };
    case 'TASK_DEFINITION_CREATED':
      return {
        icon: <ListChecks className="w-3.5 h-3.5 text-blue-600 dark:text-blue-400" />,
        badgeBg:
          'bg-blue-50 dark:bg-blue-950/60 text-blue-700 dark:text-blue-300 border-blue-200 dark:border-blue-800/70',
        label: 'Task Template Created',
      };
    case 'TASK_DEFINITION_UPDATED':
      return {
        icon: <Edit3 className="w-3.5 h-3.5 text-sky-600 dark:text-sky-400" />,
        badgeBg:
          'bg-sky-50 dark:bg-sky-950/60 text-sky-700 dark:text-sky-300 border-sky-200 dark:border-sky-800/70',
        label: 'Task Template Updated',
      };
    case 'TASK_FOLLOWUP_RULE_CREATED':
      return {
        icon: <GitBranch className="w-3.5 h-3.5 text-indigo-600 dark:text-indigo-400" />,
        badgeBg:
          'bg-indigo-50 dark:bg-indigo-950/60 text-indigo-700 dark:text-indigo-300 border-indigo-200 dark:border-indigo-800/70',
        label: 'Follow-up Chain Linked',
      };
    case 'TASK_INSTANCE_CREATED':
    case 'TASK_INSTANCE_PROMOTED':
      return {
        icon: <ListChecks className="w-3.5 h-3.5 text-blue-600 dark:text-blue-400" />,
        badgeBg:
          'bg-blue-50 dark:bg-blue-950/60 text-blue-700 dark:text-blue-300 border-blue-200 dark:border-blue-800/70',
        label: 'Task Ready',
      };
    case 'TASK_INSTANCE_CLAIMED':
      return {
        icon: <UserCheck className="w-3.5 h-3.5 text-teal-600 dark:text-teal-400" />,
        badgeBg:
          'bg-teal-50 dark:bg-teal-950/60 text-teal-700 dark:text-teal-300 border-teal-200 dark:border-teal-800/70',
        label: 'Task Claimed',
      };
    case 'TASK_INSTANCE_COMPLETED':
      return {
        icon: <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400" />,
        badgeBg:
          'bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 border-emerald-200 dark:border-emerald-800/70',
        label: 'Task Completed',
      };
    case 'TASK_INSTANCE_SNOOZED':
      return {
        icon: <Clock className="w-3.5 h-3.5 text-amber-600 dark:text-amber-400" />,
        badgeBg:
          'bg-amber-50 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300 border-amber-200 dark:border-amber-800/70',
        label: 'Task Snoozed',
      };
    case 'TASK_INSTANCE_SKIPPED':
      return {
        icon: <SkipForward className="w-3.5 h-3.5 text-slate-500 dark:text-slate-400" />,
        badgeBg:
          'bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300 border-slate-200 dark:border-slate-700',
        label: 'Task Skipped',
      };
    case 'REWARD_REDEEMED':
      return {
        icon: <Award className="w-3.5 h-3.5 text-purple-600 dark:text-purple-400" />,
        badgeBg:
          'bg-purple-50 dark:bg-purple-950/60 text-purple-700 dark:text-purple-300 border-purple-200 dark:border-purple-800/70',
        label: 'Reward Redeemed',
      };
    case 'TASK_CATALOG_SEEDED':
      return {
        icon: <ListChecks className="w-3.5 h-3.5 text-indigo-600 dark:text-indigo-400" />,
        badgeBg:
          'bg-indigo-50 dark:bg-indigo-950/60 text-indigo-700 dark:text-indigo-300 border-indigo-200 dark:border-indigo-800/70',
        label: 'Task Catalog Seeded',
      };
    case 'PROCUREMENT_SUGGESTED':
      return {
        icon: <Sparkles className="w-3.5 h-3.5 text-amber-600 dark:text-amber-400" />,
        badgeBg:
          'bg-amber-50 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300 border-amber-200 dark:border-amber-800/70',
        label: 'Restock Suggested',
      };
    case 'PROCUREMENT_ITEM_CREATED':
    case 'PROCUREMENT_ITEM_UPDATED':
      return {
        icon: <ShoppingCart className="w-3.5 h-3.5 text-blue-600 dark:text-blue-400" />,
        badgeBg:
          'bg-blue-50 dark:bg-blue-950/60 text-blue-700 dark:text-blue-300 border-blue-200 dark:border-blue-800/70',
        label: eventType === 'PROCUREMENT_ITEM_CREATED' ? 'Shopping Item Added' : 'Shopping Item Updated',
      };
    case 'PROCUREMENT_ITEM_RECEIVED':
    case 'SHOPPING_TRIP_COMPLETED':
      return {
        icon: <PackageCheck className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400" />,
        badgeBg:
          'bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 border-emerald-200 dark:border-emerald-800/70',
        label: eventType === 'SHOPPING_TRIP_COMPLETED' ? 'Shopping Trip Done' : 'Stock Received',
      };
    case 'ITEM_TEMPLATE_CREATED':
    case 'ITEM_TEMPLATE_UPDATED':
    case 'ITEM_TEMPLATE_DELETED':
    case 'ITEM_TEMPLATES_SEEDED':
      return {
        icon: <Layers className="w-3.5 h-3.5 text-indigo-600 dark:text-indigo-400" />,
        badgeBg:
          'bg-indigo-50 dark:bg-indigo-950/60 text-indigo-700 dark:text-indigo-300 border-indigo-200 dark:border-indigo-800/70',
        label:
          eventType === 'ITEM_TEMPLATE_CREATED'
            ? 'Template Created'
            : eventType === 'ITEM_TEMPLATE_UPDATED'
            ? 'Template Updated'
            : eventType === 'ITEM_TEMPLATE_DELETED'
            ? 'Template Deleted'
            : 'Templates Seeded',
      };
    case 'FOOD_CONSUMED':
    case 'FOOD_OPENED':
    case 'FOOD_PRECISION_UPDATED':
      return {
        icon: <CheckCircle2 className="w-3.5 h-3.5 text-lime-600 dark:text-lime-400" />,
        badgeBg:
          'bg-lime-50 dark:bg-lime-950/60 text-lime-700 dark:text-lime-300 border-lime-200 dark:border-lime-800/70',
        label:
          eventType === 'FOOD_CONSUMED'
            ? 'Food Consumed'
            : eventType === 'FOOD_OPENED'
            ? 'Food Opened'
            : 'Food Precision',
      };
    case 'FOOD_WASTED':
      return {
        icon: <Activity className="w-3.5 h-3.5 text-rose-600 dark:text-rose-400" />,
        badgeBg:
          'bg-rose-50 dark:bg-rose-950/60 text-rose-700 dark:text-rose-300 border-rose-200 dark:border-rose-800/70',
        label: 'Food Wasted',
      };
    case 'LIFECYCLE_ALERT_TASK_CREATED':
      return {
        icon: <Clock className="w-3.5 h-3.5 text-amber-600 dark:text-amber-400" />,
        badgeBg:
          'bg-amber-50 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300 border-amber-200 dark:border-amber-800/70',
        label: 'Alert Task Created',
      };
    case 'RECIPE_CREATED':
    case 'RECIPE_UPDATED':
    case 'RECIPE_DELETED':
    case 'RECIPES_SEEDED':
      return {
        icon: <Layers className="w-3.5 h-3.5 text-lime-600 dark:text-lime-400" />,
        badgeBg:
          'bg-lime-50 dark:bg-lime-950/60 text-lime-700 dark:text-lime-300 border-lime-200 dark:border-lime-800/70',
        label:
          eventType === 'RECIPE_CREATED'
            ? 'Oppskrift opprettet'
            : eventType === 'RECIPE_UPDATED'
            ? 'Oppskrift oppdatert'
            : eventType === 'RECIPE_DELETED'
            ? 'Oppskrift slettet'
            : 'Oppskrifter seedet',
      };
    case 'RECIPE_COOKED':
      return {
        icon: <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400" />,
        badgeBg:
          'bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 border-emerald-200 dark:border-emerald-800/70',
        label: 'Mat tilberedt',
      };
    case 'RECIPE_TASK_LINKED':
      return {
        icon: <ListChecks className="w-3.5 h-3.5 text-indigo-600 dark:text-indigo-400" />,
        badgeBg:
          'bg-indigo-50 dark:bg-indigo-950/60 text-indigo-700 dark:text-indigo-300 border-indigo-200 dark:border-indigo-800/70',
        label: 'Oppskrift koblet til oppgave',
      };
    case 'MEAL_PLAN_ENTRY_CREATED':
    case 'MEAL_PLAN_ENTRY_UPDATED':
    case 'MEAL_PLAN_ENTRY_DELETED':
      return {
        icon: <Clock className="w-3.5 h-3.5 text-teal-600 dark:text-teal-400" />,
        badgeBg:
          'bg-teal-50 dark:bg-teal-950/60 text-teal-700 dark:text-teal-300 border-teal-200 dark:border-teal-800/70',
        label:
          eventType === 'MEAL_PLAN_ENTRY_CREATED'
            ? 'Måltid planlagt'
            : eventType === 'MEAL_PLAN_ENTRY_UPDATED'
            ? 'Måltid oppdatert'
            : 'Måltid fjernet',
      };
    case 'MEDIA_UPLOADED':
    case 'MEDIA_DELETED':
      return {
        icon: <Camera className="w-3.5 h-3.5 text-sky-600 dark:text-sky-400" />,
        badgeBg:
          'bg-sky-50 dark:bg-sky-950/60 text-sky-700 dark:text-sky-300 border-sky-200 dark:border-sky-800/70',
        label: eventType === 'MEDIA_UPLOADED' ? 'Photo Uploaded' : 'Photo Deleted',
      };
    case 'DATA_QUALITY_QUEST_COMPLETED':
      return {
        icon: <Award className="w-3.5 h-3.5 text-amber-600 dark:text-amber-400" />,
        badgeBg:
          'bg-amber-50 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300 border-amber-200 dark:border-amber-800/70',
        label: 'Data Quality Quest',
      };
    default:
      return {
        icon: <Activity className="w-3.5 h-3.5 text-slate-500 dark:text-slate-400" />,
        badgeBg:
          'bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300 border-slate-200 dark:border-slate-700',
        label: eventType.replace(/_/g, ' '),
      };
  }
}

export const ActivityFeed: React.FC<ActivityFeedProps> = ({
  spaceId,
  selectedContainer,
  selectedItem,
  onClearSelectedItem,
  onSelectContainerById,
  allContainers,
  refreshTrigger,
  onClose,
}) => {
  const { locale, t, formatEventLabel } = useI18n();
  // Scope automatically tracks selection, but user can also manually toggle between 'root', 'container', and 'item'
  const [scope, setScope] = useState<ActivityScope>('root');
  const [events, setEvents] = useState<ActivityEvent[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Sync active scope when user selects an item or container
  useEffect(() => {
    if (selectedItem) {
      setScope('item');
      setPage(1);
    } else if (selectedContainer) {
      setScope('container');
      setPage(1);
    } else {
      setScope('root');
      setPage(1);
    }
  }, [selectedItem?.id, selectedContainer?.id]);

  const containerNameById = React.useMemo(() => {
    const map: Record<string, string> = {};
    for (const c of allContainers) {
      map[c.id] = c.name;
    }
    return map;
  }, [allContainers]);

  const resolveContainerName = useCallback(
    (id: string | null | undefined, fallbackName?: string): string => {
      if (fallbackName) return fallbackName;
      if (!id) return 'Root';
      return containerNameById[id] || `Container (${id.slice(0, 8)})`;
    },
    [containerNameById]
  );

  const loadEvents = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const effectiveContainerId =
        scope === 'container' && selectedContainer ? selectedContainer.id : null;
      const effectiveItemId = scope === 'item' && selectedItem ? selectedItem.id : null;

      const result = await fetchEvents(spaceId, {
        page,
        pageSize: 25,
        containerId: effectiveContainerId,
        itemId: effectiveItemId,
        enrich: true,
      });
      setEvents(result.events);
      setTotal(result.total);
      setTotalPages(result.total_pages);
    } catch (err: any) {
      setError(err.message || 'Failed to load activity feed');
    } finally {
      setIsLoading(false);
    }
  }, [spaceId, scope, selectedContainer, selectedItem, page]);

  useEffect(() => {
    loadEvents();
  }, [loadEvents, refreshTrigger]);

  const renderEventSummary = (ev: ActivityEvent) => {
    const p = ev.payload || {};
    switch (ev.event_type) {
      case 'CONTAINER_CREATED': {
        const name = p.name || resolveContainerName(p.container_id);
        const parentName = p.parent_id
          ? resolveContainerName(p.parent_id, p.parent_name)
          : 'Top-Level Root';
        return (
          <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
            Created container <span className="font-semibold text-slate-900 dark:text-white">{name}</span>{' '}
            in <span className="font-medium text-slate-600 dark:text-slate-300">{parentName}</span>
          </p>
        );
      }
      case 'CONTAINER_UPDATED': {
        const updates = p.updates || {};
        const name = updates.name || p.container_name || resolveContainerName(p.container_id);
        const changedKeys = Object.keys(updates);
        return (
          <div className="space-y-1">
            <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
              Updated container <span className="font-semibold text-slate-900 dark:text-white">{name}</span>
            </p>
            {changedKeys.length > 0 && (
              <div className="flex flex-wrap gap-1">
                {Object.entries(updates).map(([k, v]) => (
                  <span
                    key={k}
                    className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 border border-slate-200/70 dark:border-slate-700"
                  >
                    {k}: {String(v ?? 'none')}
                  </span>
                ))}
              </div>
            )}
          </div>
        );
      }
      case 'CONTAINER_MOVED': {
        const name =
          p.updates?.name || p.container_name || resolveContainerName(p.container_id);
        const fromName = p.old_parent_id
          ? resolveContainerName(p.old_parent_id, p.old_parent_name)
          : 'Root';
        const toName = p.new_parent_id
          ? resolveContainerName(p.new_parent_id, p.new_parent_name)
          : 'Root';
        return (
          <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
            Moved container <span className="font-semibold text-slate-900 dark:text-white">{name}</span>{' '}
            from <span className="font-medium">{fromName}</span> to{' '}
            <span className="font-medium text-blue-600 dark:text-blue-400">{toName}</span>
          </p>
        );
      }
      case 'ITEM_CREATED': {
        const itemName = p.name || `Item (${String(p.item_id || '').slice(0, 8)})`;
        const cName = resolveContainerName(p.container_id, p.container_name);
        return (
          <div className="space-y-0.5">
            <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
              Added item <span className="font-semibold text-slate-900 dark:text-white">{itemName}</span>{' '}
              ({p.quantity ?? 1} {p.unit || 'pcs'}) in{' '}
              <span className="font-medium text-slate-800 dark:text-slate-200">{cName}</span>
            </p>
          </div>
        );
      }
      case 'ITEM_UPDATED': {
        const updates = p.updates || {};
        const itemName =
          updates.name ||
          p.name ||
          (selectedItem && selectedItem.id === p.item_id ? selectedItem.name : null) ||
          `Item (${String(p.item_id || '').slice(0, 8)})`;
        return (
          <div className="space-y-1">
            <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
              Edited item <span className="font-semibold text-slate-900 dark:text-white">{itemName}</span>
              {p.container_name && (
                <>
                  {' '}
                  in <span className="font-medium">{p.container_name}</span>
                </>
              )}
            </p>
            {Object.keys(updates).length > 0 && (
              <div className="flex flex-wrap gap-1">
                {Object.entries(updates).map(([k, v]) => (
                  <span
                    key={k}
                    className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 border border-slate-200/70 dark:border-slate-700"
                  >
                    {k}: {typeof v === 'object' ? JSON.stringify(v) : String(v)}
                  </span>
                ))}
              </div>
            )}
          </div>
        );
      }
      case 'ITEM_MOVED': {
        const itemName =
          p.updates?.name ||
          p.name ||
          (selectedItem && selectedItem.id === p.item_id ? selectedItem.name : null) ||
          `Item (${String(p.item_id || '').slice(0, 8)})`;
        const fromName = resolveContainerName(p.old_container_id, p.old_container_name);
        const toName = resolveContainerName(p.new_container_id, p.new_container_name);
        return (
          <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
            Moved item <span className="font-semibold text-slate-900 dark:text-white">{itemName}</span>{' '}
            from <span className="font-medium">{fromName}</span> to{' '}
            <span className="font-medium text-blue-600 dark:text-blue-400">{toName}</span>
          </p>
        );
      }
      case 'TASK_DEFINITION_CREATED': {
        const title = p.title || `Task (${String(p.task_def_id || '').slice(0, 8)})`;
        const cName = p.container_id ? resolveContainerName(p.container_id, p.container_name) : null;
        return (
          <div className="space-y-0.5">
            <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
              Created task template{' '}
              <span className="font-semibold text-slate-900 dark:text-white">{title}</span>
              {p.category && (
                <span className="text-slate-500 dark:text-slate-400"> ({p.category})</span>
              )}
            </p>
            {(p.asset_name || cName) && (
              <p className="text-[11px] text-slate-500 dark:text-slate-400">
                Linked to {p.asset_name || cName}
              </p>
            )}
          </div>
        );
      }
      case 'TASK_DEFINITION_UPDATED': {
        const title = p.title || `Task (${String(p.task_def_id || '').slice(0, 8)})`;
        const updatedFields: string[] = Array.isArray(p.updated_fields) ? p.updated_fields : [];
        return (
          <div className="space-y-1">
            <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
              Updated task <span className="font-semibold text-slate-900 dark:text-white">{title}</span>
            </p>
            {updatedFields.length > 0 && (
              <div className="flex flex-wrap gap-1">
                {updatedFields.map((field) => (
                  <span
                    key={field}
                    className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 border border-slate-200/70 dark:border-slate-700"
                  >
                    {field}
                  </span>
                ))}
              </div>
            )}
          </div>
        );
      }
      case 'TASK_FOLLOWUP_RULE_CREATED': {
        const src = p.source_title || `Task (${String(p.source_task_def_id || '').slice(0, 8)})`;
        const tgt = p.target_title || `Task (${String(p.target_task_def_id || '').slice(0, 8)})`;
        return (
          <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
            Chained <span className="font-semibold text-slate-900 dark:text-white">{src}</span> &rarr;{' '}
            <span className="font-semibold text-indigo-700 dark:text-indigo-300">{tgt}</span>
            {typeof p.delay_minutes === 'number' && p.delay_minutes > 0 && ` (+${p.delay_minutes}m)`}
          </p>
        );
      }
      case 'TASK_INSTANCE_CREATED':
      case 'TASK_INSTANCE_PROMOTED': {
        const title = p.title || `Task (${String(p.task_def_id || '').slice(0, 8)})`;
        return (
          <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
            Task ready: <span className="font-semibold text-slate-900 dark:text-white">{title}</span>
            {p.asset_name && (
              <span className="text-slate-500 dark:text-slate-400"> ({p.asset_name})</span>
            )}
          </p>
        );
      }
      case 'TASK_INSTANCE_CLAIMED': {
        const title = p.title || `Task (${String(p.instance_id || '').slice(0, 8)})`;
        return (
          <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
            Claimed task <span className="font-semibold text-slate-900 dark:text-white">{title}</span>
          </p>
        );
      }
      case 'TASK_INSTANCE_COMPLETED': {
        const title = p.title || `Task (${String(p.instance_id || '').slice(0, 8)})`;
        const pts = p.points_earned ?? 0;
        return (
          <div className="space-y-1">
            <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
              Completed <span className="font-semibold text-slate-900 dark:text-white">{title}</span>
            </p>
            <div className="flex flex-wrap items-center gap-1.5 text-[10px]">
              <span className="font-semibold px-1.5 py-0.5 rounded bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800/70">
                +{pts} p{p.bonus_applied ? ' (+20% bonus)' : ''}
              </span>
              {p.actual_minutes != null && (
                <span className="font-mono px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300">
                  {p.actual_minutes}m
                </span>
              )}
              {p.asset_name && (
                <span className="px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300">
                  {p.asset_name}
                </span>
              )}
            </div>
          </div>
        );
      }
      case 'TASK_INSTANCE_SNOOZED': {
        const title = p.title || `Task (${String(p.instance_id || '').slice(0, 8)})`;
        return (
          <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
            Snoozed <span className="font-semibold text-slate-900 dark:text-white">{title}</span>
          </p>
        );
      }
      case 'TASK_INSTANCE_SKIPPED': {
        const title = p.title || `Task (${String(p.instance_id || '').slice(0, 8)})`;
        return (
          <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
            Skipped <span className="font-semibold text-slate-900 dark:text-white">{title}</span>
            {p.reason && <span className="text-slate-500 dark:text-slate-400"> — {p.reason}</span>}
          </p>
        );
      }
      case 'REWARD_REDEEMED': {
        return (
          <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
            Redeemed <span className="font-semibold text-purple-700 dark:text-purple-300">-{p.points_redeemed ?? 0} p</span>
            {p.reason && <> for <span className="font-medium text-slate-900 dark:text-white">{p.reason}</span></>}
          </p>
        );
      }
      case 'TASK_CATALOG_SEEDED': {
        return (
          <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
            Seeded <span className="font-semibold text-slate-900 dark:text-white">{p.created_definitions ?? 0}</span> task templates
            {p.created_initial_instances ? ` (${p.created_initial_instances} active)` : ''}
          </p>
        );
      }
      case 'PROCUREMENT_SUGGESTED': {
        return (
          <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
            Restock suggested for <span className="font-semibold text-slate-900 dark:text-white">{p.title || 'item'}</span>
            {p.item_quantity !== undefined && (
              <span className="text-slate-500 dark:text-slate-400"> (qty {p.item_quantity})</span>
            )}
          </p>
        );
      }
      case 'PROCUREMENT_ITEM_CREATED': {
        return (
          <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
            Added <span className="font-semibold text-slate-900 dark:text-white">{p.title || 'item'}</span>{' '}
            ({p.quantity ?? 1} {p.unit || 'pcs'}) to shopping list
          </p>
        );
      }
      case 'PROCUREMENT_ITEM_UPDATED': {
        const statusVal = p.updates?.status;
        return (
          <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
            Updated shopping item <span className="font-semibold text-slate-900 dark:text-white">{p.title || 'item'}</span>
            {statusVal ? ` → ${statusVal}` : ''}
          </p>
        );
      }
      case 'PROCUREMENT_ITEM_RECEIVED': {
        return (
          <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
            Received <span className="font-semibold text-slate-900 dark:text-white">{p.title || 'item'}</span>{' '}
            ({p.quantity ?? 1} {p.unit || 'pcs'}) into inventory
          </p>
        );
      }
      case 'SHOPPING_TRIP_COMPLETED': {
        return (
          <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
            Completed shopping trip
            {p.store_name ? <> at <span className="font-semibold text-slate-900 dark:text-white">{p.store_name}</span></> : ''}:{' '}
            <span className="font-semibold text-emerald-700 dark:text-emerald-300">
              {p.purchased_count ?? 0} bought
            </span>
            {p.received_count ? ` (${p.received_count} received)` : ''}
            {p.total_actual_price ? ` · ${p.total_actual_price} ${p.currency || 'NOK'}` : ''}
          </p>
        );
      }
      case 'ITEM_TEMPLATE_CREATED': {
        return (
          <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
            Created item template <span className="font-semibold text-slate-900 dark:text-white">{p.name || 'template'}</span>
            {p.domain ? ` (${p.domain})` : ''}
          </p>
        );
      }
      case 'ITEM_TEMPLATE_UPDATED': {
        return (
          <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
            Updated item template <span className="font-semibold text-slate-900 dark:text-white">{p.name || 'template'}</span>
          </p>
        );
      }
      case 'ITEM_TEMPLATE_DELETED': {
        return (
          <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
            Deleted item template <span className="font-semibold text-slate-900 dark:text-white">{p.name || 'template'}</span>
          </p>
        );
      }
      case 'ITEM_TEMPLATES_SEEDED': {
        return (
          <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
            Seeded <span className="font-semibold text-slate-900 dark:text-white">{p.created_count ?? 0}</span> starter item templates
          </p>
        );
      }
      case 'FOOD_CONSUMED': {
        const lotCnt = Array.isArray(p.lots) ? p.lots.length : 1;
        return (
          <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
            Consumed food <span className="font-semibold text-slate-900 dark:text-white">{p.name || p.ingredient_key || 'item'}</span>{' '}
            ({lotCnt} lot{lotCnt === 1 ? '' : 's'} updated)
          </p>
        );
      }
      case 'FOOD_WASTED': {
        return (
          <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
            Wasted <span className="font-semibold text-rose-700 dark:text-rose-300">{p.wasted_quantity ?? ''} {p.unit || ''}</span>{' '}
            of <span className="font-semibold text-slate-900 dark:text-white">{p.name || 'food'}</span>{' '}
            ({p.reason || 'EXPIRED'})
          </p>
        );
      }
      case 'FOOD_OPENED': {
        return (
          <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
            Marked <span className="font-semibold text-slate-900 dark:text-white">{p.name || 'food'}</span> as{' '}
            {p.opened ? 'opened' : 'unopened'}
          </p>
        );
      }
      case 'FOOD_PRECISION_UPDATED': {
        return (
          <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
            Updated precision for <span className="font-semibold text-slate-900 dark:text-white">{p.name || 'food'}</span>{' '}
            to <span className="font-mono">{p.precision_level}</span>
          </p>
        );
      }
      case 'LIFECYCLE_ALERT_TASK_CREATED': {
        return (
          <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
            Created maintenance task for{' '}
            <span className="font-semibold text-slate-900 dark:text-white">{p.item_name || 'item'}</span>{' '}
            ({p.alert_type || 'ALERT'})
          </p>
        );
      }
      case 'RECIPE_CREATED':
      case 'RECIPE_UPDATED':
      case 'RECIPE_DELETED': {
        return (
          <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
            {ev.event_type === 'RECIPE_CREATED'
              ? 'Opprettet oppskrift'
              : ev.event_type === 'RECIPE_UPDATED'
              ? 'Oppdaterte oppskrift'
              : 'Slettet oppskrift'}{' '}
            <span className="font-semibold text-slate-900 dark:text-white">{p.title || 'oppskrift'}</span>
          </p>
        );
      }
      case 'RECIPES_SEEDED': {
        return (
          <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
            La inn <span className="font-semibold text-slate-900 dark:text-white">{p.created_count ?? 0}</span>{' '}
            norske startoppskrifter
          </p>
        );
      }
      case 'RECIPE_COOKED': {
        return (
          <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
            Laget <span className="font-semibold text-slate-900 dark:text-white">{p.title || 'oppskrift'}</span>{' '}
            ({p.servings ?? 4} porsj · {p.lots_affected ?? 0} lotter trukket)
          </p>
        );
      }
      case 'RECIPE_TASK_LINKED': {
        return (
          <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
            Opprettet/koblet matoppgave i Oppgaver &amp; KCS
          </p>
        );
      }
      case 'MEAL_PLAN_ENTRY_CREATED':
      case 'MEAL_PLAN_ENTRY_UPDATED':
      case 'MEAL_PLAN_ENTRY_DELETED': {
        return (
          <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
            Måltidsplan ({p.planned_date || ''}):{' '}
            <span className="font-semibold text-slate-900 dark:text-white">
              {p.custom_title || p.status || 'Oppdatert'}
            </span>
          </p>
        );
      }
      case 'MEDIA_UPLOADED': {
        return (
          <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
            {locale === 'no' ? 'La til bilde på' : 'Uploaded photo for'}{' '}
            <span className="font-semibold text-slate-900 dark:text-white">
              {p.target_type || 'item'}
            </span>
            {p.original_filename ? ` (${p.original_filename})` : ''}
          </p>
        );
      }
      case 'MEDIA_DELETED': {
        return (
          <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
            {locale === 'no' ? 'Slettet bildevedlegg' : 'Removed photo attachment'}
          </p>
        );
      }
      case 'DATA_QUALITY_QUEST_COMPLETED': {
        return (
          <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
            {locale === 'no' ? 'Fullførte oppdrag' : 'Completed quest'}{' '}
            <span className="font-semibold text-slate-900 dark:text-white">
              {p.quest_key}
            </span>{' '}
            (+{p.points_awarded ?? 0} p)
          </p>
        );
      }
      default: {
        return (
          <p className="text-xs text-slate-600 dark:text-slate-300 font-mono break-all">
            {JSON.stringify(p)}
          </p>
        );
      }
    }
  };

  return (
    <aside
      data-testid="activity-feed-panel"
      aria-label={t.activity.title}
      className="fixed inset-x-0 bottom-0 max-h-[85vh] rounded-t-2xl shadow-2xl z-40 lg:static lg:max-h-none lg:rounded-none lg:shadow-none w-full lg:w-96 bg-white dark:bg-slate-900 border-t lg:border-t-0 lg:border-l border-slate-200 dark:border-slate-800 flex flex-col shrink-0 transition-colors overflow-hidden"
    >
      <div className="lg:hidden flex justify-center pt-2 pb-0.5">
        <span className="w-10 h-1 rounded-full bg-slate-300 dark:bg-slate-700" />
      </div>
      {/* Header & Scope Switcher */}
      <div className="p-3.5 border-b border-slate-100 dark:border-slate-800 space-y-2.5">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Activity className="w-4 h-4 text-blue-600 dark:text-blue-400" />
            <span className="text-xs font-bold text-slate-800 dark:text-slate-200 uppercase tracking-wider">
              {t.activity.title}
            </span>
            <span className="text-xs font-semibold px-1.5 py-0.5 rounded-full bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300">
              {total}
            </span>
          </div>

          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={loadEvents}
              title={t.common.refresh}
              aria-label={t.common.refresh}
              className="p-1 rounded-md text-slate-500 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 hover:text-slate-800 dark:hover:text-slate-200 transition-colors"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${isLoading ? 'animate-spin' : ''}`} />
            </button>
            {onClose && (
              <button
                type="button"
                onClick={onClose}
                data-testid="activity-panel-close"
                title={t.common.close}
                aria-label={t.common.close}
                className="lg:hidden p-1 rounded-md text-slate-500 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            )}
          </div>
        </div>

        {/* Hierarchical Scope Selector Tabs */}
        <div
          className="grid grid-cols-3 gap-1 p-1 rounded-lg bg-slate-100 dark:bg-slate-800/90 text-xs font-medium"
          role="tablist"
          aria-label={t.activity.title}
        >
          <button
            type="button"
            role="tab"
            aria-selected={scope === 'root'}
            data-testid="activity-scope-root"
            onClick={() => {
              setScope('root');
              setPage(1);
            }}
            className={`flex items-center justify-center gap-1 py-1 px-2 rounded-md transition-all truncate ${
              scope === 'root'
                ? 'bg-white dark:bg-slate-900 text-blue-600 dark:text-blue-400 shadow-sm font-semibold'
                : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200'
            }`}
          >
            <Globe className="w-3 h-3 shrink-0" />
            <span className="truncate">{t.activity.scopeSpace}</span>
          </button>

          <button
            type="button"
            role="tab"
            aria-selected={scope === 'container'}
            data-testid="activity-scope-container"
            disabled={!selectedContainer}
            onClick={() => {
              if (selectedContainer) {
                setScope('container');
                setPage(1);
              }
            }}
            className={`flex items-center justify-center gap-1 py-1 px-2 rounded-md transition-all truncate ${
              !selectedContainer
                ? 'opacity-40 cursor-not-allowed text-slate-400 dark:text-slate-600'
                : scope === 'container'
                ? 'bg-white dark:bg-slate-900 text-blue-600 dark:text-blue-400 shadow-sm font-semibold'
                : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200'
            }`}
          >
            <Layers className="w-3 h-3 shrink-0" />
            <span className="truncate">{t.activity.scopeContainer}</span>
          </button>

          <button
            type="button"
            role="tab"
            aria-selected={scope === 'item'}
            data-testid="activity-scope-item"
            disabled={!selectedItem}
            onClick={() => {
              if (selectedItem) {
                setScope('item');
                setPage(1);
              }
            }}
            className={`flex items-center justify-center gap-1 py-1 px-2 rounded-md transition-all truncate ${
              !selectedItem
                ? 'opacity-40 cursor-not-allowed text-slate-400 dark:text-slate-600'
                : scope === 'item'
                ? 'bg-white dark:bg-slate-900 text-blue-600 dark:text-blue-400 shadow-sm font-semibold'
                : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200'
            }`}
          >
            <Package className="w-3 h-3 shrink-0" />
            <span className="truncate">{t.activity.scopeItem}</span>
          </button>
        </div>

        {/* Active Scope Banner */}
        <div
          data-testid="activity-scope-banner"
          className="px-2.5 py-1.5 rounded-lg bg-slate-50 dark:bg-slate-800/60 border border-slate-200/80 dark:border-slate-700/80 flex items-center justify-between gap-2 text-xs"
        >
          {scope === 'root' && (
            <div className="flex items-center gap-1.5 text-slate-600 dark:text-slate-300 truncate">
              <Globe className="w-3.5 h-3.5 text-blue-500 shrink-0" />
              <span className="truncate font-medium text-slate-800 dark:text-slate-100">
                {t.activity.scopeSpace}
              </span>
            </div>
          )}

          {scope === 'container' && selectedContainer && (
            <div className="flex items-center gap-1.5 text-slate-600 dark:text-slate-300 truncate">
              <Box className="w-3.5 h-3.5 text-blue-500 shrink-0" />
              <span className="truncate font-medium text-slate-800 dark:text-slate-100">
                {selectedContainer.name}
              </span>
            </div>
          )}

          {scope === 'item' && selectedItem && (
            <>
              <div className="flex items-center gap-1.5 text-slate-600 dark:text-slate-300 truncate">
                <Package className="w-3.5 h-3.5 text-blue-500 shrink-0" />
                <span className="truncate font-medium text-slate-800 dark:text-slate-100">
                  {selectedItem.name}
                </span>
              </div>
              <button
                type="button"
                onClick={onClearSelectedItem}
                title={t.common.close}
                className="text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 p-0.5 rounded shrink-0"
              >
                <X className="w-3 h-3" />
              </button>
            </>
          )}
        </div>
      </div>

      {/* Events List */}
      <div className="flex-1 overflow-y-auto divide-y divide-slate-100 dark:divide-slate-800/80">
        {isLoading && events.length === 0 ? (
          <div className="p-4 space-y-3 animate-pulse" role="status" aria-label={t.common.loading}>
            {[...Array(5)].map((_, idx) => (
              <div key={idx} className="h-14 bg-slate-100 dark:bg-slate-800 rounded-lg" />
            ))}
          </div>
        ) : error ? (
          <div className="p-6 text-center text-xs text-rose-600 dark:text-rose-400">{error}</div>
        ) : events.length === 0 ? (
          <div className="p-8 text-center text-slate-400 dark:text-slate-500 space-y-2">
            <Activity className="w-8 h-8 mx-auto text-slate-300 dark:text-slate-700 stroke-1" />
            <p className="text-xs">{t.activity.empty}</p>
          </div>
        ) : (
          events.map((ev) => {
            const visuals = getEventVisuals(ev.event_type);
            const localizedLabel = formatEventLabel(ev.event_type) || visuals.label;
            const targetCid =
              ev.payload?.container_id || ev.payload?.new_container_id || null;

            return (
              <div
                key={ev.id}
                data-testid={`activity-event-${ev.id}`}
                onClick={() => {
                  if (targetCid && onSelectContainerById && containerNameById[targetCid]) {
                    onSelectContainerById(targetCid);
                  }
                }}
                className={`p-3.5 space-y-1.5 transition-colors ${
                  targetCid && containerNameById[targetCid]
                    ? 'hover:bg-slate-50 dark:hover:bg-slate-800/50 cursor-pointer'
                    : ''
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span
                    className={`inline-flex items-center gap-1 text-xs font-medium px-2 py-0.5 rounded-full border ${visuals.badgeBg}`}
                  >
                    {visuals.icon}
                    {localizedLabel}
                  </span>

                  <span
                    className="inline-flex items-center gap-1 text-xs text-slate-400 dark:text-slate-500 shrink-0"
                    title={parseUtcDate(ev.timestamp).toLocaleString()}
                  >
                    <Clock className="w-3 h-3" />
                    {formatEventTimestamp(ev.timestamp) === 'Just now'
                      ? t.activity.justNow
                      : formatEventTimestamp(ev.timestamp)}
                  </span>
                </div>

                {renderEventSummary(ev)}
              </div>
            );
          })
        )}
      </div>

      {/* Pagination Footer */}
      {totalPages > 1 && (
        <div className="p-2.5 border-t border-slate-100 dark:border-slate-800 flex items-center justify-between text-xs text-slate-500 dark:text-slate-400 bg-slate-50/50 dark:bg-slate-900">
          <button
            type="button"
            disabled={page <= 1}
            onClick={() => setPage((p) => Math.max(1, p - 1))}
            className="inline-flex items-center gap-1 px-2 py-1 rounded border border-slate-200 dark:border-slate-700 disabled:opacity-40 hover:bg-white dark:hover:bg-slate-800"
          >
            <ChevronLeft className="w-3 h-3" />
            {locale === 'no' ? 'Forrige' : 'Prev'}
          </button>
          <span className="text-xs font-medium">
            {page} / {totalPages}
          </span>
          <button
            type="button"
            disabled={page >= totalPages}
            onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
            className="inline-flex items-center gap-1 px-2 py-1 rounded border border-slate-200 dark:border-slate-700 disabled:opacity-40 hover:bg-white dark:hover:bg-slate-800"
          >
            {locale === 'no' ? 'Neste' : 'Next'}
            <ChevronRight className="w-3 h-3" />
          </button>
        </div>
      )}
    </aside>
  );
};
