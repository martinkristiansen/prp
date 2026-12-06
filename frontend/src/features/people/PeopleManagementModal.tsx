import React, { useCallback, useEffect, useState } from 'react';
import {
  Archive,
  Download,
  KeyRound,
  RotateCcw,
  ShieldAlert,
  Trash2,
  UserMinus,
  UserPlus,
  Users,
  X,
} from 'lucide-react';
import { deleteCurrentAccount } from '../../api/auth';
import {
  fetchSpaceMemberships,
  grantSpaceMembership,
  revokeSpaceMembership,
  updateSpaceMembershipRole,
} from '../../api/memberships';
import {
  archiveSpacePerson,
  createSpacePerson,
  eraseSpacePerson,
  exportSpacePerson,
  fetchSpacePeople,
  restoreSpacePerson,
  updateSpacePerson,
} from '../../api/people';
import { useI18n } from '../../i18n/I18nContext';
import type {
  CurrentUser,
  MemberProfileSummary,
  RevokeProfileOutcome,
  SpaceMembershipSummary,
  SpaceRoleName,
} from '../../types/domain';

interface PeopleManagementModalProps {
  isOpen: boolean;
  spaceId: string;
  currentUser: CurrentUser | null;
  canWrite: boolean;
  canAdmin: boolean;
  onClose: () => void;
  onShowToast: (message: string, type?: 'success' | 'error') => void;
  onPeopleChanged: () => void;
}

export const PeopleManagementModal: React.FC<PeopleManagementModalProps> = ({
  isOpen,
  spaceId,
  currentUser,
  canWrite,
  canAdmin,
  onClose,
  onShowToast,
  onPeopleChanged,
}) => {
  const { locale } = useI18n();
  const isNo = locale === 'no';
  const [activeTab, setActiveTab] = useState<'profiles' | 'memberships'>('profiles');
  const [people, setPeople] = useState<MemberProfileSummary[]>([]);
  const [memberships, setMemberships] = useState<SpaceMembershipSummary[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [isLoadingMemberships, setIsLoadingMemberships] = useState(false);
  const [displayName, setDisplayName] = useState('');
  const [profileKind, setProfileKind] = useState<'RESIDENT' | 'GUEST'>('RESIDENT');
  const [householdRole, setHouseholdRole] = useState('');
  const [guestDays, setGuestDays] = useState('7');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [confirmEraseId, setConfirmEraseId] = useState<string | null>(null);
  const [confirmArchiveId, setConfirmArchiveId] = useState<string | null>(null);
  const [confirmDeleteAccount, setConfirmDeleteAccount] = useState(false);
  const [eraseProfilesOnAccountDelete, setEraseProfilesOnAccountDelete] = useState(false);
  const [isDeletingAccount, setIsDeletingAccount] = useState(false);

  // OWNER-only Membership grant & revoke state
  const [grantSubjectId, setGrantSubjectId] = useState('');
  const [grantEmail, setGrantEmail] = useState('');
  const [grantRole, setGrantRole] = useState<SpaceRoleName>('MEMBER');
  const [grantLinkProfileId, setGrantLinkProfileId] = useState('');
  const [grantDisplayName, setGrantDisplayName] = useState('');
  const [isGranting, setIsGranting] = useState(false);
  const [confirmRevokeId, setConfirmRevokeId] = useState<string | null>(null);

  const loadPeople = useCallback(async () => {
    if (!spaceId.trim()) return;
    setIsLoading(true);
    try {
      const res = await fetchSpacePeople(spaceId, { includeInactive: true });
      setPeople(res.people || []);
    } catch (err: any) {
      onShowToast(err?.message || 'Failed to load people', 'error');
    } finally {
      setIsLoading(false);
    }
  }, [spaceId, onShowToast]);

  const loadMemberships = useCallback(async () => {
    if (!spaceId.trim() || !canAdmin) return;
    setIsLoadingMemberships(true);
    try {
      const res = await fetchSpaceMemberships(spaceId, { includeRevoked: true });
      setMemberships(res.memberships || []);
    } catch (err: any) {
      onShowToast(err?.message || 'Failed to load memberships', 'error');
    } finally {
      setIsLoadingMemberships(false);
    }
  }, [spaceId, canAdmin, onShowToast]);

  useEffect(() => {
    if (!isOpen) return;
    setActiveTab('profiles');
    setProfileKind(canAdmin ? 'RESIDENT' : 'GUEST');
    setConfirmEraseId(null);
    setConfirmRevokeId(null);
    void loadPeople();
    if (canAdmin) {
      void loadMemberships();
    }
  }, [isOpen, canAdmin, loadPeople, loadMemberships]);

  useEffect(() => {
    if (!isOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleaned = displayName.trim();
    if (!cleaned || isSubmitting) return;
    setIsSubmitting(true);
    try {
      let expiresAt: string | null = null;
      if (profileKind === 'GUEST') {
        const days = Math.max(1, parseInt(guestDays, 10) || 7);
        expiresAt = new Date(Date.now() + days * 24 * 60 * 60 * 1000).toISOString();
      }
      await createSpacePerson(spaceId, {
        display_name: cleaned,
        profile_kind: profileKind,
        household_role: householdRole.trim() || null,
        expires_at: expiresAt,
      });
      setDisplayName('');
      setHouseholdRole('');
      await loadPeople();
      onPeopleChanged();
      onShowToast(
        isNo ? `La til ${cleaned} i husstanden` : `Added ${cleaned} to household`,
        'success'
      );
    } catch (err: any) {
      onShowToast(err?.message || 'Failed to add profile', 'error');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleToggleRotation = async (p: MemberProfileSummary) => {
    try {
      await updateSpacePerson(spaceId, p.id, {
        eligible_for_rotation: !p.eligible_for_rotation,
      });
      await loadPeople();
      onPeopleChanged();
    } catch (err: any) {
      onShowToast(err?.message || 'Failed to update profile', 'error');
    }
  };

  const handleArchive = async (p: MemberProfileSummary) => {
    try {
      await archiveSpacePerson(spaceId, p.id);
      await loadPeople();
      onPeopleChanged();
      onShowToast(isNo ? 'Profil arkivert' : 'Profile archived', 'success');
    } catch (err: any) {
      onShowToast(err?.message || 'Failed to archive profile', 'error');
    }
  };

  const handleRestore = async (p: MemberProfileSummary) => {
    try {
      await restoreSpacePerson(spaceId, p.id);
      await loadPeople();
      onPeopleChanged();
      onShowToast(isNo ? 'Profil gjenopprettet' : 'Profile restored', 'success');
    } catch (err: any) {
      onShowToast(err?.message || 'Failed to restore profile', 'error');
    }
  };

  const handleErase = async (p: MemberProfileSummary) => {
    try {
      await eraseSpacePerson(spaceId, p.id);
      setConfirmEraseId(null);
      await loadPeople();
      onPeopleChanged();
      onShowToast(isNo ? 'Profildata slettet' : 'Profile PII erased', 'success');
    } catch (err: any) {
      onShowToast(err?.message || 'Failed to erase profile', 'error');
    }
  };

  const handleExport = async (p: MemberProfileSummary) => {
    try {
      const data = await exportSpacePerson(spaceId, p.id);
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `prp-profile-${p.id.slice(0, 8)}.json`;
      a.click();
      URL.revokeObjectURL(url);
      onShowToast(isNo ? 'JSON-eksport lastet ned' : 'JSON export downloaded', 'success');
    } catch (err: any) {
      onShowToast(err?.message || 'Failed to export profile', 'error');
    }
  };

  const handleGrantMembership = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleanedSubject = grantSubjectId.trim();
    if (!cleanedSubject || isGranting) return;
    setIsGranting(true);
    try {
      await grantSpaceMembership(spaceId, {
        subject_id: cleanedSubject,
        email: grantEmail.trim() || null,
        role_name: grantRole,
        link_profile_id: grantLinkProfileId || null,
        display_name: grantDisplayName.trim() || null,
      });
      setGrantSubjectId('');
      setGrantEmail('');
      setGrantRole('MEMBER');
      setGrantLinkProfileId('');
      setGrantDisplayName('');
      await Promise.all([loadMemberships(), loadPeople()]);
      onPeopleChanged();
      onShowToast(isNo ? 'Tilgang gitt' : 'Space access granted', 'success');
    } catch (err: any) {
      onShowToast(err?.message || 'Failed to grant access', 'error');
    } finally {
      setIsGranting(false);
    }
  };

  const handleChangeRole = async (m: SpaceMembershipSummary, nextRole: SpaceRoleName) => {
    if (nextRole === m.role_name) return;
    try {
      await updateSpaceMembershipRole(spaceId, m.id, nextRole);
      await Promise.all([loadMemberships(), loadPeople()]);
      onPeopleChanged();
      onShowToast(isNo ? 'Rolle oppdatert' : 'Role updated', 'success');
    } catch (err: any) {
      onShowToast(err?.message || 'Failed to update role', 'error');
    }
  };

  const handleRevoke = async (m: SpaceMembershipSummary, outcome: RevokeProfileOutcome) => {
    try {
      await revokeSpaceMembership(spaceId, m.id, outcome);
      setConfirmRevokeId(null);
      await Promise.all([loadMemberships(), loadPeople()]);
      onPeopleChanged();
      onShowToast(
        isNo ? 'Tilgang trukket tilbake' : 'Access revoked',
        'success'
      );
    } catch (err: any) {
      onShowToast(err?.message || 'Failed to revoke access', 'error');
    }
  };

  const unlinkedActiveProfiles = people.filter(
    (p) => !p.is_linked && p.status === 'ACTIVE' && !p.membership_id
  );

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 backdrop-blur-xs p-4"
      onClick={onClose}
    >
      <div
        data-testid="people-management-modal"
        role="dialog"
        aria-modal="true"
        aria-label={isNo ? 'Husstand & personer' : 'Household & People'}
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-xl bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-700 shadow-2xl overflow-hidden flex flex-col max-h-[85vh]"
      >
        <div className="px-5 py-4 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-indigo-50 dark:bg-indigo-950/70 text-indigo-600 dark:text-indigo-400 flex items-center justify-center">
              <Users className="w-4 h-4" />
            </div>
            <div>
              <h2 className="text-sm font-bold text-slate-900 dark:text-slate-100">
                {isNo ? 'Husstand & personer' : 'Household & People'}
              </h2>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                {isNo
                  ? 'Legg til husstandsmedlemmer uten innlogging eller midlertidige gjester'
                  : 'Manage household profiles (including passive members & temporary guests)'}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close"
            className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {canAdmin && (
          <div className="px-5 pt-2.5 border-b border-slate-200 dark:border-slate-800 flex items-center gap-2">
            <button
              type="button"
              data-testid="people-tab-profiles"
              onClick={() => setActiveTab('profiles')}
              className={`px-3 py-1.5 text-xs font-semibold border-b-2 transition-colors ${
                activeTab === 'profiles'
                  ? 'border-indigo-600 text-indigo-600 dark:text-indigo-400'
                  : 'border-transparent text-slate-500 hover:text-slate-700 dark:hover:text-slate-300'
              }`}
            >
              {isNo ? 'Husstandsprofiler' : 'Household Profiles'}
            </button>
            <button
              type="button"
              data-testid="people-tab-memberships"
              onClick={() => setActiveTab('memberships')}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold border-b-2 transition-colors ${
                activeTab === 'memberships'
                  ? 'border-indigo-600 text-indigo-600 dark:text-indigo-400'
                  : 'border-transparent text-slate-500 hover:text-slate-700 dark:hover:text-slate-300'
              }`}
            >
              <KeyRound className="w-3.5 h-3.5" />
              {isNo ? 'Tilgang & medlemskap' : 'Access & Memberships'}
            </button>
          </div>
        )}

        <div className="p-5 overflow-y-auto space-y-5">
          {activeTab === 'memberships' && canAdmin ? (
            <>
              <form
                onSubmit={(e) => void handleGrantMembership(e)}
                data-testid="membership-grant-form"
                className="p-3.5 rounded-xl bg-slate-50 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-700 space-y-3"
              >
                <div className="text-xs font-semibold text-slate-700 dark:text-slate-200 flex items-center gap-1.5">
                  <KeyRound className="w-3.5 h-3.5 text-indigo-500" />
                  {isNo ? 'Gi innloggingstilgang (verifisert subjekt-ID)' : 'Grant login access (verified subject ID)'}
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                  <input
                    type="text"
                    data-testid="membership-subject-input"
                    value={grantSubjectId}
                    onChange={(e) => setGrantSubjectId(e.target.value)}
                    placeholder={isNo ? 'Verifisert subjekt-ID (påkrevd)' : 'Verified subject ID (required)'}
                    maxLength={255}
                    required
                    className="px-3 py-1.5 text-xs rounded-lg bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-700 text-slate-900 dark:text-slate-100"
                  />
                  <input
                    type="email"
                    value={grantEmail}
                    onChange={(e) => setGrantEmail(e.target.value)}
                    placeholder={isNo ? 'Valgfri e-post' : 'Optional email'}
                    maxLength={255}
                    className="px-3 py-1.5 text-xs rounded-lg bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-700 text-slate-900 dark:text-slate-100"
                  />
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                  <select
                    data-testid="membership-role-select"
                    value={grantRole}
                    onChange={(e) => setGrantRole(e.target.value as SpaceRoleName)}
                    className="px-3 py-1.5 text-xs rounded-lg bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-700 text-slate-900 dark:text-slate-100"
                  >
                    <option value="MEMBER">MEMBER</option>
                    <option value="VIEWER">VIEWER</option>
                    <option value="OWNER">OWNER</option>
                  </select>
                  <select
                    data-testid="membership-link-profile-select"
                    value={grantLinkProfileId}
                    onChange={(e) => setGrantLinkProfileId(e.target.value)}
                    className="px-3 py-1.5 text-xs rounded-lg bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-700 text-slate-900 dark:text-slate-100"
                  >
                    <option value="">
                      {isNo ? 'Opprett ny profil automatisk' : 'Create new profile automatically'}
                    </option>
                    {unlinkedActiveProfiles.map((p) => (
                      <option key={p.id} value={p.id}>
                        {isNo ? `Koble til ${p.display_name}` : `Link to ${p.display_name}`}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="flex items-center gap-2.5">
                  {!grantLinkProfileId && (
                    <input
                      type="text"
                      value={grantDisplayName}
                      onChange={(e) => setGrantDisplayName(e.target.value)}
                      placeholder={isNo ? 'Valgfritt visningsnavn' : 'Optional display name'}
                      maxLength={100}
                      className="flex-1 px-3 py-1.5 text-xs rounded-lg bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-700 text-slate-900 dark:text-slate-100"
                    />
                  )}
                  <button
                    type="submit"
                    data-testid="membership-grant-submit"
                    disabled={isGranting || !grantSubjectId.trim()}
                    className="ml-auto px-3.5 py-1.5 text-xs font-semibold rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white disabled:opacity-50"
                  >
                    {isNo ? 'Gi tilgang' : 'Grant access'}
                  </button>
                </div>
              </form>

              <div className="space-y-2">
                {isLoadingMemberships && memberships.length === 0 ? (
                  <div className="text-xs text-slate-400 py-4 text-center">
                    {isNo ? 'Laster...' : 'Loading...'}
                  </div>
                ) : (
                  memberships.map((m) => (
                    <div
                      key={m.id}
                      data-testid={`membership-row-${m.id}`}
                      className="p-3 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/80 space-y-2"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <div className="min-w-0">
                          <div className="flex items-center gap-1.5 flex-wrap">
                            <span className="text-xs font-semibold text-slate-900 dark:text-slate-100 truncate">
                              {m.linked_profile_display_name ||
                                (m.linked_profile_id
                                  ? isNo
                                    ? 'Tidligere medlem (Slettet)'
                                    : 'Former member (Erased)'
                                  : isNo
                                  ? 'Uten koblet profil'
                                  : 'Unlinked membership')}
                            </span>
                            <span className="px-1.5 py-0.5 text-[10px] font-semibold rounded bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300">
                              {m.role_name}
                            </span>
                            {m.status !== 'ACTIVE' && (
                              <span className="px-1.5 py-0.5 text-[10px] font-semibold rounded bg-amber-100 dark:bg-amber-950/70 text-amber-800 dark:text-amber-300">
                                {m.status}
                              </span>
                            )}
                          </div>
                          <div className="text-[11px] text-slate-500 dark:text-slate-400 truncate mt-0.5">
                            {m.subject_id || (isNo ? 'Slettet konto' : 'Erased account')}
                            {m.email ? ` · ${m.email}` : ''}
                          </div>
                        </div>

                        {m.status === 'ACTIVE' && (
                          <div className="flex items-center gap-1.5 shrink-0">
                            <select
                              aria-label={isNo ? 'Endre rolle' : 'Change role'}
                              value={m.role_name}
                              onChange={(e) => void handleChangeRole(m, e.target.value as SpaceRoleName)}
                              className="px-2 py-1 text-[11px] rounded-md bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-700 text-slate-700 dark:text-slate-200"
                            >
                              <option value="OWNER">OWNER</option>
                              <option value="MEMBER">MEMBER</option>
                              <option value="VIEWER">VIEWER</option>
                            </select>
                            <button
                              type="button"
                              data-testid={`membership-revoke-${m.id}`}
                              onClick={() => setConfirmRevokeId(confirmRevokeId === m.id ? null : m.id)}
                              title={isNo ? 'Trekk tilbake tilgang' : 'Revoke access'}
                              className="p-1.5 rounded-md text-rose-600 hover:bg-rose-50 dark:hover:bg-rose-950/40"
                            >
                              <UserMinus className="w-3.5 h-3.5" />
                            </button>
                          </div>
                        )}
                      </div>

                      {confirmRevokeId === m.id && (
                        <div className="p-2.5 rounded-lg bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-800 text-xs text-amber-900 dark:text-amber-200 space-y-2">
                          <p>
                            {isNo
                              ? 'Velg hva som skal skje med husstandsprofilen når tilgangen trekkes tilbake:'
                              : 'Choose what happens to the household profile when access is revoked:'}
                          </p>
                          <div className="flex flex-wrap justify-end gap-2">
                            <button
                              type="button"
                              onClick={() => setConfirmRevokeId(null)}
                              className="px-2.5 py-1 rounded bg-white dark:bg-slate-800 border border-slate-300 dark:border-slate-700 text-slate-700 dark:text-slate-200"
                            >
                              {isNo ? 'Avbryt' : 'Cancel'}
                            </button>
                            <button
                              type="button"
                              onClick={() => void handleRevoke(m, 'KEEP_PASSIVE')}
                              className="px-2.5 py-1 rounded bg-indigo-600 hover:bg-indigo-700 text-white font-semibold"
                            >
                              {isNo ? 'Behold som passiv profil' : 'Keep as passive profile'}
                            </button>
                            <button
                              type="button"
                              onClick={() => void handleRevoke(m, 'ARCHIVED')}
                              className="px-2.5 py-1 rounded bg-rose-600 hover:bg-rose-700 text-white font-semibold"
                            >
                              {isNo ? 'Arkiver profil' : 'Archive profile'}
                            </button>
                          </div>
                        </div>
                      )}
                    </div>
                  ))
                )}
              </div>
            </>
          ) : (
            <>
          {canWrite && (
            <form
              onSubmit={(e) => void handleCreate(e)}
              data-testid="people-create-form"
              className="p-3.5 rounded-xl bg-slate-50 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-700 space-y-3"
            >
              <div className="text-xs font-semibold text-slate-700 dark:text-slate-200 flex items-center gap-1.5">
                <UserPlus className="w-3.5 h-3.5 text-indigo-500" />
                {isNo ? 'Legg til person' : 'Add household person'}
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                <input
                  type="text"
                  data-testid="people-display-name-input"
                  value={displayName}
                  onChange={(e) => setDisplayName(e.target.value)}
                  placeholder={isNo ? 'Visningsnavn (f.eks. Emma)' : 'Display name (e.g. Emma)'}
                  maxLength={100}
                  required
                  className="px-3 py-1.5 text-xs rounded-lg bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-700 text-slate-900 dark:text-slate-100"
                />
                <select
                  data-testid="people-kind-select"
                  value={profileKind}
                  onChange={(e) => setProfileKind(e.target.value as 'RESIDENT' | 'GUEST')}
                  className="px-3 py-1.5 text-xs rounded-lg bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-700 text-slate-900 dark:text-slate-100"
                >
                  {canAdmin && (
                    <option value="RESIDENT">
                      {isNo ? 'Fast husstandsmedlem (uten konto)' : 'Household resident (passive)'}
                    </option>
                  )}
                  <option value="GUEST">
                    {isNo ? 'Midlertidig gjest' : 'Temporary guest'}
                  </option>
                </select>
              </div>
              <div className="flex flex-wrap items-center gap-2.5">
                <input
                  type="text"
                  value={householdRole}
                  onChange={(e) => setHouseholdRole(e.target.value)}
                  placeholder={isNo ? 'Valgfri rolle (f.eks. Barn)' : 'Optional label (e.g. Child)'}
                  maxLength={30}
                  className="flex-1 min-w-[140px] px-3 py-1.5 text-xs rounded-lg bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-700 text-slate-900 dark:text-slate-100"
                />
                {profileKind === 'GUEST' && (
                  <label className="inline-flex items-center gap-1.5 text-xs text-slate-600 dark:text-slate-300">
                    <span>{isNo ? 'Utløper (dager):' : 'Expires (days):'}</span>
                    <input
                      type="number"
                      min={1}
                      max={365}
                      value={guestDays}
                      onChange={(e) => setGuestDays(e.target.value)}
                      className="w-16 px-2 py-1 text-xs rounded-lg bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-700"
                    />
                  </label>
                )}
                <button
                  type="submit"
                  data-testid="people-create-submit"
                  disabled={isSubmitting || !displayName.trim()}
                  className="px-3.5 py-1.5 text-xs font-semibold rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white disabled:opacity-50"
                >
                  {isNo ? 'Legg til' : 'Add'}
                </button>
              </div>
            </form>
          )}

          <div className="space-y-2">
            {isLoading && people.length === 0 ? (
              <div className="text-xs text-slate-400 py-4 text-center">
                {isNo ? 'Laster...' : 'Loading...'}
              </div>
            ) : (
              people.map((p) => {
                const isSelf = Boolean(currentUser?.actor_id && p.membership_id === currentUser.actor_id);
                const canManageThis = canAdmin || isSelf;
                return (
                  <div
                    key={p.id}
                    data-testid={`person-row-${p.id}`}
                    className="p-3 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/80 space-y-2"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="min-w-0">
                        <div className="flex items-center gap-1.5 flex-wrap">
                          <span className="text-xs font-semibold text-slate-900 dark:text-slate-100 truncate">
                            {p.display_name || (isNo ? 'Tidligere medlem' : 'Former member')}
                          </span>
                          <span className="px-1.5 py-0.5 text-[10px] font-semibold rounded bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300">
                            {p.is_linked
                              ? p.role_name || 'LINKED'
                              : p.profile_kind === 'GUEST'
                                ? (isNo ? 'Gjest' : 'Guest')
                                : (isNo ? 'Passiv' : 'Passive')}
                          </span>
                          {p.status !== 'ACTIVE' && (
                            <span className="px-1.5 py-0.5 text-[10px] font-semibold rounded bg-amber-100 dark:bg-amber-950/70 text-amber-800 dark:text-amber-300">
                              {p.status}
                            </span>
                          )}
                          {p.household_role && (
                            <span className="text-[11px] text-slate-500 dark:text-slate-400">
                              · {p.household_role}
                            </span>
                          )}
                        </div>
                      </div>

                      <div className="flex items-center gap-1 shrink-0">
                        {p.status === 'ACTIVE' && canManageThis && (
                          <button
                            type="button"
                            onClick={() => void handleToggleRotation(p)}
                            title={isNo ? 'Inkluder i oppgaverotasjon' : 'Include in task rotation'}
                            className={`px-2 py-1 text-[11px] rounded-md border transition-colors ${
                              p.eligible_for_rotation
                                ? 'border-emerald-200 dark:border-emerald-800 bg-emerald-50 dark:bg-emerald-950/40 text-emerald-700 dark:text-emerald-300'
                                : 'border-slate-200 dark:border-slate-700 text-slate-400'
                            }`}
                          >
                            {isNo ? 'Rotasjon' : 'Rotation'}
                          </button>
                        )}
                        {canManageThis && (
                          <button
                            type="button"
                            onClick={() => void handleExport(p)}
                            title={isNo ? 'Eksporter JSON' : 'Export JSON'}
                            className="p-1.5 rounded-md text-slate-500 hover:text-slate-800 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800"
                          >
                            <Download className="w-3.5 h-3.5" />
                          </button>
                        )}
                        {canAdmin && p.status === 'ACTIVE' && !isSelf && (
                          <button
                            type="button"
                            data-testid={`person-archive-${p.id}`}
                            onClick={() =>
                              setConfirmArchiveId(confirmArchiveId === p.id ? null : p.id)
                            }
                            title={isNo ? 'Arkiver' : 'Archive'}
                            className="p-1.5 rounded-md text-amber-600 hover:bg-amber-50 dark:hover:bg-amber-950/40"
                          >
                            <Archive className="w-3.5 h-3.5" />
                          </button>
                        )}
                        {canAdmin && p.status === 'ARCHIVED' && (
                          <button
                            type="button"
                            data-testid={`person-restore-${p.id}`}
                            onClick={() => void handleRestore(p)}
                            title={isNo ? 'Gjenopprett' : 'Restore'}
                            className="p-1.5 rounded-md text-emerald-600 hover:bg-emerald-50 dark:hover:bg-emerald-950/40"
                          >
                            <RotateCcw className="w-3.5 h-3.5" />
                          </button>
                        )}
                        {canManageThis && p.status !== 'ERASED' && (
                          <button
                            type="button"
                            data-testid={`person-erase-${p.id}`}
                            onClick={() => setConfirmEraseId(confirmEraseId === p.id ? null : p.id)}
                            title={isNo ? 'Slett profildata permanent' : 'Erase profile PII permanently'}
                            className="p-1.5 rounded-md text-rose-600 hover:bg-rose-50 dark:hover:bg-rose-950/40"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        )}
                      </div>
                    </div>

                    {confirmArchiveId === p.id && (
                      <div className="p-2.5 rounded-lg bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-800 text-xs text-amber-900 dark:text-amber-200 space-y-2">
                        <p>
                          {isNo
                            ? 'Arkivere denne profilen? Profilen skjules fra aktive oppgavelister, men kan gjenopprettes senere.'
                            : 'Archive this profile? The profile is hidden from active assignments and can be restored later.'}
                        </p>
                        <div className="flex justify-end gap-2">
                          <button
                            type="button"
                            onClick={() => setConfirmArchiveId(null)}
                            className="px-2.5 py-1 rounded bg-white dark:bg-slate-800 border border-slate-300 dark:border-slate-700 text-slate-700 dark:text-slate-200"
                          >
                            {isNo ? 'Avbryt' : 'Cancel'}
                          </button>
                          <button
                            type="button"
                            onClick={() => {
                              setConfirmArchiveId(null);
                              void handleArchive(p);
                            }}
                            className="px-2.5 py-1 rounded bg-amber-600 hover:bg-amber-700 text-white font-semibold"
                          >
                            {isNo ? 'Bekreft arkivering' : 'Confirm archive'}
                          </button>
                        </div>
                      </div>
                    )}

                    {confirmEraseId === p.id && (
                      <div className="p-2.5 rounded-lg bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-800 text-xs text-rose-800 dark:text-rose-200 space-y-2">
                        <div className="flex items-start gap-1.5">
                          <ShieldAlert className="w-4 h-4 shrink-0 mt-0.5" />
                          <span>
                            {isNo
                              ? 'Permanent sletting fjerner visningsnavnet og frigjør åpne oppgaver. Historiske logger endres ikke (vises som «Tidligere medlem»), og sikkerhetskopier utløper etter 14 dager.'
                              : 'Permanent erasure removes the display name and unassigns open tasks. Append-only history is preserved (shown as "Former member"), and backups expire after 14 days.'}
                          </span>
                        </div>
                        <div className="flex justify-end gap-2">
                          <button
                            type="button"
                            onClick={() => setConfirmEraseId(null)}
                            className="px-2.5 py-1 rounded bg-white dark:bg-slate-800 border border-slate-300 dark:border-slate-700 text-slate-700 dark:text-slate-200"
                          >
                            {isNo ? 'Avbryt' : 'Cancel'}
                          </button>
                          <button
                            type="button"
                            onClick={() => void handleErase(p)}
                            className="px-2.5 py-1 rounded bg-rose-600 hover:bg-rose-700 text-white font-semibold"
                          >
                            {isNo ? 'Bekreft sletting' : 'Confirm erase'}
                          </button>
                        </div>
                      </div>
                    )}
                  </div>
                );
              })
            )}
          </div>

          {currentUser && (
            <div className="pt-3 border-t border-slate-200 dark:border-slate-800 space-y-2">
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-semibold text-slate-600 dark:text-slate-300">
                  {isNo ? 'Kontohåndtering' : 'Account lifecycle'}
                </span>
                <button
                  type="button"
                  data-testid="account-delete-toggle"
                  onClick={() => setConfirmDeleteAccount((prev) => !prev)}
                  className="px-2.5 py-1 text-xs font-semibold rounded-lg border border-rose-300 dark:border-rose-800 text-rose-700 dark:text-rose-300 hover:bg-rose-50 dark:hover:bg-rose-950/40"
                >
                  {isNo ? 'Slett min konto' : 'Delete my account'}
                </button>
              </div>
              {confirmDeleteAccount && (
                <div className="p-3 rounded-lg bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-800 text-xs text-rose-800 dark:text-rose-200 space-y-2.5">
                  <p>
                    {isNo
                      ? 'Permanent sletting av brukerkontoen din tilbakekaller tilgangen din til alle rom. Hvis du er eneste eier av et rom, må eierskapet overføres først.'
                      : 'Permanently deleting your user account revokes your access to all Spaces. If you are the sole owner of a Space, transfer ownership first.'}
                  </p>
                  <label className="flex items-center gap-2 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={eraseProfilesOnAccountDelete}
                      onChange={(e) => setEraseProfilesOnAccountDelete(e.target.checked)}
                      className="rounded border-rose-300 text-rose-600"
                    />
                    <span>
                      {isNo
                        ? 'Slett også mine koblede husstandsprofiler permanent'
                        : 'Also permanently erase my linked household profiles'}
                    </span>
                  </label>
                  <div className="flex justify-end gap-2">
                    <button
                      type="button"
                      onClick={() => setConfirmDeleteAccount(false)}
                      className="px-2.5 py-1 rounded bg-white dark:bg-slate-800 border border-slate-300 dark:border-slate-700 text-slate-700 dark:text-slate-200"
                    >
                      {isNo ? 'Avbryt' : 'Cancel'}
                    </button>
                    <button
                      type="button"
                      disabled={isDeletingAccount}
                      data-testid="account-delete-confirm"
                      onClick={async () => {
                        setIsDeletingAccount(true);
                        try {
                          await deleteCurrentAccount(eraseProfilesOnAccountDelete);
                          onShowToast(
                            isNo ? 'Brukerkontoen ble slettet.' : 'User account deleted.',
                            'success'
                          );
                          setConfirmDeleteAccount(false);
                          onPeopleChanged();
                          onClose();
                        } catch (err: any) {
                          onShowToast(
                            err?.message ||
                              (isNo ? 'Kunne ikke slette konto' : 'Could not delete account'),
                            'error'
                          );
                        } finally {
                          setIsDeletingAccount(false);
                        }
                      }}
                      className="px-2.5 py-1 rounded bg-rose-600 hover:bg-rose-700 text-white font-semibold disabled:opacity-50"
                    >
                      {isDeletingAccount
                        ? isNo
                          ? 'Sletter...'
                          : 'Deleting...'
                        : isNo
                        ? 'Bekreft sletting av konto'
                        : 'Confirm account deletion'}
                    </button>
                  </div>
                </div>
              )}
            </div>
          )}
            </>
          )}
        </div>
      </div>
    </div>
  );
};
