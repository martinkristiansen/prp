import React from 'react';
import { Edit3, Hourglass, Timer } from 'lucide-react';
import type { TaskInstance } from '../../types/domain';
import {
  formatCountdown,
  parseUtcIso,
  renderTaskLocationPill,
  renderTaskLowStockBadge,
  renderTaskLowStockChips,
} from './taskBoardHelpers';

interface TaskScheduledTabProps {
  instances: TaskInstance[];
  nowMs: number;
  onNavigateToInventory?: (containerId: string, itemId?: string | null) => void;
  onEditDefinitionId: (defId: string) => void;
}

export const TaskScheduledTab: React.FC<TaskScheduledTabProps> = ({
  instances,
  nowMs,
  onNavigateToInventory,
  onEditDefinitionId,
}) => {
  if (instances.length === 0) {
    return (
      <div className="text-center py-12 px-4 bg-white dark:bg-slate-900 rounded-2xl border border-dashed border-slate-200 dark:border-slate-800">
        <Hourglass className="w-8 h-8 text-indigo-400 mx-auto mb-2" />
        <p className="text-sm font-semibold text-slate-800 dark:text-slate-200">
          Ingen ventende kjedeoppgaver akkurat nå
        </p>
        <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
          Når du fullfører en oppgave med tidsforsinkelse (f.eks. vaskemaskin), vises neste steg her med nedtelling.
        </p>
      </div>
    );
  }

  return (
    <>
      {instances.map((inst) => (
        <div
          key={inst.id}
          onDoubleClick={() => onEditDefinitionId(inst.task_def_id)}
          title="Dobbeltklikk for å redigere oppgavemal"
          className="p-4 rounded-xl bg-white dark:bg-slate-900 border border-indigo-200 dark:border-indigo-900/70 hover:border-indigo-400 transition-colors cursor-pointer select-none flex items-center justify-between gap-4"
        >
          <div className="space-y-1">
            <div className="flex items-center flex-wrap gap-2">
              <span className="inline-flex items-center gap-1 px-2 py-0.5 text-[11px] font-semibold rounded-md bg-indigo-50 dark:bg-indigo-950/70 text-indigo-700 dark:text-indigo-300 border border-indigo-200 dark:border-indigo-800">
                <Timer className="w-3 h-3" />
                {inst.task_title} — {formatCountdown(inst.available_at, nowMs)}
              </span>
              {inst.category && (
                <span className="text-[11px] text-slate-500 dark:text-slate-400">
                  {inst.category}
                </span>
              )}
              {renderTaskLocationPill(inst, onNavigateToInventory)}
              {renderTaskLowStockBadge(inst)}
            </div>
            {inst.parent_task_title && (
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Utløst av: <strong>{inst.parent_task_title}</strong>
              </p>
            )}
            {renderTaskLowStockChips(inst, onNavigateToInventory)}
          </div>
          <div
            className="flex items-center gap-3 shrink-0"
            onDoubleClick={(e) => e.stopPropagation()}
          >
            <div className="text-right text-xs text-slate-500 dark:text-slate-400">
              <div>
                Klar kl.{' '}
                {parseUtcIso(inst.available_at).toLocaleTimeString([], {
                  hour: '2-digit',
                  minute: '2-digit',
                })}
              </div>
              {inst.due_at && (
                <div className="text-[11px] text-indigo-600 dark:text-indigo-400">
                  Frist kl.{' '}
                  {parseUtcIso(inst.due_at).toLocaleTimeString([], {
                    hour: '2-digit',
                    minute: '2-digit',
                  })}
                </div>
              )}
            </div>
            <button
              type="button"
              onClick={() => onEditDefinitionId(inst.task_def_id)}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-medium rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 transition-colors"
            >
              <Edit3 className="w-3.5 h-3.5 text-slate-500 dark:text-slate-400" />
              <span>Rediger</span>
            </button>
          </div>
        </div>
      ))}
    </>
  );
};
