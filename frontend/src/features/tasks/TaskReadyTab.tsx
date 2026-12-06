import React, { useState } from 'react';
import {
  AlertTriangle,
  Award,
  CheckCircle2,
  Clock,
  Edit3,
  FastForward,
  GitBranch,
  UserCheck,
  X,
} from 'lucide-react';
import { useI18n } from '../../i18n/I18nContext';
import { resolveActorDisplayName } from '../people';
import type { TaskContextFilter, TaskInstance } from '../../types/domain';
import {
  formatDueText,
  renderTaskLocationPill,
  renderTaskLowStockBadge,
  renderTaskLowStockChips,
} from './taskBoardHelpers';

interface TaskReadyTabProps {
  instances: TaskInstance[];
  actorDisplayNames?: Record<string, string | null>;
  canWrite?: boolean;
  contextFilter: TaskContextFilter | null;
  onClearContextFilter?: () => void;
  onNavigateToInventory?: (containerId: string, itemId?: string | null) => void;
  onEditDefinitionId: (defId: string) => void;
  onClaim: (inst: TaskInstance) => void;
  onSnooze: (inst: TaskInstance, mins: number) => void;
  onSkip: (inst: TaskInstance) => void;
  onComplete: (inst: TaskInstance) => void;
}

export const TaskReadyTab: React.FC<TaskReadyTabProps> = ({
  instances,
  actorDisplayNames,
  canWrite = true,
  contextFilter,
  onClearContextFilter,
  onNavigateToInventory,
  onEditDefinitionId,
  onClaim,
  onSnooze,
  onSkip,
  onComplete,
}) => {
  const { t } = useI18n();
  const [confirmSkipId, setConfirmSkipId] = useState<string | null>(null);

  if (instances.length === 0) {
    return (
      <div className="text-center py-12 px-4 bg-white dark:bg-slate-900 rounded-2xl border border-dashed border-slate-200 dark:border-slate-800">
        <CheckCircle2 className="w-8 h-8 text-emerald-500 mx-auto mb-2" />
        <p className="text-sm font-semibold text-slate-800 dark:text-slate-200">
          {contextFilter ? `${t.tasks.emptyReady} (${contextFilter.label})` : t.tasks.emptyReady}
        </p>
        <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">{t.tasks.emptyReadyHint}</p>
        {contextFilter && onClearContextFilter && (
          <button
            type="button"
            onClick={onClearContextFilter}
            className="mt-3 inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-lg bg-indigo-50 dark:bg-indigo-950/60 text-indigo-700 dark:text-indigo-300 border border-indigo-200 dark:border-indigo-800 hover:bg-indigo-100 dark:hover:bg-indigo-900/60 transition-colors"
          >
            <X className="w-3.5 h-3.5" />
            <span>Vis alle oppgaver</span>
          </button>
        )}
      </div>
    );
  }

  return (
    <>
      {instances.map((inst) => {
        const isBounty = !inst.assigned_profile_id && !inst.assigned_to;
        const dueText = formatDueText(inst.due_at);
        const stepCount = inst.knowledge_content?.steps?.length || 0;
        const pitfallCount = inst.knowledge_content?.pitfalls?.length || 0;

        return (
          <div
            key={inst.id}
            onDoubleClick={() => onEditDefinitionId(inst.task_def_id)}
            title="Dobbeltklikk for å redigere oppgavemal og detaljer"
            data-testid={`task-instance-card-${inst.id}`}
            className={`p-4 rounded-xl bg-white dark:bg-slate-900 border transition-shadow hover:shadow-sm hover:border-blue-300 dark:hover:border-blue-700 cursor-pointer select-none ${
              inst.is_chained_deadline_bonus_eligible
                ? 'border-indigo-300 dark:border-indigo-700 ring-1 ring-indigo-500/20'
                : 'border-slate-200 dark:border-slate-800'
            }`}
          >
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div className="flex items-start gap-3 min-w-0">
                {inst.thumbnail_url && (
                  <div className="relative shrink-0 mt-0.5">
                    <img
                      src={inst.thumbnail_url}
                      alt={inst.task_title || 'Task'}
                      title={
                        inst.primary_media_origin === 'REPRESENTATIVE'
                          ? 'Representativt bilde'
                          : inst.task_title || 'Task'
                      }
                      className="w-11 h-11 rounded-lg object-cover border border-slate-200 dark:border-slate-700"
                    />
                    {inst.primary_media_origin === 'REPRESENTATIVE' && (
                      <span className="absolute -bottom-1 -right-1 px-1 rounded bg-amber-500 text-white text-[9px] font-bold">
                        Rep.
                      </span>
                    )}
                  </div>
                )}
                <div className="space-y-1.5 min-w-0">
                <div className="flex items-center flex-wrap gap-1.5">
                  {inst.category && (
                    <span className="px-2 py-0.5 text-xs font-medium rounded-md bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300">
                      {inst.category}
                    </span>
                  )}
                  {isBounty ? (
                    <span className="px-2 py-0.5 text-xs font-medium rounded-md bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300">
                      {t.tasks.openBounty}
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 text-xs font-medium rounded-md bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300">
                      <UserCheck className="w-3 h-3 text-slate-400" />
                      {inst.assigned_display_name ||
                        (inst.assigned_to && actorDisplayNames && Object.prototype.hasOwnProperty.call(actorDisplayNames, inst.assigned_to)
                          ? resolveActorDisplayName(inst.assigned_to, actorDisplayNames, t.common.formerMember)
                          : (inst.assigned_to_email || t.common.formerMember))}
                    </span>
                  )}
                  {inst.status === 'SNOOZED' && (
                    <span className="px-2 py-0.5 text-xs font-medium rounded-md bg-amber-50 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300">
                      {t.tasks.snoozed}
                    </span>
                  )}
                  {inst.is_chained_deadline_bonus_eligible && (
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 text-xs font-medium rounded-md bg-blue-50 dark:bg-blue-950/60 text-blue-700 dark:text-blue-300">
                      <GitBranch className="w-3 h-3" />
                      {t.tasks.chainedBonus}
                    </span>
                  )}
                  <span className="inline-flex items-center gap-1 px-2 py-0.5 text-xs font-medium rounded-md bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300">
                    <Award className="w-3 h-3 text-amber-500" />
                    {inst.base_points ?? 10} p
                  </span>
                  {renderTaskLocationPill(inst, onNavigateToInventory)}
                  {renderTaskLowStockBadge(inst)}
                </div>

                <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100">
                  {inst.task_title}
                </h3>

                <div className="flex items-center flex-wrap gap-3 text-xs text-slate-500 dark:text-slate-400">
                  <span className="inline-flex items-center gap-1">
                    <Clock className="w-3 h-3" />~{inst.estimated_minutes ?? 10} min
                  </span>
                  {dueText && (
                    <span className="font-medium text-blue-600 dark:text-blue-400">{dueText}</span>
                  )}
                  {stepCount > 0 && <span>{stepCount} steg</span>}
                  {pitfallCount > 0 && (
                    <span className="inline-flex items-center gap-1 text-amber-600 dark:text-amber-400 font-medium">
                      <AlertTriangle className="w-3 h-3" />
                      {pitfallCount}
                    </span>
                  )}
                  {inst.resource_requirements.length > 0 && (
                    <span>{inst.resource_requirements.length} res.</span>
                  )}
                  {inst.parent_task_title && <span>→ {inst.parent_task_title}</span>}
                </div>
                {renderTaskLowStockChips(inst, onNavigateToInventory)}
                </div>
              </div>

              {canWrite && (
                <div
                  className="flex items-center flex-wrap gap-1.5 shrink-0"
                  onDoubleClick={(e) => e.stopPropagation()}
                >
                  <button
                    type="button"
                    onClick={() => onEditDefinitionId(inst.task_def_id)}
                    title={t.common.doubleClickToEdit}
                    data-testid={`edit-task-btn-${inst.id}`}
                    className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-medium rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 transition-colors"
                  >
                    <Edit3 className="w-3.5 h-3.5 text-slate-500 dark:text-slate-400" />
                    <span>{t.common.edit}</span>
                  </button>
                  {isBounty && (
                    <button
                      type="button"
                      onClick={() => onClaim(inst)}
                      className="px-2.5 py-1.5 text-xs font-medium rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 transition-colors"
                    >
                      {t.tasks.claimBtn}
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => onSnooze(inst, 120)}
                    title={t.tasks.snoozeBtn}
                    className="px-2.5 py-1.5 text-xs font-medium rounded-lg border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
                  >
                    +2t
                  </button>
                  {confirmSkipId === inst.id ? (
                    <div className="inline-flex items-center gap-1">
                      <button
                        type="button"
                        onClick={() => {
                          setConfirmSkipId(null);
                          onSkip(inst);
                        }}
                        className="px-2.5 py-1.5 text-xs font-semibold rounded-lg bg-amber-600 hover:bg-amber-700 text-white transition-colors"
                      >
                        ✓ {t.tasks.skipBtn}
                      </button>
                      <button
                        type="button"
                        onClick={() => setConfirmSkipId(null)}
                        className="px-2 py-1.5 text-xs font-medium rounded-lg border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300"
                      >
                        {t.common.cancel}
                      </button>
                    </div>
                  ) : (
                    <button
                      type="button"
                      onClick={() => setConfirmSkipId(inst.id)}
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-medium rounded-lg border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
                    >
                      <FastForward className="w-3.5 h-3.5" />
                      {t.tasks.skipBtn}
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => onComplete(inst)}
                    className="inline-flex items-center gap-1 px-3 py-1.5 text-xs font-semibold rounded-lg bg-blue-600 hover:bg-blue-700 text-white shadow-sm transition-colors"
                  >
                    <CheckCircle2 className="w-3.5 h-3.5" />
                    {t.tasks.completeBtn}
                  </button>
                </div>
              )}
            </div>
          </div>
        );
      })}
    </>
  );
};
