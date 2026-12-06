import React, { useEffect, useState } from 'react';
import { Calendar, Edit3, FolderInput, Plus, QrCode, Wrench } from 'lucide-react';
import { useI18n } from '../../i18n/I18nContext';
import type { Container, ContainerDetail as ContainerDetailType, DragPayload } from '../../types/domain';
import { buildContainerBreadcrumb, canDropOnContainer } from '../../utils/hierarchy';
import { getContainerTypeBadge } from './containerBadges';

interface ContainerHeaderBannerProps {
  container: ContainerDetailType;
  allContainers: Container[];
  activeDrag?: DragPayload | null;
  totalContainerTasks: number;
  onDropMove?: (payload: DragPayload, targetContainerId: string | null) => void;
  onScrollToTasks: () => void;
  onOpenLightbox: (src: string, alt: string) => void;
  onOpenEdit: () => void;
  onOpenMove: () => void;
  onOpenAddSub: () => void;
  onOpenAddItem: () => void;
}

export const ContainerHeaderBanner: React.FC<ContainerHeaderBannerProps> = ({
  container,
  allContainers,
  activeDrag,
  totalContainerTasks,
  onDropMove,
  onScrollToTasks,
  onOpenLightbox,
  onOpenEdit,
  onOpenMove,
  onOpenAddSub,
  onOpenAddItem,
}) => {
  const { t, formatContainerType } = useI18n();
  const [isHeaderDragOver, setIsHeaderDragOver] = useState(false);
  const [isParentPillDragOver, setIsParentPillDragOver] = useState(false);

  useEffect(() => {
    setIsHeaderDragOver(false);
    setIsParentPillDragOver(false);
  }, [container.id]);

  const badge = getContainerTypeBadge(container.container_type);
  const parentBreadcrumb = buildContainerBreadcrumb(container.parent_id, allContainers);
  const headerDropValidation =
    isHeaderDragOver && activeDrag ? canDropOnContainer(activeDrag, container.id, allContainers) : null;
  const parentPillDropValidation =
    isParentPillDragOver && activeDrag && container.parent_id
      ? canDropOnContainer(activeDrag, container.parent_id, allContainers)
      : null;

  return (
    <div
      data-testid="container-header-banner"
      onDoubleClick={(e) => {
        const target = e.target as HTMLElement;
        if (target.closest('button, a, input, select, textarea')) return;
        onOpenEdit();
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

            {totalContainerTasks > 0 && (
              <button
                type="button"
                data-testid="container-tasks-summary-pill"
                onClick={onScrollToTasks}
                onDoubleClick={(e) => e.stopPropagation()}
                className="inline-flex items-center gap-1 text-xs font-semibold px-2 py-0.5 rounded-full bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300 border border-slate-200 dark:border-slate-700 hover:bg-blue-50 dark:hover:bg-blue-950/60 hover:text-blue-700 dark:hover:text-blue-300 transition-colors"
              >
                <Wrench className="w-3 h-3" />
                <span>
                  {totalContainerTasks} {t.inventory.tasksCount}
                </span>
              </button>
            )}
          </div>

          <div className="flex items-center gap-3">
            {container.thumbnail_url && (
              <button
                type="button"
                onClick={() =>
                  onOpenLightbox(container.image_url || container.thumbnail_url!, container.name)
                }
                className="relative shrink-0 rounded-xl overflow-hidden border border-slate-200 dark:border-slate-700 hover:ring-2 hover:ring-blue-500 transition-all"
                title={
                  container.primary_media_origin === 'REPRESENTATIVE'
                    ? `${t.media.representativeBadge} · ${t.media.lightboxTitle}`
                    : t.media.lightboxTitle
                }
              >
                <img
                  src={container.thumbnail_url}
                  alt={container.name}
                  data-testid={`container-thumbnail-${container.id}`}
                  className="w-12 h-12 object-cover"
                />
                {container.primary_media_origin === 'REPRESENTATIVE' && (
                  <span className="absolute bottom-0 right-0 px-1 bg-amber-500/90 text-white text-[8px] font-bold leading-tight rounded-tl">
                    {t.media.representativeShortBadge}
                  </span>
                )}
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

        <div className="flex items-center gap-2 flex-wrap">
          <button
            onClick={onOpenEdit}
            className="flex items-center gap-1.5 px-3 py-2 text-xs font-semibold rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-50 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 transition-colors"
            title={t.inventory.editContainerTitle}
            aria-label={t.common.edit}
          >
            <Edit3 className="w-3.5 h-3.5 text-slate-500 dark:text-slate-400" />
            <span>{t.common.edit}</span>
          </button>

          <button
            onClick={onOpenMove}
            className="flex items-center gap-1.5 px-3 py-2 text-xs font-semibold rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-50 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 transition-colors"
            title={t.inventory.moveContainerTitle}
            aria-label={t.common.move}
          >
            <FolderInput className="w-3.5 h-3.5 text-slate-500 dark:text-slate-400" />
            <span>{t.common.move}</span>
          </button>

          <button
            onClick={onOpenAddSub}
            className="flex items-center gap-1.5 px-3 py-2 text-xs font-semibold rounded-lg bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 transition-colors"
          >
            <Plus className="w-3.5 h-3.5" />
            <span>{t.inventory.addSubContainer}</span>
          </button>

          <button
            onClick={onOpenAddItem}
            className="flex items-center gap-1.5 px-3.5 py-2 text-xs font-semibold rounded-lg bg-blue-600 hover:bg-blue-700 text-white shadow-sm transition-colors"
          >
            <Plus className="w-3.5 h-3.5" />
            <span>{t.inventory.addItem}</span>
          </button>
        </div>
      </div>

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
  );
};
