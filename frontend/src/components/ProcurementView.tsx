import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  ShoppingCart,
  Plus,
  Edit3,
  Check,
  Sparkles,
  PackageCheck,
  WifiOff,
  RefreshCw,
  Trash2,
  MapPin,
  Store,
  ChevronDown,
  ChevronUp,
  SlidersHorizontal,
} from 'lucide-react';
import {
  CompleteTripPayload,
  Container,
  CreateProcurementItemPayload,
  ProcurementItem,
  ProcurementStatus,
  ProcurementSummary,
  ShoppingTrip,
  UpdateProcurementItemPayload,
} from '../types/domain';
import {
  completeShoppingTrip,
  createProcurementItem,
  fetchProcurementItems,
  fetchShoppingTrips,
  receiveProcurementItem,
  updateProcurementItem,
} from '../api/procurement';
import { buildContainerBreadcrumb } from '../utils/hierarchy';
import { ProcurementItemModal } from './ProcurementItemModal';
import { CompleteTripModal } from './CompleteTripModal';

interface QueuedStatusMutation {
  itemId: string;
  status: ProcurementStatus;
  queuedAt: string;
}

interface ProcurementViewProps {
  spaceId: string;
  allContainers: Container[];
  canWrite: boolean;
  refreshTrigger: number;
  onShowToast: (message: string, type: 'success' | 'error') => void;
  onProcurementActivity: () => void | Promise<void>;
  onSummaryChange?: (summary: ProcurementSummary) => void;
}

type ViewTab = 'active' | 'purchased' | 'history';

function queueStorageKey(spaceId: string): string {
  return `prp-procurement-queue-${spaceId}`;
}

function readPendingQueue(spaceId: string): QueuedStatusMutation[] {
  try {
    const raw = localStorage.getItem(queueStorageKey(spaceId));
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function writePendingQueue(spaceId: string, queue: QueuedStatusMutation[]): void {
  try {
    if (queue.length === 0) {
      localStorage.removeItem(queueStorageKey(spaceId));
    } else {
      localStorage.setItem(queueStorageKey(spaceId), JSON.stringify(queue));
    }
  } catch {
    // ignore storage quota errors
  }
}

function isLikelyNetworkError(err: unknown): boolean {
  if (typeof navigator !== 'undefined' && navigator.onLine === false) return true;
  if (err instanceof TypeError) return true;
  const msg = err instanceof Error ? err.message.toLowerCase() : String(err).toLowerCase();
  return msg.includes('network') || msg.includes('failed to fetch') || msg.includes('load failed');
}

export const ProcurementView: React.FC<ProcurementViewProps> = ({
  spaceId,
  allContainers,
  canWrite,
  refreshTrigger,
  onShowToast,
  onProcurementActivity,
  onSummaryChange,
}) => {
  const [items, setItems] = useState<ProcurementItem[]>([]);
  const [summary, setSummary] = useState<ProcurementSummary>({
    suggested_count: 0,
    planned_count: 0,
    in_cart_count: 0,
    purchased_count: 0,
    received_count: 0,
    estimated_total: '0.00',
    currency: 'NOK',
  });
  const [trips, setTrips] = useState<ShoppingTrip[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [activeTab, setActiveTab] = useState<ViewTab>('active');
  const [categoryFilter, setCategoryFilter] = useState<string>('');
  const [quickTitle, setQuickTitle] = useState('');
  const [isCreatingQuick, setIsCreatingQuick] = useState(false);
  const [isItemModalOpen, setIsItemModalOpen] = useState(false);
  const [editingItem, setEditingItem] = useState<ProcurementItem | null>(null);
  const [isCompleteTripOpen, setIsCompleteTripOpen] = useState(false);
  const [showRecentTrips, setShowRecentTrips] = useState(false);
  const [pendingQueue, setPendingQueue] = useState<QueuedStatusMutation[]>(() =>
    readPendingQueue(spaceId)
  );
  const [isSyncingQueue, setIsSyncingQueue] = useState(false);
  const [receiveContainerById, setReceiveContainerById] = useState<Record<string, string>>({});
  const [receivingItemId, setReceivingItemId] = useState<string | null>(null);

  const quickInputRef = useRef<HTMLInputElement | null>(null);
  const quickSubmittingRef = useRef(false);

  const loadAll = useCallback(async () => {
    if (!spaceId) return;
    setIsLoading(true);
    try {
      const [listRes, tripsRes] = await Promise.all([
        fetchProcurementItems(spaceId),
        fetchShoppingTrips(spaceId, 10),
      ]);
      // Overlay any locally queued offline status transitions so UI stays consistent
      const queued = readPendingQueue(spaceId);
      const queueMap = new Map(queued.map((q) => [q.itemId, q.status]));
      const mergedItems = listRes.items.map((it) => {
        const queuedStatus = queueMap.get(it.id);
        return queuedStatus ? { ...it, status: queuedStatus } : it;
      });
      setItems(mergedItems);
      setSummary(listRes.summary);
      onSummaryChange?.(listRes.summary);
      setTrips(tripsRes);
    } catch (err: any) {
      onShowToast(err.message || 'Kunne ikke laste handlelisten', 'error');
    } finally {
      setIsLoading(false);
    }
  }, [spaceId, onShowToast, onSummaryChange]);

  const flushPendingQueue = useCallback(async () => {
    const current = readPendingQueue(spaceId);
    if (current.length === 0) return;
    setIsSyncingQueue(true);
    const remaining: QueuedStatusMutation[] = [];
    let syncedCount = 0;

    for (const entry of current) {
      try {
        await updateProcurementItem(spaceId, entry.itemId, { status: entry.status });
        syncedCount += 1;
      } catch (err) {
        if (isLikelyNetworkError(err)) {
          remaining.push(entry);
        }
      }
    }

    writePendingQueue(spaceId, remaining);
    setPendingQueue(remaining);
    setIsSyncingQueue(false);
    if (syncedCount > 0) {
      onShowToast(`Synkroniserte ${syncedCount} ventende endring(er).`, 'success');
      await loadAll();
      await onProcurementActivity();
    }
  }, [spaceId, loadAll, onProcurementActivity, onShowToast]);

  useEffect(() => {
    setPendingQueue(readPendingQueue(spaceId));
    void loadAll();
  }, [spaceId, refreshTrigger, loadAll]);

  useEffect(() => {
    const handleOnline = () => {
      void flushPendingQueue();
    };
    window.addEventListener('online', handleOnline);
    return () => window.removeEventListener('online', handleOnline);
  }, [flushPendingQueue]);

  const handleQuickAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!canWrite || quickSubmittingRef.current) return;
    const trimmed = quickTitle.trim();
    if (!trimmed) return;

    quickSubmittingRef.current = true;
    setIsCreatingQuick(true);
    try {
      const created = await createProcurementItem(spaceId, {
        title: trimmed,
        status: 'PLANNED',
        source: 'MANUAL',
      });
      setQuickTitle('');
      setItems((prev) => [created, ...prev]);
      setActiveTab('active');
      await loadAll();
      await onProcurementActivity();
      quickInputRef.current?.focus();
    } catch (err: any) {
      onShowToast(err.message || 'Kunne ikke legge til vare', 'error');
    } finally {
      quickSubmittingRef.current = false;
      setIsCreatingQuick(false);
    }
  };

  const handleToggleCart = async (item: ProcurementItem) => {
    if (!canWrite) return;
    const nextStatus: ProcurementStatus = item.status === 'IN_CART' ? 'PLANNED' : 'IN_CART';
    const prevStatus = item.status;

    // Optimistic update for responsive 1-handed mobile feel
    setItems((prev) => prev.map((it) => (it.id === item.id ? { ...it, status: nextStatus } : it)));
    setSummary((prev) => {
      const delta = nextStatus === 'IN_CART' ? 1 : -1;
      const updated = {
        ...prev,
        in_cart_count: Math.max(0, prev.in_cart_count + delta),
        planned_count: Math.max(0, prev.planned_count - delta),
      };
      onSummaryChange?.(updated);
      return updated;
    });

    try {
      await updateProcurementItem(spaceId, item.id, { status: nextStatus });
      // Remove any stale queued transition for this item if sync succeeded
      const filtered = readPendingQueue(spaceId).filter((q) => q.itemId !== item.id);
      writePendingQueue(spaceId, filtered);
      setPendingQueue(filtered);
      await onProcurementActivity();
    } catch (err: any) {
      if (isLikelyNetworkError(err)) {
        const nextQueue = [
          ...readPendingQueue(spaceId).filter((q) => q.itemId !== item.id),
          { itemId: item.id, status: nextStatus, queuedAt: new Date().toISOString() },
        ];
        writePendingQueue(spaceId, nextQueue);
        setPendingQueue(nextQueue);
        onShowToast('Frakoblet: avkrysning lagret lokalt for synkronisering.', 'success');
      } else {
        setItems((prev) => prev.map((it) => (it.id === item.id ? { ...it, status: prevStatus } : it)));
        onShowToast(err.message || 'Kunne ikke oppdatere status', 'error');
        await loadAll();
      }
    }
  };

  const handleSuggestionAction = async (item: ProcurementItem, nextStatus: 'PLANNED' | 'CANCELLED') => {
    if (!canWrite) return;
    try {
      await updateProcurementItem(spaceId, item.id, { status: nextStatus });
      onShowToast(
        nextStatus === 'PLANNED'
          ? `"${item.title}" lagt til på handlelisten.`
          : `Forslag "${item.title}" avvist.`,
        'success'
      );
      await loadAll();
      await onProcurementActivity();
    } catch (err: any) {
      onShowToast(err.message || 'Kunne ikke oppdatere forslag', 'error');
    }
  };

  const handleCreateFromModal = async (payload: CreateProcurementItemPayload) => {
    await createProcurementItem(spaceId, payload);
    onShowToast(`"${payload.title}" lagt til på handlelisten.`, 'success');
    await loadAll();
    await onProcurementActivity();
  };

  const handleUpdateFromModal = async (itemId: string, payload: UpdateProcurementItemPayload) => {
    await updateProcurementItem(spaceId, itemId, payload);
    onShowToast('Vare oppdatert.', 'success');
    await loadAll();
    await onProcurementActivity();
  };

  const handleCompleteTrip = async (payload: CompleteTripPayload) => {
    const res = await completeShoppingTrip(spaceId, payload);
    onShowToast(
      `Handletur fullført: ${res.received_count} mottatt i lager, ${res.pending_receive_count} venter på plassering.`,
      'success'
    );
    await loadAll();
    await onProcurementActivity();
  };

  const handleReceiveSingle = async (item: ProcurementItem) => {
    if (!canWrite) return;
    const chosenContainerId =
      receiveContainerById[item.id] || item.preferred_container_id || undefined;
    if (!item.linked_item_id && !chosenContainerId) {
      onShowToast('Velg en container før du plasserer varen i lageret.', 'error');
      return;
    }

    setReceivingItemId(item.id);
    try {
      await receiveProcurementItem(spaceId, item.id, {
        container_id: chosenContainerId || null,
      });
      onShowToast(`"${item.title}" mottatt i lageret.`, 'success');
      await loadAll();
      await onProcurementActivity();
    } catch (err: any) {
      onShowToast(err.message || 'Kunne ikke motta vare', 'error');
    } finally {
      setReceivingItemId(null);
    }
  };

  const categories = useMemo(() => {
    const set = new Set<string>();
    for (const it of items) {
      if (it.category && it.category.trim()) set.add(it.category.trim());
    }
    return Array.from(set).sort((a, b) => a.localeCompare(b));
  }, [items]);

  const suggestedItems = useMemo(
    () => items.filter((i) => i.status === 'SUGGESTED'),
    [items]
  );

  const activeShoppingItems = useMemo(() => {
    return items.filter((i) => {
      if (i.status !== 'PLANNED' && i.status !== 'IN_CART') return false;
      if (categoryFilter && (i.category || '') !== categoryFilter) return false;
      return true;
    });
  }, [items, categoryFilter]);

  const cartItems = useMemo(
    () => items.filter((i) => i.status === 'IN_CART'),
    [items]
  );

  const purchasedItems = useMemo(
    () => items.filter((i) => i.status === 'PURCHASED'),
    [items]
  );

  const historyItems = useMemo(
    () => items.filter((i) => i.status === 'RECEIVED' || i.status === 'CANCELLED'),
    [items]
  );

  const cartEstimatedTotal = useMemo(() => {
    return cartItems.reduce((sum, it) => {
      const val = it.estimated_price !== null && it.estimated_price !== undefined
        ? Number(it.estimated_price)
        : 0;
      return sum + (Number.isFinite(val) ? val : 0);
    }, 0);
  }, [cartItems]);

  return (
    <div
      data-testid="procurement-view"
      className="h-full flex flex-col bg-slate-50/70 dark:bg-slate-950 overflow-hidden"
    >
      {/* Top Quick Capture & Filter Header */}
      <div className="bg-white dark:bg-slate-900 border-b border-slate-200 dark:border-slate-800 px-4 sm:px-6 py-4 space-y-3 shrink-0">
        <div className="max-w-4xl mx-auto space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2.5">
              <div className="w-8 h-8 rounded-lg bg-emerald-50 dark:bg-emerald-950/60 flex items-center justify-center text-emerald-600 dark:text-emerald-400">
                <ShoppingCart className="w-4 h-4" />
              </div>
              <div>
                <h2 className="text-base font-bold text-slate-900 dark:text-slate-100">
                  Handleliste &amp; Restock
                </h2>
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  Planlagt, krysset av og mottatt — felles anskaffelsesløp på tvers av domener
                </p>
              </div>
            </div>

            {pendingQueue.length > 0 && (
              <button
                type="button"
                onClick={flushPendingQueue}
                disabled={isSyncingQueue}
                data-testid="procurement-sync-queue-btn"
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-amber-50 dark:bg-amber-950/60 border border-amber-300 dark:border-amber-700 text-xs font-semibold text-amber-800 dark:text-amber-300 hover:bg-amber-100 transition-colors"
              >
                <WifiOff className="w-3.5 h-3.5" />
                <span>Venter på synkronisering ({pendingQueue.length})</span>
                <RefreshCw className={`w-3 h-3 ${isSyncingQueue ? 'animate-spin' : ''}`} />
              </button>
            )}
          </div>

          {/* UX-1 Quick Capture Bar */}
          {canWrite && (
            <form onSubmit={handleQuickAdd} className="flex items-center gap-2">
              <input
                ref={quickInputRef}
                type="text"
                value={quickTitle}
                onChange={(e) => setQuickTitle(e.target.value)}
                data-testid="procurement-quick-input"
                placeholder="Legg til på handlelisten (f.eks. Melk) og trykk Enter..."
                className="flex-1 min-h-[44px] px-3.5 py-2 text-sm rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 placeholder-slate-400 dark:placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-blue-500/30 focus:border-blue-500"
              />
              <button
                type="submit"
                disabled={isCreatingQuick || !quickTitle.trim()}
                data-testid="procurement-quick-submit"
                className="min-h-[44px] inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold disabled:opacity-40 transition-colors shadow-xs shrink-0"
              >
                <Plus className="w-4 h-4" />
                <span className="hidden sm:inline">Legg til</span>
              </button>
              <button
                type="button"
                onClick={() => {
                  setEditingItem(null);
                  setIsItemModalOpen(true);
                }}
                data-testid="procurement-open-details-btn"
                className="min-h-[44px] inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 text-xs font-semibold transition-colors shrink-0"
                title="Opprett med mengde, pris og plassering"
              >
                <SlidersHorizontal className="w-3.5 h-3.5" />
                <span>+ Detaljer</span>
              </button>
            </form>
          )}

          {/* Tabs + Category Filter */}
          <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
            <div className="inline-flex items-center p-0.5 rounded-lg bg-slate-100 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-xs">
              <button
                type="button"
                onClick={() => setActiveTab('active')}
                data-testid="procurement-tab-active"
                className={`px-3 py-1.5 rounded-md font-semibold transition-colors ${
                  activeTab === 'active'
                    ? 'bg-white dark:bg-slate-900 text-blue-600 dark:text-blue-400 shadow-2xs'
                    : 'text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white'
                }`}
              >
                Aktiv ({summary.planned_count + summary.in_cart_count})
              </button>
              <button
                type="button"
                onClick={() => setActiveTab('purchased')}
                data-testid="procurement-tab-purchased"
                className={`px-3 py-1.5 rounded-md font-semibold transition-colors ${
                  activeTab === 'purchased'
                    ? 'bg-white dark:bg-slate-900 text-blue-600 dark:text-blue-400 shadow-2xs'
                    : 'text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white'
                }`}
              >
                Kjøpt ({summary.purchased_count})
              </button>
              <button
                type="button"
                onClick={() => setActiveTab('history')}
                data-testid="procurement-tab-history"
                className={`px-3 py-1.5 rounded-md font-semibold transition-colors ${
                  activeTab === 'history'
                    ? 'bg-white dark:bg-slate-900 text-blue-600 dark:text-blue-400 shadow-2xs'
                    : 'text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white'
                }`}
              >
                Historikk ({summary.received_count})
              </button>
            </div>

            {categories.length > 0 && activeTab === 'active' && (
              <select
                value={categoryFilter}
                onChange={(e) => setCategoryFilter(e.target.value)}
                aria-label="Filtrer etter kategori"
                className="px-2.5 py-1.5 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-200"
              >
                <option value="">Alle kategorier</option>
                {categories.map((cat) => (
                  <option key={cat} value={cat}>
                    {cat}
                  </option>
                ))}
              </select>
            )}
          </div>
        </div>
      </div>

      {/* Main Scrollable Content */}
      <div className="flex-1 overflow-y-auto px-4 sm:px-6 py-4 pb-24">
        <div className="max-w-4xl mx-auto space-y-5">
          {/* Auto-Restock Suggestions Banner (PRP-CAP-032) */}
          {activeTab === 'active' && suggestedItems.length > 0 && (
            <section
              data-testid="restock-suggestions-section"
              className="rounded-2xl border border-amber-200 dark:border-amber-800/70 bg-amber-50/70 dark:bg-amber-950/30 p-3.5 space-y-2.5"
            >
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2 text-xs font-bold text-amber-800 dark:text-amber-300 uppercase tracking-wider">
                  <Sparkles className="w-4 h-4 text-amber-500" />
                  <span>Restock-forslag ({suggestedItems.length})</span>
                </div>
                <span className="text-[11px] text-amber-700/80 dark:text-amber-400/80">
                  Utløst av forbruk / lav beholdning
                </span>
              </div>

              <div className="space-y-2">
                {suggestedItems.map((sug) => (
                  <div
                    key={sug.id}
                    data-testid={`restock-suggestion-${sug.id}`}
                    onDoubleClick={() => {
                      if (canWrite) {
                        setEditingItem(sug);
                        setIsItemModalOpen(true);
                      }
                    }}
                    className="flex flex-col sm:flex-row sm:items-center justify-between gap-2.5 p-3 rounded-xl bg-white dark:bg-slate-900 border border-amber-200/80 dark:border-amber-800/50"
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                          {sug.title}
                        </span>
                        <span className="text-[11px] px-2 py-0.5 rounded-full bg-amber-100 dark:bg-amber-900/50 text-amber-800 dark:text-amber-300 font-medium">
                          {sug.source === 'TASK_RESTOCK'
                            ? 'Fra oppgaveforbruk'
                            : sug.source === 'MEAL_PLAN'
                            ? 'Fra oppskrift / måltidsplan'
                            : 'Lav beholdning'}
                        </span>
                      </div>
                      <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                        {sug.preferred_container_path
                          ? `Plassering: ${sug.preferred_container_path}`
                          : 'Ingen plassering valgt'}
                        {sug.linked_item_quantity !== null && sug.linked_item_quantity !== undefined
                          ? ` · Nå på lager: ${sug.linked_item_quantity} ${sug.linked_item_unit || ''}`
                          : ''}
                      </p>
                    </div>

                    {canWrite && (
                      <div className="flex items-center gap-1.5 shrink-0">
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            void handleSuggestionAction(sug, 'PLANNED');
                          }}
                          data-testid={`approve-suggestion-${sug.id}`}
                          className="min-h-[36px] inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold transition-colors"
                        >
                          <Plus className="w-3.5 h-3.5" />
                          <span>Legg til</span>
                        </button>
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            void handleSuggestionAction(sug, 'CANCELLED');
                          }}
                          data-testid={`dismiss-suggestion-${sug.id}`}
                          className="min-h-[36px] inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 text-xs font-medium transition-colors"
                          title="Avvis forslag"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                          <span className="sr-only sm:not-sr-only">Avvis</span>
                        </button>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </section>
          )}

          {/* Active Shopping List */}
          {activeTab === 'active' && (
            <section className="space-y-2">
              <div className="flex items-center justify-between px-1">
                <span className="text-xs font-semibold text-slate-500 dark:text-slate-400">
                  Trykk på varen for å krysse av i butikk · Dobbeltklikk for å redigere
                </span>
                {Number(summary.estimated_total) > 0 && (
                  <span className="text-xs font-semibold text-slate-700 dark:text-slate-300">
                    Estimert total: {summary.estimated_total} {summary.currency}
                  </span>
                )}
              </div>

              {isLoading && activeShoppingItems.length === 0 ? (
                <div className="p-8 text-center text-xs text-slate-500 dark:text-slate-400">
                  Laster handleliste...
                </div>
              ) : activeShoppingItems.length === 0 ? (
                <div className="rounded-2xl border border-dashed border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 p-8 text-center space-y-1.5">
                  <ShoppingCart className="w-8 h-8 text-slate-300 dark:text-slate-600 mx-auto" />
                  <p className="text-sm font-semibold text-slate-700 dark:text-slate-300">
                    Handlelisten er tom
                  </p>
                  <p className="text-xs text-slate-500 dark:text-slate-400">
                    Skriv inn en vare øverst og trykk Enter, eller legg til varer rett fra Lager &amp; Bokser.
                  </p>
                </div>
              ) : (
                <div className="space-y-2">
                  {activeShoppingItems.map((item) => {
                    const isChecked = item.status === 'IN_CART';
                    return (
                      <div
                        key={item.id}
                        data-testid={`procurement-row-${item.id}`}
                        onDoubleClick={() => {
                          if (canWrite) {
                            setEditingItem(item);
                            setIsItemModalOpen(true);
                          }
                        }}
                        className={`min-h-[56px] flex items-center justify-between gap-3 px-3.5 py-2.5 rounded-xl border transition-all select-none ${
                          isChecked
                            ? 'bg-emerald-50/70 dark:bg-emerald-950/30 border-emerald-200 dark:border-emerald-800/70'
                            : 'bg-white dark:bg-slate-900 border-slate-200 dark:border-slate-800 hover:border-blue-300 dark:hover:border-blue-700'
                        }`}
                      >
                        <div className="flex items-center gap-3 min-w-0 flex-1">
                          <button
                            type="button"
                            disabled={!canWrite}
                            onClick={(e) => {
                              e.stopPropagation();
                              void handleToggleCart(item);
                            }}
                            onDoubleClick={(e) => e.stopPropagation()}
                            data-testid={`procurement-toggle-${item.id}`}
                            aria-label={isChecked ? `Fjern avkrysning for ${item.title}` : `Kryss av ${item.title}`}
                            className={`w-10 h-10 rounded-xl flex items-center justify-center border-2 shrink-0 transition-colors ${
                              isChecked
                                ? 'bg-emerald-600 border-emerald-600 text-white'
                                : 'bg-white dark:bg-slate-800 border-slate-300 dark:border-slate-600 text-transparent hover:border-emerald-500'
                            }`}
                          >
                            <Check className="w-5 h-5" />
                          </button>

                          <div className="min-w-0 flex-1">
                            <div className="flex items-center gap-2 flex-wrap">
                              <span
                                className={`text-sm font-semibold truncate ${
                                  isChecked
                                    ? 'line-through text-slate-500 dark:text-slate-400'
                                    : 'text-slate-900 dark:text-slate-100'
                                }`}
                              >
                                {item.title}
                              </span>
                              <span className="text-xs font-mono px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300">
                                {item.quantity} {item.unit}
                              </span>
                              {item.source === 'MEAL_PLAN' && (
                                <span
                                  data-testid={`procurement-source-mealplan-${item.id}`}
                                  className="text-[11px] px-2 py-0.5 rounded-full bg-lime-50 dark:bg-lime-950/50 text-lime-700 dark:text-lime-300 font-medium"
                                >
                                  Fra oppskrift / måltidsplan
                                </span>
                              )}
                              {item.category && (
                                <span className="text-[11px] px-2 py-0.5 rounded-full bg-blue-50 dark:bg-blue-950/50 text-blue-700 dark:text-blue-300 font-medium">
                                  {item.category}
                                </span>
                              )}
                            </div>

                            <div className="flex items-center gap-3 flex-wrap text-[11px] text-slate-500 dark:text-slate-400 mt-0.5">
                              {item.preferred_container_path && (
                                <span className="inline-flex items-center gap-1 truncate">
                                  <MapPin className="w-3 h-3 shrink-0 text-slate-400" />
                                  {item.preferred_container_path}
                                </span>
                              )}
                              {item.estimated_price !== null && item.estimated_price !== undefined && (
                                <span className="font-medium text-slate-600 dark:text-slate-300">
                                  ~{item.estimated_price} {item.currency}
                                </span>
                              )}
                            </div>
                          </div>
                        </div>

                        {canWrite && (
                          <button
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation();
                              setEditingItem(item);
                              setIsItemModalOpen(true);
                            }}
                            onDoubleClick={(e) => e.stopPropagation()}
                            data-testid={`procurement-edit-${item.id}`}
                            aria-label={`Rediger ${item.title}`}
                            title="Rediger vare"
                            className="min-h-[38px] inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 text-xs font-medium text-slate-700 dark:text-slate-200 shrink-0 transition-colors"
                          >
                            <Edit3 className="w-3.5 h-3.5 text-slate-500 dark:text-slate-400" />
                            <span className="hidden sm:inline">Rediger</span>
                          </button>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
            </section>
          )}

          {/* Purchased Items Awaiting Placement */}
          {activeTab === 'purchased' && (
            <section className="space-y-2.5">
              {purchasedItems.length === 0 ? (
                <div className="rounded-2xl border border-dashed border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 p-8 text-center">
                  <PackageCheck className="w-8 h-8 text-slate-300 dark:text-slate-600 mx-auto mb-2" />
                  <p className="text-sm font-semibold text-slate-700 dark:text-slate-300">
                    Ingen kjøpte varer som venter på plassering
                  </p>
                </div>
              ) : (
                purchasedItems.map((item) => (
                  <div
                    key={item.id}
                    data-testid={`purchased-row-${item.id}`}
                    onDoubleClick={() => {
                      if (canWrite) {
                        setEditingItem(item);
                        setIsItemModalOpen(true);
                      }
                    }}
                    className="p-3.5 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
                  >
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                          {item.title}
                        </span>
                        <span className="text-xs font-mono px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300">
                          {item.quantity} {item.unit}
                        </span>
                      </div>
                      <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                        Velg hvor varen skal plasseres for å oppdatere beholdningen
                      </p>
                    </div>

                    {canWrite && (
                      <div className="flex items-center gap-2 flex-wrap">
                        <select
                          value={receiveContainerById[item.id] ?? item.preferred_container_id ?? ''}
                          onChange={(e) =>
                            setReceiveContainerById((prev) => ({
                              ...prev,
                              [item.id]: e.target.value,
                            }))
                          }
                          className="px-2.5 py-1.5 text-xs rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-100"
                        >
                          <option value="">Velg container...</option>
                          {allContainers.map((c) => (
                            <option key={c.id} value={c.id}>
                              {buildContainerBreadcrumb(c.id, allContainers)}
                            </option>
                          ))}
                        </select>
                        <button
                          type="button"
                          disabled={receivingItemId === item.id}
                          onClick={() => void handleReceiveSingle(item)}
                          data-testid={`receive-item-${item.id}`}
                          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold disabled:opacity-50"
                        >
                          <PackageCheck className="w-3.5 h-3.5" />
                          <span>Plasser i lager</span>
                        </button>
                      </div>
                    )}
                  </div>
                ))
              )}
            </section>
          )}

          {/* History Tab */}
          {activeTab === 'history' && (
            <section className="space-y-2">
              {historyItems.length === 0 ? (
                <div className="rounded-2xl border border-dashed border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 p-8 text-center text-xs text-slate-500 dark:text-slate-400">
                  Ingen mottatte eller avviste varer ennå.
                </div>
              ) : (
                historyItems.map((item) => (
                  <div
                    key={item.id}
                    onDoubleClick={() => {
                      if (canWrite) {
                        setEditingItem(item);
                        setIsItemModalOpen(true);
                      }
                    }}
                    className="p-3 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 flex items-center justify-between gap-3"
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="text-sm font-semibold text-slate-800 dark:text-slate-200 truncate">
                          {item.title}
                        </span>
                        <span className="text-xs font-mono text-slate-500 dark:text-slate-400">
                          {item.quantity} {item.unit}
                        </span>
                        <span
                          className={`text-[10px] font-semibold px-2 py-0.5 rounded-full ${
                            item.status === 'RECEIVED'
                              ? 'bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300'
                              : 'bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-400'
                          }`}
                        >
                          {item.status === 'RECEIVED' ? 'Mottatt' : 'Avvist'}
                        </span>
                      </div>
                      {item.preferred_container_path && (
                        <p className="text-[11px] text-slate-500 dark:text-slate-400 mt-0.5">
                          {item.preferred_container_path}
                        </p>
                      )}
                    </div>
                    {canWrite && (
                      <button
                        type="button"
                        onClick={() => {
                          setEditingItem(item);
                          setIsItemModalOpen(true);
                        }}
                        aria-label={`Rediger ${item.title}`}
                        className="p-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
                      >
                        <Edit3 className="w-3.5 h-3.5" />
                      </button>
                    )}
                  </div>
                ))
              )}
            </section>
          )}

          {/* Collapsible Recent Trips */}
          {trips.length > 0 && (
            <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 overflow-hidden">
              <button
                type="button"
                onClick={() => setShowRecentTrips((v) => !v)}
                className="w-full px-4 py-3 flex items-center justify-between text-xs font-bold text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800/60 transition-colors"
              >
                <span className="inline-flex items-center gap-2">
                  <Store className="w-4 h-4 text-slate-400" />
                  Siste handleturer ({trips.length})
                </span>
                {showRecentTrips ? (
                  <ChevronUp className="w-4 h-4 text-slate-400" />
                ) : (
                  <ChevronDown className="w-4 h-4 text-slate-400" />
                )}
              </button>
              {showRecentTrips && (
                <div className="divide-y divide-slate-100 dark:divide-slate-800 border-t border-slate-100 dark:border-slate-800">
                  {trips.map((t) => (
                    <div
                      key={t.id}
                      className="px-4 py-2.5 flex items-center justify-between text-xs"
                    >
                      <div>
                        <span className="font-semibold text-slate-800 dark:text-slate-100">
                          {t.store_name || 'Handletur'}
                        </span>
                        <span className="text-slate-500 dark:text-slate-400 ml-2">
                          {t.item_count} {t.item_count === 1 ? 'vare' : 'varer'} ·{' '}
                          {new Date(t.completed_at).toLocaleDateString()}
                        </span>
                      </div>
                      {t.total_actual_price !== null && t.total_actual_price !== undefined && (
                        <span className="font-mono font-semibold text-slate-800 dark:text-slate-200">
                          {t.total_actual_price} {t.currency}
                        </span>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </section>
          )}
        </div>
      </div>

      {/* Sticky Bottom Checkout Bar */}
      {canWrite && cartItems.length > 0 && (
        <div
          data-testid="procurement-checkout-bar"
          className="shrink-0 border-t border-emerald-200 dark:border-emerald-800/70 bg-emerald-50/95 dark:bg-emerald-950/90 backdrop-blur-xs px-4 sm:px-6 py-3"
        >
          <div className="max-w-4xl mx-auto flex items-center justify-between gap-3">
            <div className="text-xs">
              <p className="font-bold text-emerald-900 dark:text-emerald-100">
                {cartItems.length} {cartItems.length === 1 ? 'vare' : 'varer'} i handlekurven
              </p>
              {cartEstimatedTotal > 0 && (
                <p className="text-emerald-700 dark:text-emerald-300">
                  Estimert ~{cartEstimatedTotal.toFixed(0)} NOK
                </p>
              )}
            </div>
            <button
              type="button"
              onClick={() => setIsCompleteTripOpen(true)}
              data-testid="open-complete-trip-btn"
              className="min-h-[44px] inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs sm:text-sm font-bold shadow-md transition-colors"
            >
              <PackageCheck className="w-4 h-4" />
              <span>Fullfør handletur</span>
            </button>
          </div>
        </div>
      )}

      {/* Create / Edit Modal */}
      <ProcurementItemModal
        isOpen={isItemModalOpen}
        item={editingItem}
        initialTitle={!editingItem ? quickTitle : ''}
        allContainers={allContainers}
        onClose={() => {
          setIsItemModalOpen(false);
          setEditingItem(null);
        }}
        onCreate={handleCreateFromModal}
        onUpdate={handleUpdateFromModal}
      />

      {/* Complete Trip Modal */}
      <CompleteTripModal
        isOpen={isCompleteTripOpen}
        cartItems={cartItems}
        allContainers={allContainers}
        onClose={() => setIsCompleteTripOpen(false)}
        onConfirm={handleCompleteTrip}
      />
    </div>
  );
};
