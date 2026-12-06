import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  ArrowUpRight,
  Award,
  BookOpen,
  CheckCircle2,
  Clock,
  Edit3,
  Hourglass,
  ListChecks,
  Package,
  Play,
  Plus,
  Repeat,
  Wrench,
} from 'lucide-react';
import {
  Container,
  ContainerDetail,
  Item,
  ItemSearchResult,
  MemberRewardBalance,
  TaskCompletePayload,
  TaskContextFilter,
  TaskDefinition,
  TaskDefinitionCreatePayload,
  TaskDefinitionUpdatePayload,
  TaskInstance,
} from '../types/domain';
import {
  completeTaskInstance,
  createTaskDefinition,
  fetchTaskDefinitions,
  fetchTaskInstances,
  triggerTaskInstance,
  updateTaskDefinition,
} from '../api/tasks';
import { searchItems } from '../api/containers';
import { attachPendingImageSelection } from '../api/media';
import { TaskCompletionModal } from './TaskCompletionModal';
import { TaskDefinitionModal } from './TaskDefinitionModal';
import { useI18n } from '../i18n/I18nContext';

interface ContainerTasksSectionProps {
  spaceId: string;
  container: ContainerDetail;
  selectedItem: Item | null;
  allContainers: Container[];
  members: MemberRewardBalance[];
  actorDisplayNames?: Record<string, string | null>;
  canWrite?: boolean;
  refreshTrigger?: number;
  onShowToast?: (message: string, type?: 'success' | 'error') => void;
  onTaskActivity?: () => void | Promise<void>;
  onNavigateToTasks?: (filter: TaskContextFilter) => void;
  onLinkedTaskCountsChange?: (counts: {
    totalContainerTasks: number;
    byAssetId: Record<string, number>;
  }) => void;
}

export const ContainerTasksSection: React.FC<ContainerTasksSectionProps> = ({
  spaceId,
  container,
  selectedItem,
  allContainers,
  members,
  actorDisplayNames,
  canWrite = true,
  refreshTrigger = 0,
  onShowToast,
  onTaskActivity,
  onNavigateToTasks,
  onLinkedTaskCountsChange,
}) => {
  const { locale, t } = useI18n();
  const [readyInstances, setReadyInstances] = useState<TaskInstance[]>([]);
  const [scheduledInstances, setScheduledInstances] = useState<TaskInstance[]>([]);
  const [definitions, setDefinitions] = useState<TaskDefinition[]>([]);
  const [spaceItems, setSpaceItems] = useState<ItemSearchResult[]>([]);
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [scopeMode, setScopeMode] = useState<'container' | 'item'>(() =>
    selectedItem ? 'item' : 'container'
  );

  const [completingInstance, setCompletingInstance] = useState<TaskInstance | null>(null);
  const [defModalState, setDefModalState] = useState<{
    isOpen: boolean;
    mode: 'create' | 'edit';
    definition: TaskDefinition | null;
  }>({
    isOpen: false,
    mode: 'create',
    definition: null,
  });

  const fetchSeqRef = useRef<number>(0);

  // Follow item selection cleanly: selecting an item narrows to it; clearing restores container view
  useEffect(() => {
    setScopeMode(selectedItem ? 'item' : 'container');
  }, [selectedItem?.id]);

  const loadTasks = useCallback(async () => {
    const seq = ++fetchSeqRef.current;
    setIsLoading(true);
    try {
      const filterOpts = { containerId: container.id, includeSubcontainers: true };
      const [ready, waiting, defs] = await Promise.all([
        fetchTaskInstances(spaceId, 'ready_now', filterOpts),
        fetchTaskInstances(spaceId, 'scheduled_waiting', filterOpts),
        fetchTaskDefinitions(spaceId, filterOpts),
      ]);
      if (seq !== fetchSeqRef.current) return;

      setReadyInstances(ready);
      setScheduledInstances(waiting);
      setDefinitions(defs);

      const byAssetId: Record<string, number> = {};
      for (const def of defs) {
        if (def.asset_id) {
          byAssetId[def.asset_id] = (byAssetId[def.asset_id] || 0) + 1;
        }
      }
      onLinkedTaskCountsChange?.({
        totalContainerTasks: defs.length,
        byAssetId,
      });
    } catch (err: any) {
      if (seq === fetchSeqRef.current) {
        onShowToast?.(err.message || 'Kunne ikke laste tilknyttede oppgaver', 'error');
      }
    } finally {
      if (seq === fetchSeqRef.current) {
        setIsLoading(false);
      }
    }
  }, [spaceId, container.id, onLinkedTaskCountsChange, onShowToast]);

  useEffect(() => {
    loadTasks();
  }, [loadTasks, refreshTrigger]);

  const ensureSpaceItemsLoaded = useCallback(async () => {
    try {
      const items = await searchItems(spaceId, {});
      setSpaceItems(items);
    } catch {
      // Fallback to items already present in this container
      setSpaceItems(
        (container.items || []).map((i) => ({
          ...i,
          path: container.name,
          container_name: container.name,
        }))
      );
    }
  }, [spaceId, container.items, container.name]);

  const isItemScoped = Boolean(selectedItem && scopeMode === 'item');

  const visibleReadyInstances = useMemo(() => {
    if (!isItemScoped || !selectedItem) return readyInstances;
    return readyInstances.filter((inst) => inst.asset_id === selectedItem.id);
  }, [readyInstances, isItemScoped, selectedItem]);

  const visibleScheduledInstances = useMemo(() => {
    if (!isItemScoped || !selectedItem) return scheduledInstances;
    return scheduledInstances.filter((inst) => inst.asset_id === selectedItem.id);
  }, [scheduledInstances, isItemScoped, selectedItem]);

  const visibleDefinitions = useMemo(() => {
    if (!isItemScoped || !selectedItem) return definitions;
    return definitions.filter((def) => def.asset_id === selectedItem.id);
  }, [definitions, isItemScoped, selectedItem]);

  const categories = useMemo(() => {
    const set = new Set<string>();
    definitions.forEach((d) => {
      if (d.category) set.add(d.category);
    });
    return Array.from(set).sort();
  }, [definitions]);

  const openCreateModal = () => {
    void ensureSpaceItemsLoaded();
    setDefModalState({
      isOpen: true,
      mode: 'create',
      definition: null,
    });
  };

  const openEditForDefinition = (def: TaskDefinition) => {
    void ensureSpaceItemsLoaded();
    setDefModalState({
      isOpen: true,
      mode: 'edit',
      definition: def,
    });
  };

  const openEditForDefinitionId = (taskDefId: string) => {
    const matched = definitions.find((d) => d.id === taskDefId);
    if (!matched) {
      onShowToast?.('Fant ikke oppgavemalen for redigering.', 'error');
      return;
    }
    openEditForDefinition(matched);
  };

  const handleCreateTask = async (
    payload: TaskDefinitionCreatePayload,
    pendingSelection?: import('../types/domain').PendingImageSelection | null
  ) => {
    const created = await createTaskDefinition(spaceId, payload);
    if (pendingSelection) {
      await attachPendingImageSelection(
        spaceId,
        { taskDefinitionId: created.id },
        pendingSelection
      );
    }
    onShowToast?.(`Opprettet oppgavemal «${created.title}».`, 'success');
    await loadTasks();
    await onTaskActivity?.();
  };

  const handleUpdateTask = async (
    taskDefId: string,
    payload: TaskDefinitionUpdatePayload
  ) => {
    const updated = await updateTaskDefinition(spaceId, taskDefId, payload);
    onShowToast?.(`Oppdaterte «${updated.title}».`, 'success');
    await loadTasks();
    await onTaskActivity?.();
  };

  const handleCompleteSubmit = async (instanceId: string, payload: TaskCompletePayload) => {
    const res = await completeTaskInstance(spaceId, instanceId, payload);
    const bonusText = res.bonus_applied ? ' inkl. +20% tidsfristbonus!' : '';
    const deductText =
      res.deducted_resources.length > 0
        ? ` Trukket ${res.deducted_resources.length} forbruksvare(r) fra lager.`
        : '';
    onShowToast?.(
      `Fullført! +${res.points_earned} poeng${bonusText}${deductText}`,
      'success'
    );
    await loadTasks();
    await onTaskActivity?.();
  };

  const handleTriggerDefinition = async (def: TaskDefinition) => {
    try {
      await triggerTaskInstance(spaceId, def.id);
      onShowToast?.(`Startet ny instans av «${def.title}».`, 'success');
      await loadTasks();
      await onTaskActivity?.();
    } catch (err: any) {
      onShowToast?.(err.message || 'Kunne ikke starte oppgave', 'error');
    }
  };

  const handleOpenInTasksBoard = () => {
    if (!onNavigateToTasks) return;
    if (isItemScoped && selectedItem) {
      onNavigateToTasks({
        assetId: selectedItem.id,
        label: `${container.name} • ${selectedItem.name}`,
      });
    } else {
      onNavigateToTasks({
        containerId: container.id,
        includeSubcontainers: true,
        label: container.name,
      });
    }
  };

  const totalVisibleActive = visibleReadyInstances.length + visibleScheduledInstances.length;
  const effectiveSpaceItems =
    spaceItems.length > 0
      ? spaceItems
      : (container.items || []).map((i) => ({
          ...i,
          path: container.name,
          container_name: container.name,
        }));

  return (
    <section
      data-testid="container-tasks-section"
      aria-label="Vedlikehold og oppgaver"
      className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 shadow-xs overflow-hidden shrink-0"
    >
      {/* Section Header */}
      <div className="p-4 border-b border-slate-100 dark:border-slate-800 flex flex-wrap items-center justify-between gap-3 bg-slate-50/50 dark:bg-slate-800/40">
        <div className="flex items-center gap-2.5 flex-wrap">
          <div className="flex items-center gap-2">
            <Wrench className="w-4 h-4 text-blue-600 dark:text-blue-400" />
            <h2 className="text-xs font-bold text-slate-800 dark:text-slate-200 uppercase tracking-wider">
              {locale === 'no' ? 'Vedlikehold & Oppgaver' : 'Maintenance & Tasks'}
            </h2>
          </div>
          {(visibleDefinitions.length > 0 || totalVisibleActive > 0) && (
            <span className="text-xs font-medium px-2 py-0.5 rounded-full bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300">
              {visibleDefinitions.length} · {totalVisibleActive}
            </span>
          )}

          {/* Scope switcher when an item is selected */}
          {selectedItem && (
            <div className="inline-flex items-center p-0.5 rounded-lg bg-slate-100 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-xs">
              <button
                type="button"
                data-testid="container-tasks-scope-item"
                onClick={() => setScopeMode('item')}
                className={`px-2 py-0.5 rounded-md font-semibold transition-colors ${
                  scopeMode === 'item'
                    ? 'bg-white dark:bg-slate-900 text-blue-600 dark:text-blue-400 shadow-sm'
                    : 'text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white'
                }`}
              >
                {selectedItem.name}
              </button>
              <button
                type="button"
                data-testid="container-tasks-scope-container"
                onClick={() => setScopeMode('container')}
                className={`px-2 py-0.5 rounded-md font-semibold transition-colors ${
                  scopeMode === 'container'
                    ? 'bg-white dark:bg-slate-900 text-blue-600 dark:text-blue-400 shadow-sm'
                    : 'text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white'
                }`}
              >
                {container.name}
              </button>
            </div>
          )}
        </div>

        <div className="flex items-center gap-2 flex-wrap">
          <button
            type="button"
            onClick={openCreateModal}
            data-testid="container-add-task-btn"
            className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-semibold rounded-lg bg-blue-600 hover:bg-blue-700 text-white shadow-sm transition-colors"
          >
            <Plus className="w-3.5 h-3.5" />
            <span>{locale === 'no' ? 'Ny oppgave' : 'New Task'}</span>
          </button>

          {onNavigateToTasks && (
            <button
              type="button"
              onClick={handleOpenInTasksBoard}
              data-testid="container-open-tasks-btn"
              className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-semibold rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 transition-colors"
            >
              <span>{t.today.openTasks}</span>
              <ArrowUpRight className="w-3.5 h-3.5" />
            </button>
          )}
        </div>
      </div>

      {/* Section Content */}
      <div className="p-4 space-y-4">
        {isLoading && definitions.length === 0 ? (
          <div className="space-y-2 animate-pulse" aria-label={t.common.loading}>
            <div className="h-10 rounded-lg bg-slate-100 dark:bg-slate-800" />
          </div>
        ) : visibleDefinitions.length === 0 && totalVisibleActive === 0 ? (
          <div className="flex items-center justify-between gap-3 py-2 px-3 rounded-lg bg-slate-50/70 dark:bg-slate-800/30 text-xs text-slate-500 dark:text-slate-400">
            <span className="inline-flex items-center gap-2">
              <ListChecks className="w-4 h-4 text-slate-400 shrink-0" />
              <span>
                {isItemScoped && selectedItem
                  ? locale === 'no'
                    ? `Ingen oppgaver knyttet til «${selectedItem.name}» ennå.`
                    : `No tasks linked to "${selectedItem.name}" yet.`
                  : locale === 'no'
                  ? `Ingen oppgaver knyttet til «${container.name}» ennå.`
                  : `No tasks linked to "${container.name}" yet.`}
              </span>
            </span>
          </div>
        ) : (
          <div className="space-y-4">
            {/* Active & Scheduled Task Instances */}
            {totalVisibleActive > 0 && (
              <div className="space-y-2">
                <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                  Aktive &amp; Planlagte Oppgaver ({totalVisibleActive})
                </div>
                <div className="space-y-2">
                  {visibleReadyInstances.map((inst) => (
                    <div
                      key={inst.id}
                      onDoubleClick={() => openEditForDefinitionId(inst.task_def_id)}
                      title="Dobbeltklikk for å redigere oppgavemal"
                      data-testid={`container-task-instance-${inst.id}`}
                      className="p-3 rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50/60 dark:bg-slate-800/40 hover:border-indigo-300 dark:hover:border-indigo-700 transition-colors cursor-pointer select-none flex flex-col sm:flex-row sm:items-center justify-between gap-2.5"
                    >
                      <div className="space-y-1 min-w-0">
                        <div className="flex items-center flex-wrap gap-1.5">
                          <span className="px-2 py-0.5 text-[10px] font-semibold rounded-md bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800">
                            Klar nå
                          </span>
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 text-[10px] font-semibold rounded-md bg-blue-50 dark:bg-blue-950/60 text-blue-700 dark:text-blue-300">
                            <Award className="w-3 h-3" />
                            {inst.base_points ?? 10} p
                          </span>
                          {inst.asset_name && !isItemScoped && (
                            <span className="inline-flex items-center gap-1 px-2 py-0.5 text-[10px] font-medium rounded-md bg-sky-50 dark:bg-sky-950/50 text-sky-700 dark:text-sky-300 border border-sky-200 dark:border-sky-800">
                              <Package className="w-3 h-3" />
                              {inst.asset_name}
                            </span>
                          )}
                          {inst.has_low_stock_resources && (
                            <span
                              data-testid={`container-task-low-stock-${inst.id}`}
                              className="inline-flex items-center gap-1 px-2 py-0.5 text-[10px] font-semibold rounded-md bg-amber-50 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300 border border-amber-300 dark:border-amber-700"
                            >
                              <AlertTriangle className="w-3 h-3" />
                              Lav beholdning ({inst.low_stock_resource_count})
                            </span>
                          )}
                        </div>
                        <div className="text-xs font-bold text-slate-900 dark:text-slate-100 truncate">
                          {inst.task_title}
                        </div>
                        <div className="flex items-center gap-3 text-[11px] text-slate-500 dark:text-slate-400">
                          <span className="inline-flex items-center gap-1">
                            <Clock className="w-3 h-3" />~{inst.estimated_minutes ?? 10} min
                          </span>
                          {(inst.knowledge_content?.steps?.length || 0) > 0 && (
                            <span>{inst.knowledge_content?.steps?.length} steg</span>
                          )}
                        </div>
                      </div>

                      <div
                        className="flex items-center gap-1.5 shrink-0"
                        onDoubleClick={(e) => e.stopPropagation()}
                      >
                        <button
                          type="button"
                          onClick={() => openEditForDefinitionId(inst.task_def_id)}
                          className="inline-flex items-center gap-1 px-2 py-1 text-xs font-medium rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 transition-colors"
                        >
                          <Edit3 className="w-3 h-3" />
                          <span>Rediger</span>
                        </button>
                        <button
                          type="button"
                          onClick={() => setCompletingInstance(inst)}
                          data-testid={`container-complete-task-btn-${inst.id}`}
                          className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-semibold rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white shadow-xs transition-colors"
                        >
                          <CheckCircle2 className="w-3.5 h-3.5" />
                          <span>Fullfør</span>
                        </button>
                      </div>
                    </div>
                  ))}

                  {visibleScheduledInstances.map((inst) => (
                    <div
                      key={inst.id}
                      onDoubleClick={() => openEditForDefinitionId(inst.task_def_id)}
                      className="p-3 rounded-xl border border-indigo-200 dark:border-indigo-900/70 bg-indigo-50/40 dark:bg-indigo-950/20 flex items-center justify-between gap-2.5 cursor-pointer select-none"
                    >
                      <div className="flex items-center gap-2 min-w-0 text-xs">
                        <Hourglass className="w-3.5 h-3.5 text-indigo-500 shrink-0" />
                        <span className="font-semibold text-slate-800 dark:text-slate-200 truncate">
                          {inst.task_title}
                        </span>
                        <span className="text-[11px] text-indigo-600 dark:text-indigo-400 shrink-0">
                          Venter
                        </span>
                      </div>
                      <button
                        type="button"
                        onClick={() => openEditForDefinitionId(inst.task_def_id)}
                        onDoubleClick={(e) => e.stopPropagation()}
                        className="inline-flex items-center gap-1 px-2 py-1 text-xs font-medium rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-200"
                      >
                        <Edit3 className="w-3 h-3" />
                        <span>Rediger</span>
                      </button>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Linked KCS Templates */}
            {visibleDefinitions.length > 0 && (
              <div className="space-y-2">
                <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400 flex items-center gap-1.5">
                  <BookOpen className="w-3.5 h-3.5" />
                  Tilknyttede KCS-maler ({visibleDefinitions.length})
                </div>
                <div className="space-y-2">
                  {visibleDefinitions.map((def) => (
                    <div
                      key={def.id}
                      onDoubleClick={() => openEditForDefinition(def)}
                      title="Dobbeltklikk for å redigere mal og KCS-sjekkliste"
                      data-testid={`container-task-def-${def.id}`}
                      className="p-3 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 hover:border-indigo-300 dark:hover:border-indigo-700 transition-colors cursor-pointer select-none flex flex-col sm:flex-row sm:items-center justify-between gap-2.5"
                    >
                      <div className="space-y-1 min-w-0">
                        <div className="flex items-center flex-wrap gap-1.5">
                          <span
                            className={`px-1.5 py-0.5 text-[10px] font-semibold rounded border ${
                              def.knowledge_status === 'VERIFIED'
                                ? 'bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 border-emerald-200 dark:border-emerald-800'
                                : 'bg-amber-50 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300 border-amber-200 dark:border-amber-800'
                            }`}
                          >
                            {def.knowledge_status}
                          </span>
                          {def.recurrence_rule && (
                            <span className="inline-flex items-center gap-1 px-1.5 py-0.5 text-[10px] rounded bg-blue-50 dark:bg-blue-950/60 text-blue-700 dark:text-blue-300">
                              <Repeat className="w-2.5 h-2.5" />
                              {def.recurrence_rule.mode}
                            </span>
                          )}
                          {def.asset_name && !isItemScoped && (
                            <span className="inline-flex items-center gap-1 px-1.5 py-0.5 text-[10px] rounded bg-sky-50 dark:bg-sky-950/50 text-sky-700 dark:text-sky-300 border border-sky-200 dark:border-sky-800">
                              <Package className="w-2.5 h-2.5" />
                              {def.asset_name}
                            </span>
                          )}
                          {def.has_low_stock_resources && (
                            <span
                              data-testid={`container-def-low-stock-${def.id}`}
                              className="inline-flex items-center gap-1 px-1.5 py-0.5 text-[10px] font-semibold rounded bg-amber-50 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300 border border-amber-300 dark:border-amber-700"
                            >
                              <AlertTriangle className="w-2.5 h-2.5" />
                              Lav beholdning
                            </span>
                          )}
                        </div>
                        <div className="text-xs font-bold text-slate-900 dark:text-slate-100 truncate">
                          {def.title}
                        </div>
                        {def.knowledge_content.steps.length > 0 && (
                          <div className="text-[11px] text-slate-500 dark:text-slate-400 truncate">
                            <strong>Steg:</strong> {def.knowledge_content.steps.join(' → ')}
                          </div>
                        )}
                      </div>

                      <div
                        className="flex items-center gap-1.5 shrink-0"
                        onDoubleClick={(e) => e.stopPropagation()}
                      >
                        {canWrite && (
                          <>
                            <button
                              type="button"
                              onClick={() => openEditForDefinition(def)}
                              className="inline-flex items-center gap-1 px-2 py-1 text-xs font-medium rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 transition-colors"
                            >
                              <Edit3 className="w-3 h-3" />
                              <span>Rediger</span>
                            </button>
                            <button
                              type="button"
                              onClick={() => void handleTriggerDefinition(def)}
                              data-testid={`container-trigger-task-btn-${def.id}`}
                              className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-semibold rounded-lg bg-blue-600 hover:bg-blue-700 text-white transition-colors"
                            >
                              <Play className="w-3 h-3" />
                              <span>Start nå</span>
                            </button>
                          </>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </div>

      {/* Completion Modal */}
      <TaskCompletionModal
        instance={completingInstance}
        members={members}
        onClose={() => setCompletingInstance(null)}
        onSubmit={handleCompleteSubmit}
      />

      {/* Task Definition Create / Edit Modal pre-filled with active container/item */}
      <TaskDefinitionModal
        isOpen={defModalState.isOpen}
        mode={defModalState.mode}
        spaceId={spaceId}
        initialTitle=""
        initialContainerId={container.id}
        initialAssetId={selectedItem?.id || null}
        definition={defModalState.definition}
        categories={categories}
        containers={allContainers}
        items={effectiveSpaceItems}
        members={members}
        actorDisplayNames={actorDisplayNames}
        onClose={() => setDefModalState((prev) => ({ ...prev, isOpen: false }))}
        onSubmitCreate={handleCreateTask}
        onSubmitUpdate={handleUpdateTask}
        onMediaChanged={loadTasks}
        onShowToast={onShowToast}
      />
    </section>
  );
};
