import React, { useEffect, useState, useCallback, useMemo, useRef } from 'react';
import {
  Boxes,
  Plus,
  Search,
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
  Home,
  MapPin,
  ChevronDown,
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
  SpaceSummary,
} from './types/domain';
import {
  fetchContainerTree,
  fetchContainerDetail,
  createContainer,
  updateContainer,
  moveItem,
} from './api/containers';
import { fetchCurrentUser } from './api/auth';
import { fetchUserSpaces, createSpace } from './api/spaces';
import { fetchRewardSummary, seedHouseholdTasks } from './api/tasks';
import { createProcurementItem, fetchProcurementItems } from './api/procurement';
import { bootstrapKitchenLocations, fetchFoodOverview } from './api/food';
import { seedStarterRecipes } from './api/recipes';
import { ContainerTree } from './components/ContainerTree';
import { ContainerDetail } from './components/ContainerDetail';
import { ActivityFeed } from './components/ActivityFeed';
import { RewardsPanel } from './components/RewardsPanel';
import { HeaderMoreMenu } from './components/HeaderMoreMenu';
import { SpaceSwitcher } from './components/SpaceSwitcher';
import { CreateSpaceModal } from './components/CreateSpaceModal';
import { TodayView, AppModule } from './components/TodayView';
import { AddContainerModal } from './components/AddContainerModal';
import { HAImportModal } from './components/HAImportModal';
import { GlobalSearchModal } from './components/GlobalSearchModal';
import { TaskBoardView } from './components/TaskBoardView';
import { ProcurementView } from './components/ProcurementView';
import { FoodView } from './components/FoodView';
import { ItemTemplatesModal } from './components/ItemTemplatesModal';
import { flattenContainerTree, canDropOnContainer } from './utils/hierarchy';
import { useI18n } from './i18n/I18nContext';

const DEFAULT_SPACE_ID = '11111111-1111-1111-1111-111111111111';

const isWideViewport = (): boolean =>
  typeof window !== 'undefined' && window.matchMedia
    ? window.matchMedia('(min-width: 1536px)').matches
    : false;

function readInitialModule(): AppModule {
  if (typeof window !== 'undefined') {
    const params = new URLSearchParams(window.location.search);
    const mod = params.get('module');
    if (
      mod === 'today' ||
      mod === 'inventory' ||
      mod === 'food' ||
      mod === 'tasks' ||
      mod === 'procurement'
    ) {
      return mod;
    }
  }
  return 'today';
}

export const App: React.FC = () => {
  const { t } = useI18n();

  const [spaceId, setSpaceId] = useState<string>(() => {
    if (typeof window !== 'undefined') {
      const params = new URLSearchParams(window.location.search);
      return params.get('space_id') || params.get('space') || DEFAULT_SPACE_ID;
    }
    return DEFAULT_SPACE_ID;
  });
  const [spaces, setSpaces] = useState<SpaceSummary[]>([]);
  const [isCreateSpaceOpen, setIsCreateSpaceOpen] = useState(false);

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

  // ActivityFeed closed by default so workspace opens calm (PRP-UX-003)
  const [isActivityOpen, setIsActivityOpen] = useState<boolean>(() => {
    if (typeof window !== 'undefined') {
      const saved = localStorage.getItem('prp-activity-open');
      if (saved === 'true') {
        const rewardsSaved = localStorage.getItem('prp-rewards-open') === 'true';
        if (rewardsSaved && !isWideViewport()) {
          return false;
        }
        return true;
      }
    }
    return false;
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
  const activeSpaceIdRef = useRef<string>(spaceId);
  const [searchQuery, setSearchQuery] = useState('');
  const [isTreeLoading, setIsTreeLoading] = useState(false);
  const [isDetailLoading, setIsDetailLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [toast, setToast] = useState<{ message: string; type: 'success' | 'error' } | null>(null);
  const [isAddRootOpen, setIsAddRootOpen] = useState(false);
  const [isMobileTreeOpen, setIsMobileTreeOpen] = useState(false);
  const [isHAImportOpen, setIsHAImportOpen] = useState(false);
  const [isGlobalSearchOpen, setIsGlobalSearchOpen] = useState(false);
  const [isTemplatesOpen, setIsTemplatesOpen] = useState(false);
  const [highlightItemId, setHighlightItemId] = useState<string | null>(null);
  const [activeDrag, setActiveDrag] = useState<DragPayload | null>(null);
  const [activeModule, setActiveModule] = useState<AppModule>(readInitialModule);
  const [taskContextFilter, setTaskContextFilter] = useState<TaskContextFilter | null>(null);
  const [procurementRefreshCounter, setProcurementRefreshCounter] = useState<number>(0);
  const [procurementSummary, setProcurementSummary] = useState<ProcurementSummary | null>(null);
  const [foodRefreshCounter, setFoodRefreshCounter] = useState<number>(0);
  const [foodAttentionCount, setFoodAttentionCount] = useState<number>(0);

  useEffect(() => {
    const root = document.documentElement;
    if (isDarkMode) {
      root.classList.add('dark');
    } else {
      root.classList.remove('dark');
    }
    localStorage.setItem('prp-theme', isDarkMode ? 'dark' : 'light');
  }, [isDarkMode]);

  useEffect(() => {
    localStorage.setItem('prp-rewards-open', isRewardsOpen ? 'true' : 'false');
  }, [isRewardsOpen]);

  useEffect(() => {
    localStorage.setItem('prp-activity-open', isActivityOpen ? 'true' : 'false');
  }, [isActivityOpen]);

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

  useEffect(() => {
    if (toast) {
      const timer = setTimeout(() => setToast(null), 4000);
      return () => clearTimeout(timer);
    }
  }, [toast]);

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

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setIsGlobalSearchOpen((prev) => !prev);
      } else if (e.key === 'Escape' && isMobileTreeOpen) {
        setIsMobileTreeOpen(false);
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isMobileTreeOpen]);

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

  const loadSpaces = useCallback(async (targetSpaceId: string) => {
    try {
      const list = await fetchUserSpaces(targetSpaceId);
      setSpaces(list);
    } catch {
      // non-critical if spaces endpoint unavailable
    }
  }, []);

  const loadTree = useCallback(
    async (currentSpaceId: string) => {
      setIsTreeLoading(true);
      setError(null);
      try {
        const data = await fetchContainerTree(currentSpaceId);
        setTree(data);

        if (data.length > 0 && !selectedContainerId && !hasAutoSelectedRef.current) {
          hasAutoSelectedRef.current = true;
          setSelectedContainerId(data[0].id);
        } else if (data.length === 0) {
          setSelectedContainerId(null);
          setSelectedDetail(null);
        }
      } catch (err: any) {
        setError(err.message || 'Failed to load container tree. Ensure the Flask server is running.');
      } finally {
        setIsTreeLoading(false);
      }
    },
    [selectedContainerId]
  );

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

  useEffect(() => {
    hasAutoSelectedRef.current = false;
    loadTree(spaceId);
  }, [spaceId, loadTree]);

  useEffect(() => {
    setCurrentUser(null);
    setRewardSummary(null);
    setProcurementSummary(null);
    setFoodAttentionCount(0);
    setTaskContextFilter(null);
    setSelectedContainerId(null);
    setSelectedDetail(null);
    setSelectedItem(null);
    pendingSelectItemIdRef.current = null;
    loadAuthAndRewards(spaceId);
    loadSpaces(spaceId);
    loadProcurementSummary(spaceId);
    loadFoodAttention(spaceId);
  }, [spaceId, loadAuthAndRewards, loadSpaces, loadProcurementSummary, loadFoodAttention]);

  useEffect(() => {
    if (activeSpaceIdRef.current !== spaceId) {
      activeSpaceIdRef.current = spaceId;
      return;
    }
    if (selectedContainerId) {
      loadDetail(spaceId, selectedContainerId);
    } else {
      setSelectedDetail(null);
      setSelectedItem(null);
    }
  }, [selectedContainerId, spaceId, loadDetail]);

  const handleSelectSpace = useCallback(
    (nextId: string) => {
      const cleaned = nextId.trim();
      if (!cleaned || cleaned === spaceId) return;
      setSelectedContainerId(null);
      setSelectedDetail(null);
      setSelectedItem(null);
      setSpaceId(cleaned);
      if (typeof window !== 'undefined') {
        const url = new URL(window.location.href);
        url.searchParams.set('space_id', cleaned);
        window.history.replaceState({}, '', url.toString());
      }
      const match = spaces.find((s) => s.id === cleaned);
      showToast(`${t.spaces.spaceSwitchedToast}: ${match ? match.name : cleaned}`, 'success');
    },
    [spaceId, spaces, showToast, t.spaces.spaceSwitchedToast]
  );

  const handleCreateSpace = useCallback(
    async (name: string) => {
      try {
        const created = await createSpace(name, spaceId);
        await loadSpaces(created.id);
        setSelectedContainerId(null);
        setSelectedDetail(null);
        setSelectedItem(null);
        setSpaceId(created.id);
        setActiveModule('today');
        if (typeof window !== 'undefined') {
          const url = new URL(window.location.href);
          url.searchParams.set('space_id', created.id);
          window.history.replaceState({}, '', url.toString());
        }
        showToast(`${t.spaces.spaceCreatedToast}: "${created.name}"`, 'success');
      } catch (err: any) {
        showToast(err.message || t.spaces.createFailed, 'error');
        throw err;
      }
    },
    [spaceId, loadSpaces, showToast, t.spaces.spaceCreatedToast, t.spaces.createFailed]
  );

  const handleSelectContainer = (container: ContainerTreeNode) => {
    if (container.id !== selectedContainerId) {
      setSelectedItem(null);
    }
    setSelectedContainerId(container.id);
    setIsMobileTreeOpen(false);
  };

  const handleSelectRoot = () => {
    setSelectedItem(null);
    setSelectedContainerId(null);
    setIsMobileTreeOpen(false);
  };

  const handleRefresh = useCallback(
    async (preserveContainerId?: string) => {
      const targetId = preserveContainerId || selectedContainerId;
      await Promise.all([
        loadTree(spaceId),
        loadSpaces(spaceId),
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
    [
      loadTree,
      loadSpaces,
      loadDetail,
      loadRewards,
      loadProcurementSummary,
      loadFoodAttention,
      spaceId,
      selectedContainerId,
    ]
  );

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
      loadSpaces(spaceId),
      selectedContainerId ? loadDetail(spaceId, selectedContainerId) : Promise.resolve(),
      loadProcurementSummary(spaceId),
      loadFoodAttention(spaceId),
    ]);
    setActivityRefreshCounter((c) => c + 1);
    setTaskRefreshCounter((c) => c + 1);
    setFoodRefreshCounter((c) => c + 1);
  }, [loadTree, loadSpaces, loadDetail, loadProcurementSummary, loadFoodAttention, spaceId, selectedContainerId]);

  const handleFoodActivity = useCallback(async () => {
    await Promise.all([
      loadTree(spaceId),
      loadSpaces(spaceId),
      selectedContainerId ? loadDetail(spaceId, selectedContainerId) : Promise.resolve(),
      loadProcurementSummary(spaceId),
      loadFoodAttention(spaceId),
    ]);
    setActivityRefreshCounter((c) => c + 1);
    setTaskRefreshCounter((c) => c + 1);
    setProcurementRefreshCounter((c) => c + 1);
  }, [loadTree, loadSpaces, loadDetail, loadProcurementSummary, loadFoodAttention, spaceId, selectedContainerId]);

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
        `${t.onboarding.tasksSeededToast} (+${stats.created_definitions}, +${stats.created_follow_up_rules})`,
        'success'
      );
      await handleRefresh();
    } catch (err: any) {
      showToast(err.message || 'Seed failed', 'error');
    } finally {
      seedingRef.current = false;
      setIsSeedingCatalog(false);
    }
  }, [spaceId, showToast, handleRefresh, t.onboarding.tasksSeededToast]);

  const handleSeedKitchenStarter = useCallback(async () => {
    try {
      await bootstrapKitchenLocations(spaceId, true);
      showToast(t.onboarding.kitchenSeededToast, 'success');
      await handleRefresh();
    } catch (err: any) {
      showToast(err.message || 'Failed to prepare kitchen', 'error');
    }
  }, [spaceId, showToast, handleRefresh, t.onboarding.kitchenSeededToast]);

  const handleSeedRecipesStarter = useCallback(async () => {
    try {
      await seedStarterRecipes(spaceId);
      showToast(t.onboarding.recipesSeededToast, 'success');
      await handleRefresh();
    } catch (err: any) {
      showToast(err.message || 'Failed to seed recipes', 'error');
    }
  }, [spaceId, showToast, handleRefresh, t.onboarding.recipesSeededToast]);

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
        showToast(`"${item.name}" → ${t.nav.procurementShort}`, 'success');
        await loadProcurementSummary(spaceId);
        setProcurementRefreshCounter((c) => c + 1);
        setActivityRefreshCounter((c) => c + 1);
      } catch (err: any) {
        showToast(err.message || 'Could not add to shopping list', 'error');
      }
    },
    [spaceId, showToast, loadProcurementSummary, t.nav.procurementShort]
  );

  const handleCreateRootContainer = async (payload: CreateContainerPayload) => {
    const newContainer = await createContainer(spaceId, payload);
    showToast(`${t.onboarding.locationCreatedToast}: "${payload.name}"`, 'success');
    await Promise.all([loadTree(spaceId), loadSpaces(spaceId)]);
    setSelectedContainerId(newContainer.id);
    setActiveModule('inventory');
    await loadDetail(spaceId, newContainer.id);
    setActivityRefreshCounter((c) => c + 1);
  };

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
            ? allContainers.find((c) => c.id === targetContainerId)?.name || 'target'
            : 'Root';
          showToast(`${payload.name} → ${targetName}`, 'success');
          await handleRefresh();
        } else if (payload.type === 'item') {
          if (!targetContainerId) return;
          await moveItem(spaceId, payload.id, targetContainerId);
          const targetName =
            allContainers.find((c) => c.id === targetContainerId)?.name || 'target';
          showToast(`${payload.name} → ${targetName}`, 'success');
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
  const activeSpaceName =
    spaces.find((s) => s.id === spaceId)?.name || `${spaceId.slice(0, 8)}…`;

  const navTabClass = (isActive: boolean) =>
    `inline-flex items-center gap-1.5 px-2 xl:px-2.5 py-1 rounded-md font-semibold whitespace-nowrap transition-colors ${
      isActive
        ? 'bg-white dark:bg-slate-900 text-blue-600 dark:text-blue-400 shadow-sm'
        : 'text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white'
    }`;

  const mobileTabClass = (isActive: boolean) =>
    `relative flex flex-col items-center justify-center gap-0.5 py-2 transition-colors ${
      isActive
        ? 'text-blue-600 dark:text-blue-400 bg-blue-50/50 dark:bg-blue-950/30'
        : 'text-slate-500 dark:text-slate-400'
    }`;

  return (
    <div className="flex flex-col h-screen w-screen overflow-hidden bg-slate-100 dark:bg-slate-950 text-slate-900 dark:text-slate-100 font-sans transition-colors duration-150">
      {/* Top Application Header */}
      <header className="h-14 bg-white dark:bg-slate-900 border-b border-slate-200 dark:border-slate-800 px-3 xl:px-4 2xl:px-6 flex items-center justify-between gap-2 xl:gap-3 shrink-0 shadow-sm z-10 transition-colors">
        <div className="flex items-center gap-2 2xl:gap-3 min-w-0">
          <div className="w-8 h-8 rounded-lg bg-blue-600 flex items-center justify-center text-white shadow-sm shrink-0">
            <Boxes className="w-5 h-5" />
          </div>
          <div className="hidden 2xl:block shrink-0">
            <h1 className="text-sm font-bold text-slate-900 dark:text-slate-100 leading-tight whitespace-nowrap">
              {t.common.appName}
            </h1>
            <p className="text-xs text-slate-500 dark:text-slate-400 whitespace-nowrap">
              {t.common.appSubtitle}
            </p>
          </div>

          {/* Primary Module Switcher (5 calm tabs with unified blue active accent) */}
          <div
            data-testid="module-switcher"
            className="hidden lg:flex ml-1 2xl:ml-3 items-center p-0.5 rounded-lg bg-slate-100 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-xs max-w-full overflow-x-auto"
          >
            <button
              type="button"
              data-testid="module-tab-today"
              onClick={() => setActiveModule('today')}
              className={navTabClass(activeModule === 'today')}
            >
              <Home className="w-3.5 h-3.5 shrink-0" />
              <span className="xl:hidden">{t.nav.todayShort}</span>
              <span className="hidden xl:inline">{t.nav.today}</span>
            </button>
            <button
              type="button"
              data-testid="module-tab-inventory"
              onClick={() => setActiveModule('inventory')}
              className={navTabClass(activeModule === 'inventory')}
            >
              <Boxes className="w-3.5 h-3.5 shrink-0" />
              <span className="xl:hidden">{t.nav.inventoryShort}</span>
              <span className="hidden xl:inline">{t.nav.inventory}</span>
            </button>
            <button
              type="button"
              data-testid="module-tab-food"
              onClick={() => setActiveModule('food')}
              className={navTabClass(activeModule === 'food')}
            >
              <Utensils className="w-3.5 h-3.5 shrink-0" />
              <span className="xl:hidden">{t.nav.foodShort}</span>
              <span className="hidden xl:inline">{t.nav.food}</span>
              {foodAttentionCount > 0 && (
                <span
                  data-testid="food-badge-count"
                  className="text-xs font-semibold px-1.5 rounded-full bg-amber-100 dark:bg-amber-950/80 text-amber-800 dark:text-amber-300"
                >
                  {foodAttentionCount}
                </span>
              )}
            </button>
            <button
              type="button"
              data-testid="module-tab-tasks"
              onClick={() => setActiveModule('tasks')}
              className={navTabClass(activeModule === 'tasks')}
            >
              <ListChecks className="w-3.5 h-3.5 shrink-0" />
              <span className="xl:hidden">{t.nav.tasksShort}</span>
              <span className="hidden xl:inline">{t.nav.tasks}</span>
            </button>
            <button
              type="button"
              data-testid="module-tab-procurement"
              onClick={() => setActiveModule('procurement')}
              className={navTabClass(activeModule === 'procurement')}
            >
              <ShoppingCart className="w-3.5 h-3.5 shrink-0" />
              <span>{t.nav.procurement}</span>
              {activeProcurementCount > 0 && (
                <span
                  data-testid="procurement-badge-count"
                  className="text-xs font-semibold px-1.5 rounded-full bg-blue-100 dark:bg-blue-950/80 text-blue-700 dark:text-blue-300"
                >
                  {activeProcurementCount}
                </span>
              )}
            </button>
          </div>
        </div>

        {/* Right Header Controls (Preserves PRP-UX-002 order) */}
        <div
          data-testid="header-right-controls"
          className="flex items-center gap-1.5 xl:gap-2 2xl:gap-2.5 text-xs shrink-0"
        >
          {/* Quick Search Button (Ctrl+K) */}
          <button
            onClick={() => setIsGlobalSearchOpen(true)}
            className="flex items-center gap-1.5 px-2 xl:px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/80 hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-600 dark:text-slate-300 text-xs whitespace-nowrap shrink-0 transition-colors group"
            title={t.nav.searchShortcutTitle}
          >
            <Search className="w-3.5 h-3.5 text-slate-400 group-hover:text-slate-600 dark:group-hover:text-slate-300 shrink-0" />
            <span className="hidden 2xl:inline">{t.nav.searchItems}</span>
            <kbd className="hidden xl:inline-flex items-center text-[11px] font-mono px-1.5 py-0.5 rounded bg-white dark:bg-slate-900 text-slate-500 dark:text-slate-400 border border-slate-200 dark:border-slate-700">
              Ctrl K
            </kbd>
          </button>

          {/* Human-readable Space Switcher */}
          <SpaceSwitcher
            spaceId={spaceId}
            spaces={spaces}
            onSelectSpace={handleSelectSpace}
          />

          {/* User Status (calm, no pulsing dot) */}
          <div
            data-testid="current-user-badge"
            title={currentUser ? `${currentUser.email} (${currentUser.role})` : 'dev@prp.local'}
            className="flex items-center gap-1.5 px-2 xl:px-2.5 py-1.5 bg-slate-50 dark:bg-slate-800/80 border border-slate-200 dark:border-slate-700 rounded-lg text-slate-700 dark:text-slate-200 font-medium whitespace-nowrap shrink-0"
          >
            <UserCheck className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400 shrink-0" />
            <span className="hidden sm:inline max-w-[95px] xl:max-w-[150px] 2xl:max-w-[200px] truncate">
              {currentUser?.email || 'dev@prp.local'}
            </span>
          </div>

          {/* Rewards Ledger Toggle Button */}
          <button
            type="button"
            onClick={handleToggleRewards}
            data-testid="rewards-panel-toggle"
            aria-pressed={isRewardsOpen}
            aria-expanded={isRewardsOpen}
            aria-label={isRewardsOpen ? t.nav.hideRewards : t.nav.showRewards}
            title={isRewardsOpen ? t.nav.hideRewards : t.nav.showRewards}
            className={`flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border font-semibold whitespace-nowrap shrink-0 transition-colors ${
              isRewardsOpen
                ? 'border-blue-300 dark:border-blue-700 bg-blue-50 dark:bg-blue-950/60 text-blue-700 dark:text-blue-300'
                : 'border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/80 text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800'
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
            aria-label={isActivityOpen ? t.nav.hideActivity : t.nav.showActivity}
            title={isActivityOpen ? t.nav.hideActivity : t.nav.showActivity}
            className={`flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border font-medium whitespace-nowrap shrink-0 transition-colors ${
              isActivityOpen
                ? 'border-blue-200 dark:border-blue-800/80 bg-blue-50 dark:bg-blue-950/60 text-blue-700 dark:text-blue-300'
                : 'border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800'
            }`}
          >
            <Activity className="w-3.5 h-3.5 shrink-0" />
            <span className="hidden xl:inline">{t.nav.activity}</span>
          </button>

          {/* Dark Mode Toggle Button */}
          <button
            type="button"
            onClick={() => setIsDarkMode((prev) => !prev)}
            data-testid="theme-toggle"
            aria-label={isDarkMode ? t.nav.switchToLight : t.nav.switchToDark}
            title={isDarkMode ? t.nav.switchToLight : t.nav.switchToDark}
            className="p-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 hover:text-slate-900 dark:hover:text-white shrink-0 transition-colors"
          >
            {isDarkMode ? (
              <Sun className="w-3.5 h-3.5 text-amber-400" />
            ) : (
              <Moon className="w-3.5 h-3.5" />
            )}
          </button>

          {/* More Menu (last item in header, includes NO/EN language switcher) */}
          <HeaderMoreMenu
            canImportHA={canImportHA}
            canSeedCatalog={canWrite}
            isRefreshing={isTreeLoading || isRewardsLoading}
            isSeeding={isSeedingCatalog}
            onRefreshAll={() => handleRefresh()}
            onOpenCreateSpace={() => setIsCreateSpaceOpen(true)}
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

      {/* Main Workspace */}
      <div className="flex-1 flex overflow-hidden">
        {activeModule === 'today' ? (
          <main className="flex-1 bg-slate-50/70 dark:bg-slate-950 overflow-hidden transition-colors">
            <TodayView
              spaceId={spaceId}
              spaceName={activeSpaceName}
              allContainers={allContainers}
              isTreeLoading={isTreeLoading}
              canWrite={canWrite}
              refreshTrigger={
                activityRefreshCounter + taskRefreshCounter + procurementRefreshCounter + foodRefreshCounter
              }
              onNavigateModule={(mod) => setActiveModule(mod)}
              onNavigateToInventory={handleNavigateToInventory}
              onCreateFirstLocation={handleCreateRootContainer}
              onSeedKitchen={handleSeedKitchenStarter}
              onSeedRecipes={handleSeedRecipesStarter}
              onSeedTasks={handleSeedCatalog}
              onShowToast={showToast}
              onProcurementChanged={handleProcurementActivity}
            />
          </main>
        ) : activeModule === 'inventory' ? (
          <>
            {/* Desktop Left Sidebar: Container Tree (hidden on mobile in favor of bottom sheet) */}
            <aside className="hidden md:flex w-72 lg:w-80 bg-white dark:bg-slate-900 border-r border-slate-200 dark:border-slate-800 flex-col shrink-0 transition-colors">
              <div className="p-3.5 border-b border-slate-100 dark:border-slate-800 space-y-2.5">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold text-slate-700 dark:text-slate-200 uppercase tracking-wider">
                    {t.inventory.containerTree}
                  </span>
                  <button
                    onClick={() => setIsAddRootOpen(true)}
                    className="flex items-center gap-1 text-xs font-semibold px-2.5 py-1 rounded-md bg-blue-50 dark:bg-blue-950/70 text-blue-700 dark:text-blue-300 hover:bg-blue-100 dark:hover:bg-blue-900/60 transition-colors"
                  >
                    <Plus className="w-3.5 h-3.5" />
                    {t.inventory.newRoot}
                  </button>
                </div>

                <div className="relative">
                  <Search className="w-3.5 h-3.5 absolute left-2.5 top-2.5 text-slate-400 dark:text-slate-500" />
                  <input
                    type="text"
                    placeholder={t.inventory.filterContainers}
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    aria-label={t.inventory.filterContainers}
                    className="w-full pl-8 pr-3 py-1.5 text-xs bg-slate-50 dark:bg-slate-800/80 border border-slate-200 dark:border-slate-700 text-slate-800 dark:text-slate-100 placeholder-slate-400 dark:placeholder-slate-500 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 transition-all"
                  />
                </div>
              </div>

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

            {/* Center Main Panel: Mobile Location Bar + Container Details & Items */}
            <main className="flex-1 flex flex-col bg-slate-50/70 dark:bg-slate-950 overflow-hidden transition-colors">
              <div className="md:hidden px-3 py-2 bg-white dark:bg-slate-900 border-b border-slate-200 dark:border-slate-800 flex items-center gap-2 shrink-0">
                <button
                  type="button"
                  onClick={() => setIsMobileTreeOpen(true)}
                  data-testid="mobile-location-sheet-btn"
                  className="flex-1 min-h-[44px] px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/80 flex items-center justify-between gap-2 text-xs font-semibold text-slate-800 dark:text-slate-100"
                >
                  <span className="flex items-center gap-2 min-w-0">
                    <MapPin className="w-4 h-4 text-blue-600 dark:text-blue-400 shrink-0" />
                    <span className="truncate">
                      {selectedDetail?.name || t.mobile.locationsSheetTitle}
                    </span>
                  </span>
                  <span className="inline-flex items-center gap-1 text-blue-600 dark:text-blue-400 shrink-0">
                    <span>{t.mobile.locationsBtn}</span>
                    <ChevronDown className="w-3.5 h-3.5" />
                  </span>
                </button>
                <button
                  type="button"
                  onClick={() => setIsAddRootOpen(true)}
                  aria-label={t.inventory.newRoot}
                  className="min-h-[44px] min-w-[44px] px-3 rounded-xl bg-blue-50 dark:bg-blue-950/70 text-blue-700 dark:text-blue-300 border border-blue-200 dark:border-blue-800 flex items-center justify-center shrink-0"
                >
                  <Plus className="w-4 h-4" />
                </button>
              </div>
              <div className="flex-1 overflow-hidden">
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
                canWrite={canWrite}
                onCreateFirstLocation={handleCreateRootContainer}
                onSeedKitchen={handleSeedKitchenStarter}
                onSeedRecipes={handleSeedRecipesStarter}
                onSeedTasks={handleSeedCatalog}
              />
              </div>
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

        {(isRewardsOpen || isActivityOpen) && (
          <div
            onClick={() => {
              setIsRewardsOpen(false);
              setIsActivityOpen(false);
            }}
            className="fixed inset-0 z-30 bg-slate-950/50 backdrop-blur-xs lg:hidden"
            aria-hidden="true"
          />
        )}

        {isRewardsOpen && (
          <RewardsPanel
            spaceId={spaceId}
            rewardSummary={rewardSummary}
            currentUser={currentUser}
            isLoading={isRewardsLoading}
            canRedeem={canWrite}
            refreshTrigger={activityRefreshCounter + taskRefreshCounter + foodRefreshCounter}
            onRefresh={() => loadRewards(spaceId)}
            onClose={() => setIsRewardsOpen(false)}
            onShowToast={showToast}
            onRewardRedeemed={handleRewardRedeemed}
            onNavigateModule={(mod) => {
              setActiveModule(mod);
              if (!isWideViewport()) {
                setIsRewardsOpen(false);
              }
            }}
          />
        )}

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
            onClose={() => setIsActivityOpen(false)}
          />
        )}
      </div>

      {/* Mobile / Tablet Bottom Navigation Bar (5 modules) */}
      <nav
        aria-label={t.nav.mobileNavLabel}
        data-testid="mobile-bottom-nav"
        className="lg:hidden shrink-0 bg-white dark:bg-slate-900 border-t border-slate-200 dark:border-slate-800 grid grid-cols-5 text-[11px] font-semibold z-20"
      >
        <button
          type="button"
          data-testid="mobile-tab-today"
          onClick={() => setActiveModule('today')}
          className={mobileTabClass(activeModule === 'today')}
        >
          <Home className="w-4 h-4" />
          <span>{t.nav.todayShort}</span>
        </button>
        <button
          type="button"
          data-testid="mobile-tab-inventory"
          onClick={() => setActiveModule('inventory')}
          className={mobileTabClass(activeModule === 'inventory')}
        >
          <Boxes className="w-4 h-4" />
          <span>{t.nav.inventoryShort}</span>
        </button>
        <button
          type="button"
          data-testid="mobile-tab-food"
          onClick={() => setActiveModule('food')}
          className={mobileTabClass(activeModule === 'food')}
        >
          <div className="relative">
            <Utensils className="w-4 h-4" />
            {foodAttentionCount > 0 && (
              <span className="absolute -top-1.5 -right-2.5 px-1 min-w-[16px] text-center text-[10px] font-bold rounded-full bg-amber-600 text-white">
                {foodAttentionCount}
              </span>
            )}
          </div>
          <span>{t.nav.foodShort}</span>
        </button>
        <button
          type="button"
          data-testid="mobile-tab-tasks"
          onClick={() => setActiveModule('tasks')}
          className={mobileTabClass(activeModule === 'tasks')}
        >
          <ListChecks className="w-4 h-4" />
          <span>{t.nav.tasksShort}</span>
        </button>
        <button
          type="button"
          data-testid="mobile-tab-procurement"
          onClick={() => setActiveModule('procurement')}
          className={mobileTabClass(activeModule === 'procurement')}
        >
          <div className="relative">
            <ShoppingCart className="w-4 h-4" />
            {activeProcurementCount > 0 && (
              <span className="absolute -top-1.5 -right-2.5 px-1 min-w-[16px] text-center text-[10px] font-bold rounded-full bg-blue-600 text-white">
                {activeProcurementCount}
              </span>
            )}
          </div>
          <span>{t.nav.procurementShort}</span>
        </button>
      </nav>

      {/* Floating Notification Toast */}
      {toast && (
        <div
          role="status"
          aria-live="polite"
          className={`fixed bottom-16 lg:bottom-5 right-5 z-50 flex items-center gap-2.5 px-4 py-3 rounded-xl shadow-lg border text-xs font-medium transition-all duration-200 ${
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
            aria-label={t.common.close}
          >
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      )}

      <AddContainerModal
        isOpen={isAddRootOpen}
        onClose={() => setIsAddRootOpen(false)}
        onSubmit={handleCreateRootContainer}
        parentId={null}
        parentName={null}
      />

      <HAImportModal
        isOpen={isHAImportOpen}
        onClose={() => setIsHAImportOpen(false)}
        spaceId={spaceId}
        onSuccess={() => handleRefresh()}
      />

      <GlobalSearchModal
        isOpen={isGlobalSearchOpen}
        onClose={() => setIsGlobalSearchOpen(false)}
        spaceId={spaceId}
        onSelectItem={handleSelectSearchResult}
      />

      <ItemTemplatesModal
        isOpen={isTemplatesOpen}
        spaceId={spaceId}
        allContainers={allContainers}
        canWrite={canWrite}
        onClose={() => setIsTemplatesOpen(false)}
        onShowToast={showToast}
        onTemplatesChanged={() => setActivityRefreshCounter((c) => c + 1)}
      />

      <CreateSpaceModal
        isOpen={isCreateSpaceOpen}
        onClose={() => setIsCreateSpaceOpen(false)}
        onCreateSpace={handleCreateSpace}
      />

      {/* Mobile Bottom Sheet for Container Tree Navigation (PRP-UX-005) */}
      {isMobileTreeOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label={t.mobile.locationsSheetTitle}
          data-testid="mobile-container-tree-sheet"
          onClick={(e) => {
            if (e.target === e.currentTarget) setIsMobileTreeOpen(false);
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
                    setIsMobileTreeOpen(false);
                    setIsAddRootOpen(true);
                  }}
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-semibold bg-blue-50 dark:bg-blue-950/70 text-blue-700 dark:text-blue-300"
                >
                  <Plus className="w-3.5 h-3.5" />
                  <span>{t.inventory.newRoot}</span>
                </button>
                <button
                  type="button"
                  onClick={() => setIsMobileTreeOpen(false)}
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
                  onChange={(e) => setSearchQuery(e.target.value)}
                  className="w-full pl-8 pr-3 py-2 text-xs bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg text-slate-800 dark:text-slate-100"
                />
              </div>
            </div>
            <div className="flex-1 overflow-y-auto p-1">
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
          </div>
        </div>
      )}
    </div>
  );
};

export default App;
