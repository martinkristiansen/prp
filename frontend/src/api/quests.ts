import { QuestClaimResponse, QuestsOverview } from '../types/domain';
import { requestJson } from './http';

export async function fetchQuests(spaceId: string): Promise<QuestsOverview> {
  return requestJson<QuestsOverview>(
    `/api/spaces/${spaceId}/quests`,
    { method: 'GET' },
    'Failed to fetch data quality quests'
  );
}

export async function claimQuest(
  spaceId: string,
  questKey: string
): Promise<QuestClaimResponse> {
  return requestJson<QuestClaimResponse>(
    `/api/spaces/${spaceId}/quests/${encodeURIComponent(questKey)}/claim`,
    { method: 'POST' },
    'Failed to claim quest reward'
  );
}
