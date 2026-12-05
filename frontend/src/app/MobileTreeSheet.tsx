import React from 'react';
import { Plus, Search, X } from 'lucide-react';
import { ContainerTree } from '../components/ContainerTree';
import { useI18n } from '../i18n/I18nContext';
import type { Container, ContainerTree as ContainerTreeNode, DragPayload } from '../types/domain';

interface MobileTreeSheetProps {
  isOpen: boolean;
  searchQuery: string;
  filteredTree: ContainerTreeNode[];
  selectedContainerId: string | null;
  isTreeLoading: boolean;
  activeDrag: DragPayload | null;
  allContainers: Container[];
  onClose: () => void;
  onOpenAddRoot: () => void;
  onChangeSearch: (value: string) => void;
  onSelectContainer: (node: ContainerTreeNode) => void;
  onSelectRoot: () => void;
  onDragStartEntity: (payload: DragPayload) => void;
  onDragEndEntity: () => void;
  onDropMove: (payload: DragPayload, targetId: string | null) => void;
}

export const MobileTreeSheet: React.FC<MobileTreeSheetProps> = ({
  isOpen,
  searchQuery,
  filteredTree,
  selectedContainerId,
  isTreeLoading,
  activeDrag,
  allContainers,
  onClose,
  onOpenAddRoot,
  onChangeSearch,
  onSelectContainer,
  onSelectRoot,
  onDragStartEntity,
  onDragEndEntity,
  onDropMove,
}) => {
  const { t } = useI18n();
  if (!isOpen) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={t.mobile.locationsSheetTitle}
      data-testid="mobile-container-tree-sheet"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
      className="md:hidden fixed inset-0 z-50 flex items-end bg-slate-950/60 backdrop-blur-xs"
    >
      <div className="w-full max-h-[82vh] rounded-t-2xl bg-white dark:bg-slate-900 border-t border-slate-200 dark:border-slate-700 shadow-2xl flex flex-col overflow-hidden">
        <div className="flex justify-center pt-2 pb-1">
          <span className="w-10 h-1 rounded-full bg-slate-300 dark:bg-slate-700" />
        </div>
        <div className="px-4 py-2.5 border-b border-slate-100 dark:border-slate-800 flex items-center justify-between gap-2">
          <span className="text-sm font-bold text-slate-900 dark:text-slate-100">
            {t.mobile.locationsSheetTitle}
          </span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => {
                onClose();
                onOpenAddRoot();
              }}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-semibold bg-blue-50 dark:bg-blue-950/70 text-blue-700 dark:text-blue-300"
            >
              <Plus className="w-3.5 h-3.5" />
              <span>{t.inventory.newRoot}</span>
            </button>
            <button
              type="button"
              onClick={onClose}
              aria-label={t.common.close}
              className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 dark:hover:text-slate-200"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>
        <div className="p-3 border-b border-slate-100 dark:border-slate-800">
          <div className="relative">
            <Search className="w-3.5 h-3.5 absolute left-2.5 top-3 text-slate-400" />
            <input
              type="text"
              placeholder={t.inventory.filterContainers}
              value={searchQuery}
              onChange={(e) => onChangeSearch(e.target.value)}
              className="w-full pl-8 pr-3 py-2 text-xs bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg text-slate-800 dark:text-slate-100"
            />
          </div>
        </div>
        <div className="flex-1 overflow-y-auto p-1">
          <ContainerTree
            tree={filteredTree}
            selectedContainerId={selectedContainerId}
            onSelectContainer={onSelectContainer}
            onSelectRoot={onSelectRoot}
            isLoading={isTreeLoading}
            activeDrag={activeDrag}
            allContainers={allContainers}
            onDragStartEntity={onDragStartEntity}
            onDragEndEntity={onDragEndEntity}
            onDropMove={onDropMove}
          />
        </div>
      </div>
    </div>
  );
};
