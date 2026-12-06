import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  BookOpen,
  CheckCircle2,
  Filter,
  Hourglass,
  ListChecks,
  Plus,
  RefreshCw,
  SlidersHorizontal,
  X,
  Zap,
} from 'lucide-react';
import type {
  Container,
  FollowUpAssignmentMode,
  ItemSearchResult,
  KnowledgeStatus,
  MemberRewardBalance,
  TaskCompletePayload,
  TaskContextFilter,
  TaskDefinition,
  TaskDefinitionCreatePayload,
  TaskDefinitionUpdatePayload,
  TaskInstance,
} from '../../types/domain';
import {
  addFollowUpRule,
  claimTaskInstance,
  completeTaskInstance,
  createQuickTask,
  createTaskDefinition,
  fetchTaskDefinitions,
  fetchTaskInstances,
  skipTaskInstance,
  snoozeTaskInstance,
  triggerTaskInstance,
  updateTaskDefinition,
} from '../../api/tasks';
import { fetchContainers, searchItems } from '../../api/containers';
import { attachPendingImageSelection } from '../../api/media';
import { TaskCompletionModal } from '../../components/TaskCompletionModal';
import { TaskDefinitionModal } from '../../components/TaskDefinitionModal';
import { LifecycleAlertsBanner } from '../../components/LifecycleAlertsBanner';
import { ModuleHeader } from '../../components/ui/ModuleHeader';
import { SegmentedTabs } from '../../components/ui/SegmentedTabs';
import { useI18n } from '../../i18n/I18nContext';
import { parseUtcIso } from './taskBoardHelpers';
import { TaskDefinitionsTab } from './TaskDefinitionsTab';
import { TaskReadyTab } from './TaskReadyTab';
import { TaskScheduledTab } from './TaskScheduledTab';

interface TaskBoardViewProps {
  spaceId: string;
  members?: MemberRewardBalance[];
  actorDisplayNames?: Record<string, string | null>;
  canWrite?: boolean;
  refreshTrigger?: number;
  contextFilter?: TaskContextFilter | null;
  onClearContextFilter?: () => void;
  onNavigateToInventory?: (containerId: string, itemId?: string | null) => void;
  onShowToast: (message: string, type?: 'success' | 'error') => void;
  onTaskActivity?: () => void;
}

type BoardTab = 'ready_now' | 'scheduled_waiting' | 'definitions';


export const TaskBoardView: React.FC<TaskBoardViewProps> = ({
  spaceId,
  members = [],
  actorDisplayNames,
  canWrite = true,
  refreshTrigger,
  contextFilter = null,
  onClearContextFilter,
  onNavigateToInventory,
  onShowToast,
  onTaskActivity,
}) => {
  const { t } = useI18n();
  const [activeTab, setActiveTab] = useState<BoardTab>('ready_now');
  const [quickTitle, setQuickTitle] = useState<string>('');
  const [isQuickSaving, setIsQuickSaving] = useState<boolean>(false);

  const [readyInstances, setReadyInstances] = useState<TaskInstance[]>([]);
  const [scheduledInstances, setScheduledInstances] = useState<TaskInstance[]>([]);
  const [definitions, setDefinitions] = useState<TaskDefinition[]>([]);
  const [containers, setContainers] = useState<Container[]>([]);
  const [inventoryItems, setInventoryItems] = useState<ItemSearchResult[]>([]);
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [nowMs, setNowMs] = useState<number>(() => Date.now());

  // Completion modal
  const [completingInstance, setCompletingInstance] = useState<TaskInstance | null>(null);

  // Task definition create/edit modal (UX-1 & UX-2 parity)
  const [defModalState, setDefModalState] = useState<{
    isOpen: boolean;
    mode: 'create' | 'edit';
    initialTitle?: string;
    definition?: TaskDefinition | null;
  }>({
    isOpen: false,
    mode: 'create',
    initialTitle: '',
    definition: null,
  });

  // Definition filters
  const [categoryFilter, setCategoryFilter] = useState<string>('');
  const [knowledgeFilter, setKnowledgeFilter] = useState<KnowledgeStatus | ''>('');
  const [defQuery, setDefQuery] = useState<string>('');

  // Follow-up editor state
  const [chainEditorSourceId, setChainEditorSourceId] = useState<string | null>(null);
  const [chainTargetId, setChainTargetId] = useState<string>('');
  const [chainDelayMins, setChainDelayMins] = useState<string>('120');
  const [chainWindowMins, setChainWindowMins] = useState<string>('60');
  const [chainAssignMode, setChainAssignMode] = useState<FollowUpAssignmentMode>('INHERIT_PREVIOUS');

  const loadSeqRef = useRef(0);

  const loadAll = useCallback(async () => {
    const seq = ++loadSeqRef.current;
    setIsLoading(true);
    try {
      const ctxOpts = contextFilter
        ? {
            containerId: contextFilter.containerId,
            assetId: contextFilter.assetId,
            includeSubcontainers: contextFilter.includeSubcontainers,
          }
        : {};
      const [ready, waiting, defs, containerList, itemList] = await Promise.all([
        fetchTaskInstances(spaceId, 'ready_now', ctxOpts),
        fetchTaskInstances(spaceId, 'scheduled_waiting', ctxOpts),
        fetchTaskDefinitions(spaceId, ctxOpts),
        fetchContainers(spaceId).catch(() => [] as Container[]),
        searchItems(spaceId, {}).catch(() => [] as ItemSearchResult[]),
      ]);
      if (seq !== loadSeqRef.current) return;
      setReadyInstances(ready);
      setScheduledInstances(waiting);
      setDefinitions(defs);
      setContainers(containerList);
      setInventoryItems(itemList);
    } catch (err: any) {
      if (seq === loadSeqRef.current) {
        onShowToast(err.message || 'Kunne ikke laste oppgavedata', 'error');
      }
    } finally {
      if (seq === loadSeqRef.current) {
        setIsLoading(false);
      }
    }
  }, [spaceId, contextFilter, onShowToast]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  useEffect(() => {
    if (refreshTrigger !== undefined && refreshTrigger > 0) {
      loadAll();
    }
  }, [refreshTrigger, loadAll]);

  // Live countdown ticker for SCHEDULED tasks (every 15 seconds)
  useEffect(() => {
    const timer = setInterval(() => {
      const current = Date.now();
      setNowMs(current);
      // If any scheduled task reached available_at, reload to trigger backend promotion
      const hasDueScheduled = scheduledInstances.some(
        (inst) => parseUtcIso(inst.available_at).getTime() <= current
      );
      if (hasDueScheduled) {
        loadAll();
      }
    }, 15000);
    return () => clearInterval(timer);
  }, [scheduledInstances, loadAll]);

  const handleQuickCapture = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleaned = quickTitle.trim();
    if (!cleaned || isQuickSaving) return;
    setIsQuickSaving(true);
    try {
      await createQuickTask(spaceId, cleaned);
      setQuickTitle('');
      onShowToast(`Opprettet «${cleaned}» (DRAFT) og la til i Klar nå.`, 'success');
      await loadAll();
      onTaskActivity?.();
    } catch (err: any) {
      onShowToast(err.message || 'Hurtigregistrering feilet', 'error');
    } finally {
      setIsQuickSaving(false);
    }
  };

  const openCreateWithDetails = (seedTitle?: string) => {
    setDefModalState({
      isOpen: true,
      mode: 'create',
      initialTitle: seedTitle ?? quickTitle.trim(),
      definition: null,
    });
  };

  const openEditForDefinition = (def: TaskDefinition) => {
    setDefModalState({
      isOpen: true,
      mode: 'edit',
      initialTitle: '',
      definition: def,
    });
  };

  const openEditForDefinitionId = (taskDefId: string) => {
    const matched = definitions.find((d) => d.id === taskDefId);
    if (!matched) {
      onShowToast('Fant ikke oppgavemalen for redigering.', 'error');
      return;
    }
    openEditForDefinition(matched);
  };

  const handleCreateTaskDefinitionSubmit = async (
    payload: TaskDefinitionCreatePayload,
    pendingSelection?: import('../../types/domain').PendingImageSelection | null
  ) => {
    const created = await createTaskDefinition(spaceId, payload);
    if (pendingSelection) {
      await attachPendingImageSelection(
        spaceId,
        { taskDefinitionId: created.id },
        pendingSelection
      );
    }
    setQuickTitle('');
    onShowToast(`Opprettet oppgavemal «${created.title}».`, 'success');
    await loadAll();
    onTaskActivity?.();
  };

  const handleUpdateTaskDefinitionSubmit = async (
    taskDefId: string,
    payload: TaskDefinitionUpdatePayload
  ) => {
    const updated = await updateTaskDefinition(spaceId, taskDefId, payload);
    onShowToast(`Oppdaterte «${updated.title}».`, 'success');
    await loadAll();
    onTaskActivity?.();
  };

  const handleCompleteSubmit = async (instanceId: string, payload: TaskCompletePayload) => {
    const res = await completeTaskInstance(spaceId, instanceId, payload);
    const bonusText = res.bonus_applied ? ' inkl. +20% tidsfristbonus!' : '';
    const chainText =
      res.spawned_follow_ups.length > 0
        ? ` Startet ${res.spawned_follow_ups.length} oppfølgingsoppgave(r).`
        : '';
    const deductText =
      res.deducted_resources.length > 0
        ? ` Trukket ${res.deducted_resources.length} forbruksvare(r) fra lager.`
        : '';
    onShowToast(
      `Fullført! +${res.points_earned} poeng${bonusText}${chainText}${deductText}`,
      'success'
    );
    await loadAll();
    onTaskActivity?.();
  };

  const handleClaim = async (inst: TaskInstance) => {
    try {
      await claimTaskInstance(spaceId, inst.id);
      onShowToast(`Du tok oppgaven «${inst.task_title}».`, 'success');
      await loadAll();
      onTaskActivity?.();
    } catch (err: any) {
      onShowToast(err.message || 'Kunne ikke ta oppgaven', 'error');
    }
  };

  const handleSnooze = async (inst: TaskInstance, minutes: number) => {
    try {
      await snoozeTaskInstance(spaceId, inst.id, minutes);
      onShowToast(`Utsatt «${inst.task_title}» med ${minutes >= 60 ? `${minutes / 60}t` : `${minutes} min`}.`, 'success');
      await loadAll();
      onTaskActivity?.();
    } catch (err: any) {
      onShowToast(err.message || 'Kunne ikke utsette oppgaven', 'error');
    }
  };

  const handleSkip = async (inst: TaskInstance) => {
    try {
      await skipTaskInstance(spaceId, inst.id, 'Hoppet over fra oppgavetavlen');
      onShowToast(`Hoppet over «${inst.task_title}» (0 poeng, kjede brutt).`, 'success');
      await loadAll();
      onTaskActivity?.();
    } catch (err: any) {
      onShowToast(err.message || 'Kunne ikke hoppe over oppgaven', 'error');
    }
  };

  const handleTriggerDefinition = async (def: TaskDefinition) => {
    try {
      await triggerTaskInstance(spaceId, def.id);
      onShowToast(`Startet ny instans av «${def.title}».`, 'success');
      await loadAll();
      onTaskActivity?.();
    } catch (err: any) {
      onShowToast(err.message || 'Kunne ikke starte oppgave', 'error');
    }
  };

  const handleVerifyDefinition = async (def: TaskDefinition) => {
    try {
      await updateTaskDefinition(spaceId, def.id, { knowledge_status: 'VERIFIED' });
      onShowToast(`Merket «${def.title}» som VERIFIED.`, 'success');
      await loadAll();
      onTaskActivity?.();
    } catch (err: any) {
      onShowToast(err.message || 'Kunne ikke verifisere mal', 'error');
    }
  };

  const handleAddFollowUp = async (e: React.FormEvent, sourceDefId: string) => {
    e.preventDefault();
    if (!chainTargetId) return;
    try {
      await addFollowUpRule(spaceId, sourceDefId, {
        target_task_def_id: chainTargetId,
        delay_minutes: Math.max(0, parseInt(chainDelayMins || '0', 10) || 0),
        due_window_minutes: chainWindowMins ? Math.max(1, parseInt(chainWindowMins, 10) || 1) : null,
        assignment_mode: chainAssignMode,
      });
      onShowToast('Oppfølgingsregel lagt til i kjeden.', 'success');
      setChainEditorSourceId(null);
      setChainTargetId('');
      await loadAll();
      onTaskActivity?.();
    } catch (err: any) {
      onShowToast(err.message || 'Ugyldig oppfølgingsregel', 'error');
    }
  };

  const categories = useMemo(() => {
    const set = new Set<string>();
    definitions.forEach((d) => {
      if (d.category) set.add(d.category);
    });
    return Array.from(set).sort();
  }, [definitions]);

  const filteredDefinitions = useMemo(() => {
    const q = defQuery.trim().toLowerCase();
    return definitions.filter((d) => {
      if (categoryFilter && d.category !== categoryFilter) return false;
      if (knowledgeFilter && d.knowledge_status !== knowledgeFilter) return false;
      if (
        q &&
        !d.title.toLowerCase().includes(q) &&
        !(d.category && d.category.toLowerCase().includes(q))
      ) {
        return false;
      }
      return true;
    });
  }, [definitions, categoryFilter, knowledgeFilter, defQuery]);

  return (
    <div className="h-full flex flex-col overflow-hidden">
      {/* Main Task & KCS Workspace */}
      <div className="flex-1 flex flex-col overflow-hidden">
        <ModuleHeader
          icon={<ListChecks className="w-4 h-4" />}
          title={t.tasks.title}
          subtitle={t.tasks.subtitle}
          rightSlot={
            <button
              type="button"
              onClick={loadAll}
              className="p-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
              title={t.common.refresh}
            >
              <RefreshCw className={`w-4 h-4 ${isLoading ? 'animate-spin' : ''}`} />
            </button>
          }
        >
          {contextFilter && (
            <div
              data-testid="task-context-filter-banner"
              className="flex items-center justify-between gap-2 px-3 py-2 rounded-xl bg-blue-50 dark:bg-blue-950/60 border border-blue-200 dark:border-blue-800 text-xs text-blue-800 dark:text-blue-200"
            >
              <div className="flex items-center gap-2 min-w-0">
                <Filter className="w-3.5 h-3.5 text-blue-600 dark:text-blue-400 shrink-0" />
                <span className="truncate">
                  <strong>{contextFilter.label}</strong>
                </span>
              </div>
              {onClearContextFilter && (
                <button
                  type="button"
                  onClick={onClearContextFilter}
                  data-testid="clear-task-context-filter"
                  className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-white dark:bg-slate-900 border border-blue-200 dark:border-blue-700 text-blue-700 dark:text-blue-300 hover:bg-blue-100 dark:hover:bg-blue-900/60 font-semibold shrink-0 transition-colors"
                >
                  <X className="w-3 h-3" />
                  <span>{t.common.all}</span>
                </button>
              )}
            </div>
          )}

          {/* Quick Capture Bar */}
          <form onSubmit={handleQuickCapture} className="flex flex-wrap gap-2">
            <div className="relative flex-1 min-w-[200px]">
              <Zap className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
              <input
                type="text"
                value={quickTitle}
                onChange={(e) => setQuickTitle(e.target.value)}
                placeholder={t.tasks.quickPlaceholder}
                aria-label={t.tasks.quickPlaceholder}
                className="w-full pl-9 pr-3 py-2 text-xs rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/80 text-slate-900 dark:text-slate-100 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-blue-500/30 focus:border-blue-500"
              />
            </div>
            <button
              type="button"
              onClick={() => openCreateWithDetails(quickTitle.trim())}
              data-testid="quick-task-details-btn"
              className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-semibold rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 transition-colors"
            >
              <SlidersHorizontal className="w-3.5 h-3.5 text-slate-500" />
              {t.common.details}
            </button>
            <button
              type="submit"
              disabled={!quickTitle.trim() || isQuickSaving}
              className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold rounded-xl bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white shadow-sm transition-colors"
            >
              <Plus className="w-4 h-4" />
              {t.common.add}
            </button>
          </form>

          {/* Unified Navigation Tabs */}
          <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
            <SegmentedTabs
              activeId={activeTab}
              onChange={setActiveTab}
              items={[
                {
                  id: 'ready_now',
                  label: t.tasks.tabs.readyNow,
                  count: readyInstances.length,
                  icon: <CheckCircle2 className="w-3.5 h-3.5" />,
                },
                {
                  id: 'scheduled_waiting',
                  label: t.tasks.tabs.scheduledWaiting,
                  count: scheduledInstances.length,
                  icon: <Hourglass className="w-3.5 h-3.5" />,
                },
                {
                  id: 'definitions',
                  label: t.tasks.tabs.definitions,
                  count: definitions.length,
                  icon: <BookOpen className="w-3.5 h-3.5" />,
                },
              ]}
            />
            <span className="text-xs text-slate-400 dark:text-slate-500 hidden md:inline">
              {t.tasks.doubleClickHint}
            </span>
          </div>
        </ModuleHeader>

        {/* Tab Content Area */}
        <div className="flex-1 overflow-y-auto p-4 sm:p-5 space-y-3">
          {/* Proactive Lifecycle, Warranty & Service Alerts (PRP-CAP-020) */}
          <LifecycleAlertsBanner
            spaceId={spaceId}
            domain="ASSET,CONSUMABLE"
            refreshTrigger={refreshTrigger}
            onShowToast={onShowToast}
            onSelectItem={(cid, iid) => onNavigateToInventory?.(cid, iid)}
            onTaskCreated={async () => {
              await loadAll();
              onTaskActivity?.();
            }}
          />

          {activeTab === 'ready_now' && (
            <TaskReadyTab
              instances={readyInstances}
              actorDisplayNames={actorDisplayNames}
              canWrite={canWrite}
              contextFilter={contextFilter}
              onClearContextFilter={onClearContextFilter}
              onNavigateToInventory={onNavigateToInventory}
              onEditDefinitionId={openEditForDefinitionId}
              onClaim={(inst) => void handleClaim(inst)}
              onSnooze={(inst, mins) => void handleSnooze(inst, mins)}
              onSkip={(inst) => void handleSkip(inst)}
              onComplete={setCompletingInstance}
            />
          )}

          {activeTab === 'scheduled_waiting' && (
            <TaskScheduledTab
              instances={scheduledInstances}
              nowMs={nowMs}
              onNavigateToInventory={onNavigateToInventory}
              onEditDefinitionId={openEditForDefinitionId}
            />
          )}

          {activeTab === 'definitions' && (
            <TaskDefinitionsTab
              definitions={definitions}
              filteredDefinitions={filteredDefinitions}
              categories={categories}
              defQuery={defQuery}
              categoryFilter={categoryFilter}
              knowledgeFilter={knowledgeFilter}
              chainEditorSourceId={chainEditorSourceId}
              chainTargetId={chainTargetId}
              chainDelayMins={chainDelayMins}
              chainWindowMins={chainWindowMins}
              chainAssignMode={chainAssignMode}
              onChangeDefQuery={setDefQuery}
              onChangeCategoryFilter={setCategoryFilter}
              onChangeKnowledgeFilter={setKnowledgeFilter}
              onOpenCreate={() => openCreateWithDetails('')}
              onOpenEdit={openEditForDefinition}
              onVerifyDefinition={(def) => void handleVerifyDefinition(def)}
              onToggleChainEditor={(id) =>
                setChainEditorSourceId(chainEditorSourceId === id ? null : id)
              }
              onTriggerDefinition={(def) => void handleTriggerDefinition(def)}
              onChangeChainTargetId={setChainTargetId}
              onChangeChainDelayMins={setChainDelayMins}
              onChangeChainWindowMins={setChainWindowMins}
              onChangeChainAssignMode={setChainAssignMode}
              onSubmitFollowUp={(e, id) => void handleAddFollowUp(e, id)}
              onNavigateToInventory={onNavigateToInventory}
            />
          )}

        </div>
      </div>

      {/* Completion Modal */}
      <TaskCompletionModal
        instance={completingInstance}
        members={members}
        onClose={() => setCompletingInstance(null)}
        onSubmit={handleCompleteSubmit}
      />

      {/* Task Definition Create / Edit Modal (UX-1 & UX-2 Parity) */}
      <TaskDefinitionModal
        isOpen={defModalState.isOpen}
        mode={defModalState.mode}
        spaceId={spaceId}
        initialTitle={defModalState.initialTitle}
        initialContainerId={contextFilter?.containerId || null}
        initialAssetId={contextFilter?.assetId || null}
        definition={defModalState.definition}
        categories={categories}
        containers={containers}
        items={inventoryItems}
        members={members}
        actorDisplayNames={actorDisplayNames}
        onClose={() => setDefModalState((prev) => ({ ...prev, isOpen: false }))}
        onSubmitCreate={handleCreateTaskDefinitionSubmit}
        onSubmitUpdate={handleUpdateTaskDefinitionSubmit}
        onMediaChanged={loadAll}
        onShowToast={onShowToast}
      />
    </div>
  );
};
