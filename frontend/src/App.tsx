import React, { useEffect, useState, useCallback, useMemo } from 'react';
import {
  Boxes,
  Plus,
  RefreshCw,
  Search,
  Database,
  UserCheck,
  AlertCircle,
  CheckCircle2,
  Home,
  X,
} from 'lucide-react';
import {
  ContainerTree as ContainerTreeNode,
  ContainerDetail as ContainerDetailType,
  ItemSearchResult,
  CreateContainerPayload,
  DragPayload,
} from './types/domain';
import {
  fetchContainerTree,
  fetchContainerDetail,
  createContainer,
  updateContainer,
  moveItem,
} from './api/containers';
import { ContainerTree } from './components/ContainerTree';
import { ContainerDetail } from './components/ContainerDetail';
import { AddContainerModal } from './components/AddContainerModal';
import { HAImportModal } from './components/HAImportModal';
import { GlobalSearchModal } from './components/GlobalSearchModal';
import { flattenContainerTree, canDropOnContainer } from './utils/hierarchy';

// Default development Space UUID
const DEFAULT_SPACE_ID = '11111111-1111-1111-1111-111111111111';

export const App: React.FC = () => {
  const [spaceId, setSpaceId] = useState<string>(() => {
    if (typeof window !== 'undefined') {
      const params = new URLSearchParams(window.location.search);
      return params.get('space_id') || params.get('space') || DEFAULT_SPACE_ID;
    }
    return DEFAULT_SPACE_ID;
  });
  const [tree, setTree] = useState<ContainerTreeNode[]>([]);
  const [selectedContainerId, setSelectedContainerId] = useState<string | null>(null);
  const [selectedDetail, setSelectedDetail] = useState<ContainerDetailType | null>(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [isTreeLoading, setIsTreeLoading] = useState(false);
  const [isDetailLoading, setIsDetailLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [toast, setToast] = useState<{ message: string; type: 'success' | 'error' } | null>(null);
  const [isAddRootOpen, setIsAddRootOpen] = useState(false);
  const [isHAImportOpen, setIsHAImportOpen] = useState(false);
  const [isGlobalSearchOpen, setIsGlobalSearchOpen] = useState(false);
  const [highlightItemId, setHighlightItemId] = useState<string | null>(null);
  const [activeDrag, setActiveDrag] = useState<DragPayload | null>(null);

  // Auto-dismiss toast after 4s
  useEffect(() => {
    if (toast) {
      const timer = setTimeout(() => setToast(null), 4000);
      return () => clearTimeout(timer);
    }
  }, [toast]);

  // Window dragend listener ensures activeDrag resets if dropped outside or cancelled
  useEffect(() => {
    const handleWindowDragEnd = () => {
      setActiveDrag(null);
    };
    window.addEventListener('dragend', handleWindowDragEnd);
    window.addEventListener('drop', handleWindowDragEnd);
    return () => {
      window.removeEventListener('dragend', handleWindowDragEnd);
      window.removeEventListener('drop', handleWindowDragEnd);
    };
  }, []);

  const showToast = useCallback((message: string, type: 'success' | 'error' = 'success') => {
    setToast({ message, type });
  }, []);

  // Global Ctrl+K / Cmd+K keyboard shortcut listener
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setIsGlobalSearchOpen((prev) => !prev);
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, []);

  const handleSelectSearchResult = (item: ItemSearchResult) => {
    setSelectedContainerId(item.container_id);
    setHighlightItemId(item.id);
    setTimeout(() => {
      setHighlightItemId((curr) => (curr === item.id ? null : curr));
    }, 5000);
  };

  // Load Container Tree for the active space
  const loadTree = useCallback(
    async (currentSpaceId: string) => {
      setIsTreeLoading(true);
      setError(null);
      try {
        const data = await fetchContainerTree(currentSpaceId);
        setTree(data);

        // Auto-select first container if none is selected
        if (data.length > 0 && !selectedContainerId) {
          setSelectedContainerId(data[0].id);
        }
      } catch (err: any) {
        setError(err.message || 'Failed to load container tree. Ensure the Flask server is running.');
      } finally {
        setIsTreeLoading(false);
      }
    },
    [selectedContainerId]
  );

  // Load details of the selected container
  const loadDetail = useCallback(async (currentSpaceId: string, containerId: string) => {
    setIsDetailLoading(true);
    try {
      const detail = await fetchContainerDetail(currentSpaceId, containerId);
      setSelectedDetail(detail);
    } catch (err: any) {
      console.error(err);
      setSelectedDetail(null);
    } finally {
      setIsDetailLoading(false);
    }
  }, []);

  // Initial load
  useEffect(() => {
    loadTree(spaceId);
  }, [spaceId, loadTree]);

  // When selected container changes, fetch its details
  useEffect(() => {
    if (selectedContainerId) {
      loadDetail(spaceId, selectedContainerId);
    } else {
      setSelectedDetail(null);
    }
  }, [selectedContainerId, spaceId, loadDetail]);

  const handleSelectContainer = (container: ContainerTreeNode) => {
    setSelectedContainerId(container.id);
  };

  // Consistent state refresh without full reload
  const handleRefresh = useCallback(
    async (preserveContainerId?: string) => {
      await loadTree(spaceId);
      const targetId = preserveContainerId || selectedContainerId;
      if (targetId) {
        await loadDetail(spaceId, targetId);
      }
    },
    [loadTree, loadDetail, spaceId, selectedContainerId]
  );

  const handleCreateRootContainer = async (payload: CreateContainerPayload) => {
    const newContainer = await createContainer(spaceId, payload);
    showToast(`Root container "${payload.name}" created successfully.`, 'success');
    await loadTree(spaceId);
    setSelectedContainerId(newContainer.id);
    await loadDetail(spaceId, newContainer.id);
  };

  // Flat list of all containers in the space (for parent and destination dropdowns)
  const allContainers = useMemo(() => flattenContainerTree(tree), [tree]);

  const handleDropMove = useCallback(
    async (payload: DragPayload, targetContainerId: string | null) => {
      const validation = canDropOnContainer(payload, targetContainerId, allContainers);
      if (!validation.valid) {
        if (!validation.isNoOp && validation.reason) {
          showToast(validation.reason, 'error');
        }
        setActiveDrag(null);
        return;
      }

      try {
        if (payload.type === 'container') {
          await updateContainer(spaceId, payload.id, { parent_id: targetContainerId });
          const targetName = targetContainerId
            ? allContainers.find((c) => c.id === targetContainerId)?.name || 'target container'
            : 'Top-level Root';
          showToast(`Moved "${payload.name}" to ${targetName}.`, 'success');
          await handleRefresh();
        } else if (payload.type === 'item') {
          if (!targetContainerId) return;
          await moveItem(spaceId, payload.id, targetContainerId);
          const targetName =
            allContainers.find((c) => c.id === targetContainerId)?.name || 'target container';
          showToast(`Moved "${payload.name}" to "${targetName}".`, 'success');
          await handleRefresh();
        }
      } catch (err: any) {
        showToast(err.message || 'Failed to move item or container', 'error');
      } finally {
        setActiveDrag(null);
      }
    },
    [allContainers, handleRefresh, showToast, spaceId]
  );

  // Filter tree nodes if search query is entered
  const filterNodes = (nodes: ContainerTreeNode[], query: string): ContainerTreeNode[] => {
    if (!query.trim()) return nodes;
    const q = query.toLowerCase();

    return nodes
      .map((node) => {
        const matchesSelf =
          node.name.toLowerCase().includes(q) ||
          (node.code && node.code.toLowerCase().includes(q));

        const filteredChildren = node.children ? filterNodes(node.children, query) : [];

        if (matchesSelf || filteredChildren.length > 0) {
          return {
            ...node,
            children: filteredChildren,
          };
        }
        return null;
      })
      .filter(Boolean) as ContainerTreeNode[];
  };

  const filteredTree = filterNodes(tree, searchQuery);

  return (
    <div className="flex flex-col h-screen w-screen overflow-hidden bg-slate-100 font-sans">
      {/* Top Application Header */}
      <header className="h-14 bg-white border-b border-slate-200 px-6 flex items-center justify-between shrink-0 shadow-xs z-10">
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded-lg bg-blue-600 flex items-center justify-center text-white shadow-xs">
            <Boxes className="w-5 h-5" />
          </div>
          <div>
            <h1 className="text-sm font-bold text-slate-900 leading-tight">
              Personal Resource Planner
            </h1>
            <p className="text-[11px] text-slate-500 font-medium">
              Physical Asset & Container Tracking
            </p>
          </div>
        </div>

        {/* Space & User Status Indicators */}
        <div className="flex items-center gap-3 text-xs">
          {/* Quick Search Button (Ctrl+K) */}
          <button
            onClick={() => setIsGlobalSearchOpen(true)}
            className="flex items-center gap-2 px-3 py-1.5 rounded-lg border border-slate-200 bg-slate-50 hover:bg-slate-100 text-slate-500 hover:text-slate-800 text-xs transition-all shadow-2xs group"
            title="Global search across all items (Ctrl+K)"
          >
            <Search className="w-3.5 h-3.5 text-slate-400 group-hover:text-slate-600" />
            <span className="hidden sm:inline">Search items...</span>
            <kbd className="hidden sm:inline-flex items-center text-[10px] font-mono px-1.5 py-0.5 rounded bg-white text-slate-500 border border-slate-200">
              Ctrl K
            </kbd>
          </button>

          {/* Space Info */}
          <div className="flex items-center gap-1.5 px-3 py-1 bg-slate-50 border border-slate-200 rounded-lg text-slate-700">
            <Database className="w-3.5 h-3.5 text-blue-600" />
            <span className="font-medium">Space:</span>
            <input
              type="text"
              value={spaceId}
              onChange={(e) => setSpaceId(e.target.value)}
              className="font-mono text-[11px] bg-transparent focus:outline-none w-32 truncate text-slate-600"
              title={spaceId}
            />
          </div>

          {/* User Status */}
          <div className="flex items-center gap-1.5 px-3 py-1 bg-emerald-50 border border-emerald-200 rounded-lg text-emerald-800 font-medium">
            <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
            <UserCheck className="w-3.5 h-3.5 text-emerald-600" />
            <span>dev@prp.local</span>
          </div>

          {/* Home Assistant Import Button */}
          <button
            onClick={() => setIsHAImportOpen(true)}
            title="Import Areas & Devices from Home Assistant"
            className="flex items-center gap-1.5 px-2.5 py-1 rounded-lg border border-sky-200 bg-sky-50 text-sky-700 hover:bg-sky-100 font-medium transition-colors"
          >
            <Home className="w-3.5 h-3.5 text-sky-600" />
            <span>Import HA</span>
          </button>

          {/* Refresh Button */}
          <button
            onClick={() => handleRefresh()}
            title="Refresh tree and details"
            className="p-1.5 rounded-lg border border-slate-200 text-slate-600 hover:bg-slate-100 hover:text-slate-900 transition-colors"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${isTreeLoading ? 'animate-spin' : ''}`} />
          </button>
        </div>
      </header>

      {/* Global Error Banner */}
      {error && (
        <div
          role="alert"
          className="bg-rose-50 border-b border-rose-200 px-6 py-2.5 text-xs text-rose-700 flex items-center justify-between"
        >
          <div className="flex items-center gap-2">
            <AlertCircle className="w-4 h-4 shrink-0 text-rose-600" />
            <span>{error}</span>
          </div>
          <button
            onClick={() => setError(null)}
            className="text-rose-500 hover:text-rose-700 p-0.5 rounded"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      )}

      {/* Main Two-Column Layout */}
      <div className="flex-1 flex overflow-hidden">
        {/* Left Sidebar: Container Tree */}
        <aside className="w-80 sm:w-96 bg-white border-r border-slate-200 flex flex-col shrink-0">
          <div className="p-3.5 border-b border-slate-100 space-y-2.5">
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold text-slate-800 uppercase tracking-wider">
                Container Tree
              </span>
              <button
                onClick={() => setIsAddRootOpen(true)}
                className="flex items-center gap-1 text-xs font-semibold px-2.5 py-1 rounded-md bg-blue-50 text-blue-700 hover:bg-blue-100 transition-colors"
              >
                <Plus className="w-3.5 h-3.5" />
                New Root
              </button>
            </div>

            {/* Quick search input */}
            <div className="relative">
              <Search className="w-3.5 h-3.5 absolute left-2.5 top-2.5 text-slate-400" />
              <input
                type="text"
                placeholder="Filter containers..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                aria-label="Filter containers in tree"
                className="w-full pl-8 pr-3 py-1.5 text-xs bg-slate-50 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 transition-all"
              />
            </div>
          </div>

          {/* Tree Scroll Area */}
          <div className="flex-1 overflow-y-auto">
            <ContainerTree
              tree={filteredTree}
              selectedContainerId={selectedContainerId}
              onSelectContainer={handleSelectContainer}
              isLoading={isTreeLoading}
              activeDrag={activeDrag}
              allContainers={allContainers}
              onDragStartEntity={(payload) => setActiveDrag(payload)}
              onDragEndEntity={() => setActiveDrag(null)}
              onDropMove={handleDropMove}
            />
          </div>
        </aside>

        {/* Right Main Panel: Container Details & Items */}
        <main className="flex-1 bg-slate-50/70 overflow-hidden">
          <ContainerDetail
            container={selectedDetail}
            isLoading={isDetailLoading}
            onSelectSubContainer={(id) => setSelectedContainerId(id)}
            onRefresh={handleRefresh}
            spaceId={spaceId}
            highlightItemId={highlightItemId}
            allContainers={allContainers}
            onShowToast={showToast}
            activeDrag={activeDrag}
            onDragStartEntity={(payload) => setActiveDrag(payload)}
            onDragEndEntity={() => setActiveDrag(null)}
            onDropMove={handleDropMove}
          />
        </main>
      </div>

      {/* Floating Success/Error Notification Toast */}
      {toast && (
        <div
          role="status"
          aria-live="polite"
          className={`fixed bottom-5 right-5 z-50 flex items-center gap-2.5 px-4 py-3 rounded-xl shadow-lg border text-xs font-medium animate-in slide-in-from-bottom-3 duration-200 ${
            toast.type === 'success'
              ? 'bg-emerald-900 text-emerald-50 border-emerald-700'
              : 'bg-rose-900 text-rose-50 border-rose-700'
          }`}
        >
          {toast.type === 'success' ? (
            <CheckCircle2 className="w-4 h-4 text-emerald-300 shrink-0" />
          ) : (
            <AlertCircle className="w-4 h-4 text-rose-300 shrink-0" />
          )}
          <span>{toast.message}</span>
          <button
            onClick={() => setToast(null)}
            className="ml-2 text-white/60 hover:text-white transition-colors"
            aria-label="Dismiss notification"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      )}

      {/* Modal to add root container */}
      <AddContainerModal
        isOpen={isAddRootOpen}
        onClose={() => setIsAddRootOpen(false)}
        onSubmit={handleCreateRootContainer}
        parentId={null}
        parentName={null}
      />

      {/* Modal to import from Home Assistant */}
      <HAImportModal
        isOpen={isHAImportOpen}
        onClose={() => setIsHAImportOpen(false)}
        spaceId={spaceId}
        onSuccess={() => handleRefresh()}
      />

      {/* Quick-open Global Item Search Modal */}
      <GlobalSearchModal
        isOpen={isGlobalSearchOpen}
        onClose={() => setIsGlobalSearchOpen(false)}
        spaceId={spaceId}
        onSelectItem={handleSelectSearchResult}
      />
    </div>
  );
};

export default App;
