import React, { useCallback, useEffect, useState } from 'react';
import {
  AlertTriangle,
  CalendarClock,
  CheckCircle2,
  Clock,
  Plus,
  Wrench,
} from 'lucide-react';
import { LifecycleAlert } from '../types/domain';
import {
  createTaskFromLifecycleAlert,
  fetchLifecycleAlerts,
} from '../api/lifecycle';
import { useI18n } from '../i18n/I18nContext';

interface LifecycleAlertsBannerProps {
  spaceId: string;
  domain?: string;
  withinDays?: number;
  containerId?: string;
  refreshTrigger?: number;
  compact?: boolean;
  onShowToast?: (message: string, type?: 'success' | 'error') => void;
  onTaskCreated?: () => void | Promise<void>;
  onSelectItem?: (containerId: string, itemId: string) => void;
}

function getAlertTypeLabel(alert: LifecycleAlert): string {
  switch (alert.alert_type) {
    case 'SERVICE':
      return 'Servicefrist';
    case 'WARRANTY':
      return 'Garanti utløper';
    case 'OPENED_PERISHABLE':
      return 'Åpnet ferskvare';
    case 'EXPIRY':
    default:
      return alert.expiry_kind === 'USE_BY' ? 'Siste forbruksdag' : 'Utløpsdato';
  }
}

function getDaysBadge(days: number): { text: string; cls: string } {
  if (days < 0) {
    return {
      text: `Utløpt for ${Math.abs(days)} d siden`,
      cls: 'bg-rose-100 dark:bg-rose-950/70 text-rose-700 dark:text-rose-300 border-rose-300 dark:border-rose-800',
    };
  }
  if (days === 0) {
    return {
      text: 'Forfaller i dag',
      cls: 'bg-rose-100 dark:bg-rose-950/70 text-rose-700 dark:text-rose-300 border-rose-300 dark:border-rose-800',
    };
  }
  if (days <= 7) {
    return {
      text: `Om ${days} dag${days === 1 ? '' : 'er'}`,
      cls: 'bg-amber-100 dark:bg-amber-950/70 text-amber-800 dark:text-amber-300 border-amber-300 dark:border-amber-800',
    };
  }
  return {
    text: `Om ${days} dager`,
    cls: 'bg-sky-50 dark:bg-sky-950/60 text-sky-700 dark:text-sky-300 border-sky-200 dark:border-sky-800',
  };
}

export const LifecycleAlertsBanner: React.FC<LifecycleAlertsBannerProps> = ({
  spaceId,
  domain = 'ASSET,CONSUMABLE',
  withinDays,
  containerId,
  refreshTrigger = 0,
  compact = false,
  onShowToast,
  onTaskCreated,
  onSelectItem,
}) => {
  const { t } = useI18n();
  const [alerts, setAlerts] = useState<LifecycleAlert[]>([]);
  const [creatingItemId, setCreatingItemId] = useState<string | null>(null);

  const loadAlerts = useCallback(async () => {
    if (!spaceId.trim()) {
      setAlerts([]);
      return;
    }
    try {
      const res = await fetchLifecycleAlerts(spaceId, { domain, withinDays });
      const filtered = containerId
        ? res.alerts.filter((a) => a.container_id === containerId)
        : res.alerts;
      setAlerts(filtered);
    } catch {
      // Non-blocking banner
    }
  }, [spaceId, domain, withinDays, containerId]);

  useEffect(() => {
    void loadAlerts();
  }, [loadAlerts, refreshTrigger]);

  if (alerts.length === 0) {
    return null;
  }

  const handleCreateTask = async (alert: LifecycleAlert) => {
    if (creatingItemId === alert.item_id) return;
    setCreatingItemId(alert.item_id);
    try {
      const res = await createTaskFromLifecycleAlert(
        spaceId,
        alert.item_id,
        alert.alert_type
      );
      onShowToast?.(
        res.created_new
          ? `Opprettet vedlikeholdsoppgave: "${res.title}"`
          : `Oppgave finnes allerede: "${res.title}"`,
        'success'
      );
      await loadAlerts();
      await onTaskCreated?.();
    } catch (err: any) {
      onShowToast?.(err.message || 'Kunne ikke opprette vedlikeholdsoppgave', 'error');
    } finally {
      setCreatingItemId(null);
    }
  };

  return (
    <div
      data-testid="lifecycle-alerts-banner"
      className={`rounded-xl border border-amber-200 dark:border-amber-800/80 bg-amber-50/70 dark:bg-amber-950/30 ${
        compact ? 'p-3 space-y-2' : 'p-4 space-y-2.5'
      }`}
    >
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-xs font-bold text-amber-900 dark:text-amber-200">
          <CalendarClock className="w-4 h-4 text-amber-600 dark:text-amber-400 shrink-0" />
          <span>
            {t.alerts.bannerTitle} ({alerts.length})
          </span>
        </div>
      </div>

      <div className="space-y-1.5">
        {alerts.map((alert) => {
          const daysBadge = getDaysBadge(alert.days_remaining);
          const isBusy = creatingItemId === alert.item_id;
          return (
            <div
              key={`${alert.item_id}-${alert.alert_type}`}
              data-testid={`lifecycle-alert-row-${alert.item_id}`}
              className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 rounded-lg bg-white dark:bg-slate-900 border border-amber-200/80 dark:border-amber-900/60 text-xs"
            >
              <div className="min-w-0 flex-1 space-y-0.5">
                <div className="flex flex-wrap items-center gap-1.5">
                  <AlertTriangle className="w-3.5 h-3.5 text-amber-500 shrink-0" />
                  <button
                    type="button"
                    onClick={() => onSelectItem?.(alert.container_id, alert.item_id)}
                    className="font-semibold text-slate-900 dark:text-slate-100 hover:text-blue-600 dark:hover:text-blue-400 truncate text-left"
                  >
                    {alert.item_name}
                  </button>
                  <span
                    className={`text-[10px] font-semibold px-1.5 py-0.5 rounded-full border ${daysBadge.cls}`}
                  >
                    {daysBadge.text}
                  </span>
                  <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 font-medium">
                    {getAlertTypeLabel(alert)}: {alert.due_date}
                  </span>
                </div>
                <div className="text-[11px] text-slate-500 dark:text-slate-400 truncate flex items-center gap-1">
                  <Clock className="w-3 h-3 opacity-70 shrink-0" />
                  <span>{alert.container_path}</span>
                </div>
              </div>

              <div className="shrink-0">
                {alert.linked_task_instance_id ? (
                  <span
                    data-testid={`lifecycle-task-linked-${alert.item_id}`}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-[11px] font-semibold bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800"
                  >
                    <CheckCircle2 className="w-3 h-3" />
                    Oppgave klar: {alert.linked_task_title}
                  </span>
                ) : (
                  <button
                    type="button"
                    disabled={isBusy}
                    onClick={() => void handleCreateTask(alert)}
                    data-testid={`create-lifecycle-task-${alert.item_id}`}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-semibold bg-amber-600 hover:bg-amber-700 disabled:opacity-50 text-white shadow-sm transition-colors"
                  >
                    <Wrench className="w-3 h-3" />
                    <Plus className="w-3 h-3 -ml-0.5" />
                    <span>{isBusy ? t.common.loading : t.alerts.createTask}</span>
                  </button>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};
