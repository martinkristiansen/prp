import {
  FollowUpAssignmentMode,
  KnowledgeStatus,
  RewardSummary,
  TaskCompletePayload,
  TaskCompleteResponse,
  TaskDefinition,
  TaskDefinitionCreatePayload,
  TaskDefinitionUpdatePayload,
  TaskFollowUpRule,
  TaskInstance,
} from '../types/domain';
import { requestJson } from './http';

export async function fetchTaskDefinitions(
  spaceId: string,
  params: {
    category?: string;
    knowledgeStatus?: KnowledgeStatus | '';
    q?: string;
    containerId?: string;
    assetId?: string;
    includeSubcontainers?: boolean;
    signal?: AbortSignal;
  } = {}
): Promise<TaskDefinition[]> {
  const query = new URLSearchParams();
  if (params.category) query.set('category', params.category);
  if (params.knowledgeStatus) query.set('knowledge_status', params.knowledgeStatus);
  if (params.q) query.set('q', params.q);
  if (params.containerId) query.set('container_id', params.containerId);
  if (params.assetId) query.set('asset_id', params.assetId);
  if (params.includeSubcontainers) query.set('include_subcontainers', 'true');
  const qs = query.toString();

  return requestJson<TaskDefinition[]>(
    `/api/spaces/${encodeURIComponent(spaceId)}/tasks/definitions${qs ? `?${qs}` : ''}`,
    { method: 'GET', signal: params.signal },
    'Kunne ikke hente oppgavemaler'
  );
}

export async function createTaskDefinition(
  spaceId: string,
  payload: TaskDefinitionCreatePayload
): Promise<TaskDefinition> {
  return requestJson<TaskDefinition>(
    `/api/spaces/${spaceId}/tasks/definitions`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
    },
    'Kunne ikke opprette oppgavemal'
  );
}

export async function createQuickTask(
  spaceId: string,
  title: string,
  options: { category?: string; estimated_minutes?: number; difficulty_weight?: number } = {}
): Promise<TaskDefinition> {
  return createTaskDefinition(spaceId, {
    title,
    create_immediate_instance: true,
    ...options,
  });
}

export async function updateTaskDefinition(
  spaceId: string,
  taskDefId: string,
  payload: TaskDefinitionUpdatePayload
): Promise<TaskDefinition> {
  return requestJson<TaskDefinition>(
    `/api/spaces/${spaceId}/tasks/definitions/${taskDefId}`,
    {
      method: 'PATCH',
      body: JSON.stringify(payload),
    },
    'Kunne ikke oppdatere oppgavemal'
  );
}

export async function addFollowUpRule(
  spaceId: string,
  sourceTaskDefId: string,
  payload: {
    target_task_def_id: string;
    delay_minutes?: number;
    due_window_minutes?: number | null;
    assignment_mode?: FollowUpAssignmentMode;
    is_optional?: boolean;
  }
): Promise<TaskFollowUpRule> {
  return requestJson<TaskFollowUpRule>(
    `/api/spaces/${spaceId}/tasks/definitions/${sourceTaskDefId}/follow-ups`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
    },
    'Kunne ikke legge til oppfølgingsregel'
  );
}

export async function triggerTaskInstance(
  spaceId: string,
  taskDefId: string
): Promise<TaskInstance> {
  return requestJson<TaskInstance>(
    `/api/spaces/${spaceId}/tasks/definitions/${taskDefId}/trigger`,
    {
      method: 'POST',
      body: JSON.stringify({}),
    },
    'Kunne ikke starte oppgaveinstans'
  );
}

export async function fetchTaskInstances(
  spaceId: string,
  view: 'ready_now' | 'scheduled_waiting' | 'bounty_pool' | 'history' | 'all' = 'ready_now',
  params: {
    containerId?: string;
    assetId?: string;
    includeSubcontainers?: boolean;
    signal?: AbortSignal;
  } = {}
): Promise<TaskInstance[]> {
  const query = new URLSearchParams({ view });
  if (params.containerId) query.set('container_id', params.containerId);
  if (params.assetId) query.set('asset_id', params.assetId);
  if (params.includeSubcontainers) query.set('include_subcontainers', 'true');

  return requestJson<TaskInstance[]>(
    `/api/spaces/${encodeURIComponent(spaceId)}/tasks/instances?${query.toString()}`,
    { method: 'GET', signal: params.signal },
    'Kunne ikke hente oppgaveinstanser'
  );
}

export async function completeTaskInstance(
  spaceId: string,
  instanceId: string,
  payload: TaskCompletePayload
): Promise<TaskCompleteResponse> {
  return requestJson<TaskCompleteResponse>(
    `/api/spaces/${spaceId}/tasks/instances/${instanceId}/complete`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
    },
    'Kunne ikke fullføre oppgaven'
  );
}

export async function snoozeTaskInstance(
  spaceId: string,
  instanceId: string,
  snoozeMinutes: number
): Promise<TaskInstance> {
  return requestJson<TaskInstance>(
    `/api/spaces/${spaceId}/tasks/instances/${instanceId}/snooze`,
    {
      method: 'POST',
      body: JSON.stringify({ snooze_minutes: snoozeMinutes }),
    },
    'Kunne ikke utsette oppgaven'
  );
}

export async function skipTaskInstance(
  spaceId: string,
  instanceId: string,
  reason?: string
): Promise<{ instance: TaskInstance; points_earned: number }> {
  return requestJson<{ instance: TaskInstance; points_earned: number }>(
    `/api/spaces/${spaceId}/tasks/instances/${instanceId}/skip`,
    {
      method: 'POST',
      body: JSON.stringify({ reason: reason || null }),
    },
    'Kunne ikke hoppe over oppgaven'
  );
}

export async function claimTaskInstance(
  spaceId: string,
  instanceId: string,
  profileId?: string
): Promise<TaskInstance> {
  return requestJson<TaskInstance>(
    `/api/spaces/${encodeURIComponent(spaceId)}/tasks/instances/${encodeURIComponent(instanceId)}/claim`,
    {
      method: 'POST',
      body: JSON.stringify(profileId ? { profile_id: profileId } : {}),
    },
    'Kunne ikke ta oppgaven'
  );
}

export async function seedHouseholdTasks(
  spaceId: string
): Promise<{
  created_definitions: number;
  created_follow_up_rules: number;
  created_initial_instances: number;
  total_catalog_definitions: number;
}> {
  return requestJson<{
    created_definitions: number;
    created_follow_up_rules: number;
    created_initial_instances: number;
    total_catalog_definitions: number;
  }>(
    `/api/spaces/${spaceId}/tasks/seed`,
    {
      method: 'POST',
      body: JSON.stringify({ spawn_initial_instances: true }),
    },
    'Kunne ikke seede oppgavekatalog'
  );
}

export async function fetchRewardSummary(
  spaceId: string,
  signal?: AbortSignal
): Promise<RewardSummary> {
  return requestJson<RewardSummary>(
    `/api/spaces/${encodeURIComponent(spaceId)}/rewards/summary`,
    { method: 'GET', signal },
    'Kunne ikke hente poengoversikt'
  );
}

export async function redeemRewards(
  spaceId: string,
  points: number,
  reason: string,
  memberId?: string,
  memberProfileId?: string
): Promise<{ new_balance: number }> {
  return requestJson<{ new_balance: number }>(
    `/api/spaces/${encodeURIComponent(spaceId)}/rewards/redeem`,
    {
      method: 'POST',
      body: JSON.stringify({
        points,
        reason,
        ...(memberProfileId
          ? { member_profile_id: memberProfileId }
          : memberId
          ? { member_id: memberId }
          : {}),
      }),
    },
    'Kunne ikke løse inn poeng'
  );
}
