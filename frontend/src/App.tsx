import React, { Suspense, lazy, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { AlertCircle, CheckCircle2, ChevronDown, MapPin, Plus, Search, X } from 'lucide-react';
import {
  ContainerDetail as ContainerDetailType,
  ContainerTree as ContainerTreeNode,
  CreateContainerPayload,
  CurrentUser,
  DragPayload,
  Item,
  ItemSearchResult,
  PendingImageSelection,
  ProcurementSummary,
  RewardSummary,
  SpaceModuleKey,
  SpaceSummary,
  TaskContextFilter,
} from './types/domain';
import {
  createContainer,
  fetchContainerDetail,
  fetchContainerTree,
  moveItem,
  updateContainer,
} from './api/containers';
import { fetchCurrentUser } from './api/auth';
import { fetchSpacePeople } from './api/people';
import { createSpace, fetchUserSpaces } from './api/spaces';
import { fetchRewardSummary, seedHouseholdTasks } from './api/tasks';
import { createProcurementItem, fetchProcurementItems } from './api/procurement';
import { bootstrapKitchenLocations, fetchFoodOverview } from './api/food';
import { seedStarterRecipes } from './api/recipes';
import { AppHeader } from './app/AppHeader';
import { AppModals } from './app/AppModals';
import { MobileBottomNav } from './app/MobileBottomNav';
import { MobileTreeSheet } from './app/MobileTreeSheet';
import { ContainerTree } from './components/ContainerTree';
import { ContainerDetail } from './components/ContainerDetail';
import { RewardsPanel } from './components/RewardsPanel';
import { AppModule, TodayView } from './components/TodayView';
import { canDropOnContainer, flattenContainerTree } from './utils/hierarchy';
import { useI18n } from './i18n/I18nContext';

const FoodView = lazy(() =>
  import('./components/FoodView').then((m) => ({ default: m.FoodView }))
);
const TaskBoardView = lazy(() =>
  import('./components/TaskBoardView').then((m) => ({ default: m.TaskBoardView }))
);
const ProcurementView = lazy(() =>
  import('./components/ProcurementView').then((m) => ({ default: m.ProcurementView }))
);
const ActivityFeed = lazy(() =>
  import('./components/ActivityFeed').then((m) => ({ default: m.ActivityFeed }))
);

const DEFAULT_SPACE_ID = '11111111-1111-1111-1111-111111111111';
const ALL_SPACE_MODULES: SpaceModuleKey[] = [
  'inventory',
  'tasks',
  'procurement',
  'food',
  'integrations',
];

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

function filterContainerNodes(nodes: ContainerTreeNode[], query: string): ContainerTreeNode[] {
  if (!query.trim()) return nodes;
  const q = query.toLowerCase();
  return nodes
    .map((node) => {
      const matchesSelf =
        node.name.toLowerCase().includes(q) ||
        (node.code && node.code.toLowerCase().includes(q));
      const filteredChildren = node.children ? filterContainerNodes(node.children, query) : [];
      if (matchesSelf || filteredChildren.length > 0) {
        return { ...node, children: filteredChildren };
      }
      return null;
    })
    .filter(Boolean) as ContainerTreeNode[];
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
  const [enabledModules, setEnabledModules] = useState<SpaceModuleKey[]>(ALL_SPACE_MODULES);
  const [isCreateSpaceOpen, setIsCreateSpaceOpen] = useState(false);
  const [isSpaceModulesOpen, setIsSpaceModulesOpen] = useState(false);
  const [isPeopleModalOpen, setIsPeopleModalOpen] = useState(false);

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

  const [isRewardsOpen, setIsRewardsOpen] = useState<boolean>(() =>
    typeof window !== 'undefined' ? localStorage.getItem('prp-rewards-open') === 'true' : false
  );
  const [isActivityOpen, setIsActivityOpen] = useState<boolean>(() => {
    if (typeof window !== 'undefined' && localStorage.getItem('prp-activity-open') === 'true') {
      const rewardsSaved = localStorage.getItem('prp-rewards-open') === 'true';
      return !(rewardsSaved && !isWideViewport());
    }
    return false;
  });

  const [currentUser, setCurrentUser] = useState<CurrentUser | null>(null);
  const [rewardSummary, setRewardSummary] = useState<RewardSummary | null>(null);
  const [actorDisplayNames, setActorDisplayNames] = useState<Record<string, string | null>>({});
  const [isRewardsLoading, setIsRewardsLoading] = useState(false);
  const [isSeedingCatalog, setIsSeedingCatalog] = useState(false);
  const [activityRefreshCounter, setActivityRefreshCounter] = useState(0);
  const [taskRefreshCounter, setTaskRefreshCounter] = useState(0);
  const [procurementRefreshCounter, setProcurementRefreshCounter] = useState(0);
  const [foodRefreshCounter, setFoodRefreshCounter] = useState(0);
  const [procurementSummary, setProcurementSummary] = useState<ProcurementSummary | null>(null);
  const [foodAttentionCount, setFoodAttentionCount] = useState(0);

  const hasAutoSelectedRef = useRef(false);
  const selectedContainerIdRef = useRef<string | null>(selectedContainerId);
  selectedContainerIdRef.current = selectedContainerId;
  const authSeqRef = useRef(0);
  const rewardsSeqRef = useRef(0);
  const seedingRef = useRef(false);
  const pendingSelectItemIdRef = useRef<string | null>(null);
  const highlightTimerRef = useRef<number | null>(null);
  const activeSpaceIdRef = useRef(spaceId);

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

  const canSearchItems =
    enabledModules.includes('inventory') || enabledModules.includes('food');

  useEffect(() => {
    document.documentElement.classList.toggle('dark', isDarkMode);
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
    const onChange = (e: MediaQueryListEvent) => {
      if (!e.matches && isRewardsOpen && isActivityOpen) setIsActivityOpen(false);
    };
    mq.addEventListener('change', onChange);
    return () => mq.removeEventListener('change', onChange);
  }, [isRewardsOpen, isActivityOpen]);

  useEffect(() => {
    if (!toast) return;
    const timer = setTimeout(() => setToast(null), 4000);
    return () => clearTimeout(timer);
  }, [toast]);

  useEffect(() => {
    const clearDrag = () => setActiveDrag(null);
    window.addEventListener('dragend', clearDrag);
    window.addEventListener('drop', clearDrag);
    return () => {
      window.removeEventListener('dragend', clearDrag);
      window.removeEventListener('drop', clearDrag);
    };
  }, []);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        if (!canSearchItems) return;
        e.preventDefault();
        setIsGlobalSearchOpen((prev) => !prev);
      } else if (e.key === 'Escape' && isMobileTreeOpen) {
        setIsMobileTreeOpen(false);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [isMobileTreeOpen, canSearchItems]);

  // Fall back to 'today' if active module is disabled for the current Space
  useEffect(() => {
    if (activeModule !== 'today' && !enabledModules.includes(activeModule)) {
      setActiveModule('today');
    }
    if (!enabledModules.includes('tasks') && isRewardsOpen) {
      setIsRewardsOpen(false);
    }
  }, [activeModule, enabledModules, isRewardsOpen]);

  const showToast = useCallback((message: string, type: 'success' | 'error' = 'success') => {
    setToast({ message, type });
  }, []);

  const triggerItemHighlight = useCallback((itemId: string) => {
    if (highlightTimerRef.current !== null) window.clearTimeout(highlightTimerRef.current);
    setHighlightItemId(itemId);
    highlightTimerRef.current = window.setTimeout(() => {
      setHighlightItemId((curr) => (curr === itemId ? null : curr));
      highlightTimerRef.current = null;
    }, 5000);
  }, []);

  const loadSpaces = useCallback(async (targetSpaceId: string, signal?: AbortSignal) => {
    try {
      const list = await fetchUserSpaces(targetSpaceId, signal);
      if (!signal?.aborted) setSpaces(list);
    } catch {
      // non-critical
    }
  }, []);

  const loadTree = useCallback(
    async (currentSpaceId: string) => {
      setIsTreeLoading(true);
      setError(null);
      try {
        const data = await fetchContainerTree(currentSpaceId);
        setTree(data);
        if (data.length > 0 && !selectedContainerIdRef.current && !hasAutoSelectedRef.current) {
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
    []
  );

  const loadDetail = useCallback(async (currentSpaceId: string, containerId: string) => {
    const pendingItemId = pendingSelectItemIdRef.current;
    if (pendingItemId) pendingSelectItemIdRef.current = null;
    setIsDetailLoading(true);
    try {
      const detail = await fetchContainerDetail(currentSpaceId, containerId);
      setSelectedDetail(detail);
      setSelectedItem((prev) => {
        const targetId = pendingItemId || prev?.id;
        return targetId ? detail.items?.find((i) => i.id === targetId) || null : null;
      });
    } catch (err: any) {
      console.error(err);
      setSelectedDetail(null);
    } finally {
      setIsDetailLoading(false);
    }
  }, []);

  const loadProcurementSummary = useCallback(async (targetSpaceId: string) => {
    const trimmed = targetSpaceId.trim();
    if (!trimmed) return setProcurementSummary(null);
    try {
      const res = await fetchProcurementItems(trimmed, { activeOnly: true });
      setProcurementSummary(res.summary);
    } catch {
      // ignore non-critical badge refresh errors (e.g. module disabled)
    }
  }, []);

  const loadFoodAttention = useCallback(async (targetSpaceId: string) => {
    const trimmed = targetSpaceId.trim();
    if (!trimmed) return setFoodAttentionCount(0);
    try {
      const ov = await fetchFoodOverview(trimmed);
      setFoodAttentionCount((ov.summary?.overdue_count || 0) + (ov.summary?.critical_count || 0));
    } catch {
      // ignore non-critical badge refresh errors
    }
  }, []);

  const loadAuthAndRewards = useCallback(async (targetSpaceId: string, signal?: AbortSignal) => {
    const trimmed = targetSpaceId.trim();
    const seq = ++authSeqRef.current;
    const rSeq = ++rewardsSeqRef.current;
    if (!trimmed) {
      setCurrentUser(null);
      setRewardSummary(null);
      setActorDisplayNames({});
      setEnabledModules([]);
      return;
    }
    setIsRewardsLoading(true);
    try {
      const [userRes, peopleRes, rewardsRes] = await Promise.all([
        fetchCurrentUser(trimmed, signal).catch(() => null),
        fetchSpacePeople(trimmed, { signal }).catch(() => null),
        fetchRewardSummary(trimmed, signal).catch(() => null),
      ]);
      if (seq !== authSeqRef.current || signal?.aborted) return;
      setCurrentUser(userRes);
      if (userRes && Array.isArray(userRes.enabled_modules)) {
        setEnabledModules(userRes.enabled_modules);
      } else if (userRes) {
        setEnabledModules(ALL_SPACE_MODULES);
      } else {
        setEnabledModules([]);
      }
      setActorDisplayNames(peopleRes?.actor_display_names || {});
      if (rSeq === rewardsSeqRef.current) {
        setRewardSummary(rewardsRes);
      }
    } finally {
      if (seq === authSeqRef.current && rSeq === rewardsSeqRef.current) {
        setIsRewardsLoading(false);
      }
    }
  }, []);

  const loadRewards = useCallback(async (targetSpaceId: string) => {
    const trimmed = targetSpaceId.trim();
    if (!trimmed) return;
    const rSeq = ++rewardsSeqRef.current;
    setIsRewardsLoading(true);
    try {
      const rewardsRes = await fetchRewardSummary(trimmed);
      if (rSeq !== rewardsSeqRef.current) return;
      setRewardSummary(rewardsRes);
    } catch (err) {
      console.error(err);
    } finally {
      if (rSeq === rewardsSeqRef.current) setIsRewardsLoading(false);
    }
  }, []);

  useEffect(() => {
    hasAutoSelectedRef.current = false;
    loadTree(spaceId);
  }, [spaceId, loadTree]);

  useEffect(() => {
    const controller = new AbortController();
    setCurrentUser(null);
    setRewardSummary(null);
    setProcurementSummary(null);
    setFoodAttentionCount(0);
    setTaskContextFilter(null);
    setSelectedContainerId(null);
    setSelectedDetail(null);
    setSelectedItem(null);
    pendingSelectItemIdRef.current = null;
    void loadAuthAndRewards(spaceId, controller.signal);
    void loadSpaces(spaceId, controller.signal);
    void loadProcurementSummary(spaceId);
    void loadFoodAttention(spaceId);
    return () => controller.abort();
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

  const handleSelectSearchResult = (item: ItemSearchResult) => {
    pendingSelectItemIdRef.current = null;
    setActiveModule('inventory');
    setSelectedContainerId(item.container_id);
    setSelectedItem(item);
    triggerItemHighlight(item.id);
  };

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

  const handleCreateRootContainer = async (
    payload: CreateContainerPayload,
    pendingSelection?: PendingImageSelection | null
  ) => {
    const newContainer = await createContainer(spaceId, payload);
    if (pendingSelection) {
      const { attachPendingImageSelection } = await import('./api/media');
      await attachPendingImageSelection(spaceId, { containerId: newContainer.id }, pendingSelection);
    }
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
        if (!validation.isNoOp && validation.reason) showToast(validation.reason, 'error');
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
        } else if (payload.type === 'item' && targetContainerId) {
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

  const currentUserBalance = useMemo(() => {
    if (!rewardSummary?.members?.length || !currentUser) return 0;
    const match =
      (currentUser.profile_id &&
        rewardSummary.members.find((m) => m.profile_id === currentUser.profile_id)) ||
      (currentUser.actor_id &&
        rewardSummary.members.find((m) => m.member_id === currentUser.actor_id));
    return match ? match.balance : 0;
  }, [rewardSummary, currentUser]);

  const canWrite = Boolean(currentUser?.capabilities.includes('space:write'));
  const canImportHA = Boolean(currentUser?.capabilities.includes('space:import'));
  const canAdmin = Boolean(currentUser?.capabilities.includes('space:admin'));

  const activeProcurementCount = useMemo(
    () =>
      procurementSummary
        ? procurementSummary.suggested_count +
          procurementSummary.planned_count +
          procurementSummary.in_cart_count
        : 0,
    [procurementSummary]
  );

  const filteredTree = useMemo(() => filterContainerNodes(tree, searchQuery), [tree, searchQuery]);
  const activeSpaceName =
    spaces.find((s) => s.id === spaceId)?.name || `${spaceId.slice(0, 8)}…`;

  const handleSelectContainer = (container: ContainerTreeNode) => {
    if (container.id !== selectedContainerId) setSelectedItem(null);
    setSelectedContainerId(container.id);
    setIsMobileTreeOpen(false);
  };

  const handleSelectRoot = () => {
    setSelectedItem(null);
    setSelectedContainerId(null);
    setIsMobileTreeOpen(false);
  };

  const lazyFallback = (
    <div className="flex-1 flex items-center justify-center text-sm text-slate-500 dark:text-slate-400">
      {t.common.loading}
    </div>
  );

  return (
    <div className="flex flex-col h-screen w-screen overflow-hidden bg-slate-100 dark:bg-slate-950 text-slate-900 dark:text-slate-100 font-sans transition-colors duration-150">
      <AppHeader
        activeModule={activeModule}
        enabledModules={enabledModules}
        foodAttentionCount={foodAttentionCount}
        activeProcurementCount={activeProcurementCount}
        spaceId={spaceId}
        spaces={spaces}
        currentUser={currentUser}
        rewardSummary={rewardSummary}
        currentUserBalance={currentUserBalance}
        isRewardsLoading={isRewardsLoading}
        isTreeLoading={isTreeLoading}
        isSeedingCatalog={isSeedingCatalog}
        isRewardsOpen={isRewardsOpen}
        isActivityOpen={isActivityOpen}
        isDarkMode={isDarkMode}
        canWrite={canWrite}
        canImportHA={canImportHA}
        onSelectModule={setActiveModule}
        onOpenGlobalSearch={() => setIsGlobalSearchOpen(true)}
        onSelectSpace={handleSelectSpace}
        onToggleRewards={() => {
          const next = !isRewardsOpen;
          setIsRewardsOpen(next);
          if (next && !isWideViewport()) setIsActivityOpen(false);
        }}
        onToggleActivity={() => {
          const next = !isActivityOpen;
          setIsActivityOpen(next);
          if (next && !isWideViewport()) setIsRewardsOpen(false);
        }}
        onToggleDarkMode={() => setIsDarkMode((prev) => !prev)}
        onRefreshAll={() => void handleRefresh()}
        onOpenCreateSpace={() => setIsCreateSpaceOpen(true)}
        onOpenSpaceModules={() => setIsSpaceModulesOpen(true)}
        onOpenPeople={() => setIsPeopleModalOpen(true)}
        onOpenHAImport={() => setIsHAImportOpen(true)}
        onSeedCatalog={() => void handleSeedCatalog()}
        onOpenItemTemplates={() => setIsTemplatesOpen(true)}
      />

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

      <div className="flex-1 flex overflow-hidden">
        {activeModule === 'today' ? (
          <main className="flex-1 bg-slate-50/70 dark:bg-slate-950 overflow-hidden transition-colors">
            <TodayView
              spaceId={spaceId}
              spaceName={activeSpaceName}
              allContainers={allContainers}
              enabledModules={enabledModules}
              isTreeLoading={isTreeLoading}
              canWrite={canWrite}
              refreshTrigger={
                activityRefreshCounter +
                taskRefreshCounter +
                procurementRefreshCounter +
                foodRefreshCounter
              }
              onNavigateModule={setActiveModule}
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
                  onDragStartEntity={setActiveDrag}
                  onDragEndEntity={() => setActiveDrag(null)}
                  onDropMove={handleDropMove}
                />
              </div>
            </aside>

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
                  onSelectItem={setSelectedItem}
                  allContainers={allContainers}
                  onShowToast={showToast}
                  activeDrag={activeDrag}
                  onDragStartEntity={setActiveDrag}
                  onDragEndEntity={() => setActiveDrag(null)}
                  onDropMove={handleDropMove}
                  members={rewardSummary?.members || []}
                  actorDisplayNames={actorDisplayNames}
                  tasksEnabled={enabledModules.includes('tasks')}
                  taskRefreshTrigger={taskRefreshCounter}
                  onTaskActivity={handleTaskActivity}
                  onNavigateToTasks={handleNavigateToTasks}
                  onAddToProcurement={
                    canWrite && enabledModules.includes('procurement')
                      ? handleAddToProcurement
                      : undefined
                  }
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
          <main className="flex-1 flex flex-col bg-slate-50/70 dark:bg-slate-950 overflow-hidden transition-colors">
            <Suspense fallback={lazyFallback}>
              <FoodView
                spaceId={spaceId}
                allContainers={allContainers}
                canWrite={canWrite}
                refreshTrigger={foodRefreshCounter}
                selectedItemId={selectedItem?.id || null}
                onSelectItem={setSelectedItem}
                onShowToast={showToast}
                onFoodActivity={handleFoodActivity}
                onAddToProcurement={
                  canWrite && enabledModules.includes('procurement')
                    ? handleAddToProcurement
                    : undefined
                }
                onOpenTemplatesModal={() => setIsTemplatesOpen(true)}
                onRefreshTree={() => loadTree(spaceId)}
              />
            </Suspense>
          </main>
        ) : activeModule === 'tasks' ? (
          <main className="flex-1 flex flex-col bg-slate-50/70 dark:bg-slate-950 overflow-hidden transition-colors">
            <Suspense fallback={lazyFallback}>
              <TaskBoardView
                spaceId={spaceId}
                members={rewardSummary?.members || []}
                actorDisplayNames={actorDisplayNames}
                canWrite={canWrite}
                refreshTrigger={taskRefreshCounter}
                onShowToast={showToast}
                onTaskActivity={handleTaskActivity}
                contextFilter={taskContextFilter}
                onClearContextFilter={() => setTaskContextFilter(null)}
                onNavigateToInventory={handleNavigateToInventory}
              />
            </Suspense>
          </main>
        ) : (
          <main className="flex-1 flex flex-col bg-slate-50/70 dark:bg-slate-950 overflow-hidden transition-colors">
            <Suspense fallback={lazyFallback}>
              <ProcurementView
                spaceId={spaceId}
                allContainers={allContainers}
                canWrite={canWrite}
                refreshTrigger={procurementRefreshCounter}
                onShowToast={showToast}
                onProcurementActivity={handleProcurementActivity}
                onSummaryChange={setProcurementSummary}
              />
            </Suspense>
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
            actorDisplayNames={actorDisplayNames}
            isLoading={isRewardsLoading}
            canRedeem={canWrite}
            refreshTrigger={activityRefreshCounter + taskRefreshCounter + foodRefreshCounter}
            onRefresh={() => loadRewards(spaceId)}
            onClose={() => setIsRewardsOpen(false)}
            onShowToast={showToast}
            onRewardRedeemed={async () => {
              await loadRewards(spaceId);
              setActivityRefreshCounter((c) => c + 1);
            }}
            onNavigateModule={(mod) => {
              setActiveModule(mod);
              if (!isWideViewport()) setIsRewardsOpen(false);
            }}
          />
        )}

        {isActivityOpen && (
          <Suspense fallback={null}>
            <ActivityFeed
              spaceId={spaceId}
              selectedContainer={selectedDetail}
              selectedItem={selectedItem}
              actorDisplayNames={actorDisplayNames}
              onClearSelectedItem={() => setSelectedItem(null)}
              onSelectContainerById={(id) => {
                setSelectedItem(null);
                setSelectedContainerId(id);
              }}
              allContainers={allContainers}
              refreshTrigger={activityRefreshCounter}
              onClose={() => setIsActivityOpen(false)}
            />
          </Suspense>
        )}
      </div>

      <MobileBottomNav
        activeModule={activeModule}
        enabledModules={enabledModules}
        foodAttentionCount={foodAttentionCount}
        activeProcurementCount={activeProcurementCount}
        onSelectModule={setActiveModule}
      />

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

      <AppModals
        spaceId={spaceId}
        currentUser={currentUser}
        allContainers={allContainers}
        canWrite={canWrite}
        canAdmin={canAdmin}
        isAddRootOpen={isAddRootOpen}
        isHAImportOpen={isHAImportOpen}
        isGlobalSearchOpen={isGlobalSearchOpen}
        isTemplatesOpen={isTemplatesOpen}
        isCreateSpaceOpen={isCreateSpaceOpen}
        isSpaceModulesOpen={isSpaceModulesOpen}
        isPeopleModalOpen={isPeopleModalOpen}
        onCloseAddRoot={() => setIsAddRootOpen(false)}
        onCloseHAImport={() => setIsHAImportOpen(false)}
        onCloseGlobalSearch={() => setIsGlobalSearchOpen(false)}
        onCloseTemplates={() => setIsTemplatesOpen(false)}
        onCloseCreateSpace={() => setIsCreateSpaceOpen(false)}
        onCloseSpaceModules={() => setIsSpaceModulesOpen(false)}
        onClosePeopleModal={() => setIsPeopleModalOpen(false)}
        onCreateRootContainer={handleCreateRootContainer}
        onRefresh={() => void handleRefresh()}
        onSelectSearchResult={handleSelectSearchResult}
        onShowToast={showToast}
        onTemplatesChanged={() => setActivityRefreshCounter((c) => c + 1)}
        onCreateSpace={handleCreateSpace}
        onModulesChanged={(nextModules) => {
          setEnabledModules(nextModules);
          showToast(t.modules.updatedToast, 'success');
          setActivityRefreshCounter((c) => c + 1);
        }}
        onPeopleChanged={() => {
          void loadAuthAndRewards(spaceId);
          setTaskRefreshCounter((c) => c + 1);
          setActivityRefreshCounter((c) => c + 1);
        }}
      />

      <MobileTreeSheet
        isOpen={isMobileTreeOpen}
        searchQuery={searchQuery}
        filteredTree={filteredTree}
        selectedContainerId={selectedContainerId}
        isTreeLoading={isTreeLoading}
        activeDrag={activeDrag}
        allContainers={allContainers}
        onClose={() => setIsMobileTreeOpen(false)}
        onOpenAddRoot={() => setIsAddRootOpen(true)}
        onChangeSearch={setSearchQuery}
        onSelectContainer={handleSelectContainer}
        onSelectRoot={handleSelectRoot}
        onDragStartEntity={setActiveDrag}
        onDragEndEntity={() => setActiveDrag(null)}
        onDropMove={handleDropMove}
      />
    </div>
  );
};

export default App;
