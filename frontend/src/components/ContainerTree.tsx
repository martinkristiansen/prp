import React, { useState, useEffect } from 'react';
import {
  MapPin,
  Armchair,
  Box,
  Briefcase,
  Folder,
  ChevronDown,
  ChevronRight,
  QrCode,
} from 'lucide-react';
import { ContainerTree as ContainerTreeNode, ContainerType } from '../types/domain';
import { flattenContainerTree, getAncestorIds } from '../utils/hierarchy';

interface ContainerTreeProps {
  tree: ContainerTreeNode[];
  selectedContainerId: string | null;
  onSelectContainer: (container: ContainerTreeNode) => void;
  isLoading?: boolean;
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
}

const TreeNodeItem: React.FC<TreeNodeItemProps> = ({
  node,
  depth,
  selectedContainerId,
  onSelectContainer,
  expandedIds,
  onToggleExpand,
}) => {
  const isSelected = selectedContainerId === node.id;
  const hasChildren = node.children && node.children.length > 0;
  const isExpanded = expandedIds.has(node.id);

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
      className="select-none text-sm"
    >
      <div
        onClick={() => onSelectContainer(node)}
        onKeyDown={handleKeyDown}
        tabIndex={0}
        role="button"
        aria-label={`${node.name}, ${node.container_type}${node.code ? `, code ${node.code}` : ''}`}
        className={`group flex items-center gap-1.5 py-1.5 px-2 rounded-lg cursor-pointer transition-colors duration-150 focus:outline-none focus:ring-2 focus:ring-blue-500/30 ${
          isSelected
            ? 'bg-blue-100/90 text-blue-900 font-medium shadow-xs'
            : 'hover:bg-slate-100 text-slate-700'
        }`}
        style={{ paddingLeft: `${depth * 14 + 8}px` }}
      >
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
        />
      ))}
    </div>
  );
};
