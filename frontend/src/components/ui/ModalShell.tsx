import React, { useEffect } from 'react';

interface ModalShellProps {
  isOpen: boolean;
  onClose: () => void;
  ariaLabelledBy?: string;
  testId?: string;
  maxWidthClass?: string;
  closeDisabled?: boolean;
  children: React.ReactNode;
}

/**
 * Unified modal shell supporting bottom-sheet ergonomics on mobile (< sm)
 * and centered dialog framing on desktop (sm+), with Escape + backdrop close (UX-3).
 */
export const ModalShell: React.FC<ModalShellProps> = ({
  isOpen,
  onClose,
  ariaLabelledBy,
  testId,
  maxWidthClass = 'max-w-lg',
  closeDisabled = false,
  children,
}) => {
  useEffect(() => {
    if (!isOpen) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !closeDisabled) {
        onClose();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isOpen, onClose, closeDisabled]);

  if (!isOpen) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby={ariaLabelledBy}
      data-testid={testId}
      onClick={(e) => {
        if (e.target === e.currentTarget && !closeDisabled) {
          onClose();
        }
      }}
      className="fixed inset-0 z-50 flex items-end sm:items-center justify-center bg-slate-900/50 dark:bg-slate-950/75 backdrop-blur-sm p-0 sm:p-4"
    >
      <div
        className={`w-full ${maxWidthClass} max-h-[90vh] overflow-y-auto bg-white dark:bg-slate-900 rounded-t-2xl sm:rounded-2xl shadow-2xl border border-slate-200 dark:border-slate-800`}
      >
        <div className="sm:hidden flex justify-center pt-2 pb-0.5">
          <span className="w-10 h-1 rounded-full bg-slate-300 dark:bg-slate-700" />
        </div>
        {children}
      </div>
    </div>
  );
};
