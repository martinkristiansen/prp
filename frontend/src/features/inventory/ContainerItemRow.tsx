import React from 'react';
import {
  ArrowRightLeft,
  Calendar,
  Check,
  Edit3,
  ExternalLink,
  GripVertical,
  Minus,
  Plus,
  ShoppingCart,
  Tag,
  Wrench,
} from 'lucide-react';
import { useI18n } from '../../i18n/I18nContext';
import type { DragPayload, Item } from '../../types/domain';
import { DND_MIME_TYPE } from '../../utils/hierarchy';
import {
  extractSafeDocumentationUrl,
  getStatusBadgeStyle,
  resolveItemIcon,
} from '../../utils/itemIcons';
import { getSummaryMetadataValues } from './containerBadges';

interface ContainerItemRowProps {
  item: Item;
  containerId: string;
  isHighlighted: boolean;
  isSelected: boolean;
  isItemBeingDragged: boolean;
  isQtyUpdating: boolean;
  isConfirmingStock: boolean;
  linkedTaskCount: number;
  canWrite: boolean;
  rowRef: (el: HTMLDivElement | null) => void;
  onSelectItem?: (item: Item | null) => void;
  onEditItem: (item: Item) => void;
  onMoveItem: (item: Item) => void;
  onDragStartEntity?: (payload: DragPayload) => void;
  onDragEndEntity?: () => void;
  onOpenLightbox: (src: string, alt: string) => void;
  onConfirmStock: (item: Item) => void;
  onScrollToTasks: () => void;
  onQuantityStep: (item: Item, delta: number) => void;
  onAddToProcurement?: (item: Item) => void | Promise<void>;
}

export const ContainerItemRow: React.FC<ContainerItemRowProps> = ({
  item,
  containerId,
  isHighlighted,
  isSelected,
  isItemBeingDragged,
  isQtyUpdating,
  isConfirmingStock,
  linkedTaskCount,
  canWrite,
  rowRef,
  onSelectItem,
  onEditItem,
  onMoveItem,
  onDragStartEntity,
  onDragEndEntity,
  onOpenLightbox,
  onConfirmStock,
  onScrollToTasks,
  onQuantityStep,
  onAddToProcurement,
}) => {
  const { t, formatItemStatus } = useI18n();
  const resolvedIcon = resolveItemIcon(item);
  const ItemCategoryIcon = resolvedIcon.icon;
  const docLink = extractSafeDocumentationUrl(item.item_metadata);
  const summaryVals = getSummaryMetadataValues(item.item_metadata);
  const hasTags = Boolean(item.tags && item.tags.length > 0);

  const handleItemDragStart = (e: React.DragEvent) => {
    e.stopPropagation();
    const payload: DragPayload = {
      type: 'item',
      id: item.id,
      name: item.name,
      sourceParentId: containerId,
    };
    e.dataTransfer.setData(DND_MIME_TYPE, JSON.stringify(payload));
    e.dataTransfer.setData('text/plain', JSON.stringify(payload));
    e.dataTransfer.effectAllowed = 'move';
    onDragStartEntity?.(payload);
  };

  return (
    <div
      ref={rowRef}
      draggable={true}
      onDragStart={handleItemDragStart}
      onDragEnd={() => onDragEndEntity?.()}
      onClick={() => onSelectItem?.(isSelected ? null : item)}
      onDoubleClick={() => onEditItem(item)}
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
        <span
          className="cursor-grab active:cursor-grabbing text-slate-300 dark:text-slate-600 hover:text-slate-500 dark:hover:text-slate-400 p-0.5 transition-colors shrink-0"
          title="Drag to move item into another container"
          onClick={(e) => e.stopPropagation()}
        >
          <GripVertical className="w-4 h-4" />
        </span>

        {item.thumbnail_url ? (
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              onOpenLightbox(item.image_url || item.thumbnail_url!, item.name);
            }}
            onDoubleClick={(e) => e.stopPropagation()}
            title={
              item.primary_media_origin === 'REPRESENTATIVE'
                ? `${t.media.representativeBadge} · ${t.media.lightboxTitle}`
                : t.media.lightboxTitle
            }
            className="relative shrink-0 rounded-lg overflow-hidden border border-slate-200 dark:border-slate-700 hover:ring-2 hover:ring-blue-500 transition-all"
          >
            <img
              src={item.thumbnail_url}
              alt={item.name}
              data-testid={`item-thumbnail-${item.id}`}
              className="w-10 h-10 object-cover"
            />
            {item.primary_media_origin === 'REPRESENTATIVE' && (
              <span className="absolute bottom-0 right-0 px-1 bg-amber-500/90 text-white text-[8px] font-bold leading-tight rounded-tl">
                {t.media.representativeShortBadge}
              </span>
            )}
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
            {item.status && item.status.toUpperCase() !== 'AVAILABLE' && (
              <span
                className={`text-xs font-medium px-2 py-0.5 rounded-full border ${getStatusBadgeStyle(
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
                    disabled={isConfirmingStock}
                    onClick={(e) => {
                      e.stopPropagation();
                      onConfirmStock(item);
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
            {linkedTaskCount > 0 && (
              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation();
                  onSelectItem?.(item);
                  onScrollToTasks();
                }}
                onDoubleClick={(e) => e.stopPropagation()}
                data-testid={`item-task-badge-${item.id}`}
                className="inline-flex items-center gap-1 text-xs font-medium px-2 py-0.5 rounded-full bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300 hover:bg-blue-50 dark:hover:bg-blue-950/60 hover:text-blue-600 dark:hover:text-blue-400 transition-colors"
              >
                <Wrench className="w-3 h-3" />
                <span>
                  {linkedTaskCount} {t.inventory.tasksCount}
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

          {(summaryVals.length > 0 || hasTags) && (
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
          )}
        </div>
      </div>

      <div className="flex items-center justify-between sm:justify-end gap-3 shrink-0">
        <div className="flex items-center gap-1.5 sm:mr-2">
          <button
            type="button"
            disabled={isQtyUpdating}
            onClick={(e) => {
              e.stopPropagation();
              onQuantityStep(item, -1);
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
              onQuantityStep(item, 1);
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
              onEditItem(item);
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
              onMoveItem(item);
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
};
