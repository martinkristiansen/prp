import React, { useState, useEffect, useRef, useCallback } from 'react';
import {
  Box,
  MapPin,
  Armchair,
  Briefcase,
  Folder,
  Plus,
  Package,
  QrCode,
  Tag,
  Calendar,
  Layers,
  ArrowRight,
  Edit3,
  FolderInput,
  ArrowRightLeft,
  GripVertical,
  ExternalLink,
  Minus,
  ArchiveRestore,
  Wrench,
  ShoppingCart,
  SlidersHorizontal,
  Camera,
  Check,
  X,
} from 'lucide-react';
import {
  ContainerDetail as ContainerDetailType,
  Container,
  Item,
  ContainerType,
  CreateContainerPayload,
  UpdateContainerPayload,
  CreateItemPayload,
  UpdateItemPayload,
  DragPayload,
  MemberRewardBalance,
  TaskContextFilter,
} from '../types/domain';
import { AddContainerModal } from './AddContainerModal';
import { AddItemModal } from './AddItemModal';
import { EditContainerModal } from './EditContainerModal';
import { MoveContainerModal } from './MoveContainerModal';
import { EditItemModal } from './EditItemModal';
import { MoveItemModal } from './MoveItemModal';
import { ContainerTasksSection } from './ContainerTasksSection';
import { LifecycleAlertsBanner } from './LifecycleAlertsBanner';
import { OnboardingWelcomeCard } from './OnboardingWelcomeCard';
import { ImageLightboxModal } from './ImageLightboxModal';
import { useI18n } from '../i18n/I18nContext';
import { uploadMedia } from '../api/media';
import {
  createContainer,
  createItem,
  createItemsBatch,
  updateContainer,
  updateItem,
  moveItem,
} from '../api/containers';
import { buildContainerBreadcrumb, DND_MIME_TYPE, canDropOnContainer } from '../utils/hierarchy';
import {
  resolveItemIcon,
  extractSafeDocumentationUrl,
  getStatusBadgeStyle,
  isInactiveItemStatus,
} from '../utils/itemIcons';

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

function getContainerTypeBadge(type: ContainerType) {
  const upperType = (type || '').toUpperCase();
  switch (upperType) {
    case 'LOCATION':
      return {
        icon: <MapPin className="w-3.5 h-3.5 text-sky-600 dark:text-sky-400" />,
        bg: 'bg-sky-50 dark:bg-sky-950/60 text-sky-700 dark:text-sky-300 border-sky-200 dark:border-sky-800/70',
        label: 'Location',
      };
    case 'FURNITURE':
      return {
        icon: <Armchair className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400" />,
        bg: 'bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 border-emerald-200 dark:border-emerald-800/70',
        label: 'Furniture',
      };
    case 'CONTAINER':
    case 'BOX':
      return {
        icon: <Box className="w-3.5 h-3.5 text-amber-600 dark:text-amber-400" />,
        bg: 'bg-amber-50 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300 border-amber-200 dark:border-amber-800/70',
        label: 'Container',
      };
    case 'BAG':
      return {
        icon: <Briefcase className="w-3.5 h-3.5 text-purple-600 dark:text-purple-400" />,
        bg: 'bg-purple-50 dark:bg-purple-950/60 text-purple-700 dark:text-purple-300 border-purple-200 dark:border-purple-800/70',
        label: 'Bag',
      };
    default:
      return {
        icon: <Folder className="w-3.5 h-3.5 text-slate-600 dark:text-slate-400" />,
        bg: 'bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300 border-slate-200 dark:border-slate-700',
        label: type,
      };
  }
}

function getStatusBadge(status: string) {
  return getStatusBadgeStyle(status);
}

interface SubContainerCardProps {
  child: Container;
  currentContainerId: string;
  onSelectSubContainer: (id: string) => void;
  activeDrag?: DragPayload | null;
  allContainers: Container[];
  onDragStartEntity?: (payload: DragPayload) => void;
  onDragEndEntity?: () => void;
  onDropMove?: (payload: DragPayload, targetContainerId: string | null) => void;
}

const SubContainerCard: React.FC<SubContainerCardProps> = ({
  child,
  currentContainerId,
  onSelectSubContainer,
  activeDrag,
  allContainers,
  onDragStartEntity,
  onDragEndEntity,
  onDropMove,
}) => {
  const { t, formatContainerType } = useI18n();
  const [isDragOver, setIsDragOver] = useState(false);
  const childBadge = getContainerTypeBadge(child.container_type);
  const isSelfBeingDragged = activeDrag?.type === 'container' && activeDrag.id === child.id;
  const dropValidation =
    isDragOver && activeDrag ? canDropOnContainer(activeDrag, child.id, allContainers) : null;

  const handleDragStart = (e: React.DragEvent) => {
    e.stopPropagation();
    const payload: DragPayload = {
      type: 'container',
      id: child.id,
      name: child.name,
      sourceParentId: currentContainerId,
    };
    e.dataTransfer.setData(DND_MIME_TYPE, JSON.stringify(payload));
    e.dataTransfer.setData('text/plain', JSON.stringify(payload));
    e.dataTransfer.effectAllowed = 'move';
    onDragStartEntity?.(payload);
  };

  const handleDragEnd = () => {
    setIsDragOver(false);
    onDragEndEntity?.();
  };

  const handleDragOver = (e: React.DragEvent) => {
    if (!activeDrag) return;
    e.preventDefault();
    e.stopPropagation();
    e.dataTransfer.dropEffect = 'move';
  };

  const handleDragEnter = (e: React.DragEvent) => {
    if (!activeDrag) return;
    e.preventDefault();
    e.stopPropagation();
    setIsDragOver(true);
  };

  const handleDragLeave = (e: React.DragEvent) => {
    e.stopPropagation();
    if (e.currentTarget.contains(e.relatedTarget as Node)) return;
    setIsDragOver(false);
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragOver(false);

    let payload = activeDrag;
    if (!payload) {
      try {
        const raw = e.dataTransfer.getData(DND_MIME_TYPE) || e.dataTransfer.getData('text/plain');
        if (raw) payload = JSON.parse(raw);
      } catch {
        // ignore
      }
    }
    if (payload) {
      onDropMove?.(payload, child.id);
    }
  };

  return (
    <div
      draggable={!isSelfBeingDragged}
      onDragStart={handleDragStart}
      onDragEnd={handleDragEnd}
      onDragOver={handleDragOver}
      onDragEnter={handleDragEnter}
      onDragLeave={handleDragLeave}
      onDrop={handleDrop}
      onClick={() => onSelectSubContainer(child.id)}
      data-testid={`subcontainer-card-${child.id}`}
      className={`bg-white dark:bg-slate-900 p-4 rounded-xl border transition-all cursor-pointer group flex items-center justify-between ${
        isSelfBeingDragged
          ? 'opacity-40'
          : isDragOver && dropValidation?.valid
          ? 'border-blue-500 bg-blue-50/80 dark:bg-blue-950/70 ring-2 ring-blue-400 shadow-sm scale-[1.01]'
          : isDragOver && !dropValidation?.valid && !dropValidation?.isNoOp
          ? 'border-rose-400 bg-rose-50 dark:bg-rose-950/70 ring-2 ring-rose-300'
          : 'border-slate-200 dark:border-slate-800 hover:border-blue-400 dark:hover:border-blue-500 hover:shadow-xs'
      }`}
      role="button"
      tabIndex={0}
      onKeyDown={(e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          onSelectSubContainer(child.id);
        }
      }}
      aria-label={`Open sub-container ${child.name}`}
    >
      <div className="flex items-center gap-2.5 overflow-hidden">
        {/* Grip Drag Handle */}
        <span
          className="cursor-grab active:cursor-grabbing text-slate-300 dark:text-slate-600 group-hover:text-slate-500 dark:group-hover:text-slate-400 p-0.5 -ml-1 transition-colors"
          title="Drag to move sub-container"
          onClick={(e) => e.stopPropagation()}
        >
          <GripVertical className="w-4 h-4" />
        </span>

        <div className="p-2 rounded-lg bg-slate-50 dark:bg-slate-800 border border-slate-100 dark:border-slate-700/80 group-hover:bg-blue-50 dark:group-hover:bg-blue-950/60 transition-colors">
          {childBadge.icon}
        </div>
        <div className="overflow-hidden">
          <p className="text-sm font-medium text-slate-800 dark:text-slate-100 truncate group-hover:text-blue-600 dark:group-hover:text-blue-400 transition-colors">
            {child.name}
          </p>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            {child.code || formatContainerType(child.container_type)}
          </p>
        </div>
      </div>

      <div className="flex items-center gap-1.5 shrink-0">
        {isDragOver && dropValidation?.valid && (
          <span className="text-xs font-bold px-1.5 py-0.5 rounded bg-blue-600 text-white shadow-sm">
            {t.inventory.placeHere}
          </span>
        )}
        {isDragOver && !dropValidation?.valid && !dropValidation?.isNoOp && (
          <span
            title={dropValidation?.reason || t.inventory.doesNotFit}
            className="text-xs font-bold px-1.5 py-0.5 rounded bg-rose-600 text-white shadow-sm"
          >
            {t.inventory.doesNotFit}
          </span>
        )}
        <ArrowRight className="w-4 h-4 text-slate-300 dark:text-slate-600 group-hover:text-blue-500 dark:group-hover:text-blue-400 group-hover:translate-x-0.5 transition-all" />
      </div>
    </div>
  );
};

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
  const { t, formatContainerType, formatItemStatus } = useI18n();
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
  const [isHeaderDragOver, setIsHeaderDragOver] = useState(false);
  const [isParentPillDragOver, setIsParentPillDragOver] = useState(false);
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

  // Reset open modals if active container or space changes
  useEffect(() => {
    setIsAddContainerOpen(false);
    setIsEditContainerOpen(false);
    setIsMoveContainerOpen(false);
    setIsAddItemOpen(false);
    setEditingItem(null);
    setMovingItem(null);
    setIsHeaderDragOver(false);
    setIsParentPillDragOver(false);
    setHideFoodInMixedContainer(false);
    setLinkedTaskCounts({ totalContainerTasks: 0, byAssetId: {} });
  }, [container?.id, spaceId]);

  // Auto-scroll to highlighted item when selected via global search
  useEffect(() => {
    if (highlightItemId && itemRefs.current[highlightItemId]) {
      itemRefs.current[highlightItemId]?.scrollIntoView({
        behavior: 'smooth',
        block: 'center',
      });
    }
  }, [highlightItemId, container]);

const SUMMARY_METADATA_KEYS = ['brand', 'model', 'serial_number', 'dimensions', 'weight'] as const;

function getSummaryMetadataValues(meta?: Record<string, any> | null): string[] {
  if (!meta || typeof meta !== 'object') return [];
  const out: string[] = [];
  for (const key of SUMMARY_METADATA_KEYS) {
    const val = meta[key];
    if (val !== undefined && val !== null && String(val).trim()) {
      out.push(String(val).trim());
    }
    if (out.length >= 3) break;
  }
  return out;
}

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

  const badge = getContainerTypeBadge(container.container_type);
  const parentBreadcrumb = buildContainerBreadcrumb(container.parent_id, allContainers);
  const fullContainerPath =
    allContainers.length > 0
      ? buildContainerBreadcrumb(container.id, allContainers)
      : container.name;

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
    if (hideFoodInMixedContainer && !isHighlighted && item.domain === 'FOOD') {
      return false;
    }
    if (!showInactiveItems && !itemSearch && !isHighlighted && isInactiveItemStatus(item.status)) {
      return false;
    }
    if (!itemSearch) return true;
    const q = itemSearch.toLowerCase();
    return (
      item.name.toLowerCase().includes(q) ||
      item.status.toLowerCase().includes(q) ||
      item.tags?.some((t) => t.toLowerCase().includes(q))
    );
  });

  const handleCreateSubContainer = async (payload: CreateContainerPayload) => {
    await createContainer(spaceId, payload);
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

  const handleCreateItem = async (payload: CreateItemPayload, pendingPhoto?: File | null) => {
    const created = await createItem(spaceId, container.id, payload);
    if (pendingPhoto) {
      await uploadMedia(spaceId, { file: pendingPhoto, itemId: created.id });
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

  const headerDropValidation =
    isHeaderDragOver && activeDrag ? canDropOnContainer(activeDrag, container.id, allContainers) : null;
  const parentPillDropValidation =
    isParentPillDragOver && activeDrag && container.parent_id
      ? canDropOnContainer(activeDrag, container.parent_id, allContainers)
      : null;

  return (
    <div className="h-full flex flex-col overflow-y-auto p-6 space-y-6">
      {/* Container Header Banner */}
      <div
        data-testid="container-header-banner"
        onDoubleClick={(e) => {
          const target = e.target as HTMLElement;
          if (target.closest('button, a, input, select, textarea')) return;
          setIsEditContainerOpen(true);
        }}
        title="Double-click header to edit container"
        onDragOver={(e) => {
          if (!activeDrag || activeDrag.id === container.id) return;
          e.preventDefault();
          const v = canDropOnContainer(activeDrag, container.id, allContainers);
          e.dataTransfer.dropEffect = v.valid ? 'move' : 'none';
        }}
        onDragEnter={(e) => {
          if (!activeDrag || activeDrag.id === container.id) return;
          e.preventDefault();
          setIsHeaderDragOver(true);
        }}
        onDragLeave={(e) => {
          if (e.currentTarget.contains(e.relatedTarget as Node)) return;
          setIsHeaderDragOver(false);
        }}
        onDrop={(e) => {
          e.preventDefault();
          e.stopPropagation();
          setIsHeaderDragOver(false);
          if (activeDrag && activeDrag.id !== container.id) {
            onDropMove?.(activeDrag, container.id);
          }
        }}
        className={`bg-white dark:bg-slate-900 rounded-xl p-6 border transition-all ${
          isHeaderDragOver && headerDropValidation?.valid
            ? 'border-blue-500 bg-blue-50/70 dark:bg-blue-950/70 ring-2 ring-blue-400 shadow-sm'
            : isHeaderDragOver && !headerDropValidation?.valid && !headerDropValidation?.isNoOp
            ? 'border-rose-400 bg-rose-50 dark:bg-rose-950/70 ring-2 ring-rose-300'
            : 'border-slate-200 dark:border-slate-800 shadow-xs'
        }`}
      >
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-slate-100 dark:border-slate-800">
          <div className="space-y-1.5">
            {/* Type badge, Code, and Parent path */}
            <div className="flex items-center gap-2.5 flex-wrap">
              <span
                className={`inline-flex items-center gap-1.5 text-xs font-semibold px-2.5 py-0.5 rounded-full border ${badge.bg}`}
              >
                {badge.icon}
                {formatContainerType(container.container_type)}
              </span>

              {container.code && (
                <span className="inline-flex items-center gap-1 text-xs font-mono px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300 border border-slate-200 dark:border-slate-700">
                  <QrCode className="w-3 h-3 text-slate-500 dark:text-slate-400" />
                  {container.code}
                </span>
              )}

              {container.parent_id && (
                <span
                  data-testid="parent-breadcrumb-pill"
                  onDragOver={(e) => {
                    if (!activeDrag) return;
                    e.preventDefault();
                    const v = canDropOnContainer(activeDrag, container.parent_id, allContainers);
                    e.dataTransfer.dropEffect = v.valid ? 'move' : 'none';
                  }}
                  onDragEnter={(e) => {
                    if (!activeDrag) return;
                    e.preventDefault();
                    setIsParentPillDragOver(true);
                  }}
                  onDragLeave={(e) => {
                    if (e.currentTarget.contains(e.relatedTarget as Node)) return;
                    setIsParentPillDragOver(false);
                  }}
                  onDrop={(e) => {
                    e.preventDefault();
                    e.stopPropagation();
                    setIsParentPillDragOver(false);
                    if (activeDrag && container.parent_id) {
                      onDropMove?.(activeDrag, container.parent_id);
                    }
                  }}
                  className={`text-xs px-2 py-0.5 rounded-md border font-medium flex items-center gap-1 transition-all ${
                    isParentPillDragOver && parentPillDropValidation?.valid
                      ? 'border-blue-500 bg-blue-100 dark:bg-blue-950 text-blue-900 dark:text-blue-200 ring-2 ring-blue-400'
                      : 'text-slate-500 dark:text-slate-400 border-slate-200/80 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/70'
                  }`}
                >
                  {t.inventory.inParent}{' '}
                  <span className="text-slate-700 dark:text-slate-200 font-semibold">{parentBreadcrumb}</span>
                  {isParentPillDragOver && parentPillDropValidation?.valid && (
                    <span className="text-xs bg-blue-600 text-white font-bold px-1 rounded ml-1">
                      {t.inventory.placeHere}
                    </span>
                  )}
                </span>
              )}

              {linkedTaskCounts.totalContainerTasks > 0 && (
                <button
                  type="button"
                  data-testid="container-tasks-summary-pill"
                  onClick={() => tasksSectionRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })}
                  onDoubleClick={(e) => e.stopPropagation()}
                  className="inline-flex items-center gap-1 text-xs font-semibold px-2 py-0.5 rounded-full bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300 border border-slate-200 dark:border-slate-700 hover:bg-blue-50 dark:hover:bg-blue-950/60 hover:text-blue-700 dark:hover:text-blue-300 transition-colors"
                >
                  <Wrench className="w-3 h-3" />
                  <span>
                    {linkedTaskCounts.totalContainerTasks} {t.inventory.tasksCount}
                  </span>
                </button>
              )}
            </div>

            <div className="flex items-center gap-3">
              {container.thumbnail_url && (
                <button
                  type="button"
                  onClick={() =>
                    setLightboxMedia({
                      src: container.image_url || container.thumbnail_url!,
                      alt: container.name,
                    })
                  }
                  className="shrink-0 rounded-xl overflow-hidden border border-slate-200 dark:border-slate-700 hover:ring-2 hover:ring-blue-500 transition-all"
                  title={t.media.lightboxTitle}
                >
                  <img
                    src={container.thumbnail_url}
                    alt={container.name}
                    data-testid={`container-thumbnail-${container.id}`}
                    className="w-12 h-12 object-cover"
                  />
                </button>
              )}
              <h1 className="text-2xl font-bold text-slate-900 dark:text-slate-100 tracking-tight">
                {container.name}
              </h1>
              {isHeaderDragOver && headerDropValidation?.valid && (
                <span className="text-xs font-bold px-2 py-0.5 rounded bg-blue-600 text-white shadow-sm">
                  {t.inventory.dropToMoveHere} {container.name}
                </span>
              )}
            </div>
          </div>

          {/* Container Actions */}
          <div className="flex items-center gap-2 flex-wrap">
            <button
              onClick={() => setIsEditContainerOpen(true)}
              className="flex items-center gap-1.5 px-3 py-2 text-xs font-semibold rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-50 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 transition-colors"
              title={t.inventory.editContainerTitle}
              aria-label={t.common.edit}
            >
              <Edit3 className="w-3.5 h-3.5 text-slate-500 dark:text-slate-400" />
              <span>{t.common.edit}</span>
            </button>

            <button
              onClick={() => setIsMoveContainerOpen(true)}
              className="flex items-center gap-1.5 px-3 py-2 text-xs font-semibold rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-50 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 transition-colors"
              title={t.inventory.moveContainerTitle}
              aria-label={t.common.move}
            >
              <FolderInput className="w-3.5 h-3.5 text-slate-500 dark:text-slate-400" />
              <span>{t.common.move}</span>
            </button>

            <button
              onClick={() => setIsAddContainerOpen(true)}
              className="flex items-center gap-1.5 px-3 py-2 text-xs font-semibold rounded-lg bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 transition-colors"
            >
              <Plus className="w-3.5 h-3.5" />
              <span>{t.inventory.addSubContainer}</span>
            </button>

            <button
              onClick={() => setIsAddItemOpen(true)}
              className="flex items-center gap-1.5 px-3.5 py-2 text-xs font-semibold rounded-lg bg-blue-600 hover:bg-blue-700 text-white shadow-sm transition-colors"
            >
              <Plus className="w-3.5 h-3.5" />
              <span>{t.inventory.addItem}</span>
            </button>
          </div>
        </div>

        {/* Description & Timestamp */}
        <div className="pt-4 flex flex-col sm:flex-row gap-4 sm:items-center justify-between text-xs text-slate-500 dark:text-slate-400">
          <p className="text-sm text-slate-600 dark:text-slate-300 leading-relaxed">
            {container.description || t.common.noDescription}
          </p>

          <div className="flex items-center gap-4 shrink-0 text-slate-400 dark:text-slate-500 text-xs">
            <span className="flex items-center gap-1">
              <Calendar className="w-3.5 h-3.5" />
              {t.common.updated} {new Date(container.updated_at).toLocaleDateString()}
            </span>
          </div>
        </div>
      </div>

      {/* Sub-containers Section (if any) */}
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

      {/* Container-level Proactive Lifecycle & Service Alerts (PRP-CAP-020) */}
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

            {/* Search & Inactive Lifecycle Filter */}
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

          {/* Inline UX-1 Quick Capture Bar */}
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

        {/* Items List */}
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
              {filteredItems.map((item) => {
                const isHighlighted = item.id === highlightItemId;
                const isSelected = item.id === selectedItemId;
                const isItemBeingDragged = activeDrag?.type === 'item' && activeDrag.id === item.id;
                const resolvedIcon = resolveItemIcon(item);
                const ItemCategoryIcon = resolvedIcon.icon;
                const docLink = extractSafeDocumentationUrl(item.item_metadata);
                const isQtyUpdating = updatingQuantityId === item.id;

                const handleItemDragStart = (e: React.DragEvent) => {
                  e.stopPropagation();
                  const payload: DragPayload = {
                    type: 'item',
                    id: item.id,
                    name: item.name,
                    sourceParentId: container.id,
                  };
                  e.dataTransfer.setData(DND_MIME_TYPE, JSON.stringify(payload));
                  e.dataTransfer.setData('text/plain', JSON.stringify(payload));
                  e.dataTransfer.effectAllowed = 'move';
                  onDragStartEntity?.(payload);
                };

                const handleItemDragEnd = () => {
                  onDragEndEntity?.();
                };

                return (
                  <div
                    key={item.id}
                    ref={(el) => (itemRefs.current[item.id] = el)}
                    draggable={true}
                    onDragStart={handleItemDragStart}
                    onDragEnd={handleItemDragEnd}
                    onClick={() => onSelectItem?.(isSelected ? null : item)}
                    onDoubleClick={() => setEditingItem(item)}
                    title="Click to filter activity feed • Double-click to edit item"
                    data-testid={`item-row-${item.id}`}
                    className={`p-4 transition-all duration-200 cursor-pointer select-none flex flex-col sm:flex-row sm:items-center justify-between gap-3 ${
                      isItemBeingDragged
                        ? 'opacity-40'
                        : isHighlighted
                        ? 'bg-blue-50/90 dark:bg-blue-950/60 ring-2 ring-blue-500 rounded-xl shadow-xs'
                        : isSelected
                        ? 'bg-blue-50/70 dark:bg-blue-950/40 border-l-4 border-l-blue-500'
                        : 'hover:bg-slate-50/80 dark:hover:bg-slate-800/50'
                    }`}
                  >
                    <div className="flex items-start sm:items-center gap-2.5 min-w-0">
                      {/* Grip Drag Handle */}
                      <span
                        className="cursor-grab active:cursor-grabbing text-slate-300 dark:text-slate-600 hover:text-slate-500 dark:hover:text-slate-400 p-0.5 transition-colors shrink-0"
                        title="Drag to move item into another container"
                        onClick={(e) => e.stopPropagation()}
                      >
                        <GripVertical className="w-4 h-4" />
                      </span>

                      {/* Category / Tag Resolved Icon Badge OR Uploaded Thumbnail */}
                      {item.thumbnail_url ? (
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            setLightboxMedia({
                              src: item.image_url || item.thumbnail_url!,
                              alt: item.name,
                            });
                          }}
                          onDoubleClick={(e) => e.stopPropagation()}
                          title={t.media.lightboxTitle}
                          className="shrink-0 rounded-lg overflow-hidden border border-slate-200 dark:border-slate-700 hover:ring-2 hover:ring-blue-500 transition-all"
                        >
                          <img
                            src={item.thumbnail_url}
                            alt={item.name}
                            data-testid={`item-thumbnail-${item.id}`}
                            className="w-10 h-10 object-cover"
                          />
                        </button>
                      ) : (
                        <div
                          data-testid={`item-icon-${item.id}`}
                          title={resolvedIcon.label}
                          className={`p-2 rounded-lg border shrink-0 ${resolvedIcon.bgClass}`}
                        >
                          <ItemCategoryIcon className={`w-4 h-4 ${resolvedIcon.colorClass}`} />
                        </div>
                      )}

                      <div className="space-y-1 min-w-0">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="font-semibold text-sm text-slate-900 dark:text-slate-100">
                            {item.name}
                          </span>
                          {/* Exception-only status badge: hide default AVAILABLE */}
                          {item.status && item.status.toUpperCase() !== 'AVAILABLE' && (
                            <span
                              className={`text-xs font-medium px-2 py-0.5 rounded-full border ${getStatusBadge(
                                item.status
                              )}`}
                            >
                              {formatItemStatus(item.status)}
                            </span>
                          )}
                          {item.domain === 'FOOD' && (
                            <span className="text-xs font-medium px-2 py-0.5 rounded-full bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300">
                              {t.nav.foodShort}
                            </span>
                          )}
                          {item.precision_level && item.precision_level !== 'CONFIRMED' && (
                            <span className="inline-flex items-center gap-1.5 text-xs font-medium px-2 py-0.5 rounded-full bg-amber-50 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300 border border-amber-200 dark:border-amber-800">
                              <span>
                                {item.precision_level === 'ESTIMATED' && item.item_metadata?.estimated_percent != null
                                  ? `~${item.item_metadata.estimated_percent}%`
                                  : item.precision_level === 'AVAILABLE_ONLY'
                                  ? 'Har på lager'
                                  : 'Ubekreftet'}
                              </span>
                              {canWrite && (
                                <button
                                  type="button"
                                  disabled={confirmingStockId === item.id}
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    void handleConfirmItemStock(item);
                                  }}
                                  onDoubleClick={(e) => e.stopPropagation()}
                                  data-testid={`item-confirm-stock-btn-${item.id}`}
                                  className="inline-flex items-center gap-0.5 font-bold underline decoration-dotted hover:text-emerald-700 dark:hover:text-emerald-300"
                                >
                                  <Check className="w-3 h-3" />
                                  {t.mobile.confirmStock}
                                </button>
                              )}
                            </span>
                          )}
                          {item.item_metadata?.opened && (
                            <span className="text-xs font-medium px-2 py-0.5 rounded-full bg-amber-50 dark:bg-amber-950/60 text-amber-800 dark:text-amber-300 border border-amber-200 dark:border-amber-800">
                              {t.food.openedBtn}
                            </span>
                          )}
                          {(item.item_metadata?.expiry_date ||
                            item.item_metadata?.next_service_date ||
                            item.item_metadata?.warranty_until) && (
                            <span className="inline-flex items-center gap-1 text-xs font-medium px-2 py-0.5 rounded-full bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300">
                              <Calendar className="w-3 h-3 text-slate-400" />
                              {item.item_metadata?.expiry_date ||
                                item.item_metadata?.next_service_date ||
                                item.item_metadata?.warranty_until}
                            </span>
                          )}
                          {docLink && (
                            <a
                              href={docLink.url}
                              target="_blank"
                              rel="noopener noreferrer"
                              onClick={(e) => e.stopPropagation()}
                              onDoubleClick={(e) => e.stopPropagation()}
                              data-testid={`item-doc-link-${item.id}`}
                              title={`${docLink.label}: ${docLink.url}`}
                              className="inline-flex items-center gap-1 text-xs font-medium px-2 py-0.5 rounded-full bg-slate-100 dark:bg-slate-800 text-blue-600 dark:text-blue-400 hover:bg-blue-50 dark:hover:bg-blue-950/60 transition-colors"
                            >
                              <span>{docLink.label}</span>
                              <ExternalLink className="w-3 h-3" />
                            </a>
                          )}
                          {(linkedTaskCounts.byAssetId[item.id] || 0) > 0 && (
                            <button
                              type="button"
                              onClick={(e) => {
                                e.stopPropagation();
                                onSelectItem?.(item);
                                tasksSectionRef.current?.scrollIntoView({
                                  behavior: 'smooth',
                                  block: 'start',
                                });
                              }}
                              onDoubleClick={(e) => e.stopPropagation()}
                              data-testid={`item-task-badge-${item.id}`}
                              className="inline-flex items-center gap-1 text-xs font-medium px-2 py-0.5 rounded-full bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300 hover:bg-blue-50 dark:hover:bg-blue-950/60 hover:text-blue-600 dark:hover:text-blue-400 transition-colors"
                            >
                              <Wrench className="w-3 h-3" />
                              <span>
                                {linkedTaskCounts.byAssetId[item.id]} {t.inventory.tasksCount}
                              </span>
                            </button>
                          )}
                          {isSelected && (
                            <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-blue-100 dark:bg-blue-900/70 text-blue-700 dark:text-blue-300">
                              {t.inventory.selectedBadge}
                            </span>
                          )}
                          {isHighlighted && (
                            <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-blue-600 text-white">
                              {t.inventory.selectedResultBadge}
                            </span>
                          )}
                        </div>

                        {/* Clean summary line: human-readable metadata + tags */}
                        {(() => {
                          const summaryVals = getSummaryMetadataValues(item.item_metadata);
                          const hasTags = item.tags && item.tags.length > 0;
                          if (summaryVals.length === 0 && !hasTags) return null;
                          return (
                            <div className="flex items-center gap-2 flex-wrap text-xs text-slate-500 dark:text-slate-400 pt-0.5">
                              {summaryVals.map((val, idx) => (
                                <span key={idx} className="text-slate-600 dark:text-slate-300">
                                  {val}
                                </span>
                              ))}
                              {hasTags &&
                                item.tags.slice(0, 4).map((tag) => (
                                  <span
                                    key={tag}
                                    className="inline-flex items-center gap-1 text-xs px-2 py-0.5 rounded-md bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300"
                                  >
                                    <Tag className="w-3 h-3 opacity-60" />
                                    {tag}
                                  </span>
                                ))}
                            </div>
                          );
                        })()}
                      </div>
                    </div>

                    {/* Quantity Stepper & Item Action Buttons (UX-2 preserved) */}
                    <div className="flex items-center justify-between sm:justify-end gap-3 shrink-0">
                      <div className="flex items-center gap-1.5 sm:mr-2">
                        <button
                          type="button"
                          disabled={isQtyUpdating}
                          onClick={(e) => {
                            e.stopPropagation();
                            void handleQuickQuantityStep(item, -1);
                          }}
                          onDoubleClick={(e) => e.stopPropagation()}
                          data-testid={`qty-decrement-${item.id}`}
                          aria-label={`Decrease ${item.name} quantity`}
                          className="p-1 rounded-md border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 text-slate-600 dark:text-slate-300 disabled:opacity-40 transition-colors"
                        >
                          <Minus className="w-3 h-3" />
                        </button>

                        <div className="text-right min-w-[3.2rem] px-1">
                          <span
                            data-testid={`item-qty-value-${item.id}`}
                            className="text-sm font-bold text-slate-900 dark:text-slate-100"
                          >
                            {item.quantity}
                          </span>
                          <span className="text-xs text-slate-500 dark:text-slate-400 ml-1 font-medium">
                            {item.unit}
                          </span>
                        </div>

                        <button
                          type="button"
                          disabled={isQtyUpdating}
                          onClick={(e) => {
                            e.stopPropagation();
                            void handleQuickQuantityStep(item, 1);
                          }}
                          onDoubleClick={(e) => e.stopPropagation()}
                          data-testid={`qty-increment-${item.id}`}
                          aria-label={`Increase ${item.name} quantity`}
                          className="p-1 rounded-md border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 text-slate-600 dark:text-slate-300 disabled:opacity-40 transition-colors"
                        >
                          <Plus className="w-3 h-3" />
                        </button>
                      </div>

                      <div className="flex items-center gap-1.5">
                        {onAddToProcurement && (
                          <button
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation();
                              void onAddToProcurement(item);
                            }}
                            onDoubleClick={(e) => e.stopPropagation()}
                            data-testid={`add-to-procurement-${item.id}`}
                            className="flex items-center gap-1 px-2 py-1.5 text-xs font-medium rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 text-slate-600 dark:text-slate-300 transition-colors"
                            title={t.inventory.addToShoppingList}
                            aria-label={`${t.inventory.addToShoppingList}: ${item.name}`}
                          >
                            <ShoppingCart className="w-3.5 h-3.5" />
                          </button>
                        )}

                        <button
                          onClick={(e) => {
                            e.stopPropagation();
                            setEditingItem(item);
                          }}
                          onDoubleClick={(e) => e.stopPropagation()}
                          className="flex items-center gap-1 px-2.5 py-1.5 text-xs font-medium rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 transition-colors"
                          title={t.common.doubleClickToEdit}
                          aria-label={`Edit ${item.name}`}
                        >
                          <Edit3 className="w-3.5 h-3.5 text-slate-500 dark:text-slate-400" />
                          <span>{t.common.edit}</span>
                        </button>

                        <button
                          onClick={(e) => {
                            e.stopPropagation();
                            setMovingItem(item);
                          }}
                          onDoubleClick={(e) => e.stopPropagation()}
                          className="flex items-center gap-1 px-2.5 py-1.5 text-xs font-medium rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 transition-colors"
                          title={t.inventory.moveItem}
                          aria-label={`Move ${item.name}`}
                        >
                          <ArrowRightLeft className="w-3.5 h-3.5 text-slate-500 dark:text-slate-400" />
                          <span>{t.common.move}</span>
                        </button>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>

      {/* Bidirectional Context Bridge: Maintenance Tasks & KCS (PRP-CAP-031) */}
      <div ref={tasksSectionRef}>
        <ContainerTasksSection
          spaceId={spaceId}
          container={container}
          selectedItem={selectedItemObj}
          allContainers={allContainers}
          members={members}
          refreshTrigger={taskRefreshTrigger}
          onShowToast={onShowToast}
          onTaskActivity={onTaskActivity ?? (() => onRefresh(container.id))}
          onNavigateToTasks={onNavigateToTasks}
          onLinkedTaskCountsChange={handleLinkedTaskCountsChange}
        />
      </div>

      {/* Modals */}
      <AddContainerModal
        isOpen={isAddContainerOpen}
        onClose={() => setIsAddContainerOpen(false)}
        onSubmit={handleCreateSubContainer}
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
