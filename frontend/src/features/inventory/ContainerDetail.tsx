import React, { useCallback, useEffect, useRef, useState } from 'react';
import { ArchiveRestore, Camera, Layers, Package, Plus, SlidersHorizontal, X } from 'lucide-react';
import {
  createContainer,
  createItem,
  createItemsBatch,
  moveItem,
  updateContainer,
  updateItem,
} from '../../api/containers';
import { attachPendingImageSelection, uploadMedia } from '../../api/media';
import { AddContainerModal } from '../../components/AddContainerModal';
import { AddItemModal } from '../../components/AddItemModal';
import { ContainerTasksSection } from '../../components/ContainerTasksSection';
import { EditContainerModal } from '../../components/EditContainerModal';
import { EditItemModal } from '../../components/EditItemModal';
import { ImageLightboxModal } from '../../components/ImageLightboxModal';
import { LifecycleAlertsBanner } from '../../components/LifecycleAlertsBanner';
import { MoveContainerModal } from '../../components/MoveContainerModal';
import { MoveItemModal } from '../../components/MoveItemModal';
import { OnboardingWelcomeCard } from '../../components/OnboardingWelcomeCard';
import { useI18n } from '../../i18n/I18nContext';
import type {
  Container,
  ContainerDetail as ContainerDetailType,
  CreateContainerPayload,
  CreateItemPayload,
  DragPayload,
  Item,
  MemberRewardBalance,
  PendingImageSelection,
  TaskContextFilter,
  UpdateContainerPayload,
  UpdateItemPayload,
} from '../../types/domain';
import { buildContainerBreadcrumb } from '../../utils/hierarchy';
import { isInactiveItemStatus } from '../../utils/itemIcons';
import { ContainerHeaderBanner } from './ContainerHeaderBanner';
import { ContainerItemRow } from './ContainerItemRow';
import { SubContainerCard } from './SubContainerCard';

interface ContainerDetailProps {
  container: ContainerDetailType | null;
  isLoading: boolean;
  onSelectSubContainer: (id: string) => void;
  onRefresh: (preserveContainerId?: string) => void | Promise<void>;
  spaceId: string;
  highlightItemId?: string | null;
  selectedItemId?: string | null;
  onSelectItem?: (item: Item | null) => void;
  allContainers?: Container[];
  onShowToast?: (message: string, type?: 'success' | 'error') => void;
  activeDrag?: DragPayload | null;
  onDragStartEntity?: (payload: DragPayload) => void;
  onDragEndEntity?: () => void;
  onDropMove?: (payload: DragPayload, targetContainerId: string | null) => void;
  members?: MemberRewardBalance[];
  actorDisplayNames?: Record<string, string | null>;
  tasksEnabled?: boolean;
  taskRefreshTrigger?: number;
  onTaskActivity?: () => void | Promise<void>;
  onNavigateToTasks?: (filter: TaskContextFilter) => void;
  onAddToProcurement?: (item: Item) => void | Promise<void>;
  onOpenTemplatesModal?: () => void;
  onTemplateChanged?: () => void | Promise<void>;
  canWrite?: boolean;
  onCreateFirstLocation?: (payload: CreateContainerPayload) => Promise<void>;
  onSeedKitchen?: () => Promise<void>;
  onSeedRecipes?: () => Promise<void>;
  onSeedTasks?: () => Promise<void>;
}

export const ContainerDetail: React.FC<ContainerDetailProps> = ({
  container,
  isLoading,
  onSelectSubContainer,
  onRefresh,
  spaceId,
  highlightItemId,
  selectedItemId,
  onSelectItem,
  allContainers = [],
  onShowToast,
  activeDrag,
  onDragStartEntity,
  onDragEndEntity,
  onDropMove,
  members = [],
  actorDisplayNames,
  tasksEnabled = true,
  taskRefreshTrigger = 0,
  onTaskActivity,
  onNavigateToTasks,
  onAddToProcurement,
  onOpenTemplatesModal,
  onTemplateChanged,
  canWrite = true,
  onCreateFirstLocation,
  onSeedKitchen,
  onSeedRecipes,
  onSeedTasks,
}) => {
  const { t } = useI18n();
  const [isAddContainerOpen, setIsAddContainerOpen] = useState(false);
  const [isEditContainerOpen, setIsEditContainerOpen] = useState(false);
  const [isMoveContainerOpen, setIsMoveContainerOpen] = useState(false);
  const [isAddItemOpen, setIsAddItemOpen] = useState(false);
  const [editingItem, setEditingItem] = useState<Item | null>(null);
  const [movingItem, setMovingItem] = useState<Item | null>(null);
  const [itemSearch, setItemSearch] = useState('');
  const [quickItemName, setQuickItemName] = useState('');
  const [quickPendingPhoto, setQuickPendingPhoto] = useState<File | null>(null);
  const [isQuickItemSaving, setIsQuickItemSaving] = useState(false);
  const [confirmingStockId, setConfirmingStockId] = useState<string | null>(null);
  const [lightboxMedia, setLightboxMedia] = useState<{ src: string; alt: string } | null>(null);
  const [showInactiveItems, setShowInactiveItems] = useState(false);
  const [hideFoodInMixedContainer, setHideFoodInMixedContainer] = useState(false);
  const [updatingQuantityId, setUpdatingQuantityId] = useState<string | null>(null);
  const [linkedTaskCounts, setLinkedTaskCounts] = useState<{
    totalContainerTasks: number;
    byAssetId: Record<string, number>;
  }>({ totalContainerTasks: 0, byAssetId: {} });

  const itemRefs = useRef<Record<string, HTMLDivElement | null>>({});
  const tasksSectionRef = useRef<HTMLDivElement | null>(null);
  const quickItemInputRef = useRef<HTMLInputElement | null>(null);
  const quickPhotoInputRef = useRef<HTMLInputElement | null>(null);
  const quickSubmitRef = useRef(false);

  const handleLinkedTaskCountsChange = useCallback(
    (counts: { totalContainerTasks: number; byAssetId: Record<string, number> }) => {
      setLinkedTaskCounts(counts);
    },
    []
  );

  useEffect(() => {
    setIsAddContainerOpen(false);
    setIsEditContainerOpen(false);
    setIsMoveContainerOpen(false);
    setIsAddItemOpen(false);
    setEditingItem(null);
    setMovingItem(null);
    setHideFoodInMixedContainer(false);
    setLinkedTaskCounts({ totalContainerTasks: 0, byAssetId: {} });
  }, [container?.id, spaceId]);

  useEffect(() => {
    if (highlightItemId && itemRefs.current[highlightItemId]) {
      itemRefs.current[highlightItemId]?.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }
  }, [highlightItemId, container]);

  if (isLoading && !container) {
    return (
      <div className="p-8 space-y-6 animate-pulse" role="status" aria-label={t.common.loading}>
        <div className="h-10 bg-slate-200 dark:bg-slate-800 rounded-lg w-1/3" />
        <div className="h-24 bg-slate-200 dark:bg-slate-800 rounded-xl w-full" />
        <div className="h-64 bg-slate-200 dark:bg-slate-800 rounded-xl w-full" />
      </div>
    );
  }

  if (!container) {
    if (allContainers.length === 0 && onCreateFirstLocation) {
      return (
        <div className="h-full overflow-y-auto px-4 sm:px-6 py-4">
          <OnboardingWelcomeCard
            canWrite={canWrite}
            onCreateFirstLocation={onCreateFirstLocation}
            onSeedKitchen={onSeedKitchen}
            onSeedRecipes={onSeedRecipes}
            onSeedTasks={onSeedTasks}
          />
        </div>
      );
    }

    return (
      <div className="h-full flex flex-col items-center justify-center text-center p-8 text-slate-400 dark:text-slate-500">
        <div className="w-16 h-16 rounded-2xl bg-slate-100 dark:bg-slate-900 flex items-center justify-center mb-4 text-slate-300 dark:text-slate-700">
          <Layers className="w-8 h-8" />
        </div>
        <h3 className="text-base font-semibold text-slate-700 dark:text-slate-300 mb-1">
          {t.inventory.noContainerSelected}
        </h3>
        <p className="text-sm max-w-sm text-slate-500 dark:text-slate-400">
          {t.inventory.noContainerSelectedDesc}
        </p>
      </div>
    );
  }

  const fullContainerPath =
    allContainers.length > 0 ? buildContainerBreadcrumb(container.id, allContainers) : container.name;
  const allStoredItems = container.items || [];
  const selectedItemObj = allStoredItems.find((i) => i.id === selectedItemId) || null;
  const inactiveItemsCount = allStoredItems.filter((item) =>
    isInactiveItemStatus(item.status)
  ).length;
  const hasMixedDomains =
    allStoredItems.some((item) => item.domain === 'FOOD') &&
    allStoredItems.some((item) => (item.domain || 'ASSET') !== 'FOOD');

  const filteredItems = allStoredItems.filter((item) => {
    const isHighlighted = item.id === highlightItemId;
    if (hideFoodInMixedContainer && !isHighlighted && item.domain === 'FOOD') return false;
    if (!showInactiveItems && !itemSearch && !isHighlighted && isInactiveItemStatus(item.status))
      return false;
    if (!itemSearch) return true;
    const q = itemSearch.toLowerCase();
    return (
      item.name.toLowerCase().includes(q) ||
      item.status.toLowerCase().includes(q) ||
      item.tags?.some((tg) => tg.toLowerCase().includes(q))
    );
  });

  const handleCreateSubContainer = async (
    payload: CreateContainerPayload,
    pendingSelection?: PendingImageSelection | null
  ) => {
    const created = await createContainer(spaceId, payload);
    if (pendingSelection) {
      await attachPendingImageSelection(spaceId, { containerId: created.id }, pendingSelection);
    }
    onShowToast?.(`Sub-container "${payload.name}" created successfully.`, 'success');
    onRefresh(container.id);
  };

  const handleUpdateContainer = async (payload: UpdateContainerPayload) => {
    await updateContainer(spaceId, container.id, payload);
    onShowToast?.(`Container "${payload.name || container.name}" updated successfully.`, 'success');
    onRefresh(container.id);
  };

  const handleMoveContainer = async (payload: UpdateContainerPayload) => {
    await updateContainer(spaceId, container.id, payload);
    const targetName = payload.parent_id
      ? allContainers.find((c) => c.id === payload.parent_id)?.name || 'target container'
      : 'Top-level Root';
    onShowToast?.(`Moved "${container.name}" to ${targetName}.`, 'success');
    onRefresh(container.id);
  };

  const handleCreateItem = async (
    payload: CreateItemPayload,
    pendingSelection?: PendingImageSelection | File | null
  ) => {
    const created = await createItem(spaceId, container.id, payload);
    if (pendingSelection) {
      if (pendingSelection instanceof File) {
        await uploadMedia(spaceId, { file: pendingSelection, itemId: created.id });
      } else {
        await attachPendingImageSelection(spaceId, { itemId: created.id }, pendingSelection);
      }
    }
    onShowToast?.(`${t.inventory.quickCaptureAdded}: "${payload.name}"`, 'success');
    onRefresh(container.id);
  };

  const handleInlineQuickCapture = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleaned = quickItemName.trim();
    if (!cleaned || !canWrite || quickSubmitRef.current) return;
    quickSubmitRef.current = true;
    setIsQuickItemSaving(true);
    try {
      const created = await createItem(spaceId, container.id, {
        name: cleaned,
        quantity: 1,
        unit: 'pcs',
        status: 'AVAILABLE',
      });
      if (quickPendingPhoto) {
        await uploadMedia(spaceId, { file: quickPendingPhoto, itemId: created.id });
      }
      setQuickItemName('');
      setQuickPendingPhoto(null);
      if (quickPhotoInputRef.current) quickPhotoInputRef.current.value = '';
      onShowToast?.(`${t.inventory.quickCaptureAdded}: "${cleaned}"`, 'success');
      await onRefresh(container.id);
      requestAnimationFrame(() => quickItemInputRef.current?.focus());
    } catch (err: any) {
      onShowToast?.(err.message || 'Could not add item', 'error');
    } finally {
      quickSubmitRef.current = false;
      setIsQuickItemSaving(false);
    }
  };

  const handleConfirmItemStock = async (item: Item) => {
    if (!canWrite || confirmingStockId) return;
    setConfirmingStockId(item.id);
    try {
      await updateItem(spaceId, item.id, { precision_level: 'CONFIRMED' });
      onShowToast?.(`${t.mobile.stockConfirmedToast}: ${item.name}`, 'success');
      await onRefresh(container.id);
    } catch (err: any) {
      onShowToast?.(err?.message || 'Error', 'error');
    } finally {
      setConfirmingStockId(null);
    }
  };

  const handleCreateItemsBatch = async (items: CreateItemPayload[]) => {
    const res = await createItemsBatch(spaceId, container.id, items, false);
    onShowToast?.(`Added ${res.count} items to "${container.name}".`, 'success');
    onRefresh(container.id);
  };

  const handleQuickQuantityStep = async (item: Item, delta: number) => {
    const currentQty =
      typeof item.quantity === 'number'
        ? item.quantity
        : parseFloat(item.quantity as string) || 0;
    const nextQty = Math.max(0, Math.round((currentQty + delta) * 100) / 100);
    if (nextQty === currentQty) return;
    setUpdatingQuantityId(item.id);
    try {
      await updateItem(spaceId, item.id, { quantity: nextQty });
      onShowToast?.(`Updated "${item.name}" quantity to ${nextQty} ${item.unit}.`, 'success');
      await onRefresh(container.id);
    } catch (err: any) {
      onShowToast?.(err.message || 'Failed to update quantity', 'error');
    } finally {
      setUpdatingQuantityId(null);
    }
  };

  const handleUpdateItem = async (payload: UpdateItemPayload) => {
    if (!editingItem) return;
    await updateItem(spaceId, editingItem.id, payload);
    onShowToast?.(`Item "${payload.name || editingItem.name}" updated successfully.`, 'success');
    onRefresh(container.id);
  };

  const handleMoveItem = async (targetContainerId: string) => {
    if (!movingItem) return;
    await moveItem(spaceId, movingItem.id, targetContainerId);
    const destName = allContainers.find((c) => c.id === targetContainerId)?.name || 'target container';
    onShowToast?.(`Moved "${movingItem.name}" to "${destName}".`, 'success');
    onRefresh(container.id);
  };

  const scrollToTasks = () =>
    tasksSectionRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });

  return (
    <div className="h-full flex flex-col overflow-y-auto p-6 space-y-6">
      <ContainerHeaderBanner
        container={container}
        allContainers={allContainers}
        activeDrag={activeDrag}
        totalContainerTasks={linkedTaskCounts.totalContainerTasks}
        onDropMove={onDropMove}
        onScrollToTasks={scrollToTasks}
        onOpenLightbox={(src, alt) => setLightboxMedia({ src, alt })}
        onOpenEdit={() => setIsEditContainerOpen(true)}
        onOpenMove={() => setIsMoveContainerOpen(true)}
        onOpenAddSub={() => setIsAddContainerOpen(true)}
        onOpenAddItem={() => setIsAddItemOpen(true)}
      />

      {container.children && container.children.length > 0 && (
        <div className="space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-xs font-bold text-slate-700 dark:text-slate-300 uppercase tracking-wider flex items-center gap-2">
              <Layers className="w-4 h-4 text-slate-400 dark:text-slate-500" />
              {t.inventory.subContainers} ({container.children.length})
            </h2>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
            {container.children.map((child) => (
              <SubContainerCard
                key={child.id}
                child={child}
                currentContainerId={container.id}
                onSelectSubContainer={onSelectSubContainer}
                activeDrag={activeDrag}
                allContainers={allContainers}
                onDragStartEntity={onDragStartEntity}
                onDragEndEntity={onDragEndEntity}
                onDropMove={onDropMove}
              />
            ))}
          </div>
        </div>
      )}

      <LifecycleAlertsBanner
        spaceId={spaceId}
        domain="ALL"
        containerId={container.id}
        compact
        refreshTrigger={taskRefreshTrigger}
        onShowToast={onShowToast}
        onTaskCreated={onTaskActivity}
      />

      {/* Stored Items Section */}
      <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 shadow-sm flex flex-col shrink-0 overflow-hidden">
        <div className="p-4 border-b border-slate-100 dark:border-slate-800 space-y-3 bg-slate-50/50 dark:bg-slate-800/40">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div className="flex items-center gap-2.5 flex-wrap">
              <div className="flex items-center gap-2">
                <Package className="w-4 h-4 text-slate-500 dark:text-slate-400" />
                <h2 className="text-xs font-bold text-slate-700 dark:text-slate-200 uppercase tracking-wider">
                  {t.inventory.storedItems} ({container.items?.length || 0})
                </h2>
              </div>
              <span className="text-xs text-slate-400 dark:text-slate-500 hidden md:inline">
                {t.common.doubleClickToEdit}
              </span>
            </div>

            {container.items && container.items.length > 0 && (
              <div className="flex items-center gap-2 flex-wrap w-full sm:w-auto">
                {hasMixedDomains && (
                  <button
                    type="button"
                    onClick={() => setHideFoodInMixedContainer((prev) => !prev)}
                    data-testid="toggle-hide-food-btn"
                    className={`inline-flex items-center gap-1.5 text-xs font-medium px-2.5 py-1.5 rounded-lg border transition-colors ${
                      hideFoodInMixedContainer
                        ? 'bg-blue-50 dark:bg-blue-950/60 text-blue-700 dark:text-blue-300 border-blue-200 dark:border-blue-800'
                        : 'bg-white dark:bg-slate-800 text-slate-600 dark:text-slate-300 border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-700'
                    }`}
                  >
                    <span>{hideFoodInMixedContainer ? t.inventory.showFood : t.inventory.hideFood}</span>
                  </button>
                )}
                {inactiveItemsCount > 0 && (
                  <button
                    type="button"
                    onClick={() => setShowInactiveItems((prev) => !prev)}
                    data-testid="toggle-inactive-items-btn"
                    className={`inline-flex items-center gap-1.5 text-xs font-medium px-2.5 py-1.5 rounded-lg border transition-colors ${
                      showInactiveItems
                        ? 'bg-blue-50 dark:bg-blue-950/60 text-blue-700 dark:text-blue-300 border-blue-200 dark:border-blue-800'
                        : 'bg-white dark:bg-slate-800 text-slate-600 dark:text-slate-300 border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-700'
                    }`}
                  >
                    <ArchiveRestore className="w-3.5 h-3.5" />
                    <span>
                      {showInactiveItems ? t.inventory.hideInactive : t.inventory.showInactive} ({inactiveItemsCount})
                    </span>
                  </button>
                )}

                <input
                  type="text"
                  placeholder={t.inventory.filterItemsPlaceholder}
                  value={itemSearch}
                  onChange={(e) => setItemSearch(e.target.value)}
                  aria-label={t.inventory.filterItemsPlaceholder}
                  className="px-3 py-1.5 text-xs bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-slate-800 dark:text-slate-100 placeholder-slate-400 dark:placeholder-slate-500 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 w-full sm:w-56"
                />
              </div>
            )}
          </div>

          {canWrite && (
            <form
              onSubmit={handleInlineQuickCapture}
              data-testid="inventory-quick-capture-form"
              className="flex flex-wrap items-center gap-2"
            >
              <input
                ref={quickItemInputRef}
                type="text"
                value={quickItemName}
                onChange={(e) => setQuickItemName(e.target.value)}
                data-testid="inventory-quick-input"
                placeholder={t.inventory.quickCapturePlaceholder}
                className="flex-1 min-w-[180px] px-3 py-2 min-h-[44px] sm:min-h-0 text-xs rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-blue-500/25 focus:border-blue-500"
              />
              <input
                ref={quickPhotoInputRef}
                type="file"
                accept="image/*"
                capture="environment"
                data-testid="inventory-quick-photo-input"
                onChange={(e) => setQuickPendingPhoto(e.target.files?.[0] || null)}
                className="hidden"
              />
              <button
                type="button"
                onClick={() => quickPhotoInputRef.current?.click()}
                data-testid="inventory-quick-photo-btn"
                title={t.media.snapOrUpload}
                aria-label={t.media.snapOrUpload}
                className={`inline-flex items-center gap-1.5 px-3 py-2 min-h-[44px] sm:min-h-0 text-xs font-semibold rounded-xl border transition-colors ${
                  quickPendingPhoto
                    ? 'border-blue-300 dark:border-blue-700 bg-blue-50 dark:bg-blue-950/60 text-blue-700 dark:text-blue-300'
                    : 'border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 text-slate-600 dark:text-slate-300'
                }`}
              >
                <Camera className="w-3.5 h-3.5" />
                <span className="hidden sm:inline">{t.media.snapPhoto}</span>
              </button>
              {quickPendingPhoto && (
                <button
                  type="button"
                  onClick={() => {
                    setQuickPendingPhoto(null);
                    if (quickPhotoInputRef.current) quickPhotoInputRef.current.value = '';
                  }}
                  title={t.media.clearPhoto}
                  className="inline-flex items-center gap-1 px-2 py-1.5 text-xs rounded-lg bg-blue-50 dark:bg-blue-950/50 text-blue-700 dark:text-blue-300 border border-blue-200 dark:border-blue-800"
                >
                  <span className="max-w-[80px] truncate">{quickPendingPhoto.name}</span>
                  <X className="w-3 h-3" />
                </button>
              )}
              <button
                type="button"
                onClick={() => setIsAddItemOpen(true)}
                data-testid="inventory-open-details-btn"
                className="inline-flex items-center gap-1.5 px-3 py-2 min-h-[44px] sm:min-h-0 text-xs font-semibold rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 transition-colors"
              >
                <SlidersHorizontal className="w-3.5 h-3.5 text-slate-500" />
                <span>{t.common.details}</span>
              </button>
              <button
                type="submit"
                disabled={!quickItemName.trim() || isQuickItemSaving}
                data-testid="inventory-quick-submit"
                className="inline-flex items-center gap-1.5 px-3.5 py-2 min-h-[44px] sm:min-h-0 text-xs font-semibold rounded-xl bg-blue-600 hover:bg-blue-700 disabled:opacity-45 text-white transition-colors"
              >
                <Plus className="w-3.5 h-3.5" />
                <span>{t.common.add}</span>
              </button>
            </form>
          )}
        </div>

        <div className="max-h-[460px] overflow-y-auto">
          {!container.items || container.items.length === 0 ? (
            <div className="p-10 text-center text-slate-400 dark:text-slate-500 space-y-3">
              <Package className="w-9 h-9 mx-auto text-slate-300 dark:text-slate-700 stroke-1" />
              <p className="text-sm text-slate-500 dark:text-slate-400">{t.inventory.emptyContainer}</p>
              <button
                onClick={() => setIsAddItemOpen(true)}
                className="inline-flex items-center gap-1.5 text-xs font-semibold px-3 py-1.5 bg-blue-50 dark:bg-blue-950/70 hover:bg-blue-100 dark:hover:bg-blue-900/60 text-blue-700 dark:text-blue-300 rounded-lg transition-colors"
              >
                <Plus className="w-3.5 h-3.5" />
                {t.inventory.addFirstItem}
              </button>
            </div>
          ) : filteredItems.length === 0 ? (
            <div className="p-8 text-center text-slate-400 dark:text-slate-500 text-sm">
              {t.inventory.noItemsMatch} &quot;{itemSearch}&quot;.
            </div>
          ) : (
            <div className="divide-y divide-slate-100 dark:divide-slate-800">
              {filteredItems.map((item) => (
                <ContainerItemRow
                  key={item.id}
                  item={item}
                  containerId={container.id}
                  isHighlighted={item.id === highlightItemId}
                  isSelected={item.id === selectedItemId}
                  isItemBeingDragged={activeDrag?.type === 'item' && activeDrag.id === item.id}
                  isQtyUpdating={updatingQuantityId === item.id}
                  isConfirmingStock={confirmingStockId === item.id}
                  linkedTaskCount={linkedTaskCounts.byAssetId[item.id] || 0}
                  canWrite={canWrite}
                  rowRef={(el) => {
                    itemRefs.current[item.id] = el;
                  }}
                  onSelectItem={onSelectItem}
                  onEditItem={setEditingItem}
                  onMoveItem={setMovingItem}
                  onDragStartEntity={onDragStartEntity}
                  onDragEndEntity={onDragEndEntity}
                  onOpenLightbox={(src, alt) => setLightboxMedia({ src, alt })}
                  onConfirmStock={(it) => void handleConfirmItemStock(it)}
                  onScrollToTasks={scrollToTasks}
                  onQuantityStep={(it, delta) => void handleQuickQuantityStep(it, delta)}
                  onAddToProcurement={onAddToProcurement}
                />
              ))}
            </div>
          )}
        </div>
      </div>

      {tasksEnabled && (
        <div ref={tasksSectionRef}>
          <ContainerTasksSection
            spaceId={spaceId}
            container={container}
            selectedItem={selectedItemObj}
            allContainers={allContainers}
            members={members}
            actorDisplayNames={actorDisplayNames}
            canWrite={canWrite}
            refreshTrigger={taskRefreshTrigger}
            onShowToast={onShowToast}
            onTaskActivity={onTaskActivity ?? (() => onRefresh(container.id))}
            onNavigateToTasks={onNavigateToTasks}
            onLinkedTaskCountsChange={handleLinkedTaskCountsChange}
          />
        </div>
      )}

      <AddContainerModal
        isOpen={isAddContainerOpen}
        onClose={() => setIsAddContainerOpen(false)}
        onSubmit={handleCreateSubContainer}
        spaceId={spaceId}
        parentId={container.id}
        parentName={container.name}
      />

      <EditContainerModal
        isOpen={isEditContainerOpen}
        onClose={() => setIsEditContainerOpen(false)}
        onSubmit={handleUpdateContainer}
        container={container}
        allContainers={allContainers}
        spaceId={spaceId}
        onMediaChanged={() => onRefresh(container.id)}
        onShowToast={onShowToast}
      />

      <MoveContainerModal
        isOpen={isMoveContainerOpen}
        onClose={() => setIsMoveContainerOpen(false)}
        onSubmit={handleMoveContainer}
        container={container}
        allContainers={allContainers}
      />

      <AddItemModal
        isOpen={isAddItemOpen}
        onClose={() => setIsAddItemOpen(false)}
        onSubmit={handleCreateItem}
        onSubmitBatch={handleCreateItemsBatch}
        containerName={container.name}
        containerPath={fullContainerPath}
        containerCode={container.code}
        containerId={container.id}
        spaceId={spaceId}
        onOpenTemplatesModal={onOpenTemplatesModal}
      />

      <EditItemModal
        isOpen={Boolean(editingItem)}
        onClose={() => setEditingItem(null)}
        onSubmit={handleUpdateItem}
        item={editingItem}
        spaceId={spaceId}
        onShowToast={onShowToast}
        onTemplateCreated={onTemplateChanged}
        onMediaChanged={() => onRefresh(container.id)}
      />

      <MoveItemModal
        isOpen={Boolean(movingItem)}
        onClose={() => setMovingItem(null)}
        onSubmit={handleMoveItem}
        item={movingItem}
        currentContainerName={container.name}
        allContainers={allContainers}
      />

      <ImageLightboxModal
        src={lightboxMedia?.src || null}
        alt={lightboxMedia?.alt}
        onClose={() => setLightboxMedia(null)}
      />
    </div>
  );
};
