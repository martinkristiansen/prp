import React, { useState, useEffect, useRef } from 'react';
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
} from '../types/domain';
import { AddContainerModal } from './AddContainerModal';
import { AddItemModal } from './AddItemModal';
import { EditContainerModal } from './EditContainerModal';
import { MoveContainerModal } from './MoveContainerModal';
import { EditItemModal } from './EditItemModal';
import { MoveItemModal } from './MoveItemModal';
import {
  createContainer,
  createItem,
  updateContainer,
  updateItem,
  moveItem,
} from '../api/containers';
import { buildContainerBreadcrumb, DND_MIME_TYPE, canDropOnContainer } from '../utils/hierarchy';

interface ContainerDetailProps {
  container: ContainerDetailType | null;
  isLoading: boolean;
  onSelectSubContainer: (id: string) => void;
  onRefresh: (preserveContainerId?: string) => void | Promise<void>;
  spaceId: string;
  highlightItemId?: string | null;
  allContainers?: Container[];
  onShowToast?: (message: string, type?: 'success' | 'error') => void;
  activeDrag?: DragPayload | null;
  onDragStartEntity?: (payload: DragPayload) => void;
  onDragEndEntity?: () => void;
  onDropMove?: (payload: DragPayload, targetContainerId: string | null) => void;
}

function getContainerTypeBadge(type: ContainerType) {
  const upperType = (type || '').toUpperCase();
  switch (upperType) {
    case 'LOCATION':
      return {
        icon: <MapPin className="w-3.5 h-3.5 text-sky-600" />,
        bg: 'bg-sky-50 text-sky-700 border-sky-200',
        label: 'Location',
      };
    case 'FURNITURE':
      return {
        icon: <Armchair className="w-3.5 h-3.5 text-emerald-600" />,
        bg: 'bg-emerald-50 text-emerald-700 border-emerald-200',
        label: 'Furniture',
      };
    case 'CONTAINER':
    case 'BOX':
      return {
        icon: <Box className="w-3.5 h-3.5 text-amber-600" />,
        bg: 'bg-amber-50 text-amber-700 border-amber-200',
        label: 'Container',
      };
    case 'BAG':
      return {
        icon: <Briefcase className="w-3.5 h-3.5 text-purple-600" />,
        bg: 'bg-purple-50 text-purple-700 border-purple-200',
        label: 'Bag',
      };
    default:
      return {
        icon: <Folder className="w-3.5 h-3.5 text-slate-600" />,
        bg: 'bg-slate-100 text-slate-700 border-slate-200',
        label: type,
      };
  }
}

function getStatusBadge(status: string) {
  const upper = (status || '').toUpperCase();
  switch (upper) {
    case 'AVAILABLE':
      return 'bg-emerald-50 text-emerald-700 border-emerald-200';
    case 'IN_USE':
      return 'bg-blue-50 text-blue-700 border-blue-200';
    case 'RESERVED':
      return 'bg-amber-50 text-amber-700 border-amber-200';
    case 'MAINTENANCE':
      return 'bg-rose-50 text-rose-700 border-rose-200';
    default:
      return 'bg-slate-100 text-slate-700 border-slate-200';
  }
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
      className={`bg-white p-4 rounded-xl border transition-all cursor-pointer group flex items-center justify-between ${
        isSelfBeingDragged
          ? 'opacity-40'
          : isDragOver && dropValidation?.valid
          ? 'border-blue-500 bg-blue-50/80 ring-2 ring-blue-400 shadow-sm scale-[1.01]'
          : isDragOver && !dropValidation?.valid && !dropValidation?.isNoOp
          ? 'border-rose-400 bg-rose-50 ring-2 ring-rose-300'
          : 'border-slate-200 hover:border-blue-400 hover:shadow-xs'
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
          className="cursor-grab active:cursor-grabbing text-slate-300 group-hover:text-slate-500 p-0.5 -ml-1 transition-colors"
          title="Drag to move sub-container"
          onClick={(e) => e.stopPropagation()}
        >
          <GripVertical className="w-4 h-4" />
        </span>

        <div className="p-2 rounded-lg bg-slate-50 border border-slate-100 group-hover:bg-blue-50 transition-colors">
          {childBadge.icon}
        </div>
        <div className="overflow-hidden">
          <p className="text-sm font-medium text-slate-800 truncate group-hover:text-blue-600 transition-colors">
            {child.name}
          </p>
          <p className="text-xs text-slate-400 font-mono">
            {child.code || child.container_type}
          </p>
        </div>
      </div>

      <div className="flex items-center gap-1.5 shrink-0">
        {isDragOver && dropValidation?.valid && (
          <span className="text-[10px] font-bold px-1.5 py-0.5 rounded bg-blue-600 text-white shadow-xs">
            Drop here
          </span>
        )}
        {isDragOver && !dropValidation?.valid && !dropValidation?.isNoOp && (
          <span className="text-[10px] font-bold px-1.5 py-0.5 rounded bg-rose-600 text-white shadow-xs">
            Invalid
          </span>
        )}
        <ArrowRight className="w-4 h-4 text-slate-300 group-hover:text-blue-500 group-hover:translate-x-0.5 transition-all" />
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
  allContainers = [],
  onShowToast,
  activeDrag,
  onDragStartEntity,
  onDragEndEntity,
  onDropMove,
}) => {
  const [isAddContainerOpen, setIsAddContainerOpen] = useState(false);
  const [isEditContainerOpen, setIsEditContainerOpen] = useState(false);
  const [isMoveContainerOpen, setIsMoveContainerOpen] = useState(false);
  const [isAddItemOpen, setIsAddItemOpen] = useState(false);
  const [editingItem, setEditingItem] = useState<Item | null>(null);
  const [movingItem, setMovingItem] = useState<Item | null>(null);
  const [itemSearch, setItemSearch] = useState('');
  const [isHeaderDragOver, setIsHeaderDragOver] = useState(false);
  const [isParentPillDragOver, setIsParentPillDragOver] = useState(false);
  const itemRefs = useRef<Record<string, HTMLDivElement | null>>({});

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
        <div className="h-10 bg-slate-200 rounded-lg w-1/3" />
        <div className="h-24 bg-slate-200 rounded-xl w-full" />
        <div className="h-64 bg-slate-200 rounded-xl w-full" />
      </div>
    );
  }

  if (!container) {
    return (
      <div className="h-full flex flex-col items-center justify-center text-center p-8 text-slate-400">
        <div className="w-16 h-16 rounded-2xl bg-slate-100 flex items-center justify-center mb-4 text-slate-300">
          <Layers className="w-8 h-8" />
        </div>
        <h3 className="text-base font-semibold text-slate-700 mb-1">No Container Selected</h3>
        <p className="text-sm max-w-sm text-slate-500">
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

  const filteredItems = (container.items || []).filter((item) => {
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
        className={`bg-white rounded-xl p-6 border transition-all ${
          isHeaderDragOver && headerDropValidation?.valid
            ? 'border-blue-500 bg-blue-50/70 ring-2 ring-blue-400 shadow-sm'
            : isHeaderDragOver && !headerDropValidation?.valid && !headerDropValidation?.isNoOp
            ? 'border-rose-400 bg-rose-50 ring-2 ring-rose-300'
            : 'border-slate-200 shadow-xs'
        }`}
      >
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-slate-100">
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
                <span className="inline-flex items-center gap-1 text-xs font-mono px-2 py-0.5 rounded bg-slate-100 text-slate-700 border border-slate-200">
                  <QrCode className="w-3 h-3 text-slate-500" />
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
                      ? 'border-blue-500 bg-blue-100 text-blue-900 ring-2 ring-blue-400'
                      : 'text-slate-500 border-slate-200/80 bg-slate-50'
                  }`}
                >
                  in <span className="text-slate-700 font-semibold">{parentBreadcrumb}</span>
                  {isParentPillDragOver && parentPillDropValidation?.valid && (
                    <span className="text-[10px] bg-blue-600 text-white font-bold px-1 rounded ml-1">
                      Drop to move to parent
                    </span>
                  )}
                </span>
              )}
            </div>

            <div className="flex items-center gap-2">
              <h1 className="text-2xl font-bold text-slate-900 tracking-tight">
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
              className="flex items-center gap-1.5 px-3 py-2 text-xs font-semibold rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 transition-colors shadow-2xs"
              title="Edit container details or hierarchy"
              aria-label="Edit container"
            >
              <Edit3 className="w-3.5 h-3.5 text-slate-500" />
              <span>Edit</span>
            </button>

            <button
              onClick={() => setIsMoveContainerOpen(true)}
              className="flex items-center gap-1.5 px-3 py-2 text-xs font-semibold rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 transition-colors shadow-2xs"
              title="Move container to another parent or root"
              aria-label="Move container"
            >
              <FolderInput className="w-3.5 h-3.5 text-slate-500" />
              <span>Move</span>
            </button>

            <button
              onClick={() => setIsAddContainerOpen(true)}
              className="flex items-center gap-1.5 px-3 py-2 text-xs font-semibold rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700 transition-colors"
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
        <div className="pt-4 flex flex-col sm:flex-row gap-4 sm:items-center justify-between text-xs text-slate-500">
          <p className="text-sm text-slate-600 leading-relaxed">
            {container.description || 'No description provided.'}
          </p>

          <div className="flex items-center gap-4 shrink-0 text-slate-400 font-mono text-[11px]">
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
            <h2 className="text-sm font-bold text-slate-800 uppercase tracking-wider flex items-center gap-2">
              <Layers className="w-4 h-4 text-slate-400" />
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

      {/* Stored Items Section */}
      <div className="bg-white rounded-xl border border-slate-200 shadow-xs flex-1 flex flex-col overflow-hidden">
        <div className="p-4 border-b border-slate-100 flex flex-col sm:flex-row sm:items-center justify-between gap-3 bg-slate-50/50">
          <div className="flex items-center gap-2">
            <Package className="w-4 h-4 text-slate-500" />
            <h2 className="text-sm font-bold text-slate-800 uppercase tracking-wider">
              Stored Items ({container.items?.length || 0})
            </h2>
          </div>

          {/* Search items filter */}
          {container.items && container.items.length > 0 && (
            <input
              type="text"
              placeholder="Filter items by name, status, tag..."
              value={itemSearch}
              onChange={(e) => setItemSearch(e.target.value)}
              aria-label="Filter items"
              className="px-3 py-1.5 text-xs bg-white border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 w-full sm:w-64"
            />
          )}
        </div>

        {/* Items List */}
        <div className="flex-1 overflow-y-auto">
          {!container.items || container.items.length === 0 ? (
            <div className="p-12 text-center text-slate-400 space-y-3">
              <Package className="w-10 h-10 mx-auto text-slate-300 stroke-1" />
              <p className="text-sm text-slate-500">This container is currently empty.</p>
              <button
                onClick={() => setIsAddItemOpen(true)}
                className="inline-flex items-center gap-1.5 text-xs font-semibold px-3 py-1.5 bg-blue-50 hover:bg-blue-100 text-blue-700 rounded-lg transition-colors"
              >
                <Plus className="w-3.5 h-3.5" />
                Add First Item
              </button>
            </div>
          ) : filteredItems.length === 0 ? (
            <div className="p-8 text-center text-slate-400 text-sm">
              No items match &quot;{itemSearch}&quot;.
            </div>
          ) : (
            <div className="divide-y divide-slate-100">
              {filteredItems.map((item) => {
                const isHighlighted = item.id === highlightItemId;
                const isItemBeingDragged = activeDrag?.type === 'item' && activeDrag.id === item.id;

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
                    data-testid={`item-row-${item.id}`}
                    className={`p-4 transition-all duration-300 flex flex-col sm:flex-row sm:items-center justify-between gap-3 ${
                      isItemBeingDragged
                        ? 'opacity-40'
                        : isHighlighted
                        ? 'bg-blue-50/90 ring-2 ring-blue-500 rounded-xl shadow-xs'
                        : 'hover:bg-slate-50/80'
                    }`}
                  >
                    <div className="flex items-start sm:items-center gap-2.5 min-w-0">
                      {/* Grip Drag Handle */}
                      <span
                        className="cursor-grab active:cursor-grabbing text-slate-300 hover:text-slate-500 p-0.5 transition-colors shrink-0"
                        title="Drag to move item into another container"
                      >
                        <GripVertical className="w-4 h-4" />
                      </span>

                      <div className="space-y-1 min-w-0">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="font-semibold text-sm text-slate-800">
                            {item.name}
                          </span>
                          <span
                            className={`text-[10px] font-semibold px-2 py-0.5 rounded-full border ${getStatusBadge(
                              item.status
                            )}`}
                          >
                            {item.status}
                          </span>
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
                                className="inline-flex items-center gap-1 text-[11px] px-2 py-0.5 rounded-md bg-slate-100 text-slate-600"
                              >
                                <Tag className="w-2.5 h-2.5 opacity-60" />
                                {tag}
                              </span>
                            ))}
                          </div>
                        )}

                        {/* Metadata Key-Values */}
                        {item.item_metadata && Object.keys(item.item_metadata).length > 0 && (
                          <div className="flex items-center gap-2 flex-wrap text-[11px] text-slate-500 font-mono pt-0.5">
                            <Info className="w-3 h-3 text-slate-400 shrink-0" />
                            {Object.entries(item.item_metadata).map(([k, v]) => (
                              <span key={k} className="bg-slate-50 px-1.5 py-0.5 rounded border border-slate-200/60">
                                {k}: <span className="text-slate-700 font-semibold">{String(v)}</span>
                              </span>
                            ))}
                          </div>
                        )}
                      </div>
                    </div>

                    {/* Quantity & Item Action Buttons */}
                    <div className="flex items-center justify-between sm:justify-end gap-3 shrink-0">
                      <div className="text-right sm:mr-2">
                        <span className="text-base font-bold text-slate-900">
                          {item.quantity}
                        </span>
                        <span className="text-xs text-slate-500 ml-1 font-medium">
                          {item.unit}
                        </span>
                      </div>

                      {/* Item Actions: Edit & Move */}
                      <div className="flex items-center gap-1.5">
                        <button
                          onClick={() => setEditingItem(item)}
                          className="flex items-center gap-1 px-2.5 py-1.5 text-xs font-medium rounded-lg border border-slate-200 bg-white hover:bg-slate-100 text-slate-700 transition-colors shadow-2xs"
                          title="Edit item properties"
                          aria-label={`Edit ${item.name}`}
                        >
                          <Edit3 className="w-3.5 h-3.5 text-slate-500" />
                          <span>Edit</span>
                        </button>

                        <button
                          onClick={() => setMovingItem(item)}
                          className="flex items-center gap-1 px-2.5 py-1.5 text-xs font-medium rounded-lg border border-slate-200 bg-white hover:bg-slate-100 text-slate-700 transition-colors shadow-2xs"
                          title="Move item to another container"
                          aria-label={`Move ${item.name}`}
                        >
                          <ArrowRightLeft className="w-3.5 h-3.5 text-indigo-500" />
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
        containerName={container.name}
        containerPath={fullContainerPath}
        containerCode={container.code}
        containerId={container.id}
      />

      <EditItemModal
        isOpen={Boolean(editingItem)}
        onClose={() => setEditingItem(null)}
        onSubmit={handleUpdateItem}
        item={editingItem}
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
