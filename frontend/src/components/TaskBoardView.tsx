import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  ArrowUpRight,
  Award,
  BookOpen,
  CheckCircle2,
  Clock,
  Edit3,
  FastForward,
  Filter,
  GitBranch,
  Hourglass,
  ListChecks,
  Package,
  Play,
  Plus,
  RefreshCw,
  Repeat,
  ShieldCheck,
  SlidersHorizontal,
  Timer,
  UserCheck,
  X,
  Zap,
} from 'lucide-react';
import {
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
  TaskResourceRequirement,
} from '../types/domain';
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
} from '../api/tasks';
import { fetchContainers, searchItems } from '../api/containers';
import { TaskCompletionModal } from './TaskCompletionModal';
import { TaskDefinitionModal } from './TaskDefinitionModal';
import { LifecycleAlertsBanner } from './LifecycleAlertsBanner';

interface TaskBoardViewProps {
  spaceId: string;
  members?: MemberRewardBalance[];
  refreshTrigger?: number;
  contextFilter?: TaskContextFilter | null;
  onClearContextFilter?: () => void;
  onNavigateToInventory?: (containerId: string, itemId?: string | null) => void;
  onShowToast: (message: string, type?: 'success' | 'error') => void;
  onTaskActivity?: () => void;
}

type BoardTab = 'ready_now' | 'scheduled_waiting' | 'definitions';

function parseUtcIso(iso: string): Date {
  const trimmed = (iso || '').trim();
  const hasTz = /Z$|[+-]\d{2}:?\d{2}$/i.test(trimmed);
  return new Date(hasTz ? trimmed : `${trimmed}Z`);
}

function formatCountdown(targetIso: string, nowMs: number): string {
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

function formatDueText(dueIso?: string | null): string | null {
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

export const TaskBoardView: React.FC<TaskBoardViewProps> = ({
  spaceId,
  members = [],
  refreshTrigger,
  contextFilter = null,
  onClearContextFilter,
  onNavigateToInventory,
  onShowToast,
  onTaskActivity,
}) => {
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

  const loadAll = useCallback(async () => {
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
      setReadyInstances(ready);
      setScheduledInstances(waiting);
      setDefinitions(defs);
      setContainers(containerList);
      setInventoryItems(itemList);
    } catch (err: any) {
      onShowToast(err.message || 'Kunne ikke laste oppgavedata', 'error');
    } finally {
      setIsLoading(false);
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

  const handleCreateTaskDefinitionSubmit = async (payload: TaskDefinitionCreatePayload) => {
    const created = await createTaskDefinition(spaceId, payload);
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

  const renderLocationPill = (entity: {
    id: string;
    container_id?: string | null;
    container_name?: string | null;
    container_path?: string | null;
    asset_id?: string | null;
    asset_name?: string | null;
    asset_container_id?: string | null;
  }) => {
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
  };

  const renderLowStockBadge = (entity: {
    id: string;
    has_low_stock_resources?: boolean;
    low_stock_resource_count?: number;
    resource_requirements?: TaskResourceRequirement[];
  }) => {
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
  };

  const renderLowStockChips = (entity: {
    id: string;
    resource_requirements?: TaskResourceRequirement[];
  }) => {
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
  };

  return (
    <div className="h-full flex flex-col overflow-hidden">
      {/* Main Task & KCS Workspace */}
      <div className="flex-1 flex flex-col overflow-hidden">
        {/* Quick Capture Bar & Tabs */}
        <div className="p-4 sm:p-5 bg-white dark:bg-slate-900 border-b border-slate-200 dark:border-slate-800 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-bold text-slate-900 dark:text-slate-100 flex items-center gap-2">
                <ListChecks className="w-5 h-5 text-blue-600 dark:text-blue-400" />
                Oppgavetavle, KCS & Kjeder
              </h2>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Hurtigregistrering, kjedede husarbeidsprosesser og gjenbrukbar kunnskapsbase
              </p>
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={loadAll}
                className="p-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
                title="Oppdater oppgaver"
              >
                <RefreshCw className={`w-4 h-4 ${isLoading ? 'animate-spin' : ''}`} />
              </button>
            </div>
          </div>

          {contextFilter && (
            <div
              data-testid="task-context-filter-banner"
              className="flex items-center justify-between gap-2 px-3 py-2 rounded-xl bg-indigo-50 dark:bg-indigo-950/60 border border-indigo-200 dark:border-indigo-800 text-xs text-indigo-800 dark:text-indigo-200"
            >
              <div className="flex items-center gap-2 min-w-0">
                <Filter className="w-3.5 h-3.5 text-indigo-600 dark:text-indigo-400 shrink-0" />
                <span className="truncate">
                  Filtrert på lagerkontekst: <strong>{contextFilter.label}</strong>
                </span>
              </div>
              {onClearContextFilter && (
                <button
                  type="button"
                  onClick={onClearContextFilter}
                  data-testid="clear-task-context-filter"
                  className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-white dark:bg-slate-900 border border-indigo-200 dark:border-indigo-700 text-indigo-700 dark:text-indigo-300 hover:bg-indigo-100 dark:hover:bg-indigo-900/60 font-semibold shrink-0 transition-colors"
                >
                  <X className="w-3 h-3" />
                  <span>Vis alle oppgaver</span>
                </button>
              )}
            </div>
          )}

          {/* Quick Capture Bar */}
          <form onSubmit={handleQuickCapture} className="flex flex-wrap gap-2">
            <div className="relative flex-1 min-w-[200px]">
              <Zap className="w-4 h-4 text-amber-500 absolute left-3 top-2.5" />
              <input
                type="text"
                value={quickTitle}
                onChange={(e) => setQuickTitle(e.target.value)}
                placeholder="Hurtiglogg: Skriv oppgavetittel og trykk Enter for umiddelbar registrering (DRAFT)..."
                aria-label="Hurtigregistrering av oppgave"
                className="w-full pl-9 pr-3 py-2 text-xs rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/80 text-slate-900 dark:text-slate-100 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-blue-500/30 focus:border-blue-500"
              />
            </div>
            <button
              type="button"
              onClick={() => openCreateWithDetails(quickTitle.trim())}
              data-testid="quick-task-details-btn"
              title="Opprett oppgave med sjekkliste, gjentakelse og utstyrskobling"
              className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-semibold rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 transition-colors"
            >
              <SlidersHorizontal className="w-3.5 h-3.5 text-indigo-500" />
              + Detaljer
            </button>
            <button
              type="submit"
              disabled={!quickTitle.trim() || isQuickSaving}
              className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold rounded-xl bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white shadow-xs transition-colors"
            >
              <Plus className="w-4 h-4" />
              Legg til
            </button>
          </form>

          {/* Navigation Tabs */}
          <div className="flex flex-wrap items-center gap-2 border-t border-slate-100 dark:border-slate-800 pt-3">
            <button
              type="button"
              onClick={() => setActiveTab('ready_now')}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition-colors ${
                activeTab === 'ready_now'
                  ? 'bg-blue-600 text-white shadow-xs'
                  : 'bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-slate-700'
              }`}
            >
              <CheckCircle2 className="w-3.5 h-3.5" />
              Klar nå ({readyInstances.length})
            </button>
            <button
              type="button"
              onClick={() => setActiveTab('scheduled_waiting')}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition-colors ${
                activeTab === 'scheduled_waiting'
                  ? 'bg-indigo-600 text-white shadow-xs'
                  : 'bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-slate-700'
              }`}
            >
              <Hourglass className="w-3.5 h-3.5" />
              Pågår / Venter ({scheduledInstances.length})
            </button>
            <button
              type="button"
              onClick={() => setActiveTab('definitions')}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition-colors ${
                activeTab === 'definitions'
                  ? 'bg-emerald-600 text-white shadow-xs'
                  : 'bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-slate-700'
              }`}
            >
              <BookOpen className="w-3.5 h-3.5" />
              Kunnskapsbase & Maler ({definitions.length})
            </button>
            <span className="text-[11px] text-slate-400 dark:text-slate-500 hidden md:inline ml-auto">
              Dobbeltklikk på en oppgave for å redigere detaljer og sjekkliste
            </span>
          </div>
        </div>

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

          {/* TAB 1: READY NOW */}
          {activeTab === 'ready_now' && (
            <>
              {readyInstances.length === 0 ? (
                <div className="text-center py-12 px-4 bg-white dark:bg-slate-900 rounded-2xl border border-dashed border-slate-200 dark:border-slate-800">
                  <CheckCircle2 className="w-8 h-8 text-emerald-500 mx-auto mb-2" />
                  <p className="text-sm font-semibold text-slate-800 dark:text-slate-200">
                    {contextFilter
                      ? `Ingen åpne oppgaver for «${contextFilter.label}» akkurat nå`
                      : 'Ingen åpne oppgaver akkurat nå!'}
                  </p>
                  <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
                    {contextFilter
                      ? 'Prøv «Pågår / Venter» eller «Kunnskapsbase & Maler», opprett med «+ Detaljer», eller fjern kontekstfilteret.'
                      : 'Bruk hurtigloggen over, eller åpne Mer-menyen (⋯) øverst til høyre → «Seed standardkatalog» for å legge inn husarbeid- og klesvaskmalene.'}
                  </p>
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
              ) : (
                readyInstances.map((inst) => {
                  const isBounty = !inst.assigned_to;
                  const dueText = formatDueText(inst.due_at);
                  const stepCount = inst.knowledge_content?.steps?.length || 0;
                  const pitfallCount = inst.knowledge_content?.pitfalls?.length || 0;

                  return (
                    <div
                      key={inst.id}
                      onDoubleClick={() => openEditForDefinitionId(inst.task_def_id)}
                      title="Dobbeltklikk for å redigere oppgavemal og detaljer"
                      data-testid={`task-instance-card-${inst.id}`}
                      className={`p-4 rounded-xl bg-white dark:bg-slate-900 border transition-shadow hover:shadow-sm hover:border-blue-300 dark:hover:border-blue-700 cursor-pointer select-none ${
                        inst.is_chained_deadline_bonus_eligible
                          ? 'border-indigo-300 dark:border-indigo-700 ring-1 ring-indigo-500/20'
                          : 'border-slate-200 dark:border-slate-800'
                      }`}
                    >
                      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                        <div className="space-y-1.5">
                          <div className="flex items-center flex-wrap gap-1.5">
                            {inst.category && (
                              <span className="px-2 py-0.5 text-[11px] font-semibold rounded-md bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300">
                                {inst.category}
                              </span>
                            )}
                            {isBounty ? (
                              <span className="px-2 py-0.5 text-[11px] font-semibold rounded-md bg-amber-50 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300 border border-amber-200 dark:border-amber-800">
                                Åpen Tavle (Bounty)
                              </span>
                            ) : (
                              <span className="inline-flex items-center gap-1 px-2 py-0.5 text-[11px] font-semibold rounded-md bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800">
                                <UserCheck className="w-3 h-3" />
                                {inst.assigned_to_email || 'Tildelt'}
                              </span>
                            )}
                            {inst.status === 'SNOOZED' && (
                              <span className="px-2 py-0.5 text-[11px] font-semibold rounded-md bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-400">
                                Utsatt
                              </span>
                            )}
                            {inst.is_chained_deadline_bonus_eligible && (
                              <span className="inline-flex items-center gap-1 px-2 py-0.5 text-[11px] font-semibold rounded-md bg-indigo-50 dark:bg-indigo-950/70 text-indigo-700 dark:text-indigo-300 border border-indigo-200 dark:border-indigo-800">
                                <GitBranch className="w-3 h-3" />
                                Tidskritisk kjede (+20% bonus)
                              </span>
                            )}
                            <span className="inline-flex items-center gap-1 px-2 py-0.5 text-[11px] font-semibold rounded-md bg-blue-50 dark:bg-blue-950/60 text-blue-700 dark:text-blue-300">
                              <Award className="w-3 h-3" />
                              {inst.base_points ?? 10} p
                            </span>
                            {renderLocationPill(inst)}
                            {renderLowStockBadge(inst)}
                          </div>

                          <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100">
                            {inst.task_title}
                          </h3>

                          <div className="flex items-center flex-wrap gap-3 text-[11px] text-slate-500 dark:text-slate-400">
                            <span className="inline-flex items-center gap-1">
                              <Clock className="w-3 h-3" />~{inst.estimated_minutes ?? 10} min
                            </span>
                            {dueText && <span className="font-medium text-indigo-600 dark:text-indigo-400">{dueText}</span>}
                            {stepCount > 0 && <span>{stepCount} sjekkliste-steg</span>}
                            {pitfallCount > 0 && (
                              <span className="inline-flex items-center gap-1 text-amber-600 dark:text-amber-400 font-medium">
                                <AlertTriangle className="w-3 h-3" />
                                {pitfallCount} fallgruve(r)
                              </span>
                            )}
                            {inst.resource_requirements.length > 0 && (
                              <span>{inst.resource_requirements.length} forbruksvare(r)</span>
                            )}
                            {inst.parent_task_title && (
                              <span>Etter: {inst.parent_task_title}</span>
                            )}
                          </div>
                          {renderLowStockChips(inst)}
                        </div>

                        {/* Actions */}
                        <div
                          className="flex items-center flex-wrap gap-1.5 shrink-0"
                          onDoubleClick={(e) => e.stopPropagation()}
                        >
                          <button
                            type="button"
                            onClick={() => openEditForDefinitionId(inst.task_def_id)}
                            title="Rediger oppgavemal og sjekkliste"
                            data-testid={`edit-task-btn-${inst.id}`}
                            className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-medium rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 transition-colors"
                          >
                            <Edit3 className="w-3.5 h-3.5 text-slate-500 dark:text-slate-400" />
                            <span>Rediger</span>
                          </button>
                          {isBounty && (
                            <button
                              type="button"
                              onClick={() => handleClaim(inst)}
                              className="px-2.5 py-1.5 text-xs font-semibold rounded-lg border border-amber-200 dark:border-amber-800 bg-amber-50 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300 hover:bg-amber-100 dark:hover:bg-amber-900/60 transition-colors"
                            >
                              Ta oppgaven
                            </button>
                          )}
                          <button
                            type="button"
                            onClick={() => handleSnooze(inst, 120)}
                            title="Utsett 2 timer"
                            className="px-2.5 py-1.5 text-xs font-medium rounded-lg border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
                          >
                            +2t
                          </button>
                          <button
                            type="button"
                            onClick={() => handleSkip(inst)}
                            title="Hopp over (0 poeng)"
                            className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-medium rounded-lg border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-rose-50 dark:hover:bg-rose-950/50 hover:text-rose-700 dark:hover:text-rose-300 transition-colors"
                          >
                            <FastForward className="w-3.5 h-3.5" />
                            Hopp over
                          </button>
                          <button
                            type="button"
                            onClick={() => setCompletingInstance(inst)}
                            className="inline-flex items-center gap-1 px-3 py-1.5 text-xs font-semibold rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white shadow-xs transition-colors"
                          >
                            <CheckCircle2 className="w-3.5 h-3.5" />
                            Fullfør
                          </button>
                        </div>
                      </div>
                    </div>
                  );
                })
              )}
            </>
          )}

          {/* TAB 2: SCHEDULED WAITING */}
          {activeTab === 'scheduled_waiting' && (
            <>
              {scheduledInstances.length === 0 ? (
                <div className="text-center py-12 px-4 bg-white dark:bg-slate-900 rounded-2xl border border-dashed border-slate-200 dark:border-slate-800">
                  <Hourglass className="w-8 h-8 text-indigo-400 mx-auto mb-2" />
                  <p className="text-sm font-semibold text-slate-800 dark:text-slate-200">
                    Ingen ventende kjedeoppgaver akkurat nå
                  </p>
                  <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
                    Når du fullfører en oppgave med tidsforsinkelse (f.eks. vaskemaskin), vises neste steg her med nedtelling.
                  </p>
                </div>
              ) : (
                scheduledInstances.map((inst) => (
                  <div
                    key={inst.id}
                    onDoubleClick={() => openEditForDefinitionId(inst.task_def_id)}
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
                          <span className="text-[11px] text-slate-500 dark:text-slate-400">{inst.category}</span>
                        )}
                        {renderLocationPill(inst)}
                        {renderLowStockBadge(inst)}
                      </div>
                      {inst.parent_task_title && (
                        <p className="text-xs text-slate-500 dark:text-slate-400">
                          Utløst av: <strong>{inst.parent_task_title}</strong>
                        </p>
                      )}
                      {renderLowStockChips(inst)}
                    </div>
                    <div
                      className="flex items-center gap-3 shrink-0"
                      onDoubleClick={(e) => e.stopPropagation()}
                    >
                      <div className="text-right text-xs text-slate-500 dark:text-slate-400">
                        <div>Klar kl. {parseUtcIso(inst.available_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</div>
                        {inst.due_at && (
                          <div className="text-[11px] text-indigo-600 dark:text-indigo-400">
                            Frist kl. {parseUtcIso(inst.due_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                          </div>
                        )}
                      </div>
                      <button
                        type="button"
                        onClick={() => openEditForDefinitionId(inst.task_def_id)}
                        className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-medium rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 transition-colors"
                      >
                        <Edit3 className="w-3.5 h-3.5 text-slate-500 dark:text-slate-400" />
                        <span>Rediger</span>
                      </button>
                    </div>
                  </div>
                ))
              )}
            </>
          )}

          {/* TAB 3: KNOWLEDGE BASE & DEFINITIONS */}
          {activeTab === 'definitions' && (
            <div className="space-y-3">
              {/* Filters */}
              <div className="flex flex-wrap items-center gap-2 bg-white dark:bg-slate-900 p-3 rounded-xl border border-slate-200 dark:border-slate-800">
                <input
                  type="text"
                  value={defQuery}
                  onChange={(e) => setDefQuery(e.target.value)}
                  placeholder="Søk i kunnskapsbasen..."
                  className="flex-1 min-w-[160px] px-3 py-1.5 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100"
                />
                <select
                  value={categoryFilter}
                  onChange={(e) => setCategoryFilter(e.target.value)}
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
                    onClick={() => setKnowledgeFilter(statusVal)}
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
                  onClick={() => openCreateWithDetails('')}
                  className="inline-flex items-center gap-1 px-3 py-1.5 text-xs font-semibold rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white transition-colors"
                >
                  <Plus className="w-3.5 h-3.5" />
                  Ny oppgavemal
                </button>
              </div>

              {filteredDefinitions.map((def) => (
                <div
                  key={def.id}
                  onDoubleClick={() => openEditForDefinition(def)}
                  title="Dobbeltklikk for å redigere oppgavemal"
                  data-testid={`task-def-card-${def.id}`}
                  className="p-4 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 hover:border-blue-300 dark:hover:border-blue-700 transition-colors cursor-pointer select-none space-y-2.5"
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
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
                        {renderLocationPill(def)}
                        {renderLowStockBadge(def)}
                        <span className="text-[11px] text-slate-500 dark:text-slate-400">
                          ~{def.estimated_minutes} min • {def.base_points} p
                        </span>
                      </div>
                      <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100">{def.title}</h3>
                      {def.summary && (
                        <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">{def.summary}</p>
                      )}
                      {renderLowStockChips(def)}
                    </div>

                    <div
                      className="flex items-center flex-wrap gap-1.5"
                      onDoubleClick={(e) => e.stopPropagation()}
                    >
                      <button
                        type="button"
                        onClick={() => openEditForDefinition(def)}
                        className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-medium rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-700 transition-colors"
                      >
                        <Edit3 className="w-3.5 h-3.5 text-slate-500 dark:text-slate-400" />
                        <span>Rediger</span>
                      </button>
                      {def.knowledge_status === 'DRAFT' && (
                        <button
                          type="button"
                          onClick={() => handleVerifyDefinition(def)}
                          className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-semibold rounded-lg border border-emerald-200 dark:border-emerald-800 text-emerald-700 dark:text-emerald-300 hover:bg-emerald-50 dark:hover:bg-emerald-950/50 transition-colors"
                        >
                          <ShieldCheck className="w-3.5 h-3.5" />
                          Verifiser
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() =>
                          setChainEditorSourceId(chainEditorSourceId === def.id ? null : def.id)
                        }
                        className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-medium rounded-lg border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
                      >
                        <GitBranch className="w-3.5 h-3.5" />
                        + Kjede
                      </button>
                      <button
                        type="button"
                        onClick={() => handleTriggerDefinition(def)}
                        className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-semibold rounded-lg bg-blue-600 hover:bg-blue-700 text-white transition-colors"
                      >
                        <Play className="w-3.5 h-3.5" />
                        Start nå
                      </button>
                    </div>
                  </div>

                  {/* KCS details */}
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

                  {/* Follow-up chains */}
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

                  {/* Inline Add Follow-up Rule Form */}
                  {chainEditorSourceId === def.id && (
                    <form
                      onSubmit={(e) => handleAddFollowUp(e, def.id)}
                      className="mt-2 p-3 rounded-lg bg-slate-50 dark:bg-slate-800/80 border border-slate-200 dark:border-slate-700 grid grid-cols-1 sm:grid-cols-4 gap-2 items-end"
                    >
                      <div className="sm:col-span-2">
                        <label className="block text-[11px] font-semibold text-slate-600 dark:text-slate-300 mb-1">
                          Neste oppgave i kjeden
                        </label>
                        <select
                          required
                          value={chainTargetId}
                          onChange={(e) => setChainTargetId(e.target.value)}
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
                            onChange={(e) => setChainDelayMins(e.target.value)}
                            className="w-1/2 px-2 py-1.5 text-xs rounded-md border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900"
                          />
                          <input
                            type="number"
                            min={1}
                            value={chainWindowMins}
                            onChange={(e) => setChainWindowMins(e.target.value)}
                            className="w-1/2 px-2 py-1.5 text-xs rounded-md border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900"
                          />
                        </div>
                      </div>
                      <div className="flex gap-1">
                        <select
                          value={chainAssignMode}
                          onChange={(e) => setChainAssignMode(e.target.value as FollowUpAssignmentMode)}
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
          )}
        </div>
      </div>

      {/* Completion Modal */}
      <TaskCompletionModal
        instance={completingInstance}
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
        onClose={() => setDefModalState((prev) => ({ ...prev, isOpen: false }))}
        onSubmitCreate={handleCreateTaskDefinitionSubmit}
        onSubmitUpdate={handleUpdateTaskDefinitionSubmit}
      />
    </div>
  );
};
