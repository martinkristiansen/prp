import React, { useState } from 'react';
import { Boxes, CheckCircle2, ChefHat, ListChecks, MapPin, Plus, SlidersHorizontal, Sparkles } from 'lucide-react';
import { CreateContainerPayload } from '../types/domain';
import { useI18n } from '../i18n/I18nContext';
import { AddContainerModal } from './AddContainerModal';

interface OnboardingWelcomeCardProps {
  canWrite: boolean;
  onCreateFirstLocation: (payload: CreateContainerPayload) => Promise<void>;
  onSeedKitchen?: () => Promise<void>;
  onSeedRecipes?: () => Promise<void>;
  onSeedTasks?: () => Promise<void>;
}

export const OnboardingWelcomeCard: React.FC<OnboardingWelcomeCardProps> = ({
  canWrite,
  onCreateFirstLocation,
  onSeedKitchen,
  onSeedRecipes,
  onSeedTasks,
}) => {
  const { locale, setLocale, t } = useI18n();
  const [locationName, setLocationName] = useState('');
  const [isCreating, setIsCreating] = useState(false);
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [busyPack, setBusyPack] = useState<'kitchen' | 'recipes' | 'tasks' | null>(null);

  const handleQuickCreate = async (nameToCreate: string) => {
    const cleaned = nameToCreate.trim();
    if (!cleaned || isCreating || !canWrite) return;
    setIsCreating(true);
    try {
      await onCreateFirstLocation({
        name: cleaned,
        container_type: 'LOCATION',
      });
      setLocationName('');
    } finally {
      setIsCreating(false);
    }
  };

  const handleFormSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    await handleQuickCreate(locationName);
  };

  const runStarterPack = async (
    pack: 'kitchen' | 'recipes' | 'tasks',
    fn?: () => Promise<void>
  ) => {
    if (!fn || busyPack) return;
    setBusyPack(pack);
    try {
      await fn();
    } finally {
      setBusyPack(null);
    }
  };

  return (
    <div
      data-testid="onboarding-welcome-card"
      className="max-w-2xl mx-auto my-6 bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 shadow-sm p-6 sm:p-8 space-y-6"
    >
      {/* Header + Language Toggle */}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-2 max-w-lg">
          <span className="inline-flex items-center gap-1.5 text-xs font-semibold px-2.5 py-1 rounded-full bg-blue-50 dark:bg-blue-950/60 text-blue-700 dark:text-blue-300 border border-blue-200 dark:border-blue-800">
            <Sparkles className="w-3.5 h-3.5" />
            {t.onboarding.badge}
          </span>
          <h2 className="text-xl font-bold text-slate-900 dark:text-slate-100">
            {t.onboarding.title}
          </h2>
          <p className="text-sm text-slate-600 dark:text-slate-300 leading-relaxed">
            {t.onboarding.subtitle}
          </p>
        </div>

        <div
          data-testid="onboarding-locale-toggle"
          className="inline-flex items-center p-0.5 rounded-lg bg-slate-100 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-xs shrink-0"
        >
          <button
            type="button"
            onClick={() => setLocale('no')}
            className={`px-2.5 py-1 rounded-md font-semibold transition-colors ${
              locale === 'no'
                ? 'bg-white dark:bg-slate-900 text-blue-600 dark:text-blue-400 shadow-sm'
                : 'text-slate-600 dark:text-slate-300'
            }`}
          >
            Norsk
          </button>
          <button
            type="button"
            onClick={() => setLocale('en')}
            className={`px-2.5 py-1 rounded-md font-semibold transition-colors ${
              locale === 'en'
                ? 'bg-white dark:bg-slate-900 text-blue-600 dark:text-blue-400 shadow-sm'
                : 'text-slate-600 dark:text-slate-300'
            }`}
          >
            English
          </button>
        </div>
      </div>

      {/* Step 1: Create first location (UX-1) */}
      <div className="p-4 sm:p-5 rounded-xl bg-slate-50 dark:bg-slate-800/50 border border-slate-200 dark:border-slate-700/80 space-y-3">
        <div className="flex items-start gap-2.5">
          <MapPin className="w-5 h-5 text-blue-600 dark:text-blue-400 shrink-0 mt-0.5" />
          <div>
            <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100">
              {t.onboarding.step1Title}
            </h3>
            <p className="text-xs text-slate-600 dark:text-slate-400 mt-0.5">
              {t.onboarding.step1Desc}
            </p>
          </div>
        </div>

        {canWrite && (
          <>
            <form onSubmit={handleFormSubmit} className="flex flex-wrap gap-2">
              <input
                type="text"
                value={locationName}
                onChange={(e) => setLocationName(e.target.value)}
                data-testid="onboarding-location-input"
                placeholder={t.onboarding.locationPlaceholder}
                className="flex-1 min-w-[200px] px-3 py-2 text-sm rounded-xl border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-blue-500/30 focus:border-blue-500"
              />
              <button
                type="button"
                onClick={() => setIsModalOpen(true)}
                className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-semibold rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 transition-colors"
              >
                <SlidersHorizontal className="w-3.5 h-3.5" />
                <span>{t.common.details}</span>
              </button>
              <button
                type="submit"
                disabled={!locationName.trim() || isCreating}
                data-testid="onboarding-location-submit"
                className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold rounded-xl bg-blue-600 hover:bg-blue-700 disabled:opacity-45 text-white transition-colors"
              >
                <Plus className="w-4 h-4" />
                <span>{t.onboarding.createLocationBtn}</span>
              </button>
            </form>

            <div className="flex flex-wrap items-center gap-2 pt-1">
              <span className="text-xs text-slate-500 dark:text-slate-400">
                {t.onboarding.presetsLabel}
              </span>
              {t.onboarding.presets.map((preset) => (
                <button
                  key={preset}
                  type="button"
                  disabled={isCreating}
                  data-testid={`onboarding-preset-${preset.toLowerCase()}`}
                  onClick={() => void handleQuickCreate(preset)}
                  className="px-2.5 py-1 text-xs font-medium rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 hover:border-blue-400 hover:text-blue-600 dark:hover:text-blue-400 text-slate-700 dark:text-slate-200 transition-colors"
                >
                  + {preset}
                </button>
              ))}
            </div>
          </>
        )}
      </div>

      {/* Step 2 Preview */}
      <div className="flex items-start gap-3 px-4 py-3 rounded-xl border border-slate-200/80 dark:border-slate-800 bg-white dark:bg-slate-900/50">
        <Boxes className="w-5 h-5 text-slate-400 dark:text-slate-500 shrink-0 mt-0.5" />
        <div>
          <h3 className="text-sm font-semibold text-slate-800 dark:text-slate-200">
            {t.onboarding.step2Title}
          </h3>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5 leading-relaxed">
            {t.onboarding.step2Desc}
          </p>
        </div>
      </div>

      {/* Step 3 Optional Starter Packs */}
      {canWrite && (onSeedKitchen || onSeedRecipes || onSeedTasks) && (
        <div className="pt-2 border-t border-slate-100 dark:border-slate-800 space-y-2.5">
          <div>
            <h3 className="text-xs font-semibold text-slate-700 dark:text-slate-300">
              {t.onboarding.step3Title}
            </h3>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              {t.onboarding.step3Desc}
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            {onSeedKitchen && (
              <button
                type="button"
                disabled={busyPack !== null}
                data-testid="onboarding-seed-kitchen"
                onClick={() => void runStarterPack('kitchen', onSeedKitchen)}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 disabled:opacity-50 transition-colors"
              >
                <CheckCircle2 className="w-3.5 h-3.5 text-blue-600 dark:text-blue-400" />
                <span>{t.onboarding.starterKitchenBtn}</span>
              </button>
            )}
            {onSeedRecipes && (
              <button
                type="button"
                disabled={busyPack !== null}
                data-testid="onboarding-seed-recipes"
                onClick={() => void runStarterPack('recipes', onSeedRecipes)}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 disabled:opacity-50 transition-colors"
              >
                <ChefHat className="w-3.5 h-3.5 text-blue-600 dark:text-blue-400" />
                <span>{t.onboarding.starterRecipesBtn}</span>
              </button>
            )}
            {onSeedTasks && (
              <button
                type="button"
                disabled={busyPack !== null}
                data-testid="onboarding-seed-tasks"
                onClick={() => void runStarterPack('tasks', onSeedTasks)}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 disabled:opacity-50 transition-colors"
              >
                <ListChecks className="w-3.5 h-3.5 text-blue-600 dark:text-blue-400" />
                <span>{t.onboarding.starterTasksBtn}</span>
              </button>
            )}
          </div>
        </div>
      )}

      <AddContainerModal
        isOpen={isModalOpen}
        onClose={() => setIsModalOpen(false)}
        onSubmit={onCreateFirstLocation}
        parentId={null}
        parentName={null}
      />
    </div>
  );
};
