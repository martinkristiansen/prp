import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  Award,
  BookOpen,
  CheckCircle2,
  Clock,
  Edit3,
  FastForward,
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
  Sparkles,
  Timer,
  Trophy,
  UserCheck,
  Zap,
} from 'lucide-react';
import {
  Container,
  FollowUpAssignmentMode,
  ItemSearchResult,
  KnowledgeStatus,
  RewardSummary,
  TaskCompletePayload,
  TaskDefinition,
  TaskDefinitionCreatePayload,
  TaskDefinitionUpdatePayload,
  TaskInstance,
} from '../types/domain';
import {
  addFollowUpRule,
  claimTaskInstance,
  completeTaskInstance,
  createQuickTask,
  createTaskDefinition,
  fetchRewardSummary,
  fetchTaskDefinitions,
  fetchTaskInstances,
  redeemRewards,
  seedHouseholdTasks,
  skipTaskInstance,
  snoozeTaskInstance,
  triggerTaskInstance,
  updateTaskDefinition,
} from '../api/tasks';
import { fetchContainers, searchItems } from '../api/containers';
import { TaskCompletionModal } from './TaskCompletionModal';
import { TaskDefinitionModal } from './TaskDefinitionModal';

interface TaskBoardViewProps {
  spaceId: string;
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
  onShowToast,
  onTaskActivity,
}) => {
  const [activeTab, setActiveTab] = useState<BoardTab>('ready_now');
  const [quickTitle, setQuickTitle] = useState<string>('');
  const [isQuickSaving, setIsQuickSaving] = useState<boolean>(false);

  const [readyInstances, setReadyInstances] = useState<TaskInstance[]>([]);
  const [scheduledInstances, setScheduledInstances] = useState<TaskInstance[]>([]);
  const [definitions, setDefinitions] = useState<TaskDefinition[]>([]);
  const [rewardSummary, setRewardSummary] = useState<RewardSummary | null>(null);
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

  // Reward redeem state
  const [redeemPoints, setRedeemPoints] = useState<string>('20');
  const [redeemReason, setRedeemReason] = useState<string>('');
  const [isRedeeming, setIsRedeeming] = useState<boolean>(false);

  const loadAll = useCallback(async () => {
    setIsLoading(true);
    try {
      const [ready, waiting, defs, rewards, containerList, itemList] = await Promise.all([
        fetchTaskInstances(spaceId, 'ready_now'),
        fetchTaskInstances(spaceId, 'scheduled_waiting'),
        fetchTaskDefinitions(spaceId),
        fetchRewardSummary(spaceId),
        fetchContainers(spaceId).catch(() => [] as Container[]),
        searchItems(spaceId, {}).catch(() => [] as ItemSearchResult[]),
      ]);
      setReadyInstances(ready);
      setScheduledInstances(waiting);
      setDefinitions(defs);
      setRewardSummary(rewards);
      setContainers(containerList);
      setInventoryItems(itemList);
    } catch (err: any) {
      onShowToast(err.message || 'Kunne ikke laste oppgavedata', 'error');
    } finally {
      setIsLoading(false);
    }
  }, [spaceId, onShowToast]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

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

  const handleSeedCatalog = async () => {
    try {
      const stats = await seedHouseholdTasks(spaceId);
      onShowToast(
        `Katalog synkronisert: ${stats.created_definitions} nye maler, ${stats.created_follow_up_rules} kjeder.`,
        'success'
      );
      await loadAll();
      onTaskActivity?.();
    } catch (err: any) {
      onShowToast(err.message || 'Kunne ikke seede katalog', 'error');
    }
  };

  const handleRedeem = async (e: React.FormEvent) => {
    e.preventDefault();
    const pts = parseInt(redeemPoints, 10);
    if (Number.isNaN(pts) || pts < 1 || !redeemReason.trim()) return;
    setIsRedeeming(true);
    try {
      const res = await redeemRewards(spaceId, pts, redeemReason.trim());
      setRedeemReason('');
      onShowToast(`Innløst ${pts} poeng! Ny saldo: ${res.new_balance} p.`, 'success');
      await loadAll();
      onTaskActivity?.();
    } catch (err: any) {
      onShowToast(err.message || 'Innløsning feilet', 'error');
    } finally {
      setIsRedeeming(false);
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
    <div className="h-full flex flex-col lg:flex-row overflow-hidden">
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
                onClick={handleSeedCatalog}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold border border-indigo-200 dark:border-indigo-800 bg-indigo-50 dark:bg-indigo-950/60 text-indigo-700 dark:text-indigo-300 hover:bg-indigo-100 dark:hover:bg-indigo-900/60 transition-colors"
              >
                <Sparkles className="w-3.5 h-3.5" />
                Seed standardkatalog
              </button>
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
          {/* TAB 1: READY NOW */}
          {activeTab === 'ready_now' && (
            <>
              {readyInstances.length === 0 ? (
                <div className="text-center py-12 px-4 bg-white dark:bg-slate-900 rounded-2xl border border-dashed border-slate-200 dark:border-slate-800">
                  <CheckCircle2 className="w-8 h-8 text-emerald-500 mx-auto mb-2" />
                  <p className="text-sm font-semibold text-slate-800 dark:text-slate-200">
                    Ingen åpne oppgaver akkurat nå!
                  </p>
                  <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
                    Bruk hurtigloggen over, eller trykk «Seed standardkatalog» for å legge inn husarbeid- og klesvaskmalene.
                  </p>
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
                            {(inst.container_name || inst.asset_name) && (
                              <span className="inline-flex items-center gap-1 px-2 py-0.5 text-[11px] font-medium rounded-md bg-sky-50 dark:bg-sky-950/50 text-sky-700 dark:text-sky-300 border border-sky-200 dark:border-sky-800">
                                <Package className="w-3 h-3" />
                                {[inst.container_name, inst.asset_name].filter(Boolean).join(' • ')}
                              </span>
                            )}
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
                      <div className="flex items-center gap-2">
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 text-[11px] font-semibold rounded-md bg-indigo-50 dark:bg-indigo-950/70 text-indigo-700 dark:text-indigo-300 border border-indigo-200 dark:border-indigo-800">
                          <Timer className="w-3 h-3" />
                          {inst.task_title} — {formatCountdown(inst.available_at, nowMs)}
                        </span>
                        {inst.category && (
                          <span className="text-[11px] text-slate-500 dark:text-slate-400">{inst.category}</span>
                        )}
                      </div>
                      {inst.parent_task_title && (
                        <p className="text-xs text-slate-500 dark:text-slate-400">
                          Utløst av: <strong>{inst.parent_task_title}</strong>
                        </p>
                      )}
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
                        {(def.container_name || def.asset_name) && (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 text-[11px] rounded-md bg-sky-50 dark:bg-sky-950/50 text-sky-700 dark:text-sky-300 border border-sky-200 dark:border-sky-800">
                            <Package className="w-3 h-3" />
                            {[def.container_name, def.asset_name].filter(Boolean).join(' • ')}
                          </span>
                        )}
                        <span className="text-[11px] text-slate-500 dark:text-slate-400">
                          ~{def.estimated_minutes} min • {def.base_points} p
                        </span>
                      </div>
                      <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100">{def.title}</h3>
                      {def.summary && (
                        <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">{def.summary}</p>
                      )}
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

      {/* Right Panel: Poengoversikt & RewardLedger */}
      <aside className="w-full lg:w-80 bg-white dark:bg-slate-900 border-t lg:border-t-0 lg:border-l border-slate-200 dark:border-slate-800 flex flex-col shrink-0 overflow-hidden">
        <div className="p-4 border-b border-slate-100 dark:border-slate-800 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Trophy className="w-4 h-4 text-amber-500" />
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-800 dark:text-slate-200">
              Poengoversikt
            </h3>
          </div>
          <span className="text-[11px] text-slate-500 dark:text-slate-400">RewardLedger</span>
        </div>

        <div className="flex-1 overflow-y-auto p-4 space-y-5">
          {/* Member Balances */}
          <div className="space-y-2">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
              Husstandsmedlemmer
            </div>
            {rewardSummary?.members.length ? (
              rewardSummary.members.map((m) => (
                <div
                  key={m.member_id}
                  className="flex items-center justify-between p-2.5 rounded-xl bg-slate-50 dark:bg-slate-800/70 border border-slate-200 dark:border-slate-700"
                >
                  <div className="min-w-0">
                    <div className="text-xs font-semibold text-slate-800 dark:text-slate-100 truncate">
                      {m.email}
                    </div>
                    <div className="text-[10px] text-slate-500 dark:text-slate-400">
                      {m.role_name || 'MEMBER'}
                    </div>
                  </div>
                  <div className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-amber-50 dark:bg-amber-950/60 border border-amber-200 dark:border-amber-800 text-amber-700 dark:text-amber-300 text-xs font-bold shrink-0">
                    <Award className="w-3.5 h-3.5" />
                    {m.balance} p
                  </div>
                </div>
              ))
            ) : (
              <p className="text-xs text-slate-500 dark:text-slate-400">Ingen medlemmer registrert.</p>
            )}
          </div>

          {/* Redeem Points Form */}
          <form
            onSubmit={handleRedeem}
            className="p-3 rounded-xl bg-slate-50 dark:bg-slate-800/50 border border-slate-200 dark:border-slate-700 space-y-2"
          >
            <div className="text-[11px] font-bold text-slate-700 dark:text-slate-200">
              Løs inn poeng
            </div>
            <div className="flex gap-2">
              <input
                type="number"
                min={1}
                value={redeemPoints}
                onChange={(e) => setRedeemPoints(e.target.value)}
                className="w-20 px-2.5 py-1.5 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900"
                placeholder="Poeng"
              />
              <input
                type="text"
                value={redeemReason}
                onChange={(e) => setRedeemReason(e.target.value)}
                className="flex-1 px-2.5 py-1.5 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900"
                placeholder="Belønning (f.eks. Kino)..."
              />
            </div>
            <button
              type="submit"
              disabled={!redeemReason.trim() || isRedeeming}
              className="w-full py-1.5 text-xs font-semibold rounded-lg bg-amber-600 hover:bg-amber-700 disabled:opacity-50 text-white transition-colors"
            >
              {isRedeeming ? 'Registrerer...' : 'Løs inn poeng'}
            </button>
          </form>

          {/* Recent Ledger Events */}
          <div className="space-y-2">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
              Siste poenghendelser
            </div>
            {rewardSummary?.recent_ledger.length ? (
              <div className="space-y-1.5">
                {rewardSummary.recent_ledger.map((entry) => (
                  <div
                    key={entry.id}
                    className="p-2 rounded-lg border border-slate-100 dark:border-slate-800 bg-white dark:bg-slate-900/80 text-xs flex items-start justify-between gap-2"
                  >
                    <div className="min-w-0">
                      <div className="font-medium text-slate-800 dark:text-slate-200 truncate">
                        {entry.reason}
                      </div>
                      <div className="text-[10px] text-slate-400 truncate">
                        {entry.member_email || entry.member_id}
                      </div>
                    </div>
                    <span
                      className={`font-bold shrink-0 ${
                        entry.points_delta >= 0
                          ? 'text-emerald-600 dark:text-emerald-400'
                          : 'text-rose-600 dark:text-rose-400'
                      }`}
                    >
                      {entry.points_delta >= 0 ? `+${entry.points_delta}` : entry.points_delta}
                    </span>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-xs text-slate-500 dark:text-slate-400">Ingen poeng logget ennå.</p>
            )}
          </div>
        </div>
      </aside>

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
        initialTitle={defModalState.initialTitle}
        definition={defModalState.definition}
        categories={categories}
        containers={containers}
        items={inventoryItems}
        members={rewardSummary?.members || []}
        onClose={() => setDefModalState((prev) => ({ ...prev, isOpen: false }))}
        onSubmitCreate={handleCreateTaskDefinitionSubmit}
        onSubmitUpdate={handleUpdateTaskDefinitionSubmit}
      />
    </div>
  );
};
