import { CreateLifecycleTaskResponse, LifecycleAlertsResponse } from '../types/domain';
import { requestJson } from './http';

export async function fetchLifecycleAlerts(
  spaceId: string,
  params: { domain?: string; withinDays?: number } = {}
): Promise<LifecycleAlertsResponse> {
  const query = new URLSearchParams();
  if (params.domain) query.set('domain', params.domain);
  if (params.withinDays !== undefined) query.set('within_days', String(params.withinDays));
  const qs = query.toString();
  return requestJson<LifecycleAlertsResponse>(
    `/api/spaces/${spaceId}/lifecycle/alerts${qs ? `?${qs}` : ''}`,
    { method: 'GET' },
    'Failed to fetch lifecycle alerts'
  );
}

export async function createTaskFromLifecycleAlert(
  spaceId: string,
  itemId: string,
  alertType?: string
): Promise<CreateLifecycleTaskResponse> {
  return requestJson<CreateLifecycleTaskResponse>(
    `/api/spaces/${spaceId}/lifecycle/alerts/${itemId}/create-task`,
    {
      method: 'POST',
      body: JSON.stringify(alertType ? { alert_type: alertType } : {}),
    },
    'Failed to create maintenance task'
  );
}
