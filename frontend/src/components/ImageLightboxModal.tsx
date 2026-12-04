import React, { useEffect } from 'react';
import { X } from 'lucide-react';
import { useI18n } from '../i18n/I18nContext';

interface ImageLightboxModalProps {
  src: string | null;
  alt?: string;
  onClose: () => void;
}

/**
 * Full-size authenticated photo lightbox supporting Escape & backdrop close (UX-3).
 */
export const ImageLightboxModal: React.FC<ImageLightboxModalProps> = ({ src, alt, onClose }) => {
  const { t } = useI18n();

  useEffect(() => {
    if (!src) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        onClose();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [src, onClose]);

  if (!src) return null;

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
          <span className="text-sm font-semibold truncate">{alt || t.media.lightboxTitle}</span>
          <button
            type="button"
            onClick={onClose}
            data-testid="image-lightbox-close"
            aria-label={t.common.close}
            className="p-2 rounded-lg bg-white/10 hover:bg-white/20 text-white transition-colors"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
        <img
          src={src}
          alt={alt || t.media.lightboxTitle}
          className="max-h-[80vh] w-auto max-w-full rounded-xl shadow-2xl border border-white/10 object-contain bg-slate-900"
        />
      </div>
    </div>
  );
};
