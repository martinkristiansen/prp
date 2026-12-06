import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Award, CheckCircle2, Eye, EyeOff, RefreshCw, Sparkles, Trophy, X } from 'lucide-react';
import { CurrentUser, DataQualityQuest, RewardSummary } from '../types/domain';
import { redeemRewards } from '../api/tasks';
import { claimQuest, fetchQuests } from '../api/quests';
import { resolveActorDisplayName } from '../features/people';
import { useI18n } from '../i18n/I18nContext';

interface RewardsPanelProps {
  spaceId: string;
  rewardSummary: RewardSummary | null;
  currentUser: CurrentUser | null;
  actorDisplayNames?: Record<string, string | null>;
  isLoading: boolean;
  canRedeem: boolean;
  refreshTrigger?: number;
  onRefresh: () => void | Promise<void>;
  onClose: () => void;
  onShowToast: (message: string, type?: 'success' | 'error') => void;
  onRewardRedeemed: () => void | Promise<void>;
  onNavigateModule?: (mod: 'inventory' | 'food' | 'tasks') => void;
}

export const RewardsPanel: React.FC<RewardsPanelProps> = ({
  spaceId,
  rewardSummary,
  currentUser,
  actorDisplayNames,
  isLoading,
  canRedeem,
  refreshTrigger = 0,
  onRefresh,
  onClose,
  onShowToast,
  onRewardRedeemed,
  onNavigateModule,
}) => {
  const { t } = useI18n();
  const [redeemPoints, setRedeemPoints] = useState<string>('20');
  const [redeemReason, setRedeemReason] = useState<string>('');
  const [redeemTargetProfileId, setRedeemTargetProfileId] = useState<string>('');
  const [isRedeeming, setIsRedeeming] = useState<boolean>(false);
  const redeemingRef = useRef<boolean>(false);

  const isOwner = currentUser?.role?.toUpperCase() === 'OWNER';
  const redeemableProfiles = (rewardSummary?.members || []).filter(
    (m) => Boolean(m.profile_id) && (isOwner ? m.is_linked === false || m.profile_id === currentUser?.profile_id : m.profile_id === currentUser?.profile_id)
  );

  const [questsEnabled, setQuestsEnabled] = useState<boolean>(() => {
    if (typeof window !== 'undefined') {
      const saved = localStorage.getItem('prp-quests-enabled');
      if (saved === 'false') return false;
    }
    return true;
  });
  const [quests, setQuests] = useState<DataQualityQuest[]>([]);
  const [claimingKey, setClaimingKey] = useState<string | null>(null);
  const claimingRef = useRef<boolean>(false);

  const loadQuests = useCallback(async () => {
    if (!spaceId.trim() || !questsEnabled) return;
    try {
      const ov = await fetchQuests(spaceId);
      setQuests(ov.quests || []);
    } catch {
      setQuests([]);
    }
  }, [spaceId, questsEnabled]);

  useEffect(() => {
    void loadQuests();
  }, [loadQuests, refreshTrigger]);

  const handleToggleQuests = () => {
    setQuestsEnabled((prev) => {
      const next = !prev;
      if (typeof window !== 'undefined') {
        localStorage.setItem('prp-quests-enabled', String(next));
      }
      return next;
    });
  };

  const handleClaimQuest = async (quest: DataQualityQuest) => {
    if (!canRedeem || claimingRef.current || quest.status !== 'CLAIMABLE') return;
    claimingRef.current = true;
    setClaimingKey(quest.quest_key);
    try {
      const res = await claimQuest(spaceId, quest.quest_key);
      setQuests(res.overview.quests || []);
      onShowToast(
        t.quests.claimSuccessToast.replace('{n}', String(res.points_awarded)),
        'success'
      );
      await onRewardRedeemed();
    } catch (err: any) {
      onShowToast(err?.message || 'Could not claim quest', 'error');
    } finally {
      claimingRef.current = false;
      setClaimingKey(null);
    }
  };

  const handleRedeem = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!canRedeem || redeemingRef.current) return;

    const pts = parseInt(redeemPoints, 10);
    const reason = redeemReason.trim();
    if (Number.isNaN(pts) || pts < 1 || !reason) return;

    redeemingRef.current = true;
    setIsRedeeming(true);
    try {
      const targetProfileId =
        isOwner && redeemTargetProfileId
          ? redeemTargetProfileId
          : currentUser?.profile_id || undefined;
      const res = await redeemRewards(spaceId, pts, reason, undefined, targetProfileId);
      setRedeemReason('');
      onShowToast(`Innløst ${pts} poeng! Ny saldo: ${res.new_balance} p.`, 'success');
      await onRewardRedeemed();
    } catch (err: any) {
      onShowToast(err.message || 'Innløsning feilet', 'error');
    } finally {
      redeemingRef.current = false;
      setIsRedeeming(false);
    }
  };

  return (
    <aside
      data-testid="rewards-panel"
      aria-label={t.rewards.title}
      className="fixed inset-x-0 bottom-0 max-h-[85vh] rounded-t-2xl shadow-2xl z-40 lg:static lg:max-h-none lg:rounded-none lg:shadow-none w-full lg:w-80 bg-white dark:bg-slate-900 border-t lg:border-t-0 lg:border-l border-slate-200 dark:border-slate-800 flex flex-col shrink-0 overflow-hidden transition-colors"
    >
      <div className="lg:hidden flex justify-center pt-2 pb-0.5">
        <span className="w-10 h-1 rounded-full bg-slate-300 dark:bg-slate-700" />
      </div>
      {/* Header */}
      <div className="p-3.5 border-b border-slate-100 dark:border-slate-800 flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 min-w-0">
          <Trophy className="w-4 h-4 text-amber-500 shrink-0" />
          <h3 className="text-xs font-bold uppercase tracking-wider text-slate-800 dark:text-slate-200 truncate">
            {t.rewards.title}
          </h3>
        </div>

        <div className="flex items-center gap-1 shrink-0">
          <button
            type="button"
            onClick={() => {
              void onRefresh();
              void loadQuests();
            }}
            title={t.common.refresh}
            aria-label={t.common.refresh}
            className="p-1 rounded-md text-slate-500 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 hover:text-slate-800 dark:hover:text-slate-200 transition-colors"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${isLoading ? 'animate-spin' : ''}`} />
          </button>
          <button
            type="button"
            onClick={onClose}
            data-testid="rewards-panel-close"
            title={t.common.close}
            aria-label={t.common.close}
            className="p-1 rounded-md text-slate-500 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 hover:text-slate-800 dark:hover:text-slate-200 transition-colors"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {/* Scrollable Body */}
      <div className="flex-1 overflow-y-auto p-4 space-y-5">
        {/* Member Balances */}
        <div className="space-y-2">
          <div className="text-xs font-semibold text-slate-500 dark:text-slate-400">
            {t.rewards.members}
          </div>
          {rewardSummary?.members.length ? (
            rewardSummary.members.map((m) => {
              const rowKey = m.profile_id || m.member_id || m.display_name;
              const isCurrentUser =
                Boolean(currentUser?.actor_id && m.member_id && m.member_id === currentUser.actor_id) ||
                Boolean(currentUser?.profile_id && m.profile_id && m.profile_id === currentUser.profile_id);

              return (
                <div
                  key={rowKey}
                  data-testid={`reward-member-${rowKey}`}
                  className={`flex items-center justify-between p-2.5 rounded-xl border transition-colors ${
                    isCurrentUser
                      ? 'bg-blue-50/70 dark:bg-blue-950/30 border-blue-200 dark:border-blue-800'
                      : 'bg-slate-50 dark:bg-slate-800/70 border-slate-200 dark:border-slate-700'
                  }`}
                >
                  <div className="min-w-0 pr-2">
                    <div className="flex items-center gap-1.5">
                      <span className="text-xs font-semibold text-slate-800 dark:text-slate-100 truncate">
                        {m.member_id && actorDisplayNames && Object.prototype.hasOwnProperty.call(actorDisplayNames, m.member_id)
                          ? resolveActorDisplayName(m.member_id, actorDisplayNames, t.common.formerMember)
                          : m.display_name}
                      </span>
                      {isCurrentUser && (
                        <span className="px-1.5 py-0.5 text-xs font-semibold rounded bg-blue-100 dark:bg-blue-900/70 text-blue-800 dark:text-blue-200 shrink-0">
                          {t.common.you}
                        </span>
                      )}
                    </div>
                    <div className="text-xs text-slate-500 dark:text-slate-400">
                      {m.is_linked === false ? (m.profile_kind || 'RESIDENT') : (m.role_name || 'MEMBER')}
                    </div>
                  </div>
                  <div className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 text-slate-800 dark:text-slate-100 text-xs font-bold shrink-0">
                    <Award className="w-3.5 h-3.5 text-amber-500" />
                    {m.balance} p
                  </div>
                </div>
              );
            })
          ) : isLoading ? (
            <div className="space-y-2 animate-pulse" aria-label={t.common.loading}>
              <div className="h-12 rounded-xl bg-slate-100 dark:bg-slate-800" />
              <div className="h-12 rounded-xl bg-slate-100 dark:bg-slate-800" />
            </div>
          ) : (
            <p className="text-xs text-slate-500 dark:text-slate-400">{t.rewards.noMembers}</p>
          )}
        </div>

        {/* Redeem Points Form */}
        {canRedeem ? (
          <form
            onSubmit={handleRedeem}
            className="p-3 rounded-xl bg-slate-50 dark:bg-slate-800/50 border border-slate-200 dark:border-slate-700 space-y-2"
          >
            <div className="text-xs font-semibold text-slate-700 dark:text-slate-200">
              {t.rewards.redeemTitle}
            </div>
            {isOwner && redeemableProfiles.length > 1 && (
              <select
                aria-label="Mottakerprofil for innløsning"
                data-testid="rewards-redeem-target-select"
                value={redeemTargetProfileId}
                onChange={(e) => setRedeemTargetProfileId(e.target.value)}
                className="w-full px-2.5 py-1.5 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100"
              >
                <option value="">{t.common.you}</option>
                {redeemableProfiles
                  .filter((m) => m.profile_id !== currentUser?.profile_id)
                  .map((m) => (
                    <option key={m.profile_id!} value={m.profile_id!}>
                      {m.display_name} ({m.balance} p)
                    </option>
                  ))}
              </select>
            )}
            <div className="flex gap-2">
              <input
                type="number"
                min={1}
                value={redeemPoints}
                onChange={(e) => setRedeemPoints(e.target.value)}
                aria-label={t.rewards.pointsLabel}
                className="w-20 px-2.5 py-1.5 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100"
                placeholder={t.rewards.pointsLabel}
              />
              <input
                type="text"
                value={redeemReason}
                onChange={(e) => setRedeemReason(e.target.value)}
                aria-label={t.rewards.reasonPlaceholder}
                className="flex-1 px-2.5 py-1.5 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100"
                placeholder={t.rewards.reasonPlaceholder}
              />
            </div>
            <button
              type="submit"
              disabled={!redeemReason.trim() || isRedeeming}
              data-testid="redeem-rewards-submit"
              className="w-full py-1.5 text-xs font-semibold rounded-lg bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white transition-colors"
            >
              {isRedeeming ? t.common.loading : t.rewards.redeemBtn}
            </button>
          </form>
        ) : (
          <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-800/50 border border-slate-200 dark:border-slate-700 text-xs text-slate-500 dark:text-slate-400">
            {t.moreMenu.requiresWrite}
          </div>
        )}

        {/* Opt-in Data Quality Quests (PRP-CAP-022) */}
        <div data-testid="data-quality-quests-section" className="space-y-2.5 pt-1 border-t border-slate-100 dark:border-slate-800">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-600 dark:text-slate-300">
              <Sparkles className="w-3.5 h-3.5 text-blue-500 shrink-0" />
              <span>{t.quests.sectionTitle}</span>
            </div>
            <button
              type="button"
              onClick={handleToggleQuests}
              data-testid="quests-visibility-toggle"
              className="inline-flex items-center gap-1 text-xs font-medium text-slate-500 dark:text-slate-400 hover:text-slate-800 dark:hover:text-slate-200 px-1.5 py-0.5 rounded hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
            >
              {questsEnabled ? (
                <>
                  <EyeOff className="w-3 h-3" />
                  <span>{t.quests.hideQuests}</span>
                </>
              ) : (
                <>
                  <Eye className="w-3 h-3" />
                  <span>{t.quests.showQuests}</span>
                </>
              )}
            </button>
          </div>

          {!questsEnabled ? (
            <p className="text-xs text-slate-400 dark:text-slate-500">{t.quests.hiddenHint}</p>
          ) : (
            <div className="space-y-2">
              {quests.map((q) => {
                const trackCopy = t.quests.tracks[q.quest_key] || {
                  title: q.quest_key,
                  desc: `${q.current_count}/${q.milestone_target}`,
                };
                const isClaimable = q.status === 'CLAIMABLE';
                const isClaimed = q.status === 'CLAIMED';

                return (
                  <div
                    key={q.quest_key}
                    data-testid={`quest-card-${q.quest_key}`}
                    className={`p-2.5 rounded-xl border space-y-2 transition-colors ${
                      isClaimable
                        ? 'bg-emerald-50/70 dark:bg-emerald-950/30 border-emerald-200 dark:border-emerald-800'
                        : 'bg-slate-50/70 dark:bg-slate-800/50 border-slate-200 dark:border-slate-700'
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <div className="text-xs font-semibold text-slate-800 dark:text-slate-100">
                          {trackCopy.title}
                        </div>
                        <div className="text-xs text-slate-500 dark:text-slate-400 leading-snug">
                          {trackCopy.desc}
                        </div>
                      </div>
                      <span className="shrink-0 text-xs font-bold px-2 py-0.5 rounded-full bg-amber-100 dark:bg-amber-950/60 text-amber-800 dark:text-amber-300 border border-amber-200 dark:border-amber-800">
                        +{q.points_reward} p
                      </span>
                    </div>

                    <div className="space-y-1">
                      <div className="flex items-center justify-between text-xs text-slate-500 dark:text-slate-400">
                        <span>
                          {Math.min(q.current_count, q.milestone_target)} / {q.milestone_target}
                        </span>
                        <span>{q.progress_percent}%</span>
                      </div>
                      <div className="h-1.5 rounded-full bg-slate-200 dark:bg-slate-700 overflow-hidden">
                        <div
                          className={`h-full rounded-full transition-all ${
                            isClaimed || isClaimable ? 'bg-emerald-500' : 'bg-blue-600'
                          }`}
                          style={{ width: `${q.progress_percent}%` }}
                        />
                      </div>
                    </div>

                    <div className="flex items-center justify-between gap-2 pt-0.5">
                      {onNavigateModule && (
                        <button
                          type="button"
                          onClick={() => onNavigateModule(q.target_module)}
                          className="text-xs font-medium text-blue-600 dark:text-blue-400 hover:underline"
                        >
                          {t.quests.goToModule}
                        </button>
                      )}
                      <div className="ml-auto">
                        {isClaimed ? (
                          <span className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-700 dark:text-emerald-300">
                            <CheckCircle2 className="w-3.5 h-3.5" />
                            {t.quests.claimed}
                          </span>
                        ) : isClaimable && canRedeem ? (
                          <button
                            type="button"
                            disabled={claimingKey === q.quest_key}
                            onClick={() => void handleClaimQuest(q)}
                            data-testid={`claim-quest-${q.quest_key}`}
                            className="px-2.5 py-1 text-xs font-semibold rounded-lg bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 text-white transition-colors"
                          >
                            {claimingKey === q.quest_key
                              ? t.quests.claiming
                              : t.quests.claimReward.replace('{n}', String(q.points_reward))}
                          </button>
                        ) : (
                          <span className="text-xs text-slate-400 dark:text-slate-500">
                            {t.quests.inProgress}
                          </span>
                        )}
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* Recent Ledger Events */}
        <div className="space-y-2">
          <div className="text-xs font-semibold text-slate-500 dark:text-slate-400">
            {t.rewards.recentEvents}
          </div>
          {rewardSummary?.recent_ledger.length ? (
            <div className="space-y-1.5">
              {rewardSummary.recent_ledger.map((entry) => (
                <div
                  key={entry.id}
                  data-testid={`reward-ledger-entry-${entry.id}`}
                  className="p-2 rounded-lg border border-slate-100 dark:border-slate-800 bg-white dark:bg-slate-900/80 text-xs flex items-start justify-between gap-2"
                >
                  <div className="min-w-0">
                    <div className="font-medium text-slate-800 dark:text-slate-200 truncate">
                      {entry.reason}
                    </div>
                    <div className="text-xs text-slate-400 truncate">
                      {entry.member_display_name ||
                        (entry.member_id && actorDisplayNames && Object.prototype.hasOwnProperty.call(actorDisplayNames, entry.member_id)
                          ? resolveActorDisplayName(entry.member_id, actorDisplayNames, t.common.formerMember)
                          : t.common.formerMember)}
                    </div>
                  </div>
                  <span
                    className={`font-bold shrink-0 ${
                      entry.points_delta >= 0
                        ? 'text-emerald-600 dark:text-emerald-400'
                        : 'text-rose-600 dark:text-rose-400'
                    }`}
                  >
                    {entry.points_delta >= 0 ? `+${entry.points_delta}` : entry.points_delta}
                  </span>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-xs text-slate-500 dark:text-slate-400">{t.rewards.noEvents}</p>
          )}
        </div>
      </div>
    </aside>
  );
};
