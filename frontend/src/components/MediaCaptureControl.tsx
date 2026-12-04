import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Camera, ImagePlus, Star, Trash2, X } from 'lucide-react';
import { MediaAttachment } from '../types/domain';
import { deleteMedia, fetchEntityMedia, setPrimaryMedia, uploadMedia } from '../api/media';
import { useI18n } from '../i18n/I18nContext';
import { ImageLightboxModal } from './ImageLightboxModal';

interface MediaCaptureControlProps {
  spaceId?: string;
  itemId?: string;
  containerId?: string;
  recipeId?: string;
  canWrite?: boolean;
  /** Queued mode (before entity exists): parent stores File and uploads after creation */
  pendingFile?: File | null;
  onPendingFileChange?: (file: File | null) => void;
  onMediaChanged?: () => void | Promise<void>;
  onShowToast?: (message: string, type: 'success' | 'error') => void;
}

/**
 * Reusable mobile-friendly photo capture & gallery control (PRP-CAP-023B).
 * Supports both live entity attachments and pre-creation queued photo selection.
 */
export const MediaCaptureControl: React.FC<MediaCaptureControlProps> = ({
  spaceId,
  itemId,
  containerId,
  recipeId,
  canWrite = true,
  pendingFile = null,
  onPendingFileChange,
  onMediaChanged,
  onShowToast,
}) => {
  const { t } = useI18n();
  const isLiveEntity = Boolean(spaceId && (itemId || containerId || recipeId));
  const [attachments, setAttachments] = useState<MediaAttachment[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [busyMediaId, setBusyMediaId] = useState<string | null>(null);
  const [lightbox, setLightbox] = useState<{ src: string; alt: string } | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const uploadingRef = useRef(false);

  const pendingPreviewUrl = useMemo(() => {
    if (!pendingFile) return null;
    return URL.createObjectURL(pendingFile);
  }, [pendingFile]);

  useEffect(() => {
    return () => {
      if (pendingPreviewUrl) URL.revokeObjectURL(pendingPreviewUrl);
    };
  }, [pendingPreviewUrl]);

  const loadMedia = useCallback(async () => {
    if (!spaceId || !(itemId || containerId || recipeId)) {
      setAttachments([]);
      return;
    }
    setIsLoading(true);
    try {
      const list = await fetchEntityMedia(spaceId, { itemId, containerId, recipeId });
      setAttachments(list);
    } catch {
      setAttachments([]);
    } finally {
      setIsLoading(false);
    }
  }, [spaceId, itemId, containerId, recipeId]);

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
      onPendingFileChange?.(file);
      return;
    }
    if (!spaceId || uploadingRef.current) return;

    uploadingRef.current = true;
    setIsUploading(true);
    try {
      await uploadMedia(spaceId, { file, itemId, containerId, recipeId });
      onShowToast?.(t.media.uploadSuccess, 'success');
      await loadMedia();
      await onMediaChanged?.();
    } catch (err: any) {
      onShowToast?.(err?.message || 'Upload failed', 'error');
    } finally {
      uploadingRef.current = false;
      setIsUploading(false);
      if (fileInputRef.current) fileInputRef.current.value = '';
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

  return (
    <div className="space-y-2 rounded-xl border border-slate-200 dark:border-slate-700/80 bg-slate-50/70 dark:bg-slate-800/40 p-3">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-700 dark:text-slate-200">
          <Camera className="w-3.5 h-3.5 text-blue-600 dark:text-blue-400" />
          <span>{t.media.photosHeading}</span>
        </div>
        {canWrite && (
          <>
            <input
              ref={fileInputRef}
              type="file"
              accept="image/*"
              capture="environment"
              data-testid="media-capture-file-input"
              onChange={(e) => void handleFileSelected(e.target.files?.[0] || null)}
              className="hidden"
            />
            <button
              type="button"
              disabled={isUploading}
              onClick={() => fileInputRef.current?.click()}
              data-testid="media-capture-trigger-btn"
              className="inline-flex items-center gap-1.5 px-2.5 py-1.5 min-h-[36px] text-xs font-semibold rounded-lg border border-blue-200 dark:border-blue-800 bg-white dark:bg-slate-900 hover:bg-blue-50 dark:hover:bg-blue-950/60 text-blue-700 dark:text-blue-300 transition-colors disabled:opacity-50"
            >
              <ImagePlus className="w-3.5 h-3.5" />
              <span>{isUploading ? t.media.uploading : t.media.snapOrUpload}</span>
            </button>
          </>
        )}
      </div>

      {/* Pending pre-creation preview */}
      {!isLiveEntity && pendingPreviewUrl && pendingFile && (
        <div className="flex items-center gap-2.5 p-2 rounded-lg bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700">
          <img
            src={pendingPreviewUrl}
            alt={pendingFile.name}
            className="w-12 h-12 rounded-lg object-cover border border-slate-200 dark:border-slate-700 shrink-0"
          />
          <div className="min-w-0 flex-1">
            <div className="text-xs font-semibold text-slate-800 dark:text-slate-100 truncate">
              {t.media.queuedPhotoLabel}
            </div>
            <div className="text-xs text-slate-500 dark:text-slate-400 truncate">
              {pendingFile.name}
            </div>
          </div>
          <button
            type="button"
            onClick={() => onPendingFileChange?.(null)}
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
              {attachments.map((att) => (
                <div
                  key={att.id}
                  data-testid={`media-attachment-card-${att.id}`}
                  className="relative group w-20 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 overflow-hidden"
                >
                  <button
                    type="button"
                    onClick={() =>
                      setLightbox({
                        src: att.content_url,
                        alt: att.original_filename || t.media.photosHeading,
                      })
                    }
                    className="block w-full h-20 focus:outline-none"
                    title={t.media.lightboxTitle}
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
              ))}
            </div>
          )}
        </>
      )}

      <ImageLightboxModal
        src={lightbox?.src || null}
        alt={lightbox?.alt}
        onClose={() => setLightbox(null)}
      />
    </div>
  );
};
