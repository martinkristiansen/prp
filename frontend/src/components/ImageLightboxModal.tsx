import React, { useEffect } from 'react';
import { ExternalLink, X } from 'lucide-react';
import { ImageOrigin } from '../types/domain';
import { useI18n } from '../i18n/I18nContext';

export interface LightboxMetadata {
  imageOrigin?: ImageOrigin | null;
  sourceProvider?: string | null;
  sourceUrl?: string | null;
  sourceAuthor?: string | null;
  sourceLicense?: string | null;
  sourceLicenseUrl?: string | null;
  sourceAttribution?: string | null;
}

interface ImageLightboxModalProps {
  src: string | null;
  alt?: string;
  metadata?: LightboxMetadata | null;
  onClose: () => void;
}

function isSafeHttpsUrl(url?: string | null): url is string {
  return Boolean(url && /^https:\/\//i.test(url.trim()));
}

/**
 * Full-size authenticated photo lightbox supporting Escape & backdrop close (UX-3)
 * plus actual-vs-representative badge and provenance/licensing metadata (PRP-CAP-040).
 */
export const ImageLightboxModal: React.FC<ImageLightboxModalProps> = ({
  src,
  alt,
  metadata,
  onClose,
}) => {
  const { t } = useI18n();

  useEffect(() => {
    if (!src) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        e.stopPropagation();
        onClose();
      }
    };
    window.addEventListener('keydown', handleKeyDown, true);
    return () => window.removeEventListener('keydown', handleKeyDown, true);
  }, [src, onClose]);

  if (!src) return null;

  const isRepresentative = metadata?.imageOrigin === 'REPRESENTATIVE';
  const hasProvenance = Boolean(
    metadata &&
      (metadata.sourceAttribution ||
        metadata.sourceAuthor ||
        metadata.sourceLicense ||
        metadata.sourceUrl ||
        metadata.sourceProvider)
  );

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={alt || t.media.lightboxTitle}
      data-testid="image-lightbox-modal"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
      className="fixed inset-0 z-[60] flex items-center justify-center bg-slate-950/85 backdrop-blur-sm p-4"
    >
      <div className="relative max-w-3xl w-full flex flex-col items-center">
        <div className="w-full flex items-center justify-between gap-3 mb-2 text-white">
          <div className="flex items-center gap-2 min-w-0">
            <span className="text-sm font-semibold truncate">{alt || t.media.lightboxTitle}</span>
            {metadata?.imageOrigin && (
              <span
                className={`shrink-0 px-2 py-0.5 rounded-full text-[11px] font-semibold ${
                  isRepresentative
                    ? 'bg-amber-500/20 text-amber-200 border border-amber-400/40'
                    : 'bg-emerald-500/20 text-emerald-200 border border-emerald-400/40'
                }`}
              >
                {isRepresentative ? t.media.representativeBadge : t.media.actualPhotoBadge}
              </span>
            )}
          </div>
          <button
            type="button"
            onClick={onClose}
            data-testid="image-lightbox-close"
            aria-label={t.common.close}
            className="p-2 rounded-lg bg-white/10 hover:bg-white/20 text-white transition-colors shrink-0"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
        <img
          src={src}
          alt={alt || t.media.lightboxTitle}
          className="max-h-[75vh] w-auto max-w-full rounded-xl shadow-2xl border border-white/10 object-contain bg-slate-900"
        />
        {hasProvenance && metadata && (
          <div className="mt-2.5 w-full rounded-lg bg-slate-900/90 border border-white/10 px-3 py-2 text-xs text-slate-200 flex flex-wrap items-center justify-between gap-2">
            <div className="space-y-0.5 min-w-0">
              {metadata.sourceAttribution && (
                <div className="truncate">{metadata.sourceAttribution}</div>
              )}
              <div className="flex flex-wrap items-center gap-x-3 gap-y-0.5 text-[11px] text-slate-400">
                {metadata.sourceAuthor && (
                  <span>
                    {t.media.authorLabel}: {metadata.sourceAuthor}
                  </span>
                )}
                {metadata.sourceLicense && (
                  <span>
                    {t.media.licenseLabel}:{' '}
                    {isSafeHttpsUrl(metadata.sourceLicenseUrl) ? (
                      <a
                        href={metadata.sourceLicenseUrl}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="underline hover:text-white"
                      >
                        {metadata.sourceLicense}
                      </a>
                    ) : (
                      metadata.sourceLicense
                    )}
                  </span>
                )}
                {metadata.sourceProvider && (
                  <span>
                    {t.media.sourceLabel}: {metadata.sourceProvider}
                  </span>
                )}
              </div>
            </div>
            {isSafeHttpsUrl(metadata.sourceUrl) && (
              <a
                href={metadata.sourceUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 px-2 py-1 rounded bg-white/10 hover:bg-white/20 text-[11px] font-medium text-white shrink-0"
              >
                <span>{t.media.openSource}</span>
                <ExternalLink className="w-3 h-3" />
              </a>
            )}
          </div>
        )}
      </div>
    </div>
  );
};
