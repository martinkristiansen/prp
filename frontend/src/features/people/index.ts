export type {
  MemberProfileKind,
  MemberProfileStatus,
  MemberProfileSummary,
  PeopleDirectoryResponse,
} from '../../types/people';
export { fetchSpacePeople } from '../../api/people';

/**
 * Resolves a human-friendly display name for a membership/actor UUID from the Core People directory,
 * falling back to the localized "Former member" label when an actor is erased or unlinked.
 */
export function resolveActorDisplayName(
  actorId: string | null | undefined,
  actorDisplayNames: Record<string, string | null> | undefined,
  formerMemberLabel: string
): string {
  if (!actorId) return formerMemberLabel;
  if (actorDisplayNames && Object.prototype.hasOwnProperty.call(actorDisplayNames, actorId)) {
    const resolved = actorDisplayNames[actorId];
    return resolved && resolved.trim() ? resolved : formerMemberLabel;
  }
  return formerMemberLabel;
}
