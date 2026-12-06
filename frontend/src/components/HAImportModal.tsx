import React, { useEffect, useState } from 'react';
import { X, Home, Download, AlertCircle, CheckCircle2, Eye } from 'lucide-react';
import { importHomeAssistant } from '../api/containers';
import { useModalEscape } from '../utils/useModalEscape';

interface HAImportModalProps {
  isOpen: boolean;
  onClose: () => void;
  spaceId: string;
  onSuccess: () => void;
}

export const HAImportModal: React.FC<HAImportModalProps> = ({
  isOpen,
  onClose,
  spaceId,
  onSuccess,
}) => {
  const [haUrl, setHaUrl] = useState('http://homeassistant.local:8123');
  const [haToken, setHaToken] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<any | null>(null);

  useEffect(() => {
    if (!isOpen) {
      setHaToken('');
      setHaUrl('http://homeassistant.local:8123');
      setError(null);
      setResult(null);
      setIsSubmitting(false);
    }
  }, [isOpen]);

  useEffect(() => {
    setHaToken('');
    setError(null);
    setResult(null);
  }, [spaceId]);

  useModalEscape(isOpen, onClose, isSubmitting);

  if (!isOpen) return null;

  const runImport = async (dryRun: boolean) => {
    if (!haUrl.trim()) {
      setError('Home Assistant URL is required.');
      return;
    }
    if (!haToken.trim()) {
      setError('Home Assistant Long-Lived Access Token is required.');
      return;
    }

    setIsSubmitting(true);
    setError(null);

    try {
      const res = await importHomeAssistant(spaceId, haUrl.trim(), haToken.trim(), dryRun);
      setResult(res);
      if (!dryRun) {
        onSuccess();
      }
    } catch (err: any) {
      setError(err.message || 'Home Assistant import failed');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    await runImport(false);
  };

  const handlePreview = async (e: React.MouseEvent) => {
    e.preventDefault();
    await runImport(true);
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 dark:bg-slate-950/70 backdrop-blur-xs p-4">
      <div className="bg-white dark:bg-slate-900 rounded-xl shadow-xl w-full max-w-lg overflow-hidden border border-slate-200 dark:border-slate-800 animate-in fade-in zoom-in-95 duration-150">
        <div className="flex items-center justify-between px-5 py-4 border-b border-slate-100 dark:border-slate-800">
          <div className="flex items-center gap-2">
            <Home className="w-5 h-5 text-sky-600 dark:text-sky-400" />
            <h3 className="font-semibold text-slate-800 dark:text-slate-100">
              Import from Home Assistant
            </h3>
          </div>
          <button
            onClick={onClose}
            className="text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 p-1 rounded-md hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {result ? (
          <div className="p-6 space-y-4 text-center">
            {result.dry_run ? (
              <Eye className="w-12 h-12 text-sky-500 mx-auto" />
            ) : (
              <CheckCircle2 className="w-12 h-12 text-emerald-500 mx-auto" />
            )}
            <h4 className="text-base font-bold text-slate-800 dark:text-slate-100">
              {result.dry_run ? 'Dry-Run Preview' : 'Import Completed Successfully!'}
            </h4>
            <div className="bg-slate-50 dark:bg-slate-800/70 p-4 rounded-lg border border-slate-200 dark:border-slate-700 text-xs text-slate-600 dark:text-slate-300 space-y-1 text-left font-mono">
              <p>Location: <span className="text-slate-900 dark:text-slate-100 font-semibold">{result.ha_location}</span></p>
              <p>HA Version: <span className="text-slate-900 dark:text-slate-100 font-semibold">{result.ha_version}</span></p>
              <p>
                Areas to Create: <span className="text-emerald-700 dark:text-emerald-400 font-bold">{result.containers_created}</span>{' '}
                (Updated: {result.containers_updated})
              </p>
              <p>
                Devices to Create: <span className="text-emerald-700 dark:text-emerald-400 font-bold">{result.items_created}</span>{' '}
                (Updated: {result.items_updated}, Moved: {result.items_moved || 0})
              </p>
              {result.dry_run && (
                <p className="text-sky-700 dark:text-sky-400 font-semibold pt-1">
                  * Preview only. No changes have been committed to the database.
                </p>
              )}
            </div>

            {result.dry_run ? (
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => setResult(null)}
                  className="flex-1 py-2 bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 font-medium text-sm rounded-lg transition-colors"
                >
                  Back to Form
                </button>
                <button
                  type="button"
                  disabled={isSubmitting}
                  onClick={() => runImport(false)}
                  className="flex-1 py-2 bg-emerald-600 hover:bg-emerald-700 text-white font-medium text-sm rounded-lg transition-colors disabled:opacity-60"
                >
                  {isSubmitting ? 'Importing...' : 'Confirm & Commit'}
                </button>
              </div>
            ) : (
              <button
                type="button"
                onClick={onClose}
                className="w-full py-2 bg-blue-600 hover:bg-blue-700 text-white font-medium text-sm rounded-lg transition-colors"
              >
                Close & View Inventory
              </button>
            )}
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="p-5 space-y-4">
            <p className="text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
              Bootstrap your PRP inventory by importing all <strong className="text-slate-700 dark:text-slate-200">Areas</strong> as Location Containers and all assigned <strong className="text-slate-700 dark:text-slate-200">Devices</strong> as Items with hardware metadata.
            </p>

            {error && (
              <div className="p-3 text-xs bg-rose-50 dark:bg-rose-950/60 text-rose-700 dark:text-rose-300 border border-rose-200 dark:border-rose-800 rounded-lg flex items-start gap-2">
                <AlertCircle className="w-4 h-4 shrink-0 text-rose-600 dark:text-rose-400 mt-0.5" />
                <span>{error}</span>
              </div>
            )}

            <div>
              <label className="block text-xs font-semibold text-slate-600 dark:text-slate-400 uppercase tracking-wider mb-1">
                Home Assistant URL *
              </label>
              <input
                type="url"
                required
                value={haUrl}
                onChange={(e) => setHaUrl(e.target.value)}
                placeholder="http://homeassistant.local:8123"
                className="w-full px-3 py-2 text-sm bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 placeholder-slate-400 dark:placeholder-slate-500 border border-slate-300 dark:border-slate-700 rounded-lg focus:outline-none focus:ring-2 focus:ring-sky-500/20 focus:border-sky-500 font-mono transition-all"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-600 dark:text-slate-400 uppercase tracking-wider mb-1">
                Long-Lived Access Token *
              </label>
              <input
                type="password"
                required
                value={haToken}
                onChange={(e) => setHaToken(e.target.value)}
                placeholder="eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."
                className="w-full px-3 py-2 text-sm bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 placeholder-slate-400 dark:placeholder-slate-500 border border-slate-300 dark:border-slate-700 rounded-lg focus:outline-none focus:ring-2 focus:ring-sky-500/20 focus:border-sky-500 font-mono transition-all"
              />
              <p className="text-[11px] text-slate-400 dark:text-slate-500 mt-1">
                Generate in HA via Profile &gt; Security &gt; Long-Lived Access Tokens.
              </p>
            </div>

            <div className="flex justify-between items-center pt-2 border-t border-slate-100 dark:border-slate-800">
              <button
                type="button"
                onClick={onClose}
                disabled={isSubmitting}
                className="px-3 py-2 text-sm text-slate-600 dark:text-slate-400 hover:text-slate-800 dark:hover:text-slate-200 font-medium rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
              >
                Cancel
              </button>
              <div className="flex gap-2">
                <button
                  type="button"
                  disabled={isSubmitting}
                  onClick={handlePreview}
                  className="flex items-center gap-1.5 px-3 py-2 text-sm border border-sky-300 dark:border-sky-700 text-sky-700 dark:text-sky-300 hover:bg-sky-50 dark:hover:bg-sky-950/60 font-medium rounded-lg transition-colors disabled:opacity-60"
                >
                  <Eye className="w-4 h-4" />
                  {isSubmitting ? 'Checking...' : 'Preview Changes'}
                </button>
                <button
                  type="submit"
                  disabled={isSubmitting}
                  className="flex items-center gap-1.5 px-4 py-2 text-sm bg-sky-600 hover:bg-sky-700 text-white font-medium rounded-lg shadow-xs transition-colors disabled:opacity-60"
                >
                  <Download className="w-4 h-4" />
                  {isSubmitting ? 'Importing...' : 'Start Import'}
                </button>
              </div>
            </div>
          </form>
        )}
      </div>
    </div>
  );
};
