import { Container, Item } from '../types/domain';
import { buildContainerBreadcrumb, getDescendantIds } from './hierarchy';

export interface PlacementTargetOption {
  containerId: string | null;
  name: string;
  breadcrumb: string;
  containerType: string;
  compatible: boolean;
  isCurrent: boolean;
  isRecommended: boolean;
  recommendationReason?: string;
  incompatibilityCode?: string;
  incompatibilityReason?: string;
}

/**
 * Evaluates all containers in the active Space as potential destinations for an Item ("Plasser i").
 */
export function evaluateItemPlacementTargets(
  item: Item,
  allContainers: Container[],
  preferredContainerId?: string | null
): PlacementTargetOption[] {
  const currentContainer = allContainers.find((c) => c.id === item.container_id) || null;
  const siblingParentId = currentContainer?.parent_id ?? null;
  const templatePreferredId =
    preferredContainerId ??
    (typeof item.item_metadata?.preferred_container_id === 'string'
      ? item.item_metadata.preferred_container_id
      : null);

  const options: PlacementTargetOption[] = allContainers.map((c) => {
    const isCurrent = c.id === item.container_id;
    const breadcrumb = buildContainerBreadcrumb(c.id, allContainers);
    const cType = (c.container_type || '').toUpperCase();

    if (isCurrent) {
      return {
        containerId: c.id,
        name: c.name,
        breadcrumb,
        containerType: cType,
        compatible: false,
        isCurrent: true,
        isRecommended: false,
        incompatibilityCode: 'ERR_ALREADY_HERE',
        incompatibilityReason: 'Passer ikke: Gjenstanden ligger allerede her',
      };
    }

    let isRecommended = false;
    let recommendationReason: string | undefined;

    if (templatePreferredId && c.id === templatePreferredId) {
      isRecommended = true;
      recommendationReason = 'Standardforslag fra mal';
    } else if (siblingParentId && c.parent_id === siblingParentId) {
      isRecommended = true;
      recommendationReason = 'Samme sone / rom';
    } else if (!templatePreferredId && (cType === 'CONTAINER' || cType === 'BOX' || cType === 'BAG')) {
      isRecommended = true;
      recommendationReason = 'Egnet oppbevaringsbeholder';
    }

    return {
      containerId: c.id,
      name: c.name,
      breadcrumb,
      containerType: cType,
      compatible: true,
      isCurrent: false,
      isRecommended,
      recommendationReason,
    };
  });

  return options.sort((a, b) => {
    if (a.compatible !== b.compatible) return a.compatible ? -1 : 1;
    if (a.isRecommended !== b.isRecommended) return a.isRecommended ? -1 : 1;
    return a.breadcrumb.localeCompare(b.breadcrumb);
  });
}

/**
 * Evaluates all potential parent targets (including Top-level Root) for moving a Container ("Plasser i").
 */
export function evaluateContainerPlacementTargets(
  container: Container,
  allContainers: Container[]
): PlacementTargetOption[] {
  const descendantIds = getDescendantIds(container.id, allContainers);
  const movingType = (container.container_type || '').toUpperCase();

  const rootIsCurrent = container.parent_id === null;
  const rootOption: PlacementTargetOption = {
    containerId: null,
    name: 'Toppnivå (Rot)',
    breadcrumb: 'Toppnivå (Rot)',
    containerType: 'ROOT',
    compatible: !rootIsCurrent,
    isCurrent: rootIsCurrent,
    isRecommended: !rootIsCurrent && movingType === 'LOCATION',
    recommendationReason: !rootIsCurrent && movingType === 'LOCATION' ? 'Naturlig plassering for rom/område' : undefined,
    incompatibilityCode: rootIsCurrent ? 'ERR_ALREADY_HERE' : undefined,
    incompatibilityReason: rootIsCurrent ? 'Nåværende plassering (ligger allerede på toppnivå)' : undefined,
  };

  const containerOptions: PlacementTargetOption[] = allContainers.map((c) => {
    const breadcrumb = buildContainerBreadcrumb(c.id, allContainers);
    const cType = (c.container_type || '').toUpperCase();
    const isSelf = c.id === container.id;
    const isDescendant = descendantIds.has(c.id);
    const isCurrentParent = c.id === container.parent_id;

    if (isSelf) {
      return {
        containerId: c.id,
        name: c.name,
        breadcrumb,
        containerType: cType,
        compatible: false,
        isCurrent: false,
        isRecommended: false,
        incompatibilityCode: 'ERR_SELF_CONTAINMENT',
        incompatibilityReason: 'Passer ikke: Kan ikke plasseres i seg selv',
      };
    }

    if (isDescendant) {
      return {
        containerId: c.id,
        name: c.name,
        breadcrumb,
        containerType: cType,
        compatible: false,
        isCurrent: false,
        isRecommended: false,
        incompatibilityCode: 'ERR_CIRCULAR_CONTAINMENT',
        incompatibilityReason: 'Passer ikke: Ligger inne i denne beholderen (sirkulær referanse)',
      };
    }

    if (isCurrentParent) {
      return {
        containerId: c.id,
        name: c.name,
        breadcrumb,
        containerType: cType,
        compatible: false,
        isCurrent: true,
        isRecommended: false,
        incompatibilityCode: 'ERR_ALREADY_HERE',
        incompatibilityReason: 'Passer ikke: Nåværende overordnet beholder',
      };
    }

    let isRecommended = false;
    let recommendationReason: string | undefined;

    if (movingType === 'FURNITURE' && cType === 'LOCATION') {
      isRecommended = true;
      recommendationReason = 'Rom / hovedområde for møbel';
    } else if (
      (movingType === 'CONTAINER' || movingType === 'BOX' || movingType === 'BAG') &&
      (cType === 'FURNITURE' || cType === 'LOCATION')
    ) {
      isRecommended = true;
      recommendationReason = cType === 'FURNITURE' ? 'Hylle / møbel for boks' : 'Rom / område';
    }

    return {
      containerId: c.id,
      name: c.name,
      breadcrumb,
      containerType: cType,
      compatible: true,
      isCurrent: false,
      isRecommended,
      recommendationReason,
    };
  });

  const all = [rootOption, ...containerOptions];
  return all.sort((a, b) => {
    if (a.compatible !== b.compatible) return a.compatible ? -1 : 1;
    if (a.isRecommended !== b.isRecommended) return a.isRecommended ? -1 : 1;
    if (a.containerId === null) return -1;
    if (b.containerId === null) return 1;
    return a.breadcrumb.localeCompare(b.breadcrumb);
  });
}
