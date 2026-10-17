import React, { useState, useEffect, useRef } from 'react';
import {
  MapPin,
  Armchair,
  Box,
  Briefcase,
  Folder,
  ChevronDown,
  ChevronRight,
  QrCode,
  GripVertical,
} from 'lucide-react';
import {
  ContainerTree as ContainerTreeNode,
  ContainerType,
  Container,
  DragPayload,
} from '../types/domain';
import {
  flattenContainerTree,
  getAncestorIds,
  DND_MIME_TYPE,
  canDropOnContainer,
} from '../utils/hierarchy';

interface ContainerTreeProps {
  tree: ContainerTreeNode[];
  selectedContainerId: string | null;
  onSelectContainer: (container: ContainerTreeNode) => void;
  isLoading?: boolean;
  activeDrag?: DragPayload | null;
  allContainers?: Container[];
  onDragStartEntity?: (payload: DragPayload) => void;
  onDragEndEntity?: () => void;
  onDropMove?: (payload: DragPayload, targetContainerId: string | null) => void;
}

/**
 * Returns a styled Lucide icon based on the container type.
 */
function getContainerIcon(type: ContainerType) {
  const upperType = (type || '').toUpperCase();
  const iconProps = { className: "w-4 h-4 shrink-0" };

  switch (upperType) {
    case 'LOCATION':
      return <MapPin {...iconProps} className="w-4 h-4 text-sky-600 shrink-0" />;
    case 'FURNITURE':
      return <Armchair {...iconProps} className="w-4 h-4 text-emerald-600 shrink-0" />;
    case 'CONTAINER':
    case 'BOX':
      return <Box {...iconProps} className="w-4 h-4 text-amber-600 shrink-0" />;
    case 'BAG':
      return <Briefcase {...iconProps} className="w-4 h-4 text-purple-600 shrink-0" />;
    default:
      return <Folder {...iconProps} className="w-4 h-4 text-slate-500 shrink-0" />;
  }
}

interface TreeNodeItemProps {
  node: ContainerTreeNode;
  depth: number;
  selectedContainerId: string | null;
  onSelectContainer: (container: ContainerTreeNode) => void;
  expandedIds: Set<string>;
  onToggleExpand: (id: string) => void;
  activeDrag?: DragPayload | null;
  allContainers: (Container | ContainerTreeNode)[];
  onDragStartEntity?: (payload: DragPayload) => void;
  onDragEndEntity?: () => void;
  onDropMove?: (payload: DragPayload, targetContainerId: string | null) => void;
}

const TreeNodeItem: React.FC<TreeNodeItemProps> = ({
  node,
  depth,
  selectedContainerId,
  onSelectContainer,
  expandedIds,
  onToggleExpand,
  activeDrag,
  allContainers,
  onDragStartEntity,
  onDragEndEntity,
  onDropMove,
}) => {
  const isSelected = selectedContainerId === node.id;
  const hasChildren = node.children && node.children.length > 0;
  const isExpanded = expandedIds.has(node.id);
  const [isDragOver, setIsDragOver] = useState(false);
  const hoverTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    return () => {
      if (hoverTimerRef.current) clearTimeout(hoverTimerRef.current);
    };
  }, []);

  const isSelfBeingDragged = activeDrag?.type === 'container' && activeDrag.id === node.id;
  const dropValidation =
    isDragOver && activeDrag ? canDropOnContainer(activeDrag, node.id, allContainers) : null;

  const handleDragStart = (e: React.DragEvent) => {
    e.stopPropagation();
    const payload: DragPayload = {
      type: 'container',
      id: node.id,
      name: node.name,
      sourceParentId: node.parent_id,
    };
    e.dataTransfer.setData(DND_MIME_TYPE, JSON.stringify(payload));
    e.dataTransfer.setData('text/plain', JSON.stringify(payload));
    e.dataTransfer.effectAllowed = 'move';
    onDragStartEntity?.(payload);
  };

  const handleDragEnd = () => {
    if (hoverTimerRef.current) clearTimeout(hoverTimerRef.current);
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

    if (hasChildren && !isExpanded) {
      if (hoverTimerRef.current) clearTimeout(hoverTimerRef.current);
      hoverTimerRef.current = setTimeout(() => {
        onToggleExpand(node.id);
      }, 500);
    }
  };

  const handleDragLeave = (e: React.DragEvent) => {
    e.stopPropagation();
    if (e.currentTarget.contains(e.relatedTarget as Node)) return;
    setIsDragOver(false);
    if (hoverTimerRef.current) clearTimeout(hoverTimerRef.current);
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragOver(false);
    if (hoverTimerRef.current) clearTimeout(hoverTimerRef.current);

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
      onDropMove?.(payload, node.id);
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      onSelectContainer(node);
    } else if (e.key === 'ArrowRight' && hasChildren && !isExpanded) {
      e.preventDefault();
      onToggleExpand(node.id);
    } else if (e.key === 'ArrowLeft' && hasChildren && isExpanded) {
      e.preventDefault();
      onToggleExpand(node.id);
    }
  };

  return (
    <div
      role="treeitem"
      aria-selected={isSelected}
      aria-expanded={hasChildren ? isExpanded : undefined}
      className={`select-none text-sm transition-opacity ${
        isSelfBeingDragged ? 'opacity-40' : ''
      }`}
    >
      <div
        draggable={!isSelfBeingDragged}
        onDragStart={handleDragStart}
        onDragEnd={handleDragEnd}
        onDragOver={handleDragOver}
        onDragEnter={handleDragEnter}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
        onClick={() => onSelectContainer(node)}
        onKeyDown={handleKeyDown}
        tabIndex={0}
        role="button"
        data-testid={`tree-node-${node.id}`}
        aria-label={`${node.name}, ${node.container_type}${node.code ? `, code ${node.code}` : ''}`}
        className={`group relative flex items-center gap-1.5 py-1.5 px-2 rounded-lg cursor-pointer transition-all duration-150 focus:outline-none focus:ring-2 focus:ring-blue-500/30 ${
          isDragOver && dropValidation?.valid
            ? 'ring-2 ring-blue-500 bg-blue-100 text-blue-900 shadow-sm scale-[1.01]'
            : isDragOver && !dropValidation?.valid && !dropValidation?.isNoOp
            ? 'ring-2 ring-rose-400 bg-rose-50 text-rose-800'
            : isSelected
            ? 'bg-blue-100/90 text-blue-900 font-medium shadow-xs'
            : 'hover:bg-slate-100 text-slate-700'
        }`}
        style={{ paddingLeft: `${depth * 14 + 8}px` }}
      >
        {/* Grip Drag Handle */}
        <span
          className="cursor-grab active:cursor-grabbing text-slate-300 group-hover:text-slate-500 p-0.5 -ml-1 transition-colors"
          title="Drag to move container"
        >
          <GripVertical className="w-3.5 h-3.5" />
        </span>

        {/* Expand/Collapse Chevron */}
        <button
          type="button"
          tabIndex={-1}
          onClick={(e) => {
            e.stopPropagation();
            if (hasChildren) {
              onToggleExpand(node.id);
            }
          }}
          className={`p-0.5 rounded hover:bg-slate-200/70 text-slate-400 hover:text-slate-700 transition-colors ${
            !hasChildren ? 'invisible' : ''
          }`}
          aria-label={isExpanded ? `Collapse ${node.name}` : `Expand ${node.name}`}
        >
          {isExpanded ? (
            <ChevronDown className="w-3.5 h-3.5" />
          ) : (
            <ChevronRight className="w-3.5 h-3.5" />
          )}
        </button>

        {/* Type Icon */}
        {getContainerIcon(node.container_type)}

        {/* Container Name */}
        <span className="truncate flex-1 font-medium">{node.name}</span>

        {/* Code Badge */}
        {node.code && (
          <span className="inline-flex items-center gap-0.5 text-[10px] font-mono px-1.5 py-0.5 rounded bg-slate-200/70 text-slate-600 border border-slate-300/50">
            <QrCode className="w-2.5 h-2.5 opacity-70" />
            {node.code}
          </span>
        )}

        {/* Child Count Badge */}
        {hasChildren && (
          <span className="text-[11px] font-semibold px-1.5 py-0.2 rounded-full bg-slate-200 text-slate-600">
            {node.children.length}
          </span>
        )}

        {/* Drop indicator badges */}
        {isDragOver && dropValidation?.valid && (
          <span className="text-[10px] font-bold px-1.5 py-0.5 rounded bg-blue-600 text-white shadow-xs">
            Drop to move
          </span>
        )}
        {isDragOver && !dropValidation?.valid && !dropValidation?.isNoOp && (
          <span className="text-[10px] font-bold px-1.5 py-0.5 rounded bg-rose-600 text-white shadow-xs">
            Cannot drop here
          </span>
        )}
      </div>

      {/* Nested Children */}
      {hasChildren && isExpanded && (
        <div role="group" className="border-l border-slate-200 ml-3">
          {node.children.map((child) => (
            <TreeNodeItem
              key={child.id}
              node={child}
              depth={depth + 1}
              selectedContainerId={selectedContainerId}
              onSelectContainer={onSelectContainer}
              expandedIds={expandedIds}
              onToggleExpand={onToggleExpand}
              activeDrag={activeDrag}
              allContainers={allContainers}
              onDragStartEntity={onDragStartEntity}
              onDragEndEntity={onDragEndEntity}
              onDropMove={onDropMove}
            />
          ))}
        </div>
      )}
    </div>
  );
};

export const ContainerTree: React.FC<ContainerTreeProps> = ({
  tree,
  selectedContainerId,
  onSelectContainer,
  isLoading,
  activeDrag,
  allContainers = [],
  onDragStartEntity,
  onDragEndEntity,
  onDropMove,
}) => {
  // Track expanded nodes
  const [expandedIds, setExpandedIds] = useState<Set<string>>(() => {
    const ids = new Set<string>();
    tree.forEach((root) => {
      ids.add(root.id);
      root.children?.forEach((child) => ids.add(child.id));
    });
    return ids;
  });

  const [isRootDragOver, setIsRootDragOver] = useState(false);

  // Keep roots, selected container, and its ancestors expanded
  useEffect(() => {
    if (tree.length > 0) {
      setExpandedIds((prev) => {
        const next = new Set(prev);
        // Expand all roots
        tree.forEach((root) => next.add(root.id));

        if (selectedContainerId) {
          next.add(selectedContainerId);
          const flat = flattenContainerTree(tree);
          const ancestors = getAncestorIds(selectedContainerId, flat);
          ancestors.forEach((a) => next.add(a));
        }
        return next;
      });
    }
  }, [selectedContainerId, tree]);

  const handleToggleExpand = (id: string) => {
    setExpandedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) {
        next.delete(id);
      } else {
        next.add(id);
      }
      return next;
    });
  };

  if (isLoading) {
    return (
      <div className="p-4 space-y-2 animate-pulse" role="status" aria-label="Loading container tree">
        {[...Array(6)].map((_, i) => (
          <div key={i} className="h-7 bg-slate-200 rounded-md w-full" />
        ))}
      </div>
    );
  }

  if (tree.length === 0) {
    return (
      <div className="p-6 text-center text-slate-500 text-sm">
        <Box className="w-8 h-8 mx-auto text-slate-300 mb-2" />
        No containers found in this space.
      </div>
    );
  }

  const flatContainers = allContainers.length > 0 ? allContainers : flattenContainerTree(tree);
  const isDraggingNestedContainer =
    activeDrag?.type === 'container' && activeDrag.sourceParentId !== null;

  return (
    <div role="tree" aria-label="Container Hierarchy" className="p-2 space-y-0.5">
      {tree.map((node) => (
        <TreeNodeItem
          key={node.id}
          node={node}
          depth={0}
          selectedContainerId={selectedContainerId}
          onSelectContainer={onSelectContainer}
          expandedIds={expandedIds}
          onToggleExpand={handleToggleExpand}
          activeDrag={activeDrag}
          allContainers={flatContainers}
          onDragStartEntity={onDragStartEntity}
          onDragEndEntity={onDragEndEntity}
          onDropMove={onDropMove}
        />
      ))}

      {/* Top-Level Root Drop Zone (placed below tree nodes so dragging never shifts node coordinates) */}
      <div
        data-testid="root-drop-zone"
        onDragOver={(e) => {
          if (activeDrag && activeDrag.type !== 'container') {
            e.dataTransfer.dropEffect = 'none';
            return;
          }
          e.preventDefault();
          e.dataTransfer.dropEffect = 'move';
        }}
        onDragEnter={(e) => {
          if (activeDrag && activeDrag.type !== 'container') return;
          e.preventDefault();
          setIsRootDragOver(true);
        }}
        onDragLeave={(e) => {
          if (e.currentTarget.contains(e.relatedTarget as Node)) return;
          setIsRootDragOver(false);
        }}
        onDrop={(e) => {
          e.preventDefault();
          e.stopPropagation();
          setIsRootDragOver(false);
          let payload = activeDrag;
          if (!payload) {
            try {
              const raw =
                e.dataTransfer.getData(DND_MIME_TYPE) || e.dataTransfer.getData('text/plain');
              if (raw) payload = JSON.parse(raw);
            } catch {
              // ignore
            }
          }
          if (payload) {
            onDropMove?.(payload, null);
          }
        }}
        className={`mx-1 mt-3 p-2.5 rounded-lg border-2 border-dashed text-xs text-center font-medium transition-all flex items-center justify-center gap-1.5 ${
          isRootDragOver
            ? 'border-blue-500 bg-blue-50 text-blue-800 scale-[1.01] shadow-xs'
            : isDraggingNestedContainer
            ? 'border-blue-300 bg-blue-50/50 text-blue-700'
            : 'border-slate-200 bg-slate-50/40 text-slate-400 hover:border-slate-300'
        }`}
      >
        <Folder
          className={`w-3.5 h-3.5 shrink-0 ${
            isRootDragOver || isDraggingNestedContainer ? 'text-blue-600' : 'text-slate-400'
          }`}
        />
        <span>
          {isDraggingNestedContainer
            ? `Drop here to move "${activeDrag.name}" to Top-Level Root`
            : 'Drop container here to move to Root'}
        </span>
      </div>
    </div>
  );
};

