import React, { useEffect, useState, useCallback, useMemo, useRef } from 'react';
import {
  Boxes,
  Plus,
  Search,
  Database,
  UserCheck,
  AlertCircle,
  CheckCircle2,
  X,
  Moon,
  Sun,
  Activity,
  ListChecks,
  Trophy,
  ShoppingCart,
  Utensils,
} from 'lucide-react';
import {
  ContainerTree as ContainerTreeNode,
  ContainerDetail as ContainerDetailType,
  Item,
  ItemSearchResult,
  CreateContainerPayload,
  DragPayload,
  CurrentUser,
  RewardSummary,
  TaskContextFilter,
  ProcurementSummary,
} from './types/domain';
import {
  fetchContainerTree,
  fetchContainerDetail,
  createContainer,
  updateContainer,
  moveItem,
} from './api/containers';
import { fetchCurrentUser } from './api/auth';
import { fetchRewardSummary, seedHouseholdTasks } from './api/tasks';
import { createProcurementItem, fetchProcurementItems } from './api/procurement';
import { fetchFoodOverview } from './api/food';
import { ContainerTree } from './components/ContainerTree';
import { ContainerDetail } from './components/ContainerDetail';
import { ActivityFeed } from './components/ActivityFeed';
import { RewardsPanel } from './components/RewardsPanel';
import { HeaderMoreMenu } from './components/HeaderMoreMenu';
import { AddContainerModal } from './components/AddContainerModal';
import { HAImportModal } from './components/HAImportModal';
import { GlobalSearchModal } from './components/GlobalSearchModal';
import { TaskBoardView } from './components/TaskBoardView';
import { ProcurementView } from './components/ProcurementView';
import { FoodView } from './components/FoodView';
import { ItemTemplatesModal } from './components/ItemTemplatesModal';
import { flattenContainerTree, canDropOnContainer } from './utils/hierarchy';

// Default development Space UUID
const DEFAULT_SPACE_ID = '11111111-1111-1111-1111-111111111111';

const isWideViewport = (): boolean =>
  typeof window !== 'undefined' && window.matchMedia
    ? window.matchMedia('(min-width: 1536px)').matches
    : false;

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
  const [isRewardsOpen, setIsRewardsOpen] = useState<boolean>(() => {
    if (typeof window !== 'undefined') {
      return localStorage.getItem('prp-rewards-open') === 'true';
    }
    return false;
  });
  const [isActivityOpen, setIsActivityOpen] = useState<boolean>(() => {
    if (typeof window !== 'undefined') {
      const rewardsSaved = localStorage.getItem('prp-rewards-open') === 'true';
      if (rewardsSaved && !isWideViewport()) {
        return false;
      }
    }
    return true;
  });
  const [currentUser, setCurrentUser] = useState<CurrentUser | null>(null);
  const [rewardSummary, setRewardSummary] = useState<RewardSummary | null>(null);
  const [isRewardsLoading, setIsRewardsLoading] = useState<boolean>(false);
  const [isSeedingCatalog, setIsSeedingCatalog] = useState<boolean>(false);
  const [activityRefreshCounter, setActivityRefreshCounter] = useState<number>(0);
  const [taskRefreshCounter, setTaskRefreshCounter] = useState<number>(0);
  const hasAutoSelectedRef = useRef<boolean>(false);
  const authRewardsSeqRef = useRef<number>(0);
  const seedingRef = useRef<boolean>(false);
  const pendingSelectItemIdRef = useRef<string | null>(null);
  const highlightTimerRef = useRef<number | null>(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [isTreeLoading, setIsTreeLoading] = useState(false);
  const [isDetailLoading, setIsDetailLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [toast, setToast] = useState<{ message: string; type: 'success' | 'error' } | null>(null);
  const [isAddRootOpen, setIsAddRootOpen] = useState(false);
  const [isHAImportOpen, setIsHAImportOpen] = useState(false);
  const [isGlobalSearchOpen, setIsGlobalSearchOpen] = useState(false);
  const [isTemplatesOpen, setIsTemplatesOpen] = useState(false);
  const [highlightItemId, setHighlightItemId] = useState<string | null>(null);
  const [activeDrag, setActiveDrag] = useState<DragPayload | null>(null);
  const [activeModule, setActiveModule] = useState<'inventory' | 'food' | 'tasks' | 'procurement'>('inventory');
  const [taskContextFilter, setTaskContextFilter] = useState<TaskContextFilter | null>(null);
  const [procurementRefreshCounter, setProcurementRefreshCounter] = useState<number>(0);
  const [procurementSummary, setProcurementSummary] = useState<ProcurementSummary | null>(null);
  const [foodRefreshCounter, setFoodRefreshCounter] = useState<number>(0);
  const [foodAttentionCount, setFoodAttentionCount] = useState<number>(0);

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

  // Persist RewardsPanel toggle state
  useEffect(() => {
    localStorage.setItem('prp-rewards-open', isRewardsOpen ? 'true' : 'false');
  }, [isRewardsOpen]);

  // Keep right drawers mutually exclusive below 2xl (1536px)
  useEffect(() => {
    if (typeof window === 'undefined' || !window.matchMedia) return;
    const mq = window.matchMedia('(min-width: 1536px)');
    const handleViewportChange = (e: MediaQueryListEvent) => {
      if (!e.matches && isRewardsOpen && isActivityOpen) {
        setIsActivityOpen(false);
      }
    };
    mq.addEventListener('change', handleViewportChange);
    return () => mq.removeEventListener('change', handleViewportChange);
  }, [isRewardsOpen, isActivityOpen]);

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

  const triggerItemHighlight = useCallback((itemId: string) => {
    if (highlightTimerRef.current !== null) {
      window.clearTimeout(highlightTimerRef.current);
    }
    setHighlightItemId(itemId);
    highlightTimerRef.current = window.setTimeout(() => {
      setHighlightItemId((curr) => (curr === itemId ? null : curr));
      highlightTimerRef.current = null;
    }, 5000);
  }, []);

  const handleSelectSearchResult = (item: ItemSearchResult) => {
    pendingSelectItemIdRef.current = null;
    setActiveModule('inventory');
    setSelectedContainerId(item.container_id);
    setSelectedItem(item);
    triggerItemHighlight(item.id);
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
    const pendingItemId = pendingSelectItemIdRef.current;
    if (pendingItemId) {
      pendingSelectItemIdRef.current = null;
    }
    setIsDetailLoading(true);
    try {
      const detail = await fetchContainerDetail(currentSpaceId, containerId);
      setSelectedDetail(detail);
      setSelectedItem((prev) => {
        const targetId = pendingItemId || prev?.id;
        if (!targetId) return null;
        return detail.items?.find((i) => i.id === targetId) || null;
      });
    } catch (err: any) {
      console.error(err);
      setSelectedDetail(null);
    } finally {
      setIsDetailLoading(false);
    }
  }, []);

  const handleNavigateToInventory = useCallback(
    (containerId: string, itemId?: string | null) => {
      setActiveModule('inventory');
      if (itemId) {
        pendingSelectItemIdRef.current = itemId;
        triggerItemHighlight(itemId);
      } else {
        pendingSelectItemIdRef.current = null;
        setHighlightItemId(null);
      }

      if (containerId === selectedContainerId) {
        loadDetail(spaceId, containerId);
      } else {
        setSelectedItem(null);
        setSelectedContainerId(containerId);
      }
    },
    [selectedContainerId, spaceId, loadDetail, triggerItemHighlight]
  );

  const handleNavigateToTasks = useCallback((filter?: TaskContextFilter) => {
    setTaskContextFilter(filter || null);
    setActiveModule('tasks');
  }, []);

  const loadProcurementSummary = useCallback(async (targetSpaceId: string) => {
    const trimmed = targetSpaceId.trim();
    if (!trimmed) {
      setProcurementSummary(null);
      return;
    }
    try {
      const res = await fetchProcurementItems(trimmed, { activeOnly: true });
      setProcurementSummary(res.summary);
    } catch {
      // ignore non-critical badge refresh errors
    }
  }, []);

  const loadFoodAttention = useCallback(async (targetSpaceId: string) => {
    const trimmed = targetSpaceId.trim();
    if (!trimmed) {
      setFoodAttentionCount(0);
      return;
    }
    try {
      const ov = await fetchFoodOverview(trimmed);
      setFoodAttentionCount((ov.summary?.overdue_count || 0) + (ov.summary?.critical_count || 0));
    } catch {
      // ignore non-critical badge refresh errors
    }
  }, []);

  // Load authenticated user & rewards summary for the active space
  const loadAuthAndRewards = useCallback(async (targetSpaceId: string) => {
    const trimmed = targetSpaceId.trim();
    const seq = ++authRewardsSeqRef.current;
    if (!trimmed) {
      setCurrentUser(null);
      setRewardSummary(null);
      return;
    }

    setIsRewardsLoading(true);
    try {
      const [userRes, rewardsRes] = await Promise.all([
        fetchCurrentUser(trimmed).catch(() => null),
        fetchRewardSummary(trimmed).catch(() => null),
      ]);
      if (seq !== authRewardsSeqRef.current) return;
      setCurrentUser(userRes);
      setRewardSummary(rewardsRes);
    } finally {
      if (seq === authRewardsSeqRef.current) {
        setIsRewardsLoading(false);
      }
    }
  }, []);

  const loadRewards = useCallback(async (targetSpaceId: string) => {
    const trimmed = targetSpaceId.trim();
    if (!trimmed) return;
    const seq = ++authRewardsSeqRef.current;
    setIsRewardsLoading(true);
    try {
      const rewardsRes = await fetchRewardSummary(trimmed);
      if (seq !== authRewardsSeqRef.current) return;
      setRewardSummary(rewardsRes);
    } catch (err) {
      console.error(err);
    } finally {
      if (seq === authRewardsSeqRef.current) {
        setIsRewardsLoading(false);
      }
    }
  }, []);

  // Initial load
  useEffect(() => {
    hasAutoSelectedRef.current = false;
    loadTree(spaceId);
  }, [spaceId, loadTree]);

  // Clear and reload auth + rewards when spaceId changes
  useEffect(() => {
    setCurrentUser(null);
    setRewardSummary(null);
    setProcurementSummary(null);
    setFoodAttentionCount(0);
    setTaskContextFilter(null);
    pendingSelectItemIdRef.current = null;
    loadAuthAndRewards(spaceId);
    loadProcurementSummary(spaceId);
    loadFoodAttention(spaceId);
  }, [spaceId, loadAuthAndRewards, loadProcurementSummary, loadFoodAttention]);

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

  // Global refresh without full page reload (keeps active module and selections)
  const handleRefresh = useCallback(
    async (preserveContainerId?: string) => {
      const targetId = preserveContainerId || selectedContainerId;
      await Promise.all([
        loadTree(spaceId),
        targetId ? loadDetail(spaceId, targetId) : Promise.resolve(),
        loadRewards(spaceId),
        loadProcurementSummary(spaceId),
        loadFoodAttention(spaceId),
      ]);
      setActivityRefreshCounter((c) => c + 1);
      setTaskRefreshCounter((c) => c + 1);
      setProcurementRefreshCounter((c) => c + 1);
      setFoodRefreshCounter((c) => c + 1);
    },
    [loadTree, loadDetail, loadRewards, loadProcurementSummary, loadFoodAttention, spaceId, selectedContainerId]
  );

  // Refresh triggered by TaskBoardView mutations (avoids re-triggering TaskBoardView's own loadAll)
  const handleTaskActivity = useCallback(async () => {
    await Promise.all([
      loadTree(spaceId),
      selectedContainerId ? loadDetail(spaceId, selectedContainerId) : Promise.resolve(),
      loadRewards(spaceId),
      loadProcurementSummary(spaceId),
      loadFoodAttention(spaceId),
    ]);
    setActivityRefreshCounter((c) => c + 1);
    setProcurementRefreshCounter((c) => c + 1);
    setFoodRefreshCounter((c) => c + 1);
  }, [loadTree, loadDetail, loadRewards, loadProcurementSummary, loadFoodAttention, spaceId, selectedContainerId]);

  const handleProcurementActivity = useCallback(async () => {
    await Promise.all([
      loadTree(spaceId),
      selectedContainerId ? loadDetail(spaceId, selectedContainerId) : Promise.resolve(),
      loadProcurementSummary(spaceId),
      loadFoodAttention(spaceId),
    ]);
    setActivityRefreshCounter((c) => c + 1);
    setTaskRefreshCounter((c) => c + 1);
    setFoodRefreshCounter((c) => c + 1);
  }, [loadTree, loadDetail, loadProcurementSummary, loadFoodAttention, spaceId, selectedContainerId]);

  const handleFoodActivity = useCallback(async () => {
    await Promise.all([
      loadTree(spaceId),
      selectedContainerId ? loadDetail(spaceId, selectedContainerId) : Promise.resolve(),
      loadProcurementSummary(spaceId),
      loadFoodAttention(spaceId),
    ]);
    setActivityRefreshCounter((c) => c + 1);
    setTaskRefreshCounter((c) => c + 1);
    setProcurementRefreshCounter((c) => c + 1);
  }, [loadTree, loadDetail, loadProcurementSummary, loadFoodAttention, spaceId, selectedContainerId]);

  const handleRewardRedeemed = useCallback(async () => {
    await loadRewards(spaceId);
    setActivityRefreshCounter((c) => c + 1);
  }, [loadRewards, spaceId]);

  const handleSeedCatalog = useCallback(async () => {
    if (seedingRef.current) return;
    seedingRef.current = true;
    setIsSeedingCatalog(true);
    try {
      const stats = await seedHouseholdTasks(spaceId);
      showToast(
        `Katalog synkronisert: ${stats.created_definitions} nye maler, ${stats.created_follow_up_rules} kjeder.`,
        'success'
      );
      await handleRefresh();
    } catch (err: any) {
      showToast(err.message || 'Kunne ikke seede katalog', 'error');
    } finally {
      seedingRef.current = false;
      setIsSeedingCatalog(false);
    }
  }, [spaceId, showToast, handleRefresh]);

  const handleToggleRewards = useCallback(() => {
    const next = !isRewardsOpen;
    setIsRewardsOpen(next);
    if (next && !isWideViewport()) {
      setIsActivityOpen(false);
    }
  }, [isRewardsOpen]);

  const handleToggleActivity = useCallback(() => {
    const next = !isActivityOpen;
    setIsActivityOpen(next);
    if (next && !isWideViewport()) {
      setIsRewardsOpen(false);
    }
  }, [isActivityOpen]);

  const currentUserBalance = useMemo(() => {
    if (!rewardSummary?.members?.length) return 0;
    if (currentUser?.actor_id) {
      const byId = rewardSummary.members.find((m) => m.member_id === currentUser.actor_id);
      if (byId) return byId.balance;
    }
    if (currentUser?.email) {
      const byEmail = rewardSummary.members.find((m) => m.email === currentUser.email);
      if (byEmail) return byEmail.balance;
    }
    if (rewardSummary.members.length === 1) {
      return rewardSummary.members[0].balance;
    }
    return 0;
  }, [rewardSummary, currentUser]);

  const canWrite = currentUser ? currentUser.capabilities.includes('space:write') : true;
  const canImportHA = currentUser ? currentUser.capabilities.includes('space:import') : true;

  const activeProcurementCount = useMemo(() => {
    if (!procurementSummary) return 0;
    return (
      procurementSummary.suggested_count +
      procurementSummary.planned_count +
      procurementSummary.in_cart_count
    );
  }, [procurementSummary]);

  const handleAddToProcurement = useCallback(
    async (item: Item) => {
      try {
        await createProcurementItem(spaceId, {
          title: item.name,
          unit: item.unit || 'pcs',
          quantity: 1,
          status: 'PLANNED',
          source: 'MANUAL',
          linked_item_id: item.id,
          preferred_container_id: item.container_id,
        });
        showToast(`"${item.name}" lagt til på handlelisten.`, 'success');
        await loadProcurementSummary(spaceId);
        setProcurementRefreshCounter((c) => c + 1);
        setActivityRefreshCounter((c) => c + 1);
      } catch (err: any) {
        showToast(err.message || 'Kunne ikke legge til på handleliste', 'error');
      }
    },
    [spaceId, showToast, loadProcurementSummary]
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
      <header className="h-14 bg-white dark:bg-slate-900 border-b border-slate-200 dark:border-slate-800 px-4 2xl:px-6 flex items-center justify-between gap-3 shrink-0 shadow-xs z-10 transition-colors">
        <div className="flex items-center gap-2.5 2xl:gap-3 min-w-0">
          <div className="w-8 h-8 rounded-lg bg-blue-600 flex items-center justify-center text-white shadow-xs shrink-0">
            <Boxes className="w-5 h-5" />
          </div>
          <div className="hidden 2xl:block shrink-0">
            <h1 className="text-sm font-bold text-slate-900 dark:text-slate-100 leading-tight whitespace-nowrap">
              Personal Resource Planner
            </h1>
            <p className="text-[11px] text-slate-500 dark:text-slate-400 font-medium whitespace-nowrap">
              Physical Asset &amp; Container Tracking
            </p>
          </div>

          {/* Primary Module Switcher (Desktop/Tablet) */}
          <div
            data-testid="module-switcher"
            className="hidden md:flex ml-1 2xl:ml-3 items-center p-0.5 rounded-lg bg-slate-100 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-xs shrink-0"
          >
            <button
              type="button"
              onClick={() => setActiveModule('inventory')}
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md font-semibold whitespace-nowrap transition-colors ${
                activeModule === 'inventory'
                  ? 'bg-white dark:bg-slate-900 text-blue-600 dark:text-blue-400 shadow-2xs'
                  : 'text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white'
              }`}
            >
              <Boxes className="w-3.5 h-3.5 shrink-0" />
              <span>Lager &amp; Bokser</span>
            </button>
            <button
              type="button"
              data-testid="module-tab-food"
              onClick={() => setActiveModule('food')}
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md font-semibold whitespace-nowrap transition-colors ${
                activeModule === 'food'
                  ? 'bg-white dark:bg-slate-900 text-lime-600 dark:text-lime-400 shadow-2xs'
                  : 'text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white'
              }`}
            >
              <Utensils className="w-3.5 h-3.5 shrink-0" />
              <span>Mat &amp; Holdbarhet</span>
              {foodAttentionCount > 0 && (
                <span
                  data-testid="food-badge-count"
                  className="text-[10px] font-bold px-1.5 py-0.2 rounded-full bg-amber-100 dark:bg-amber-950/80 text-amber-800 dark:text-amber-300"
                >
                  {foodAttentionCount}
                </span>
              )}
            </button>
            <button
              type="button"
              onClick={() => setActiveModule('tasks')}
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md font-semibold whitespace-nowrap transition-colors ${
                activeModule === 'tasks'
                  ? 'bg-white dark:bg-slate-900 text-blue-600 dark:text-blue-400 shadow-2xs'
                  : 'text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white'
              }`}
            >
              <ListChecks className="w-3.5 h-3.5 shrink-0" />
              <span>Oppgaver &amp; KCS</span>
            </button>
            <button
              type="button"
              data-testid="module-tab-procurement"
              onClick={() => setActiveModule('procurement')}
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md font-semibold whitespace-nowrap transition-colors ${
                activeModule === 'procurement'
                  ? 'bg-white dark:bg-slate-900 text-emerald-600 dark:text-emerald-400 shadow-2xs'
                  : 'text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white'
              }`}
            >
              <ShoppingCart className="w-3.5 h-3.5 shrink-0" />
              <span>Handleliste</span>
              {activeProcurementCount > 0 && (
                <span
                  data-testid="procurement-badge-count"
                  className="text-[10px] font-bold px-1.5 py-0.2 rounded-full bg-emerald-100 dark:bg-emerald-950/80 text-emerald-700 dark:text-emerald-300"
                >
                  {activeProcurementCount}
                </span>
              )}
            </button>
          </div>
        </div>

        {/* Space & User Status Indicators */}
        <div data-testid="header-right-controls" className="flex items-center gap-2 2xl:gap-2.5 text-xs shrink-0">
          {/* Quick Search Button (Ctrl+K) */}
          <button
            onClick={() => setIsGlobalSearchOpen(true)}
            className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/80 hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-500 dark:text-slate-400 hover:text-slate-800 dark:hover:text-slate-200 text-xs whitespace-nowrap shrink-0 transition-all shadow-2xs group"
            title="Global search across all items (Ctrl+K)"
          >
            <Search className="w-3.5 h-3.5 text-slate-400 group-hover:text-slate-600 dark:group-hover:text-slate-300 shrink-0" />
            <span className="hidden 2xl:inline">Search items...</span>
            <kbd className="hidden sm:inline-flex items-center text-[10px] font-mono px-1.5 py-0.5 rounded bg-white dark:bg-slate-900 text-slate-500 dark:text-slate-400 border border-slate-200 dark:border-slate-700">
              Ctrl K
            </kbd>
          </button>

          {/* Space Info */}
          <div className="flex items-center gap-1.5 px-2.5 py-1 bg-slate-50 dark:bg-slate-800/80 border border-slate-200 dark:border-slate-700 rounded-lg text-slate-700 dark:text-slate-300 shrink-0">
            <Database className="w-3.5 h-3.5 text-blue-600 dark:text-blue-400 shrink-0" />
            <span className="hidden 2xl:inline font-medium whitespace-nowrap">Space:</span>
            <input
              type="text"
              value={spaceId}
              onChange={(e) => setSpaceId(e.target.value)}
              className="font-mono text-[11px] bg-transparent focus:outline-none w-24 2xl:w-32 truncate text-slate-600 dark:text-slate-300"
              title={`Space: ${spaceId}`}
            />
          </div>

          {/* User Status */}
          <div
            data-testid="current-user-badge"
            title={currentUser ? `${currentUser.email} (${currentUser.role})` : 'Innlogget bruker'}
            className="flex items-center gap-1.5 px-2.5 py-1 bg-emerald-50 dark:bg-emerald-950/60 border border-emerald-200 dark:border-emerald-800/70 rounded-lg text-emerald-800 dark:text-emerald-300 font-medium whitespace-nowrap shrink-0"
          >
            <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse shrink-0" />
            <UserCheck className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400 shrink-0" />
            <span className="max-w-[150px] 2xl:max-w-[200px] truncate">{currentUser?.email || 'dev@prp.local'}</span>
          </div>

          {/* Rewards Ledger Toggle Button (immediately behind logged-in user) */}
          <button
            type="button"
            onClick={handleToggleRewards}
            data-testid="rewards-panel-toggle"
            aria-pressed={isRewardsOpen}
            aria-expanded={isRewardsOpen}
            aria-label={isRewardsOpen ? 'Skjul poengoversikt' : 'Vis poengoversikt'}
            title={isRewardsOpen ? 'Skjul poengoversikt' : 'Vis poengoversikt'}
            className={`flex items-center gap-1.5 px-2.5 py-1 rounded-lg border font-semibold whitespace-nowrap shrink-0 transition-colors ${
              isRewardsOpen
                ? 'border-amber-300 dark:border-amber-700 bg-amber-50 dark:bg-amber-950/60 text-amber-800 dark:text-amber-300'
                : 'border-amber-200/80 dark:border-amber-800/60 bg-amber-50/50 dark:bg-amber-950/30 text-amber-700 dark:text-amber-300 hover:bg-amber-100/70 dark:hover:bg-amber-900/50'
            }`}
          >
            <Trophy className="w-3.5 h-3.5 text-amber-500 dark:text-amber-400 shrink-0" />
            <span>{isRewardsLoading && !rewardSummary ? '… p' : `${currentUserBalance} p`}</span>
          </button>

          {/* Activity Feed Toggle Button */}
          <button
            type="button"
            onClick={handleToggleActivity}
            data-testid="activity-feed-toggle"
            aria-pressed={isActivityOpen}
            aria-expanded={isActivityOpen}
            aria-label={isActivityOpen ? 'Hide activity feed' : 'Show activity feed'}
            title={isActivityOpen ? 'Hide activity feed' : 'Show activity feed'}
            className={`flex items-center gap-1.5 px-2.5 py-1 rounded-lg border font-medium whitespace-nowrap shrink-0 transition-colors ${
              isActivityOpen
                ? 'border-blue-200 dark:border-blue-800/80 bg-blue-50 dark:bg-blue-950/60 text-blue-700 dark:text-blue-300'
                : 'border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800'
            }`}
          >
            <Activity className="w-3.5 h-3.5 shrink-0" />
            <span className="hidden xl:inline">Activity</span>
          </button>

          {/* Dark Mode Toggle Button */}
          <button
            type="button"
            onClick={() => setIsDarkMode((prev) => !prev)}
            data-testid="theme-toggle"
            aria-label={isDarkMode ? 'Switch to light mode' : 'Switch to dark mode'}
            title={isDarkMode ? 'Switch to light mode' : 'Switch to dark mode'}
            className="p-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 hover:text-slate-900 dark:hover:text-white shrink-0 transition-colors"
          >
            {isDarkMode ? (
              <Sun className="w-3.5 h-3.5 text-amber-400" />
            ) : (
              <Moon className="w-3.5 h-3.5" />
            )}
          </button>

          {/* More Menu (last item in header) */}
          <HeaderMoreMenu
            canImportHA={canImportHA}
            canSeedCatalog={canWrite}
            isRefreshing={isTreeLoading || isRewardsLoading}
            isSeeding={isSeedingCatalog}
            onRefreshAll={() => handleRefresh()}
            onOpenHAImport={() => setIsHAImportOpen(true)}
            onSeedCatalog={handleSeedCatalog}
            onOpenItemTemplates={() => setIsTemplatesOpen(true)}
          />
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
                members={rewardSummary?.members || []}
                taskRefreshTrigger={taskRefreshCounter}
                onTaskActivity={handleTaskActivity}
                onNavigateToTasks={handleNavigateToTasks}
                onAddToProcurement={canWrite ? handleAddToProcurement : undefined}
                onOpenTemplatesModal={() => setIsTemplatesOpen(true)}
                onTemplateChanged={() => setActivityRefreshCounter((c) => c + 1)}
              />
            </main>
          </>
        ) : activeModule === 'food' ? (
          <main className="flex-1 bg-slate-50/70 dark:bg-slate-950 overflow-hidden transition-colors">
            <FoodView
              spaceId={spaceId}
              allContainers={allContainers}
              canWrite={canWrite}
              refreshTrigger={foodRefreshCounter}
              selectedItemId={selectedItem?.id || null}
              onSelectItem={(item) => setSelectedItem(item)}
              onShowToast={showToast}
              onFoodActivity={handleFoodActivity}
              onAddToProcurement={canWrite ? handleAddToProcurement : undefined}
              onOpenTemplatesModal={() => setIsTemplatesOpen(true)}
              onRefreshTree={() => loadTree(spaceId)}
            />
          </main>
        ) : activeModule === 'tasks' ? (
          <main className="flex-1 bg-slate-50/70 dark:bg-slate-950 overflow-hidden transition-colors">
            <TaskBoardView
              spaceId={spaceId}
              members={rewardSummary?.members || []}
              refreshTrigger={taskRefreshCounter}
              onShowToast={showToast}
              onTaskActivity={handleTaskActivity}
              contextFilter={taskContextFilter}
              onClearContextFilter={() => setTaskContextFilter(null)}
              onNavigateToInventory={handleNavigateToInventory}
            />
          </main>
        ) : (
          <main className="flex-1 bg-slate-50/70 dark:bg-slate-950 overflow-hidden transition-colors">
            <ProcurementView
              spaceId={spaceId}
              allContainers={allContainers}
              canWrite={canWrite}
              refreshTrigger={procurementRefreshCounter}
              onShowToast={showToast}
              onProcurementActivity={handleProcurementActivity}
              onSummaryChange={setProcurementSummary}
            />
          </main>
        )}

        {/* Right Sidebar: Global Toggleable Poengoversikt (RewardLedger) */}
        {isRewardsOpen && (
          <RewardsPanel
            spaceId={spaceId}
            rewardSummary={rewardSummary}
            currentUser={currentUser}
            isLoading={isRewardsLoading}
            canRedeem={canWrite}
            onRefresh={() => loadRewards(spaceId)}
            onClose={() => setIsRewardsOpen(false)}
            onShowToast={showToast}
            onRewardRedeemed={handleRewardRedeemed}
          />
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

      {/* Mobile Bottom Navigation Bar (1-handed switching on small viewports) */}
      <nav
        aria-label="Mobilnavigasjon"
        data-testid="mobile-bottom-nav"
        className="md:hidden shrink-0 bg-white dark:bg-slate-900 border-t border-slate-200 dark:border-slate-800 grid grid-cols-4 text-[11px] font-semibold z-20"
      >
        <button
          type="button"
          onClick={() => setActiveModule('inventory')}
          className={`flex flex-col items-center justify-center gap-0.5 py-2.5 transition-colors ${
            activeModule === 'inventory'
              ? 'text-blue-600 dark:text-blue-400 bg-blue-50/50 dark:bg-blue-950/30'
              : 'text-slate-500 dark:text-slate-400'
          }`}
        >
          <Boxes className="w-4 h-4" />
          <span>Lager</span>
        </button>
        <button
          type="button"
          data-testid="mobile-tab-food"
          onClick={() => setActiveModule('food')}
          className={`relative flex flex-col items-center justify-center gap-0.5 py-2.5 transition-colors ${
            activeModule === 'food'
              ? 'text-lime-600 dark:text-lime-400 bg-lime-50/50 dark:bg-lime-950/30'
              : 'text-slate-500 dark:text-slate-400'
          }`}
        >
          <div className="relative">
            <Utensils className="w-4 h-4" />
            {foodAttentionCount > 0 && (
              <span className="absolute -top-1.5 -right-2.5 px-1 min-w-[16px] text-center text-[9px] font-bold rounded-full bg-amber-600 text-white">
                {foodAttentionCount}
              </span>
            )}
          </div>
          <span>Mat</span>
        </button>
        <button
          type="button"
          onClick={() => setActiveModule('tasks')}
          className={`flex flex-col items-center justify-center gap-0.5 py-2.5 transition-colors ${
            activeModule === 'tasks'
              ? 'text-blue-600 dark:text-blue-400 bg-blue-50/50 dark:bg-blue-950/30'
              : 'text-slate-500 dark:text-slate-400'
          }`}
        >
          <ListChecks className="w-4 h-4" />
          <span>Oppgaver</span>
        </button>
        <button
          type="button"
          data-testid="mobile-tab-procurement"
          onClick={() => setActiveModule('procurement')}
          className={`relative flex flex-col items-center justify-center gap-0.5 py-2.5 transition-colors ${
            activeModule === 'procurement'
              ? 'text-emerald-600 dark:text-emerald-400 bg-emerald-50/50 dark:bg-emerald-950/30'
              : 'text-slate-500 dark:text-slate-400'
          }`}
        >
          <div className="relative">
            <ShoppingCart className="w-4 h-4" />
            {activeProcurementCount > 0 && (
              <span className="absolute -top-1.5 -right-2.5 px-1 min-w-[16px] text-center text-[9px] font-bold rounded-full bg-emerald-600 text-white">
                {activeProcurementCount}
              </span>
            )}
          </div>
          <span>Handleliste</span>
        </button>
      </nav>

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

      {/* Reusable Item Templates / Blueprints Modal (PRP-CAP-021) */}
      <ItemTemplatesModal
        isOpen={isTemplatesOpen}
        spaceId={spaceId}
        allContainers={allContainers}
        canWrite={canWrite}
        onClose={() => setIsTemplatesOpen(false)}
        onShowToast={showToast}
        onTemplatesChanged={() => setActivityRefreshCounter((c) => c + 1)}
      />
    </div>
  );
};

export default App;
