import { Container, ContainerTree, DragPayload } from '../types/domain';

/**
 * Recursively flattens a ContainerTree hierarchy into an array of Container objects.
 */
export function flattenContainerTree(tree: ContainerTree[]): Container[] {
  const result: Container[] = [];
  function traverse(nodes: ContainerTree[]) {
    for (const node of nodes) {
      result.push(node);
      if (node.children && node.children.length > 0) {
        traverse(node.children);
      }
    }
  }
  traverse(tree);
  return result;
}

/**
 * Returns a Set of container IDs that are descendants (children, grandchildren, etc.)
 * of the specified containerId.
 * Used for preventing circular parent-child references when moving containers.
 */
export function getDescendantIds(
  containerId: string,
  containers: (Container | ContainerTree)[]
): Set<string> {
  const flat = containers.length > 0 && 'children' in containers[0]
    ? flattenContainerTree(containers as ContainerTree[])
    : (containers as Container[]);

  const descendants = new Set<string>();
  let added = true;

  while (added) {
    added = false;
    for (const c of flat) {
      if (c.parent_id && (c.parent_id === containerId || descendants.has(c.parent_id))) {
        if (!descendants.has(c.id)) {
          descendants.add(c.id);
          added = true;
        }
      }
    }
  }

  return descendants;
}

/**
 * Resolves the full breadcrumb path of containers, e.g. "Garage > Shelf > Box"
 */
export function buildContainerBreadcrumb(
  containerId: string | null,
  containers: Container[]
): string {
  if (!containerId) return 'Root Level';
  const containerMap = new Map<string, Container>(containers.map((c) => [c.id, c]));
  const path: string[] = [];
  const visited = new Set<string>();
  let current = containerMap.get(containerId);

  while (current && !visited.has(current.id)) {
    visited.add(current.id);
    path.unshift(current.name);
    current = current.parent_id ? containerMap.get(current.parent_id) : undefined;
  }

  return path.length > 0 ? path.join(' > ') : 'Unknown';
}

/**
 * Finds all ancestor IDs of a given container in the tree.
 * Useful for ensuring ancestor nodes are expanded when selecting a deep node.
 */
export function getAncestorIds(
  containerId: string | null,
  containers: Container[]
): Set<string> {
  const ancestors = new Set<string>();
  if (!containerId) return ancestors;

  const containerMap = new Map<string, Container>(containers.map((c) => [c.id, c]));
  let current = containerMap.get(containerId);

  while (current && current.parent_id) {
    ancestors.add(current.parent_id);
    current = containerMap.get(current.parent_id);
  }

  return ancestors;
}

export const DND_MIME_TYPE = 'application/x-prp-dnd';

export interface DropValidationResult {
  valid: boolean;
  isNoOp?: boolean;
  reason?: string;
}

/**
 * Validates whether the dragged item or container can be dropped onto targetContainerId
 * (where targetContainerId === null represents the Top-Level Root).
 */
export function canDropOnContainer(
  drag: DragPayload | null,
  targetContainerId: string | null,
  allContainers: (Container | ContainerTree)[]
): DropValidationResult {
  if (!drag) return { valid: false };

  if (drag.type === 'item') {
    if (targetContainerId === null) {
      return { valid: false, reason: 'Items must be stored inside a container.' };
    }
    if (drag.sourceParentId === targetContainerId) {
      return { valid: false, isNoOp: true, reason: 'Item is already in this container.' };
    }
    return { valid: true };
  }

  // drag.type === 'container'
  if (targetContainerId === drag.id) {
    return { valid: false, isNoOp: true, reason: 'Cannot move a container into itself.' };
  }
  if (drag.sourceParentId === targetContainerId) {
    return {
      valid: false,
      isNoOp: true,
      reason:
        targetContainerId === null
          ? 'Container is already at the root level.'
          : 'Container is already inside this parent.',
    };
  }
  if (targetContainerId !== null) {
    const descendants = getDescendantIds(drag.id, allContainers);
    if (descendants.has(targetContainerId)) {
      return {
        valid: false,
        reason: 'Circular reference: Cannot move a container inside its own descendant.',
      };
    }
  }
  return { valid: true };
}

