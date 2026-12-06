import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Camera,
  Check,
  Loader2,
  Search,
  Sparkles,
  Star,
  Trash2,
  Upload,
  X,
} from 'lucide-react';
import {
  ImageSearchCandidate,
  ImageSearchConfig,
  MediaAttachment,
  PendingImageSelection,
} from '../types/domain';
import {
  deleteMedia,
  fetchEntityMedia,
  fetchImageSearchConfig,
  importRepresentativeImage,
  searchRepresentativeImages,
  setPrimaryMedia,
  uploadMedia,
} from '../api/media';
import { useI18n } from '../i18n/I18nContext';
import { ImageLightboxModal, LightboxMetadata } from './ImageLightboxModal';

const searchConfigCache = new Map<string, ImageSearchConfig>();

export function clearImageSearchConfigCache(): void {
  searchConfigCache.clear();
}

export interface ImagePickerProps {
  spaceId?: string;
  itemId?: string;
  containerId?: string;
  recipeId?: string;
  taskDefinitionId?: string;
  /** Current entity title used ONLY to pre-populate the search box when user opens Search. */
  entityTitle?: string;
  canWrite?: boolean;
  /** Queued mode (before entity exists): parent stores File or confirmed remote selection */
  pendingSelection?: PendingImageSelection | null;
  onPendingSelectionChange?: (selection: PendingImageSelection | null) => void;
  /** Backwards-compatible queued file props */
  pendingFile?: File | null;
  onPendingFileChange?: (file: File | null) => void;
  onMediaChanged?: () => void | Promise<void>;
  onShowToast?: (message: string, type: 'success' | 'error') => void;
}

/**
 * Shared ImagePicker component (PRP-CAP-040):
 * - Camera capture (`capture="environment"`), file upload, and optional representative image search
 * - Privacy-first: never transmits `entityTitle` externally until user explicitly submits Search
 * - Two-step explicit confirmation before associating a search result with an entity
 * - Preserves existing attachments when entity is renamed
 * - Distinguishes ACTUAL_PHOTO from REPRESENTATIVE images and preserves source/licensing metadata
 */
export const ImagePicker: React.FC<ImagePickerProps> = ({
  spaceId,
  itemId,
  containerId,
  recipeId,
  taskDefinitionId,
  entityTitle = '',
  canWrite = true,
  pendingSelection,
  onPendingSelectionChange,
  pendingFile = null,
  onPendingFileChange,
  onMediaChanged,
  onShowToast,
}) => {
  const { t } = useI18n();
  const isLiveEntity = Boolean(
    spaceId && (itemId || containerId || recipeId || taskDefinitionId)
  );

  const effectivePending: PendingImageSelection | null = useMemo(() => {
    if (pendingSelection !== undefined) return pendingSelection;
    if (pendingFile) return { kind: 'file', file: pendingFile };
    return null;
  }, [pendingSelection, pendingFile]);

  const setPending = useCallback(
    (next: PendingImageSelection | null) => {
      onPendingSelectionChange?.(next);
      if (onPendingFileChange) {
        onPendingFileChange(next && next.kind === 'file' ? next.file : null);
      }
    },
    [onPendingSelectionChange, onPendingFileChange]
  );

  const [attachments, setAttachments] = useState<MediaAttachment[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [busyMediaId, setBusyMediaId] = useState<string | null>(null);
  const [lightbox, setLightbox] = useState<{
    src: string;
    alt: string;
    metadata?: LightboxMetadata;
  } | null>(null);

  // External image search state
  const [searchConfig, setSearchConfig] = useState<ImageSearchConfig | null>(null);
  const [isSearchOpen, setIsSearchOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [isSearching, setIsSearching] = useState(false);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [hasSearched, setHasSearched] = useState(false);
  const [searchResults, setSearchResults] = useState<ImageSearchCandidate[]>([]);
  const [selectedCandidate, setSelectedCandidate] = useState<ImageSearchCandidate | null>(null);
  const [isImporting, setIsImporting] = useState(false);

  const cameraInputRef = useRef<HTMLInputElement | null>(null);
  const uploadInputRef = useRef<HTMLInputElement | null>(null);
  const searchInputRef = useRef<HTMLInputElement | null>(null);
  const uploadingRef = useRef(false);
  const importingRef = useRef(false);

  const pendingFilePreviewUrl = useMemo(() => {
    if (!effectivePending || effectivePending.kind !== 'file') return null;
    return URL.createObjectURL(effectivePending.file);
  }, [effectivePending]);

  useEffect(() => {
    return () => {
      if (pendingFilePreviewUrl) URL.revokeObjectURL(pendingFilePreviewUrl);
    };
  }, [pendingFilePreviewUrl]);

  // Load search availability config (never transmits entityTitle or secrets)
  useEffect(() => {
    if (!spaceId || !canWrite) {
      setSearchConfig(null);
      return;
    }
    const cached = searchConfigCache.get(spaceId);
    if (cached) {
      setSearchConfig(cached);
      return;
    }
    let cancelled = false;
    fetchImageSearchConfig(spaceId)
      .then((cfg) => {
        searchConfigCache.set(spaceId, cfg);
        if (!cancelled) setSearchConfig(cfg);
      })
      .catch(() => {
        if (!cancelled) setSearchConfig({ enabled: false, provider: null });
      });
    return () => {
      cancelled = true;
    };
  }, [spaceId, canWrite]);

  // Nested Escape closes search panel without closing the parent modal (UX-3)
  useEffect(() => {
    if (!isSearchOpen) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        e.stopPropagation();
        setIsSearchOpen(false);
        setSelectedCandidate(null);
      }
    };
    window.addEventListener('keydown', handleKeyDown, true);
    return () => window.removeEventListener('keydown', handleKeyDown, true);
  }, [isSearchOpen]);

  const loadMedia = useCallback(async () => {
    if (!spaceId || !(itemId || containerId || recipeId || taskDefinitionId)) {
      setAttachments([]);
      return;
    }
    setIsLoading(true);
    try {
      const list = await fetchEntityMedia(spaceId, {
        itemId,
        containerId,
        recipeId,
        taskDefinitionId,
      });
      setAttachments(list);
    } catch {
      setAttachments([]);
    } finally {
      setIsLoading(false);
    }
  }, [spaceId, itemId, containerId, recipeId, taskDefinitionId]);

  useEffect(() => {
    if (isLiveEntity) {
      void loadMedia();
    } else {
      setAttachments([]);
    }
  }, [isLiveEntity, loadMedia]);

  const handleFileSelected = async (file: File | null) => {
    if (!file) return;
    if (!isLiveEntity) {
      setPending({ kind: 'file', file });
      if (cameraInputRef.current) cameraInputRef.current.value = '';
      if (uploadInputRef.current) uploadInputRef.current.value = '';
      return;
    }
    if (!spaceId || uploadingRef.current) return;

    uploadingRef.current = true;
    setIsUploading(true);
    try {
      const created = await uploadMedia(spaceId, {
        file,
        itemId,
        containerId,
        recipeId,
        taskDefinitionId,
      });
      const pts = created.points_awarded ? ` (+${created.points_awarded}p)` : '';
      onShowToast?.(`${t.media.uploadSuccess}${pts}`, 'success');
      await loadMedia();
      await onMediaChanged?.();
    } catch (err: any) {
      onShowToast?.(err?.message || 'Upload failed', 'error');
    } finally {
      uploadingRef.current = false;
      setIsUploading(false);
      if (cameraInputRef.current) cameraInputRef.current.value = '';
      if (uploadInputRef.current) uploadInputRef.current.value = '';
    }
  };

  const handleOpenSearch = () => {
    if (isSearchOpen) {
      setIsSearchOpen(false);
      setSelectedCandidate(null);
      return;
    }
    setSearchQuery((entityTitle || '').trim());
    setSearchError(null);
    setSelectedCandidate(null);
    setIsSearchOpen(true);
    setTimeout(() => searchInputRef.current?.focus(), 0);
  };

  const handleRunSearch = async () => {
    if (!spaceId || isSearching) return;
    const trimmed = searchQuery.trim();
    if (!trimmed) return;

    setIsSearching(true);
    setSearchError(null);
    setSelectedCandidate(null);
    try {
      const res = await searchRepresentativeImages(spaceId, trimmed, { limit: 12, page: 1 });
      setSearchResults(res.results || []);
      setHasSearched(true);
    } catch (err: any) {
      setSearchError(err?.message || 'Search failed');
      setSearchResults([]);
      setHasSearched(true);
    } finally {
      setIsSearching(false);
    }
  };

  const handleConfirmRepresentative = async () => {
    if (!selectedCandidate || importingRef.current) return;

    if (!isLiveEntity) {
      setPending({ kind: 'remote', candidate: selectedCandidate });
      setIsSearchOpen(false);
      setSelectedCandidate(null);
      return;
    }
    if (!spaceId) return;

    importingRef.current = true;
    setIsImporting(true);
    try {
      const created = await importRepresentativeImage(spaceId, {
        selectionToken: selectedCandidate.selection_token,
        itemId,
        containerId,
        recipeId,
        taskDefinitionId,
      });
      const pts = created.points_awarded ? ` (+${created.points_awarded}p)` : '';
      onShowToast?.(`${t.media.importSuccess}${pts}`, 'success');
      setIsSearchOpen(false);
      setSelectedCandidate(null);
      await loadMedia();
      await onMediaChanged?.();
    } catch (err: any) {
      onShowToast?.(err?.message || 'Import failed', 'error');
    } finally {
      importingRef.current = false;
      setIsImporting(false);
    }
  };

  const handleSetPrimary = async (mediaId: string) => {
    if (!spaceId || busyMediaId) return;
    setBusyMediaId(mediaId);
    try {
      await setPrimaryMedia(spaceId, mediaId);
      await loadMedia();
      await onMediaChanged?.();
    } catch (err: any) {
      onShowToast?.(err?.message || 'Error', 'error');
    } finally {
      setBusyMediaId(null);
    }
  };

  const handleDelete = async (mediaId: string) => {
    if (!spaceId || busyMediaId) return;
    setBusyMediaId(mediaId);
    try {
      await deleteMedia(spaceId, mediaId);
      onShowToast?.(t.media.deletedSuccess, 'success');
      await loadMedia();
      await onMediaChanged?.();
    } catch (err: any) {
      onShowToast?.(err?.message || 'Error', 'error');
    } finally {
      setBusyMediaId(null);
    }
  };

  const busyAction = isUploading || isImporting;

  return (
    <div
      data-testid="image-picker"
      className="space-y-2.5 rounded-xl border border-slate-200 dark:border-slate-700/80 bg-slate-50/70 dark:bg-slate-800/40 p-3"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-700 dark:text-slate-200">
          <Camera className="w-3.5 h-3.5 text-blue-600 dark:text-blue-400" />
          <span>{t.media.photosHeading}</span>
        </div>

        {canWrite && (
          <div className="flex flex-wrap items-center gap-1.5">
            {/* Camera input (mobile rear camera) */}
            <input
              ref={cameraInputRef}
              type="file"
              accept="image/*"
              capture="environment"
              data-testid="media-capture-file-input"
              onChange={(e) => void handleFileSelected(e.target.files?.[0] || null)}
              className="hidden"
            />
            {/* File upload input (gallery / file system) */}
            <input
              ref={uploadInputRef}
              type="file"
              accept="image/*"
              data-testid="image-picker-upload-input"
              onChange={(e) => void handleFileSelected(e.target.files?.[0] || null)}
              className="hidden"
            />

            <button
              type="button"
              disabled={busyAction}
              onClick={() => cameraInputRef.current?.click()}
              data-testid="media-capture-trigger-btn"
              className="inline-flex items-center gap-1 px-2.5 py-1.5 min-h-[34px] text-xs font-semibold rounded-lg border border-blue-200 dark:border-blue-800 bg-white dark:bg-slate-900 hover:bg-blue-50 dark:hover:bg-blue-950/60 text-blue-700 dark:text-blue-300 transition-colors disabled:opacity-50"
            >
              <Camera className="w-3.5 h-3.5" />
              <span>{isUploading ? t.media.uploading : t.media.snapPhoto}</span>
            </button>

            <button
              type="button"
              disabled={busyAction}
              onClick={() => uploadInputRef.current?.click()}
              data-testid="image-picker-upload-btn"
              className="inline-flex items-center gap-1 px-2.5 py-1.5 min-h-[34px] text-xs font-semibold rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-700 dark:text-slate-200 transition-colors disabled:opacity-50"
            >
              <Upload className="w-3.5 h-3.5" />
              <span>{t.media.uploadFile}</span>
            </button>

            {searchConfig?.enabled && (
              <button
                type="button"
                disabled={busyAction}
                onClick={handleOpenSearch}
                data-testid="image-picker-search-toggle-btn"
                aria-expanded={isSearchOpen}
                className={`inline-flex items-center gap-1 px-2.5 py-1.5 min-h-[34px] text-xs font-semibold rounded-lg border transition-colors disabled:opacity-50 ${
                  isSearchOpen
                    ? 'border-indigo-400 bg-indigo-50 dark:bg-indigo-950/60 text-indigo-700 dark:text-indigo-200'
                    : 'border-indigo-200 dark:border-indigo-800 bg-white dark:bg-slate-900 hover:bg-indigo-50 dark:hover:bg-indigo-950/50 text-indigo-700 dark:text-indigo-300'
                }`}
              >
                <Search className="w-3.5 h-3.5" />
                <span>{t.media.searchImage}</span>
              </button>
            )}
          </div>
        )}
      </div>

      {/* Representative Image Search Panel */}
      {isSearchOpen && searchConfig?.enabled && (
        <div
          data-testid="image-picker-search-panel"
          className="space-y-2.5 rounded-lg border border-indigo-200/80 dark:border-indigo-800/80 bg-white dark:bg-slate-900 p-2.5"
        >
          <div className="flex items-center gap-1.5">
            <input
              ref={searchInputRef}
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') {
                  e.preventDefault();
                  e.stopPropagation();
                  void handleRunSearch();
                }
              }}
              placeholder={t.media.searchPlaceholder}
              data-testid="image-picker-search-input"
              className="flex-1 px-2.5 py-1.5 text-xs bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500/40 text-slate-800 dark:text-slate-100"
            />
            <button
              type="button"
              disabled={isSearching || !searchQuery.trim()}
              onClick={() => void handleRunSearch()}
              data-testid="image-picker-search-submit-btn"
              className="inline-flex items-center gap-1 px-3 py-1.5 text-xs font-semibold rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white transition-colors disabled:opacity-50"
            >
              {isSearching ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
              ) : (
                <Search className="w-3.5 h-3.5" />
              )}
              <span>{isSearching ? t.media.searching : t.media.searchButton}</span>
            </button>
            <button
              type="button"
              onClick={() => {
                setIsSearchOpen(false);
                setSelectedCandidate(null);
              }}
              aria-label={t.common.close}
              className="p-1.5 rounded-lg text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>

          <p className="text-[11px] text-slate-500 dark:text-slate-400">
            {t.media.searchPrivacyHint}
          </p>

          {searchError && (
            <div className="p-2 text-xs rounded-lg bg-rose-50 dark:bg-rose-950/40 text-rose-700 dark:text-rose-300 border border-rose-200 dark:border-rose-800">
              {searchError}
            </div>
          )}

          {hasSearched && !isSearching && !searchError && searchResults.length === 0 && (
            <p className="text-xs text-slate-500 dark:text-slate-400 py-2 text-center">
              {t.media.searchNoResults}
            </p>
          )}

          {searchResults.length > 0 && (
            <div
              data-testid="image-picker-search-results"
              className="grid grid-cols-3 sm:grid-cols-4 gap-2 max-h-52 overflow-y-auto pr-0.5"
            >
              {searchResults.map((cand) => {
                const isSelected =
                  selectedCandidate?.selection_token === cand.selection_token;
                return (
                  <button
                    key={cand.selection_token}
                    type="button"
                    onClick={() => setSelectedCandidate(cand)}
                    data-testid="image-picker-result-card"
                    aria-pressed={isSelected}
                    className={`relative group text-left rounded-lg overflow-hidden border transition-all focus:outline-none ${
                      isSelected
                        ? 'border-indigo-500 ring-2 ring-indigo-500/40'
                        : 'border-slate-200 dark:border-slate-700 hover:border-indigo-300'
                    }`}
                  >
                    <img
                      src={cand.preview_url}
                      alt={cand.title || t.media.representativeBadge}
                      loading="lazy"
                      className="w-full h-20 object-cover bg-slate-100 dark:bg-slate-800"
                    />
                    {isSelected && (
                      <span className="absolute top-1 right-1 w-5 h-5 rounded-full bg-indigo-600 text-white flex items-center justify-center shadow">
                        <Check className="w-3 h-3" />
                      </span>
                    )}
                    <div className="px-1.5 py-1 bg-white dark:bg-slate-900 text-[10px] text-slate-600 dark:text-slate-300 truncate">
                      {cand.license || cand.author || cand.title || cand.provider}
                    </div>
                  </button>
                );
              })}
            </div>
          )}

          {/* Explicit Confirmation Bar */}
          {selectedCandidate && (
            <div
              data-testid="image-picker-confirm-bar"
              className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-slate-200 dark:border-slate-700"
            >
              <div className="flex items-center gap-2 min-w-0 flex-1">
                <img
                  src={selectedCandidate.preview_url}
                  alt={selectedCandidate.title || t.media.representativeBadge}
                  className="w-10 h-10 rounded-md object-cover border border-slate-200 dark:border-slate-700 shrink-0"
                />
                <div className="min-w-0 text-[11px]">
                  <div className="font-semibold text-slate-800 dark:text-slate-100 truncate">
                    {selectedCandidate.title || t.media.representativeBadge}
                  </div>
                  <div className="text-slate-500 dark:text-slate-400 truncate">
                    {[
                      selectedCandidate.author,
                      selectedCandidate.license,
                      selectedCandidate.provider,
                    ]
                      .filter(Boolean)
                      .join(' · ')}
                  </div>
                </div>
              </div>
              <div className="flex items-center gap-1.5 shrink-0">
                <button
                  type="button"
                  disabled={isImporting}
                  onClick={() => setSelectedCandidate(null)}
                  className="px-2.5 py-1.5 text-xs font-medium rounded-lg text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
                >
                  {t.common.cancel}
                </button>
                <button
                  type="button"
                  disabled={isImporting}
                  onClick={() => void handleConfirmRepresentative()}
                  data-testid="image-picker-confirm-btn"
                  className="inline-flex items-center gap-1 px-3 py-1.5 text-xs font-semibold rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white transition-colors disabled:opacity-50"
                >
                  {isImporting ? (
                    <Loader2 className="w-3.5 h-3.5 animate-spin" />
                  ) : (
                    <Check className="w-3.5 h-3.5" />
                  )}
                  <span>{isImporting ? t.media.importing : t.media.confirmUseImage}</span>
                </button>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Pending pre-creation preview (local file OR confirmed representative candidate) */}
      {!isLiveEntity && effectivePending && (
        <div
          data-testid="image-picker-pending-preview"
          className="flex items-center gap-2.5 p-2 rounded-lg bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700"
        >
          {effectivePending.kind === 'file' && pendingFilePreviewUrl ? (
            <img
              src={pendingFilePreviewUrl}
              alt={effectivePending.file.name}
              className="w-12 h-12 rounded-lg object-cover border border-slate-200 dark:border-slate-700 shrink-0"
            />
          ) : effectivePending.kind === 'remote' ? (
            <img
              src={effectivePending.candidate.preview_url}
              alt={effectivePending.candidate.title || t.media.representativeBadge}
              className="w-12 h-12 rounded-lg object-cover border border-slate-200 dark:border-slate-700 shrink-0"
            />
          ) : null}
          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-1.5">
              <span className="text-xs font-semibold text-slate-800 dark:text-slate-100 truncate">
                {effectivePending.kind === 'remote'
                  ? t.media.queuedRepresentativeLabel
                  : t.media.queuedPhotoLabel}
              </span>
              {effectivePending.kind === 'remote' && (
                <span className="px-1.5 py-0.5 rounded bg-amber-100 dark:bg-amber-900/40 text-amber-800 dark:text-amber-300 text-[10px] font-semibold shrink-0">
                  {t.media.representativeShortBadge}
                </span>
              )}
            </div>
            <div className="text-xs text-slate-500 dark:text-slate-400 truncate">
              {effectivePending.kind === 'file'
                ? effectivePending.file.name
                : effectivePending.candidate.attribution ||
                  effectivePending.candidate.title ||
                  effectivePending.candidate.provider}
            </div>
          </div>
          <button
            type="button"
            onClick={() => setPending(null)}
            className="inline-flex items-center gap-1 px-2 py-1 text-xs rounded-md text-slate-500 hover:text-rose-600 hover:bg-rose-50 dark:hover:bg-rose-950/40 transition-colors"
          >
            <X className="w-3.5 h-3.5" />
            <span>{t.media.clearPhoto}</span>
          </button>
        </div>
      )}

      {/* Live entity gallery */}
      {isLiveEntity && (
        <>
          {isLoading ? (
            <div className="text-xs text-slate-400">{t.common.loading}</div>
          ) : attachments.length === 0 ? (
            <p className="text-xs text-slate-500 dark:text-slate-400">{t.media.noPhotos}</p>
          ) : (
            <div className="flex flex-wrap gap-2">
              {attachments.map((att) => {
                const isRep = att.image_origin === 'REPRESENTATIVE';
                const tooltipParts = [
                  isRep ? t.media.representativeBadge : t.media.actualPhotoBadge,
                  att.source_attribution || att.source_author,
                  att.source_license,
                ].filter(Boolean);
                return (
                  <div
                    key={att.id}
                    data-testid={`media-attachment-card-${att.id}`}
                    data-image-origin={att.image_origin}
                    className="relative group w-24 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 overflow-hidden"
                  >
                    <button
                      type="button"
                      onClick={() =>
                        setLightbox({
                          src: att.content_url,
                          alt: att.original_filename || t.media.photosHeading,
                          metadata: {
                            imageOrigin: att.image_origin,
                            sourceProvider: att.source_provider,
                            sourceUrl: att.source_url,
                            sourceAuthor: att.source_author,
                            sourceLicense: att.source_license,
                            sourceLicenseUrl: att.source_license_url,
                            sourceAttribution: att.source_attribution,
                          },
                        })
                      }
                      className="block w-full h-20 focus:outline-none"
                      title={tooltipParts.join(' · ') || t.media.lightboxTitle}
                    >
                      <img
                        src={att.thumbnail_url || att.content_url}
                        alt={att.original_filename || t.media.photosHeading}
                        className="w-full h-full object-cover"
                      />
                    </button>
                    {att.is_primary && (
                      <span className="absolute top-1 left-1 px-1 py-0.5 rounded bg-blue-600 text-white text-[10px] font-bold">
                        ★
                      </span>
                    )}
                    {isRep && (
                      <span
                        data-testid={`media-representative-badge-${att.id}`}
                        title={t.media.representativeBadge}
                        className="absolute top-1 right-1 inline-flex items-center gap-0.5 px-1 py-0.5 rounded bg-amber-500/90 text-white text-[9px] font-bold shadow-sm"
                      >
                        <Sparkles className="w-2.5 h-2.5" />
                        <span>{t.media.representativeShortBadge}</span>
                      </span>
                    )}
                    {isRep && (att.source_license || att.source_author || att.source_provider) && (
                      <div className="px-1 py-0.5 bg-amber-50/80 dark:bg-amber-950/30 text-[9px] text-amber-800 dark:text-amber-300 truncate border-t border-amber-200/60 dark:border-amber-800/50">
                        {att.source_license || att.source_author || att.source_provider}
                      </div>
                    )}
                    {canWrite && (
                      <div className="flex items-center justify-between px-1 py-0.5 bg-slate-50 dark:bg-slate-800 border-t border-slate-200 dark:border-slate-700">
                        {!att.is_primary ? (
                          <button
                            type="button"
                            disabled={busyMediaId === att.id}
                            onClick={() => void handleSetPrimary(att.id)}
                            title={t.media.makePrimary}
                            aria-label={t.media.makePrimary}
                            className="p-0.5 text-slate-400 hover:text-amber-500 transition-colors"
                          >
                            <Star className="w-3 h-3" />
                          </button>
                        ) : (
                          <span className="text-[10px] font-medium text-blue-600 dark:text-blue-400 px-0.5 truncate">
                            {t.media.primaryBadge}
                          </span>
                        )}
                        <button
                          type="button"
                          disabled={busyMediaId === att.id}
                          onClick={() => void handleDelete(att.id)}
                          data-testid={`media-delete-btn-${att.id}`}
                          title={t.media.deletePhoto}
                          aria-label={t.media.deletePhoto}
                          className="p-0.5 text-slate-400 hover:text-rose-600 transition-colors"
                        >
                          <Trash2 className="w-3 h-3" />
                        </button>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </>
      )}

      <ImageLightboxModal
        src={lightbox?.src || null}
        alt={lightbox?.alt}
        metadata={lightbox?.metadata}
        onClose={() => setLightbox(null)}
      />
    </div>
  );
};
