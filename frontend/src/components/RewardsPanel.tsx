import React, { useRef, useState } from 'react';
import { Award, RefreshCw, Trophy, X } from 'lucide-react';
import { CurrentUser, RewardSummary } from '../types/domain';
import { redeemRewards } from '../api/tasks';

interface RewardsPanelProps {
  spaceId: string;
  rewardSummary: RewardSummary | null;
  currentUser: CurrentUser | null;
  isLoading: boolean;
  canRedeem: boolean;
  onRefresh: () => void | Promise<void>;
  onClose: () => void;
  onShowToast: (message: string, type?: 'success' | 'error') => void;
  onRewardRedeemed: () => void | Promise<void>;
}

export const RewardsPanel: React.FC<RewardsPanelProps> = ({
  spaceId,
  rewardSummary,
  currentUser,
  isLoading,
  canRedeem,
  onRefresh,
  onClose,
  onShowToast,
  onRewardRedeemed,
}) => {
  const [redeemPoints, setRedeemPoints] = useState<string>('20');
  const [redeemReason, setRedeemReason] = useState<string>('');
  const [isRedeeming, setIsRedeeming] = useState<boolean>(false);
  const redeemingRef = useRef<boolean>(false);

  const handleRedeem = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!canRedeem || redeemingRef.current) return;

    const pts = parseInt(redeemPoints, 10);
    const reason = redeemReason.trim();
    if (Number.isNaN(pts) || pts < 1 || !reason) return;

    redeemingRef.current = true;
    setIsRedeeming(true);
    try {
      const res = await redeemRewards(spaceId, pts, reason);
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
      aria-label="Poengoversikt"
      className="w-80 bg-white dark:bg-slate-900 border-l border-slate-200 dark:border-slate-800 flex flex-col shrink-0 overflow-hidden transition-colors"
    >
      {/* Header */}
      <div className="p-3.5 border-b border-slate-100 dark:border-slate-800 flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 min-w-0">
          <Trophy className="w-4 h-4 text-amber-500 shrink-0" />
          <h3 className="text-xs font-bold uppercase tracking-wider text-slate-800 dark:text-slate-200 truncate">
            Poengoversikt
          </h3>
          <span className="text-[10px] font-medium px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-400">
            RewardLedger
          </span>
        </div>

        <div className="flex items-center gap-1 shrink-0">
          <button
            type="button"
            onClick={() => void onRefresh()}
            title="Oppdater poengoversikt"
            aria-label="Oppdater poengoversikt"
            className="p-1 rounded-md text-slate-500 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 hover:text-slate-800 dark:hover:text-slate-200 transition-colors"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${isLoading ? 'animate-spin' : ''}`} />
          </button>
          <button
            type="button"
            onClick={onClose}
            data-testid="rewards-panel-close"
            title="Lukk poengoversikt"
            aria-label="Lukk poengoversikt"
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
          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
            Husstandsmedlemmer
          </div>
          {rewardSummary?.members.length ? (
            rewardSummary.members.map((m) => {
              const isCurrentUser =
                Boolean(currentUser?.actor_id && m.member_id === currentUser.actor_id) ||
                Boolean(currentUser?.email && m.email === currentUser.email);

              return (
                <div
                  key={m.member_id}
                  data-testid={`reward-member-${m.member_id}`}
                  className={`flex items-center justify-between p-2.5 rounded-xl border transition-colors ${
                    isCurrentUser
                      ? 'bg-amber-50/70 dark:bg-amber-950/30 border-amber-300 dark:border-amber-700/80'
                      : 'bg-slate-50 dark:bg-slate-800/70 border-slate-200 dark:border-slate-700'
                  }`}
                >
                  <div className="min-w-0 pr-2">
                    <div className="flex items-center gap-1.5">
                      <span className="text-xs font-semibold text-slate-800 dark:text-slate-100 truncate">
                        {m.email}
                      </span>
                      {isCurrentUser && (
                        <span className="px-1.5 py-0.5 text-[10px] font-bold rounded bg-amber-100 dark:bg-amber-900/70 text-amber-800 dark:text-amber-200 shrink-0">
                          Deg
                        </span>
                      )}
                    </div>
                    <div className="text-[10px] text-slate-500 dark:text-slate-400">
                      {m.role_name || 'MEMBER'}
                    </div>
                  </div>
                  <div className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-amber-50 dark:bg-amber-950/60 border border-amber-200 dark:border-amber-800 text-amber-700 dark:text-amber-300 text-xs font-bold shrink-0">
                    <Award className="w-3.5 h-3.5" />
                    {m.balance} p
                  </div>
                </div>
              );
            })
          ) : isLoading ? (
            <div className="space-y-2 animate-pulse" aria-label="Laster poengoversikt">
              <div className="h-12 rounded-xl bg-slate-100 dark:bg-slate-800" />
              <div className="h-12 rounded-xl bg-slate-100 dark:bg-slate-800" />
            </div>
          ) : (
            <p className="text-xs text-slate-500 dark:text-slate-400">Ingen medlemmer registrert.</p>
          )}
        </div>

        {/* Redeem Points Form */}
        {canRedeem ? (
          <form
            onSubmit={handleRedeem}
            className="p-3 rounded-xl bg-slate-50 dark:bg-slate-800/50 border border-slate-200 dark:border-slate-700 space-y-2"
          >
            <div className="text-[11px] font-bold text-slate-700 dark:text-slate-200">
              Løs inn poeng
            </div>
            <div className="flex gap-2">
              <input
                type="number"
                min={1}
                value={redeemPoints}
                onChange={(e) => setRedeemPoints(e.target.value)}
                aria-label="Antall poeng å løse inn"
                className="w-20 px-2.5 py-1.5 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100"
                placeholder="Poeng"
              />
              <input
                type="text"
                value={redeemReason}
                onChange={(e) => setRedeemReason(e.target.value)}
                aria-label="Belønning eller begrunnelse"
                className="flex-1 px-2.5 py-1.5 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100"
                placeholder="Belønning (f.eks. Kino)..."
              />
            </div>
            <button
              type="submit"
              disabled={!redeemReason.trim() || isRedeeming}
              data-testid="redeem-rewards-submit"
              className="w-full py-1.5 text-xs font-semibold rounded-lg bg-amber-600 hover:bg-amber-700 disabled:opacity-50 text-white transition-colors"
            >
              {isRedeeming ? 'Registrerer...' : 'Løs inn poeng'}
            </button>
          </form>
        ) : (
          <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-800/50 border border-slate-200 dark:border-slate-700 text-[11px] text-slate-500 dark:text-slate-400">
            Kun medlemmer med skrivetilgang (<span className="font-mono">space:write</span>) kan løse inn poeng.
          </div>
        )}

        {/* Recent Ledger Events */}
        <div className="space-y-2">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
            Siste poenghendelser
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
                    <div className="text-[10px] text-slate-400 truncate">
                      {entry.member_email || entry.member_id}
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
            <p className="text-xs text-slate-500 dark:text-slate-400">Ingen poeng logget ennå.</p>
          )}
        </div>
      </div>
    </aside>
  );
};
