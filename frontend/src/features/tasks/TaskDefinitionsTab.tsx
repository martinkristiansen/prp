import React from 'react';
import { Edit3, GitBranch, Play, Plus, Repeat, ShieldCheck } from 'lucide-react';
import type { FollowUpAssignmentMode, KnowledgeStatus, TaskDefinition } from '../../types/domain';
import {
  renderTaskLocationPill,
  renderTaskLowStockBadge,
  renderTaskLowStockChips,
} from './taskBoardHelpers';

interface TaskDefinitionsTabProps {
  definitions: TaskDefinition[];
  filteredDefinitions: TaskDefinition[];
  categories: string[];
  defQuery: string;
  categoryFilter: string;
  knowledgeFilter: KnowledgeStatus | '';
  chainEditorSourceId: string | null;
  chainTargetId: string;
  chainDelayMins: string;
  chainWindowMins: string;
  chainAssignMode: FollowUpAssignmentMode;
  onChangeDefQuery: (val: string) => void;
  onChangeCategoryFilter: (val: string) => void;
  onChangeKnowledgeFilter: (val: KnowledgeStatus | '') => void;
  onOpenCreate: () => void;
  onOpenEdit: (def: TaskDefinition) => void;
  onVerifyDefinition: (def: TaskDefinition) => void;
  onToggleChainEditor: (defId: string) => void;
  onTriggerDefinition: (def: TaskDefinition) => void;
  onChangeChainTargetId: (val: string) => void;
  onChangeChainDelayMins: (val: string) => void;
  onChangeChainWindowMins: (val: string) => void;
  onChangeChainAssignMode: (val: FollowUpAssignmentMode) => void;
  onSubmitFollowUp: (e: React.FormEvent, sourceDefId: string) => void;
  onNavigateToInventory?: (containerId: string, itemId?: string | null) => void;
}

export const TaskDefinitionsTab: React.FC<TaskDefinitionsTabProps> = ({
  definitions,
  filteredDefinitions,
  categories,
  defQuery,
  categoryFilter,
  knowledgeFilter,
  chainEditorSourceId,
  chainTargetId,
  chainDelayMins,
  chainWindowMins,
  chainAssignMode,
  onChangeDefQuery,
  onChangeCategoryFilter,
  onChangeKnowledgeFilter,
  onOpenCreate,
  onOpenEdit,
  onVerifyDefinition,
  onToggleChainEditor,
  onTriggerDefinition,
  onChangeChainTargetId,
  onChangeChainDelayMins,
  onChangeChainWindowMins,
  onChangeChainAssignMode,
  onSubmitFollowUp,
  onNavigateToInventory,
}) => {
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2 bg-white dark:bg-slate-900 p-3 rounded-xl border border-slate-200 dark:border-slate-800">
        <input
          type="text"
          value={defQuery}
          onChange={(e) => onChangeDefQuery(e.target.value)}
          placeholder="Søk i kunnskapsbasen..."
          className="flex-1 min-w-[160px] px-3 py-1.5 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100"
        />
        <select
          value={categoryFilter}
          onChange={(e) => onChangeCategoryFilter(e.target.value)}
          className="px-2.5 py-1.5 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-800 dark:text-slate-200"
        >
          <option value="">Alle kategorier</option>
          {categories.map((cat) => (
            <option key={cat} value={cat}>
              {cat}
            </option>
          ))}
        </select>
        {(['', 'DRAFT', 'VERIFIED'] as const).map((statusVal) => (
          <button
            key={statusVal || 'ALL'}
            type="button"
            onClick={() => onChangeKnowledgeFilter(statusVal)}
            className={`px-2.5 py-1.5 text-xs font-semibold rounded-lg border transition-colors ${
              knowledgeFilter === statusVal
                ? 'bg-slate-900 dark:bg-slate-100 text-white dark:text-slate-900 border-slate-900 dark:border-slate-100'
                : 'border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300'
            }`}
          >
            {statusVal || 'Alle'}
          </button>
        ))}
        <button
          type="button"
          onClick={onOpenCreate}
          className="inline-flex items-center gap-1 px-3 py-1.5 text-xs font-semibold rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white transition-colors"
        >
          <Plus className="w-3.5 h-3.5" />
          Ny oppgavemal
        </button>
      </div>

      {filteredDefinitions.map((def) => (
        <div
          key={def.id}
          onDoubleClick={() => onOpenEdit(def)}
          title="Dobbeltklikk for å redigere oppgavemal"
          data-testid={`task-def-card-${def.id}`}
          className="p-4 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 hover:border-blue-300 dark:hover:border-blue-700 transition-colors cursor-pointer select-none space-y-2.5"
        >
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div className="flex items-start gap-3 min-w-0">
              {def.thumbnail_url && (
                <div className="relative shrink-0">
                  <img
                    src={def.thumbnail_url}
                    alt={def.title}
                    title={
                      def.primary_media_origin === 'REPRESENTATIVE'
                        ? 'Representativt bilde'
                        : def.title
                    }
                    className="w-11 h-11 rounded-lg object-cover border border-slate-200 dark:border-slate-700"
                  />
                  {def.primary_media_origin === 'REPRESENTATIVE' && (
                    <span className="absolute -bottom-1 -right-1 px-1 rounded bg-amber-500 text-white text-[9px] font-bold">
                      Rep.
                    </span>
                  )}
                </div>
              )}
              <div className="min-w-0">
              <div className="flex items-center flex-wrap gap-1.5 mb-1">
                {def.category && (
                  <span className="px-2 py-0.5 text-[11px] font-semibold rounded-md bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300">
                    {def.category}
                  </span>
                )}
                <span
                  className={`px-2 py-0.5 text-[11px] font-semibold rounded-md border ${
                    def.knowledge_status === 'VERIFIED'
                      ? 'bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 border-emerald-200 dark:border-emerald-800'
                      : 'bg-amber-50 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300 border-amber-200 dark:border-amber-800'
                  }`}
                >
                  {def.knowledge_status}
                </span>
                {def.recurrence_rule && (
                  <span className="inline-flex items-center gap-1 px-2 py-0.5 text-[11px] rounded-md bg-blue-50 dark:bg-blue-950/60 text-blue-700 dark:text-blue-300">
                    <Repeat className="w-3 h-3" />
                    {def.recurrence_rule.mode}
                    {def.recurrence_rule.interval_days ? ` (${def.recurrence_rule.interval_days}d)` : ''}
                    {def.recurrence_rule.rrule_string ? ` (${def.recurrence_rule.rrule_string})` : ''}
                  </span>
                )}
                {renderTaskLocationPill(def, onNavigateToInventory)}
                {renderTaskLowStockBadge(def)}
                <span className="text-[11px] text-slate-500 dark:text-slate-400">
                  ~{def.estimated_minutes} min • {def.base_points} p
                </span>
              </div>
              <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100">{def.title}</h3>
              {def.summary && (
                <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">{def.summary}</p>
              )}
              {renderTaskLowStockChips(def, onNavigateToInventory)}
              </div>
            </div>

            <div
              className="flex items-center flex-wrap gap-1.5"
              onDoubleClick={(e) => e.stopPropagation()}
            >
              <button
                type="button"
                onClick={() => onOpenEdit(def)}
                className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-medium rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-700 transition-colors"
              >
                <Edit3 className="w-3.5 h-3.5 text-slate-500 dark:text-slate-400" />
                <span>Rediger</span>
              </button>
              {def.knowledge_status === 'DRAFT' && (
                <button
                  type="button"
                  onClick={() => onVerifyDefinition(def)}
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-semibold rounded-lg border border-emerald-200 dark:border-emerald-800 text-emerald-700 dark:text-emerald-300 hover:bg-emerald-50 dark:hover:bg-emerald-950/50 transition-colors"
                >
                  <ShieldCheck className="w-3.5 h-3.5" />
                  Verifiser
                </button>
              )}
              <button
                type="button"
                onClick={() => onToggleChainEditor(def.id)}
                className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-medium rounded-lg border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
              >
                <GitBranch className="w-3.5 h-3.5" />
                + Kjede
              </button>
              <button
                type="button"
                onClick={() => onTriggerDefinition(def)}
                className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-semibold rounded-lg bg-blue-600 hover:bg-blue-700 text-white transition-colors"
              >
                <Play className="w-3.5 h-3.5" />
                Start nå
              </button>
            </div>
          </div>

          {(def.knowledge_content.steps.length > 0 ||
            def.knowledge_content.pitfalls.length > 0 ||
            def.knowledge_content.equipment_notes.length > 0) && (
            <div className="text-xs text-slate-600 dark:text-slate-300 space-y-1 pt-1 border-t border-slate-100 dark:border-slate-800">
              {def.knowledge_content.equipment_notes.length > 0 && (
                <div>
                  <strong>Utstyr:</strong> {def.knowledge_content.equipment_notes.join(', ')}
                </div>
              )}
              {def.knowledge_content.steps.length > 0 && (
                <div>
                  <strong>Steg:</strong> {def.knowledge_content.steps.join(' → ')}
                </div>
              )}
              {def.knowledge_content.pitfalls.length > 0 && (
                <div className="text-amber-700 dark:text-amber-300">
                  <strong>Fallgruve:</strong> {def.knowledge_content.pitfalls.join(' • ')}
                </div>
              )}
            </div>
          )}

          {def.follow_up_rules.length > 0 && (
            <div className="flex flex-wrap gap-1.5 pt-1">
              {def.follow_up_rules.map((rule) => (
                <span
                  key={rule.id}
                  className="inline-flex items-center gap-1 px-2 py-0.5 text-[11px] rounded-md bg-indigo-50 dark:bg-indigo-950/60 text-indigo-700 dark:text-indigo-300 border border-indigo-200 dark:border-indigo-800"
                >
                  <GitBranch className="w-3 h-3" />
                  → {rule.target_task_title || rule.target_task_def_id} ({rule.delay_minutes} min)
                  {rule.is_optional && ' [Valgfri]'}
                </span>
              ))}
            </div>
          )}

          {chainEditorSourceId === def.id && (
            <form
              onSubmit={(e) => onSubmitFollowUp(e, def.id)}
              className="mt-2 p-3 rounded-lg bg-slate-50 dark:bg-slate-800/80 border border-slate-200 dark:border-slate-700 grid grid-cols-1 sm:grid-cols-4 gap-2 items-end"
            >
              <div className="sm:col-span-2">
                <label className="block text-[11px] font-semibold text-slate-600 dark:text-slate-300 mb-1">
                  Neste oppgave i kjeden
                </label>
                <select
                  required
                  value={chainTargetId}
                  onChange={(e) => onChangeChainTargetId(e.target.value)}
                  className="w-full px-2 py-1.5 text-xs rounded-md border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100"
                >
                  <option value="">Velg måloppgave...</option>
                  {definitions
                    .filter((d) => d.id !== def.id)
                    .map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.title}
                      </option>
                    ))}
                </select>
              </div>
              <div>
                <label className="block text-[11px] font-semibold text-slate-600 dark:text-slate-300 mb-1">
                  Forsinkelse / Vindu (min)
                </label>
                <div className="flex gap-1">
                  <input
                    type="number"
                    min={0}
                    value={chainDelayMins}
                    onChange={(e) => onChangeChainDelayMins(e.target.value)}
                    className="w-1/2 px-2 py-1.5 text-xs rounded-md border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900"
                  />
                  <input
                    type="number"
                    min={1}
                    value={chainWindowMins}
                    onChange={(e) => onChangeChainWindowMins(e.target.value)}
                    className="w-1/2 px-2 py-1.5 text-xs rounded-md border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900"
                  />
                </div>
              </div>
              <div className="flex gap-1">
                <select
                  value={chainAssignMode}
                  onChange={(e) => onChangeChainAssignMode(e.target.value as FollowUpAssignmentMode)}
                  className="flex-1 px-2 py-1.5 text-xs rounded-md border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900"
                >
                  <option value="INHERIT_PREVIOUS">Arv utfører</option>
                  <option value="BOUNTY_POOL">Bounty Pool</option>
                  <option value="USE_TARGET_DEFAULT">Malens standard</option>
                </select>
                <button
                  type="submit"
                  className="px-3 py-1.5 text-xs font-semibold rounded-md bg-indigo-600 hover:bg-indigo-700 text-white"
                >
                  Lagre
                </button>
              </div>
            </form>
          )}
        </div>
      ))}
    </div>
  );
};
