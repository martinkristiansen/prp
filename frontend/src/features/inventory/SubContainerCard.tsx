import React, { useState } from 'react';
import { ArrowRight, GripVertical } from 'lucide-react';
import { useI18n } from '../../i18n/I18nContext';
import type { Container, DragPayload } from '../../types/domain';
import { canDropOnContainer, DND_MIME_TYPE } from '../../utils/hierarchy';
import { getContainerTypeBadge } from './containerBadges';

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

export const SubContainerCard: React.FC<SubContainerCardProps> = ({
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
