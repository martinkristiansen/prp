import React, { useEffect, useState, useCallback, useMemo, useRef } from 'react';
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
  Moon,
  Sun,
  Activity,
  ListChecks,
} from 'lucide-react';
import {
  ContainerTree as ContainerTreeNode,
  ContainerDetail as ContainerDetailType,
  Item,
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
import { ActivityFeed } from './components/ActivityFeed';
import { AddContainerModal } from './components/AddContainerModal';
import { HAImportModal } from './components/HAImportModal';
import { GlobalSearchModal } from './components/GlobalSearchModal';
import { TaskBoardView } from './components/TaskBoardView';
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
  const [isDarkMode, setIsDarkMode] = useState<boolean>(() => {
    if (typeof window !== 'undefined') {
      const saved = localStorage.getItem('prp-theme');
      if (saved === 'dark') return true;
      if (saved === 'light') return false;
      return window.matchMedia?.('(prefers-color-scheme: dark)').matches ?? false;
    }
    return false;
  });
  const [tree, setTree] = useState<ContainerTreeNode[]>([]);
  const [selectedContainerId, setSelectedContainerId] = useState<string | null>(null);
  const [selectedDetail, setSelectedDetail] = useState<ContainerDetailType | null>(null);
  const [selectedItem, setSelectedItem] = useState<Item | null>(null);
  const [isActivityOpen, setIsActivityOpen] = useState<boolean>(true);
  const [activityRefreshCounter, setActivityRefreshCounter] = useState<number>(0);
  const hasAutoSelectedRef = useRef<boolean>(false);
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
  const [activeModule, setActiveModule] = useState<'inventory' | 'tasks'>('inventory');

  // Sync dark mode class on root html element and persist preference
  useEffect(() => {
    const root = document.documentElement;
    if (isDarkMode) {
      root.classList.add('dark');
    } else {
      root.classList.remove('dark');
    }
    localStorage.setItem('prp-theme', isDarkMode ? 'dark' : 'light');
  }, [isDarkMode]);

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
    setSelectedItem(item);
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

        // Auto-select first container on initial load only
        if (data.length > 0 && !selectedContainerId && !hasAutoSelectedRef.current) {
          hasAutoSelectedRef.current = true;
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
      setSelectedItem((prev) => {
        if (!prev) return null;
        return detail.items?.find((i) => i.id === prev.id) || null;
      });
    } catch (err: any) {
      console.error(err);
      setSelectedDetail(null);
    } finally {
      setIsDetailLoading(false);
    }
  }, []);

  // Initial load
  useEffect(() => {
    hasAutoSelectedRef.current = false;
    loadTree(spaceId);
  }, [spaceId, loadTree]);

  // When selected container changes, fetch its details
  useEffect(() => {
    if (selectedContainerId) {
      loadDetail(spaceId, selectedContainerId);
    } else {
      setSelectedDetail(null);
      setSelectedItem(null);
    }
  }, [selectedContainerId, spaceId, loadDetail]);

  const handleSelectContainer = (container: ContainerTreeNode) => {
    if (container.id !== selectedContainerId) {
      setSelectedItem(null);
    }
    setSelectedContainerId(container.id);
  };

  const handleSelectRoot = () => {
    setSelectedItem(null);
    setSelectedContainerId(null);
  };

  // Consistent state refresh without full reload
  const handleRefresh = useCallback(
    async (preserveContainerId?: string) => {
      await loadTree(spaceId);
      const targetId = preserveContainerId || selectedContainerId;
      if (targetId) {
        await loadDetail(spaceId, targetId);
      }
      setActivityRefreshCounter((c) => c + 1);
    },
    [loadTree, loadDetail, spaceId, selectedContainerId]
  );

  const handleCreateRootContainer = async (payload: CreateContainerPayload) => {
    const newContainer = await createContainer(spaceId, payload);
    showToast(`Root container "${payload.name}" created successfully.`, 'success');
    await loadTree(spaceId);
    setSelectedContainerId(newContainer.id);
    await loadDetail(spaceId, newContainer.id);
    setActivityRefreshCounter((c) => c + 1);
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
    <div className="flex flex-col h-screen w-screen overflow-hidden bg-slate-100 dark:bg-slate-950 text-slate-900 dark:text-slate-100 font-sans transition-colors duration-150">
      {/* Top Application Header */}
      <header className="h-14 bg-white dark:bg-slate-900 border-b border-slate-200 dark:border-slate-800 px-6 flex items-center justify-between shrink-0 shadow-xs z-10 transition-colors">
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded-lg bg-blue-600 flex items-center justify-center text-white shadow-xs">
            <Boxes className="w-5 h-5" />
          </div>
          <div>
            <h1 className="text-sm font-bold text-slate-900 dark:text-slate-100 leading-tight">
              Personal Resource Planner
            </h1>
            <p className="text-[11px] text-slate-500 dark:text-slate-400 font-medium">
              Physical Asset & Container Tracking
            </p>
          </div>

          {/* Primary Module Switcher */}
          <div className="ml-4 flex items-center p-0.5 rounded-lg bg-slate-100 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-xs">
            <button
              type="button"
              onClick={() => setActiveModule('inventory')}
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md font-semibold transition-colors ${
                activeModule === 'inventory'
                  ? 'bg-white dark:bg-slate-900 text-blue-600 dark:text-blue-400 shadow-2xs'
                  : 'text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white'
              }`}
            >
              <Boxes className="w-3.5 h-3.5" />
              <span>Lager & Bokser</span>
            </button>
            <button
              type="button"
              onClick={() => setActiveModule('tasks')}
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md font-semibold transition-colors ${
                activeModule === 'tasks'
                  ? 'bg-white dark:bg-slate-900 text-blue-600 dark:text-blue-400 shadow-2xs'
                  : 'text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white'
              }`}
            >
              <ListChecks className="w-3.5 h-3.5" />
              <span>Oppgaver & KCS</span>
            </button>
          </div>
        </div>

        {/* Space & User Status Indicators */}
        <div className="flex items-center gap-3 text-xs">
          {/* Quick Search Button (Ctrl+K) */}
          <button
            onClick={() => setIsGlobalSearchOpen(true)}
            className="flex items-center gap-2 px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/80 hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-500 dark:text-slate-400 hover:text-slate-800 dark:hover:text-slate-200 text-xs transition-all shadow-2xs group"
            title="Global search across all items (Ctrl+K)"
          >
            <Search className="w-3.5 h-3.5 text-slate-400 group-hover:text-slate-600 dark:group-hover:text-slate-300" />
            <span className="hidden sm:inline">Search items...</span>
            <kbd className="hidden sm:inline-flex items-center text-[10px] font-mono px-1.5 py-0.5 rounded bg-white dark:bg-slate-900 text-slate-500 dark:text-slate-400 border border-slate-200 dark:border-slate-700">
              Ctrl K
            </kbd>
          </button>

          {/* Space Info */}
          <div className="flex items-center gap-1.5 px-3 py-1 bg-slate-50 dark:bg-slate-800/80 border border-slate-200 dark:border-slate-700 rounded-lg text-slate-700 dark:text-slate-300">
            <Database className="w-3.5 h-3.5 text-blue-600 dark:text-blue-400" />
            <span className="font-medium">Space:</span>
            <input
              type="text"
              value={spaceId}
              onChange={(e) => setSpaceId(e.target.value)}
              className="font-mono text-[11px] bg-transparent focus:outline-none w-32 truncate text-slate-600 dark:text-slate-300"
              title={spaceId}
            />
          </div>

          {/* User Status */}
          <div className="flex items-center gap-1.5 px-3 py-1 bg-emerald-50 dark:bg-emerald-950/60 border border-emerald-200 dark:border-emerald-800/70 rounded-lg text-emerald-800 dark:text-emerald-300 font-medium">
            <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
            <UserCheck className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400" />
            <span>dev@prp.local</span>
          </div>

          {/* Home Assistant Import Button */}
          <button
            onClick={() => setIsHAImportOpen(true)}
            title="Import Areas & Devices from Home Assistant"
            className="flex items-center gap-1.5 px-2.5 py-1 rounded-lg border border-sky-200 dark:border-sky-800/70 bg-sky-50 dark:bg-sky-950/60 text-sky-700 dark:text-sky-300 hover:bg-sky-100 dark:hover:bg-sky-900/60 font-medium transition-colors"
          >
            <Home className="w-3.5 h-3.5 text-sky-600 dark:text-sky-400" />
            <span>Import HA</span>
          </button>

          {/* Activity Feed Toggle Button */}
          <button
            type="button"
            onClick={() => setIsActivityOpen((prev) => !prev)}
            data-testid="activity-feed-toggle"
            aria-label={isActivityOpen ? 'Hide activity feed' : 'Show activity feed'}
            title={isActivityOpen ? 'Hide activity feed' : 'Show activity feed'}
            className={`flex items-center gap-1.5 px-2.5 py-1 rounded-lg border font-medium transition-colors ${
              isActivityOpen
                ? 'border-blue-200 dark:border-blue-800/80 bg-blue-50 dark:bg-blue-950/60 text-blue-700 dark:text-blue-300'
                : 'border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800'
            }`}
          >
            <Activity className="w-3.5 h-3.5" />
            <span className="hidden md:inline">Activity</span>
          </button>

          {/* Dark Mode Toggle Button */}
          <button
            type="button"
            onClick={() => setIsDarkMode((prev) => !prev)}
            data-testid="theme-toggle"
            aria-label={isDarkMode ? 'Switch to light mode' : 'Switch to dark mode'}
            title={isDarkMode ? 'Switch to light mode' : 'Switch to dark mode'}
            className="p-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 hover:text-slate-900 dark:hover:text-white transition-colors"
          >
            {isDarkMode ? (
              <Sun className="w-3.5 h-3.5 text-amber-400" />
            ) : (
              <Moon className="w-3.5 h-3.5" />
            )}
          </button>

          {/* Refresh Button */}
          <button
            onClick={() => handleRefresh()}
            title="Refresh tree and details"
            className="p-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 hover:text-slate-900 dark:hover:text-white transition-colors"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${isTreeLoading ? 'animate-spin' : ''}`} />
          </button>
        </div>
      </header>

      {/* Global Error Banner */}
      {error && (
        <div
          role="alert"
          className="bg-rose-50 dark:bg-rose-950/70 border-b border-rose-200 dark:border-rose-800 px-6 py-2.5 text-xs text-rose-700 dark:text-rose-300 flex items-center justify-between"
        >
          <div className="flex items-center gap-2">
            <AlertCircle className="w-4 h-4 shrink-0 text-rose-600 dark:text-rose-400" />
            <span>{error}</span>
          </div>
          <button
            onClick={() => setError(null)}
            className="text-rose-500 hover:text-rose-700 dark:text-rose-400 dark:hover:text-rose-200 p-0.5 rounded"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      )}

      {/* Main Multi-Column Layout */}
      <div className="flex-1 flex overflow-hidden">
        {activeModule === 'inventory' ? (
          <>
            {/* Left Sidebar: Container Tree */}
            <aside className="w-72 sm:w-80 bg-white dark:bg-slate-900 border-r border-slate-200 dark:border-slate-800 flex flex-col shrink-0 transition-colors">
              <div className="p-3.5 border-b border-slate-100 dark:border-slate-800 space-y-2.5">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold text-slate-800 dark:text-slate-200 uppercase tracking-wider">
                    Container Tree
                  </span>
                  <button
                    onClick={() => setIsAddRootOpen(true)}
                    className="flex items-center gap-1 text-xs font-semibold px-2.5 py-1 rounded-md bg-blue-50 dark:bg-blue-950/70 text-blue-700 dark:text-blue-300 hover:bg-blue-100 dark:hover:bg-blue-900/60 transition-colors"
                  >
                    <Plus className="w-3.5 h-3.5" />
                    New Root
                  </button>
                </div>

                {/* Quick search input */}
                <div className="relative">
                  <Search className="w-3.5 h-3.5 absolute left-2.5 top-2.5 text-slate-400 dark:text-slate-500" />
                  <input
                    type="text"
                    placeholder="Filter containers..."
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    aria-label="Filter containers in tree"
                    className="w-full pl-8 pr-3 py-1.5 text-xs bg-slate-50 dark:bg-slate-800/80 border border-slate-200 dark:border-slate-700 text-slate-800 dark:text-slate-100 placeholder-slate-400 dark:placeholder-slate-500 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 transition-all"
                  />
                </div>
              </div>

              {/* Tree Scroll Area */}
              <div className="flex-1 overflow-y-auto">
                <ContainerTree
                  tree={filteredTree}
                  selectedContainerId={selectedContainerId}
                  onSelectContainer={handleSelectContainer}
                  onSelectRoot={handleSelectRoot}
                  isLoading={isTreeLoading}
                  activeDrag={activeDrag}
                  allContainers={allContainers}
                  onDragStartEntity={(payload) => setActiveDrag(payload)}
                  onDragEndEntity={() => setActiveDrag(null)}
                  onDropMove={handleDropMove}
                />
              </div>
            </aside>

            {/* Center Main Panel: Container Details & Items */}
            <main className="flex-1 bg-slate-50/70 dark:bg-slate-950 overflow-hidden transition-colors">
              <ContainerDetail
                container={selectedDetail}
                isLoading={isDetailLoading}
                onSelectSubContainer={(id) => {
                  setSelectedItem(null);
                  setSelectedContainerId(id);
                }}
                onRefresh={handleRefresh}
                spaceId={spaceId}
                highlightItemId={highlightItemId}
                selectedItemId={selectedItem?.id || null}
                onSelectItem={(item) => setSelectedItem(item)}
                allContainers={allContainers}
                onShowToast={showToast}
                activeDrag={activeDrag}
                onDragStartEntity={(payload) => setActiveDrag(payload)}
                onDragEndEntity={() => setActiveDrag(null)}
                onDropMove={handleDropMove}
              />
            </main>
          </>
        ) : (
          <main className="flex-1 bg-slate-50/70 dark:bg-slate-950 overflow-hidden transition-colors">
            <TaskBoardView
              spaceId={spaceId}
              onShowToast={showToast}
              onTaskActivity={() => handleRefresh()}
            />
          </main>
        )}

        {/* Right Sidebar: Hierarchical Activity Feed */}
        {isActivityOpen && (
          <ActivityFeed
            spaceId={spaceId}
            selectedContainer={selectedDetail}
            selectedItem={selectedItem}
            onClearSelectedItem={() => setSelectedItem(null)}
            onSelectContainerById={(id) => {
              setSelectedItem(null);
              setSelectedContainerId(id);
            }}
            allContainers={allContainers}
            refreshTrigger={activityRefreshCounter}
          />
        )}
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
