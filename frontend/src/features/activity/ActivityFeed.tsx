import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Activity,
  Box,
  ChevronLeft,
  ChevronRight,
  Clock,
  Globe,
  Layers,
  Package,
  RefreshCw,
  X,
} from 'lucide-react';
import { fetchEvents } from '../../api/containers';
import { useI18n } from '../../i18n/I18nContext';
import type { ActivityEvent, Container, Item } from '../../types/domain';
import { renderEventSummary } from './activityEventSummary';
import { formatEventTimestamp, getEventVisuals, parseUtcDate } from './activityVisuals';
import { resolveActorDisplayName } from '../people';

export type ActivityScope = 'root' | 'container' | 'item';

interface ActivityFeedProps {
  spaceId: string;
  selectedContainer: Container | null;
  selectedItem: Item | null;
  actorDisplayNames?: Record<string, string | null>;
  onClearSelectedItem: () => void;
  onSelectContainerById?: (containerId: string) => void;
  allContainers: Container[];
  refreshTrigger: number;
  onClose?: () => void;
}


export const ActivityFeed: React.FC<ActivityFeedProps> = ({
  spaceId,
  selectedContainer,
  selectedItem,
  actorDisplayNames,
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

  const containerNameById = useMemo(() => {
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

                {renderEventSummary(ev, resolveContainerName, selectedItem, locale)}

                {ev.actor_id && (
                  <div className="text-[11px] text-slate-400 dark:text-slate-500 truncate">
                    {resolveActorDisplayName(ev.actor_id, actorDisplayNames, t.common.formerMember)}
                  </div>
                )}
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
