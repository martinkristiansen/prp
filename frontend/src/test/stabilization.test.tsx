import React from 'react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, waitFor, cleanup } from '@testing-library/react';
import { TaskDefinitionModal } from '../features/tasks/TaskDefinitionModal';
import { TaskCompletionModal } from '../components/TaskCompletionModal';
import { RewardsPanel } from '../components/RewardsPanel';
import { HAImportModal } from '../components/HAImportModal';
import { renderEventSummary } from '../features/activity/activityEventSummary';
import { encodePathSegment, requestJson } from '../api/http';
import { I18nProvider } from '../i18n/I18nContext';
import * as peopleApi from '../api/people';
import * as templatesApi from '../api/templates';
import * as tasksApi from '../api/tasks';
import * as questsApi from '../api/quests';

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe('WP-06 Stabilization Frontend Regression Tests', () => {
  it('BUG-014: TaskDefinitionModal submits canonical default_assignee_profile_id for passive profiles and validates DIRECT mode', async () => {
    vi.spyOn(templatesApi, 'fetchItemTemplates').mockResolvedValue([]);
    vi.spyOn(peopleApi, 'fetchSpacePeople').mockResolvedValue({
      space_id: 'space-1',
      people: [
        {
          id: 'profile-passive-emma',
          space_id: 'space-1',
          membership_id: null,
          display_name: 'Emma',
          profile_kind: 'RESIDENT',
          status: 'ACTIVE',
          eligible_for_rotation: true,
          household_role: 'Child',
          expires_at: null,
          is_linked: false,
          role_name: null,
        },
      ],
      actor_display_names: {},
    });

    const onSubmitCreate = vi.fn().mockResolvedValue(undefined);
    const onSubmitUpdate = vi.fn().mockResolvedValue(undefined);

    render(
      <TaskDefinitionModal
        isOpen={true}
        mode="create"
        spaceId="space-1"
        categories={[]}
        containers={[]}
        items={[]}
        members={[]}
        onClose={vi.fn()}
        onSubmitCreate={onSubmitCreate}
        onSubmitUpdate={onSubmitUpdate}
      />
    );

    const titleInput = screen.getByLabelText(/Oppgavetittel/i);
    fireEvent.change(titleInput, { target: { value: 'Rydde rommet' } });

    const modeSelect = screen.getByLabelText(/Standard tildeling/i);
    fireEvent.change(modeSelect, { target: { value: 'DIRECT' } });

    // Submitting DIRECT without selecting an assignee must show validation error
    fireEvent.click(screen.getByTestId('task-definition-submit-btn'));
    expect(await screen.findByRole('alert')).toHaveTextContent(/Velg en aktiv husstandsprofil/i);
    expect(onSubmitCreate).not.toHaveBeenCalled();

    // Select passive profile Emma
    await waitFor(() => {
      expect(screen.getByText(/Emma \(Passiv\)/i)).toBeInTheDocument();
    });
    const assigneeSelect = screen.getByLabelText(/Ansvarlig husstandsmedlem/i);
    fireEvent.change(assigneeSelect, { target: { value: 'profile-passive-emma' } });

    fireEvent.click(screen.getByTestId('task-definition-submit-btn'));
    await waitFor(() => {
      expect(onSubmitCreate).toHaveBeenCalledTimes(1);
    });
    const payload = onSubmitCreate.mock.calls[0][0];
    expect(payload.default_assignee_profile_id).toBe('profile-passive-emma');
    expect(payload.default_assignee_id).toBeUndefined();
  });

  it('TECH-001: TaskCompletionModal passes beneficiary_profile_id for passive profile credit', async () => {
    const onSubmit = vi.fn().mockResolvedValue(undefined);
    render(
      <TaskCompletionModal
        instance={{
          id: 'inst-1',
          space_id: 'space-1',
          task_def_id: 'def-1',
          assigned_profile_id: 'profile-passive-emma',
          status: 'OPEN',
          available_at: '2026-01-01T00:00:00Z',
          created_at: '2026-01-01T00:00:00Z',
          task_title: 'Tømme oppvaskmaskin',
          estimated_minutes: 10,
          base_points: 15,
          is_chained_deadline_bonus_eligible: false,
          resource_requirements: [],
          optional_follow_ups: [],
        }}
        members={[
          {
            profile_id: 'profile-passive-emma',
            member_id: null,
            display_name: 'Emma',
            profile_kind: 'RESIDENT',
            is_linked: false,
            balance: 20,
          },
        ]}
        onClose={vi.fn()}
        onSubmit={onSubmit}
      />
    );

    const beneficiarySelect = screen.getByLabelText(/Krediter poeng til/i) as HTMLSelectElement;
    expect(beneficiarySelect.value).toBe('profile-passive-emma');

    const form = beneficiarySelect.closest('form')!;
    fireEvent.submit(form);

    await waitFor(() => {
      expect(onSubmit).toHaveBeenCalledTimes(1);
    });
    expect(onSubmit.mock.calls[0][1].beneficiary_profile_id).toBe('profile-passive-emma');
  });

  it('TECH-001: RewardsPanel exposes OWNER-only target profile selector and passes memberProfileId', async () => {
    vi.spyOn(questsApi, 'fetchQuests').mockResolvedValue({
      quests: [],
      claimable_count: 0,
      claimed_count: 0,
    });
    const redeemSpy = vi.spyOn(tasksApi, 'redeemRewards').mockResolvedValue({ new_balance: 30 });

    render(
      <I18nProvider>
        <RewardsPanel
          spaceId="space-1"
          rewardSummary={{
            space_id: 'space-1',
            members: [
              {
                profile_id: 'profile-owner',
                member_id: 'mem-owner',
                display_name: 'Owner',
                is_linked: true,
                role_name: 'OWNER',
                balance: 100,
              },
              {
                profile_id: 'profile-passive-emma',
                member_id: null,
                display_name: 'Emma',
                profile_kind: 'RESIDENT',
                is_linked: false,
                balance: 50,
              },
            ],
            recent_ledger: [],
          }}
          currentUser={{
            actor_id: 'mem-owner',
            profile_id: 'profile-owner',
            display_name: 'Owner',
            email: 'owner@example.com',
            role: 'OWNER',
            space_id: 'space-1',
            capabilities: ['space:read', 'space:write', 'space:admin'],
          }}
          isLoading={false}
          canRedeem={true}
          onRefresh={vi.fn()}
          onClose={vi.fn()}
          onShowToast={vi.fn()}
          onRewardRedeemed={vi.fn()}
        />
      </I18nProvider>
    );

    const targetSelect = screen.getByTestId('rewards-redeem-target-select') as HTMLSelectElement;
    fireEvent.change(targetSelect, { target: { value: 'profile-passive-emma' } });

    const reasonInput = screen.getByRole('textbox');
    fireEvent.change(reasonInput, { target: { value: 'Lørdagsgodt' } });

    fireEvent.submit(targetSelect.closest('form')!);

    await waitFor(() => {
      expect(redeemSpy).toHaveBeenCalledWith(
        'space-1',
        20,
        'Lørdagsgodt',
        undefined,
        'profile-passive-emma'
      );
    });
  });

  it('DISC-014: HAImportModal clears token state on close and spaceId change', () => {
    const { rerender } = render(
      <HAImportModal isOpen={true} onClose={vi.fn()} spaceId="space-1" onSuccess={vi.fn()} />
    );

    const tokenInput = screen.getByPlaceholderText(/eyJhbGci/i) as HTMLInputElement;
    fireEvent.change(tokenInput, { target: { value: 'super-secret-ha-token' } });
    expect(tokenInput.value).toBe('super-secret-ha-token');

    // Switching spaceId must wipe the token
    rerender(
      <HAImportModal isOpen={true} onClose={vi.fn()} spaceId="space-2" onSuccess={vi.fn()} />
    );
    expect((screen.getByPlaceholderText(/eyJhbGci/i) as HTMLInputElement).value).toBe('');

    // Re-enter token, close modal, and re-open -> token must be empty
    fireEvent.change(screen.getByPlaceholderText(/eyJhbGci/i), {
      target: { value: 'another-secret-token' },
    });
    rerender(
      <HAImportModal isOpen={false} onClose={vi.fn()} spaceId="space-2" onSuccess={vi.fn()} />
    );
    rerender(
      <HAImportModal isOpen={true} onClose={vi.fn()} spaceId="space-2" onSuccess={vi.fn()} />
    );
    expect((screen.getByPlaceholderText(/eyJhbGci/i) as HTMLInputElement).value).toBe('');
  });

  it('RISK-004: activityEventSummary renders readable labels for identity/module events without raw JSON', () => {
    const resolveName = () => 'Kitchen';
    const { container: c1 } = render(
      <>
        {renderEventSummary(
          {
            id: 'ev-1',
            space_id: 'space-1',
            actor_id: 'a-1',
            event_type: 'MEMBER_PROFILE_ERASED',
            payload: { profile_id: 'secret-uuid-1234' },
            created_at: '2026-01-01T00:00:00Z',
          },
          resolveName,
          null,
          'en'
        )}
      </>
    );
    expect(c1.textContent).toContain('Permanently erased profile data');
    expect(c1.textContent).not.toContain('secret-uuid-1234');

    const { container: c2 } = render(
      <>
        {renderEventSummary(
          {
            id: 'ev-2',
            space_id: 'space-1',
            actor_id: 'a-1',
            event_type: 'FUTURE_UNKNOWN_EVENT',
            payload: { internal_id: 'uuid-999' },
            created_at: '2026-01-01T00:00:00Z',
          },
          resolveName,
          null,
          'en'
        )}
      </>
    );
    expect(c2.textContent).toContain('future unknown event');
    expect(c2.textContent).not.toContain('uuid-999');
  });

  it('TECH-002: requestJson omits Content-Type on bodyless GET, handles 204, and encodePathSegment escapes slashes', async () => {
    expect(encodePathSegment('a/b?c=1')).toBe('a%2Fb%3Fc%3D1');

    const fetchMock = vi.fn().mockResolvedValue(
      new Response(null, {
        status: 204,
      })
    );
    vi.stubGlobal('fetch', fetchMock);

    const res = await requestJson<void>('/api/test', { method: 'GET' }, 'Failed');
    expect(res).toBeUndefined();
    const calledHeaders = fetchMock.mock.calls[0][1].headers as Record<string, string>;
    expect(calledHeaders['X-Requested-With']).toBe('XMLHttpRequest');
    expect(calledHeaders['Content-Type']).toBeUndefined();
  });
});
