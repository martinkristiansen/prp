import { useEffect } from 'react';

/**
 * Shared UX-3 modal Escape handler: closes the modal when Escape is pressed
 * unless a submission or async action is currently in progress.
 */
export function useModalEscape(
  isOpen: boolean,
  onClose: () => void,
  disabled: boolean = false
): void {
  useEffect(() => {
    if (!isOpen) return;

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !disabled) {
        e.preventDefault();
        onClose();
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isOpen, onClose, disabled]);
}
