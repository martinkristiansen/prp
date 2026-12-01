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
  Info,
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
          <p className="text-xs text-slate-400 dark:text-slate-500 font-mono">
            {child.code || child.container_type}
          </p>
        </div>
      </div>

      <div className="flex items-center gap-1.5 shrink-0">
        {isDragOver && dropValidation?.valid && (
          <span className="text-[10px] font-bold px-1.5 py-0.5 rounded bg-blue-600 text-white shadow-xs">
            Plasser her
          </span>
        )}
        {isDragOver && !dropValidation?.valid && !dropValidation?.isNoOp && (
          <span
            title={dropValidation?.reason || 'Passer ikke'}
            className="text-[10px] font-bold px-1.5 py-0.5 rounded bg-rose-600 text-white shadow-xs"
          >
            Passer ikke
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
}) => {
  const [isAddContainerOpen, setIsAddContainerOpen] = useState(false);
  const [isEditContainerOpen, setIsEditContainerOpen] = useState(false);
  const [isMoveContainerOpen, setIsMoveContainerOpen] = useState(false);
  const [isAddItemOpen, setIsAddItemOpen] = useState(false);
  const [editingItem, setEditingItem] = useState<Item | null>(null);
  const [movingItem, setMovingItem] = useState<Item | null>(null);
  const [itemSearch, setItemSearch] = useState('');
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

  if (isLoading && !container) {
    return (
      <div className="p-8 space-y-6 animate-pulse" role="status" aria-label="Loading container details">
        <div className="h-10 bg-slate-200 dark:bg-slate-800 rounded-lg w-1/3" />
        <div className="h-24 bg-slate-200 dark:bg-slate-800 rounded-xl w-full" />
        <div className="h-64 bg-slate-200 dark:bg-slate-800 rounded-xl w-full" />
      </div>
    );
  }

  if (!container) {
    return (
      <div className="h-full flex flex-col items-center justify-center text-center p-8 text-slate-400 dark:text-slate-500">
        <div className="w-16 h-16 rounded-2xl bg-slate-100 dark:bg-slate-900 flex items-center justify-center mb-4 text-slate-300 dark:text-slate-700">
          <Layers className="w-8 h-8" />
        </div>
        <h3 className="text-base font-semibold text-slate-700 dark:text-slate-300 mb-1">No Container Selected</h3>
        <p className="text-sm max-w-sm text-slate-500 dark:text-slate-400">
          Select a container or location from the tree on the left to view its stored items, sub-containers, and details.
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

  const handleCreateItem = async (payload: CreateItemPayload) => {
    await createItem(spaceId, container.id, payload);
    onShowToast?.(`Item "${payload.name}" added successfully.`, 'success');
    onRefresh(container.id);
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
                {badge.label}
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
                  in <span className="text-slate-700 dark:text-slate-200 font-semibold">{parentBreadcrumb}</span>
                  {isParentPillDragOver && parentPillDropValidation?.valid && (
                    <span className="text-[10px] bg-blue-600 text-white font-bold px-1 rounded ml-1">
                      Drop to move to parent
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
                  className="inline-flex items-center gap-1 text-xs font-semibold px-2 py-0.5 rounded-full bg-indigo-50 dark:bg-indigo-950/60 text-indigo-700 dark:text-indigo-300 border border-indigo-200 dark:border-indigo-800 hover:bg-indigo-100 dark:hover:bg-indigo-900/70 transition-colors"
                  title="Hopp til vedlikehold og oppgaver for dette området"
                >
                  <Wrench className="w-3 h-3" />
                  <span>{linkedTaskCounts.totalContainerTasks} oppgave(r)</span>
                </button>
              )}
            </div>

            <div className="flex items-center gap-2">
              <h1 className="text-2xl font-bold text-slate-900 dark:text-slate-100 tracking-tight">
                {container.name}
              </h1>
              {isHeaderDragOver && headerDropValidation?.valid && (
                <span className="text-xs font-bold px-2 py-0.5 rounded bg-blue-600 text-white shadow-xs">
                  Drop to move inside {container.name}
                </span>
              )}
            </div>
          </div>

          {/* Container Actions */}
          <div className="flex items-center gap-2 flex-wrap">
            <button
              onClick={() => setIsEditContainerOpen(true)}
              className="flex items-center gap-1.5 px-3 py-2 text-xs font-semibold rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-50 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 transition-colors shadow-2xs"
              title="Edit container details or hierarchy"
              aria-label="Edit container"
            >
              <Edit3 className="w-3.5 h-3.5 text-slate-500 dark:text-slate-400" />
              <span>Edit</span>
            </button>

            <button
              onClick={() => setIsMoveContainerOpen(true)}
              className="flex items-center gap-1.5 px-3 py-2 text-xs font-semibold rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-50 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 transition-colors shadow-2xs"
              title="Move container to another parent or root"
              aria-label="Move container"
            >
              <FolderInput className="w-3.5 h-3.5 text-slate-500 dark:text-slate-400" />
              <span>Move</span>
            </button>

            <button
              onClick={() => setIsAddContainerOpen(true)}
              className="flex items-center gap-1.5 px-3 py-2 text-xs font-semibold rounded-lg bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 transition-colors"
              title="Add a sub-container inside this container"
            >
              <Plus className="w-3.5 h-3.5" />
              <span>Add Sub-container</span>
            </button>

            <button
              onClick={() => setIsAddItemOpen(true)}
              className="flex items-center gap-1.5 px-3.5 py-2 text-xs font-semibold rounded-lg bg-blue-600 hover:bg-blue-700 text-white shadow-xs transition-colors"
              title="Store a new item in this container"
            >
              <Plus className="w-3.5 h-3.5" />
              <span>Add Item</span>
            </button>
          </div>
        </div>

        {/* Description & Timestamp */}
        <div className="pt-4 flex flex-col sm:flex-row gap-4 sm:items-center justify-between text-xs text-slate-500 dark:text-slate-400">
          <p className="text-sm text-slate-600 dark:text-slate-300 leading-relaxed">
            {container.description || 'No description provided.'}
          </p>

          <div className="flex items-center gap-4 shrink-0 text-slate-400 dark:text-slate-500 font-mono text-[11px]">
            <span className="flex items-center gap-1">
              <Calendar className="w-3.5 h-3.5" />
              Updated {new Date(container.updated_at).toLocaleDateString()}
            </span>
          </div>
        </div>
      </div>

      {/* Sub-containers Section (if any) */}
      {container.children && container.children.length > 0 && (
        <div className="space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-bold text-slate-800 dark:text-slate-200 uppercase tracking-wider flex items-center gap-2">
              <Layers className="w-4 h-4 text-slate-400 dark:text-slate-500" />
              Sub-containers ({container.children.length})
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
      <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 shadow-xs flex flex-col shrink-0 overflow-hidden">
        <div className="p-4 border-b border-slate-100 dark:border-slate-800 flex flex-col sm:flex-row sm:items-center justify-between gap-3 bg-slate-50/50 dark:bg-slate-800/40">
          <div className="flex items-center gap-2.5 flex-wrap">
            <div className="flex items-center gap-2">
              <Package className="w-4 h-4 text-slate-500 dark:text-slate-400" />
              <h2 className="text-sm font-bold text-slate-800 dark:text-slate-200 uppercase tracking-wider">
                Stored Items ({container.items?.length || 0})
              </h2>
            </div>
            <span className="text-[11px] text-slate-400 dark:text-slate-500 hidden md:inline">
              Double-click item to edit &bull; Click to view activity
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
                      ? 'bg-amber-50 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300 border-amber-200 dark:border-amber-800'
                      : 'bg-white dark:bg-slate-800 text-slate-600 dark:text-slate-300 border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-700'
                  }`}
                >
                  <span>{hideFoodInMixedContainer ? 'Vis matvarer' : 'Skjul matvarer'}</span>
                </button>
              )}
              {inactiveItemsCount > 0 && (
                <button
                  type="button"
                  onClick={() => setShowInactiveItems((prev) => !prev)}
                  data-testid="toggle-inactive-items-btn"
                  className={`inline-flex items-center gap-1.5 text-xs font-medium px-2.5 py-1.5 rounded-lg border transition-colors ${
                    showInactiveItems
                      ? 'bg-indigo-50 dark:bg-indigo-950/60 text-indigo-700 dark:text-indigo-300 border-indigo-200 dark:border-indigo-800'
                      : 'bg-white dark:bg-slate-800 text-slate-600 dark:text-slate-300 border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-700'
                  }`}
                >
                  <ArchiveRestore className="w-3.5 h-3.5" />
                  <span>
                    {showInactiveItems ? 'Hide' : 'Show'} Consumed/Archived ({inactiveItemsCount})
                  </span>
                </button>
              )}

              <input
                type="text"
                placeholder="Filter items by name, status, tag..."
                value={itemSearch}
                onChange={(e) => setItemSearch(e.target.value)}
                aria-label="Filter items"
                className="px-3 py-1.5 text-xs bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-slate-800 dark:text-slate-100 placeholder-slate-400 dark:placeholder-slate-500 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 w-full sm:w-64"
              />
            </div>
          )}
        </div>

        {/* Items List */}
        <div className="max-h-[460px] overflow-y-auto">
          {!container.items || container.items.length === 0 ? (
            <div className="p-12 text-center text-slate-400 dark:text-slate-500 space-y-3">
              <Package className="w-10 h-10 mx-auto text-slate-300 dark:text-slate-700 stroke-1" />
              <p className="text-sm text-slate-500 dark:text-slate-400">This container is currently empty.</p>
              <button
                onClick={() => setIsAddItemOpen(true)}
                className="inline-flex items-center gap-1.5 text-xs font-semibold px-3 py-1.5 bg-blue-50 dark:bg-blue-950/70 hover:bg-blue-100 dark:hover:bg-blue-900/60 text-blue-700 dark:text-blue-300 rounded-lg transition-colors"
              >
                <Plus className="w-3.5 h-3.5" />
                Add First Item
              </button>
            </div>
          ) : filteredItems.length === 0 ? (
            <div className="p-8 text-center text-slate-400 dark:text-slate-500 text-sm">
              No items match &quot;{itemSearch}&quot;.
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

                      {/* Category / Tag Resolved Icon Badge (FR-04 Phase A) */}
                      <div
                        data-testid={`item-icon-${item.id}`}
                        title={resolvedIcon.label}
                        className={`p-2 rounded-lg border shrink-0 ${resolvedIcon.bgClass}`}
                      >
                        <ItemCategoryIcon className={`w-4 h-4 ${resolvedIcon.colorClass}`} />
                      </div>

                      <div className="space-y-1 min-w-0">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="font-semibold text-sm text-slate-800 dark:text-slate-100">
                            {item.name}
                          </span>
                          <span
                            className={`text-[10px] font-semibold px-2 py-0.5 rounded-full border ${getStatusBadge(
                              item.status
                            )}`}
                          >
                            {item.status}
                          </span>
                          {item.domain === 'FOOD' && (
                            <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded-full bg-lime-50 dark:bg-lime-950/60 text-lime-700 dark:text-lime-300 border border-lime-200 dark:border-lime-800">
                              FOOD
                            </span>
                          )}
                          {item.precision_level && item.precision_level !== 'CONFIRMED' && (
                            <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded-full bg-amber-50 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300 border border-amber-200 dark:border-amber-800">
                              {item.precision_level === 'ESTIMATED' && item.item_metadata?.estimated_percent != null
                                ? `~${item.item_metadata.estimated_percent}%`
                                : item.precision_level === 'AVAILABLE_ONLY'
                                ? 'Har på lager'
                                : 'Ubekreftet'}
                            </span>
                          )}
                          {item.item_metadata?.opened && (
                            <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded-full bg-amber-100 dark:bg-amber-950/70 text-amber-800 dark:text-amber-300 border border-amber-300 dark:border-amber-800">
                              Åpnet
                            </span>
                          )}
                          {(item.item_metadata?.expiry_date ||
                            item.item_metadata?.next_service_date ||
                            item.item_metadata?.warranty_until) && (
                            <span className="inline-flex items-center gap-1 text-[10px] font-semibold px-1.5 py-0.5 rounded-full bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300 border border-slate-200 dark:border-slate-700">
                              <Calendar className="w-2.5 h-2.5 text-amber-500" />
                              {item.item_metadata?.expiry_date
                                ? `Utløp: ${item.item_metadata.expiry_date}`
                                : item.item_metadata?.next_service_date
                                ? `Service: ${item.item_metadata.next_service_date}`
                                : `Garanti: ${item.item_metadata.warranty_until}`}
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
                              title={`Open ${docLink.label}: ${docLink.url}`}
                              className="inline-flex items-center gap-1 text-[10px] font-semibold px-2 py-0.5 rounded-full bg-indigo-50 dark:bg-indigo-950/70 text-indigo-700 dark:text-indigo-300 border border-indigo-200 dark:border-indigo-800 hover:bg-indigo-100 dark:hover:bg-indigo-900/70 transition-colors"
                            >
                              <span>{docLink.label}</span>
                              <ExternalLink className="w-2.5 h-2.5" />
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
                              title="Se vedlikeholdsoppgaver og KCS for denne gjenstanden"
                              className="inline-flex items-center gap-1 text-[10px] font-semibold px-2 py-0.5 rounded-full bg-indigo-50 dark:bg-indigo-950/70 text-indigo-700 dark:text-indigo-300 border border-indigo-200 dark:border-indigo-800 hover:bg-indigo-100 dark:hover:bg-indigo-900/70 transition-colors"
                            >
                              <Wrench className="w-2.5 h-2.5" />
                              <span>{linkedTaskCounts.byAssetId[item.id]} oppgave(r)</span>
                            </button>
                          )}
                          {isSelected && (
                            <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-blue-100 dark:bg-blue-900/70 text-blue-700 dark:text-blue-300 border border-blue-200 dark:border-blue-800">
                              Selected
                            </span>
                          )}
                          {isHighlighted && (
                            <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-blue-600 text-white animate-pulse">
                              Selected Result
                            </span>
                          )}
                        </div>

                        {/* Tags */}
                        {item.tags && item.tags.length > 0 && (
                          <div className="flex items-center gap-1.5 flex-wrap pt-0.5">
                            {item.tags.map((tag) => (
                              <span
                                key={tag}
                                className="inline-flex items-center gap-1 text-[11px] px-2 py-0.5 rounded-md bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300"
                              >
                                <Tag className="w-2.5 h-2.5 opacity-60" />
                                {tag}
                              </span>
                            ))}
                          </div>
                        )}

                        {/* Metadata Key-Values */}
                        {item.item_metadata && Object.keys(item.item_metadata).length > 0 && (
                          <div className="flex items-center gap-2 flex-wrap text-[11px] text-slate-500 dark:text-slate-400 font-mono pt-0.5">
                            <Info className="w-3 h-3 text-slate-400 dark:text-slate-500 shrink-0" />
                            {Object.entries(item.item_metadata).map(([k, v]) => (
                              <span key={k} className="bg-slate-50 dark:bg-slate-800/80 px-1.5 py-0.5 rounded border border-slate-200/60 dark:border-slate-700">
                                {k}: <span className="text-slate-700 dark:text-slate-200 font-semibold">{String(v)}</span>
                              </span>
                            ))}
                          </div>
                        )}
                      </div>
                    </div>

                    {/* Quantity Stepper & Item Action Buttons (PRP-CAP-014) */}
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
                          title="Decrease quantity by 1"
                          aria-label={`Decrease ${item.name} quantity`}
                          className="p-1 rounded-md border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 text-slate-600 dark:text-slate-300 disabled:opacity-40 transition-colors"
                        >
                          <Minus className="w-3 h-3" />
                        </button>

                        <div className="text-right min-w-[3.2rem] px-1">
                          <span
                            data-testid={`item-qty-value-${item.id}`}
                            className="text-base font-bold text-slate-900 dark:text-slate-100"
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
                          title="Increase quantity by 1"
                          aria-label={`Increase ${item.name} quantity`}
                          className="p-1 rounded-md border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 text-slate-600 dark:text-slate-300 disabled:opacity-40 transition-colors"
                        >
                          <Plus className="w-3 h-3" />
                        </button>
                      </div>

                      {/* Item Actions: Add to Shopping List, Edit & Move */}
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
                            className="flex items-center gap-1 px-2 py-1.5 text-xs font-medium rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-emerald-50 dark:hover:bg-emerald-950/50 hover:border-emerald-300 dark:hover:border-emerald-700 text-slate-700 dark:text-slate-200 transition-colors shadow-2xs"
                            title="Legg på handleliste"
                            aria-label={`Legg ${item.name} på handleliste`}
                          >
                            <ShoppingCart className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400" />
                          </button>
                        )}

                        <button
                          onClick={(e) => {
                            e.stopPropagation();
                            setEditingItem(item);
                          }}
                          onDoubleClick={(e) => e.stopPropagation()}
                          className="flex items-center gap-1 px-2.5 py-1.5 text-xs font-medium rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 transition-colors shadow-2xs"
                          title="Edit item properties"
                          aria-label={`Edit ${item.name}`}
                        >
                          <Edit3 className="w-3.5 h-3.5 text-slate-500 dark:text-slate-400" />
                          <span>Edit</span>
                        </button>

                        <button
                          onClick={(e) => {
                            e.stopPropagation();
                            setMovingItem(item);
                          }}
                          onDoubleClick={(e) => e.stopPropagation()}
                          className="flex items-center gap-1 px-2.5 py-1.5 text-xs font-medium rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 transition-colors shadow-2xs"
                          title="Move item to another container"
                          aria-label={`Move ${item.name}`}
                        >
                          <ArrowRightLeft className="w-3.5 h-3.5 text-indigo-500 dark:text-indigo-400" />
                          <span>Move</span>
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
      />

      <MoveItemModal
        isOpen={Boolean(movingItem)}
        onClose={() => setMovingItem(null)}
        onSubmit={handleMoveItem}
        item={movingItem}
        currentContainerName={container.name}
        allContainers={allContainers}
      />
    </div>
  );
};
