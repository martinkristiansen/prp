import React, { useState, useEffect, useRef, useCallback } from 'react';
import {
  Search,
  X,
  Package,
  MapPin,
  Tag,
  ArrowRight,
  Loader2,
  CornerDownLeft,
} from 'lucide-react';
import { ItemSearchResult } from '../types/domain';
import { searchItems } from '../api/containers';
import { useI18n } from '../i18n/I18nContext';

interface GlobalSearchModalProps {
  isOpen: boolean;
  onClose: () => void;
  spaceId: string;
  onSelectItem: (item: ItemSearchResult) => void;
}

function getStatusBadge(status: string) {
  const upper = (status || '').toUpperCase();
  switch (upper) {
    case 'AVAILABLE':
      return 'bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 border-emerald-200 dark:border-emerald-800/70';
    case 'IN_USE':
      return 'bg-blue-50 dark:bg-blue-950/60 text-blue-700 dark:text-blue-300 border-blue-200 dark:border-blue-800/70';
    case 'RESERVED':
      return 'bg-amber-50 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300 border-amber-200 dark:border-amber-800/70';
    case 'MAINTENANCE':
      return 'bg-rose-50 dark:bg-rose-950/60 text-rose-700 dark:text-rose-300 border-rose-200 dark:border-rose-800/70';
    default:
      return 'bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300 border-slate-200 dark:border-slate-700';
  }
}

export const GlobalSearchModal: React.FC<GlobalSearchModalProps> = ({
  isOpen,
  onClose,
  spaceId,
  onSelectItem,
}) => {
  const { locale, formatItemStatus } = useI18n();
  const [query, setQuery] = useState('');
  const [selectedTag, setSelectedTag] = useState<string>('');
  const [selectedStatus, setSelectedStatus] = useState<string>('');
  const [domainScope, setDomainScope] = useState<'NON_FOOD' | 'FOOD' | 'ALL'>('NON_FOOD');
  const [results, setResults] = useState<ItemSearchResult[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [selectedIndex, setSelectedIndex] = useState(0);

  const inputRef = useRef<HTMLInputElement>(null);
  const searchTimeoutRef = useRef<any>(null);

  // Focus input when opened
  useEffect(() => {
    if (isOpen) {
      setTimeout(() => inputRef.current?.focus(), 50);
      setSelectedIndex(0);
    } else {
      setQuery('');
      setSelectedTag('');
      setSelectedStatus('');
      setDomainScope('NON_FOOD');
      setResults([]);
    }
  }, [isOpen]);

  // Execute search API call
  const performSearch = useCallback(
    async (q: string, tag: string, status: string, scope: 'NON_FOOD' | 'FOOD' | 'ALL') => {
      setIsLoading(true);
      try {
        const data = await searchItems(spaceId, {
          q: q.trim() || undefined,
          tag: tag.trim() || undefined,
          status: status.trim() || undefined,
          domain: scope === 'FOOD' ? 'FOOD' : undefined,
          exclude_domain: scope === 'NON_FOOD' ? 'FOOD' : undefined,
        });
        setResults(data);
        setSelectedIndex(0);
      } catch (err) {
        console.error('Search error:', err);
        setResults([]);
      } finally {
        setIsLoading(false);
      }
    },
    [spaceId]
  );

  // Trigger search on filter/input change (debounced for text)
  useEffect(() => {
    if (!isOpen) return;

    if (searchTimeoutRef.current) {
      clearTimeout(searchTimeoutRef.current);
    }

    searchTimeoutRef.current = setTimeout(() => {
      performSearch(query, selectedTag, selectedStatus, domainScope);
    }, 200);

    return () => {
      if (searchTimeoutRef.current) clearTimeout(searchTimeoutRef.current);
    };
  }, [query, selectedTag, selectedStatus, domainScope, isOpen, performSearch]);

  // Keyboard navigation inside modal
  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Escape') {
      onClose();
    } else if (e.key === 'ArrowDown') {
      e.preventDefault();
      setSelectedIndex((prev) => (prev < results.length - 1 ? prev + 1 : prev));
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setSelectedIndex((prev) => (prev > 0 ? prev - 1 : 0));
    } else if (e.key === 'Enter') {
      e.preventDefault();
      if (results[selectedIndex]) {
        onSelectItem(results[selectedIndex]);
        onClose();
      }
    }
  };

  if (!isOpen) return null;

  // Extract all unique tags present across results for quick filtering
  const allTags = Array.from(
    new Set(results.flatMap((i) => i.tags || []))
  ).slice(0, 8);

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center bg-slate-900/50 dark:bg-slate-950/70 backdrop-blur-xs p-4 pt-16 sm:pt-24"
      onClick={onClose}
    >
      <div
        className="bg-white dark:bg-slate-900 rounded-2xl shadow-2xl w-full max-w-2xl overflow-hidden border border-slate-200 dark:border-slate-800 animate-in fade-in zoom-in-95 duration-150 flex flex-col max-h-[75vh]"
        onClick={(e) => e.stopPropagation()}
        onKeyDown={handleKeyDown}
      >
        {/* Search Header Bar */}
        <div className="p-3.5 border-b border-slate-100 dark:border-slate-800 flex items-center gap-3">
          <Search className="w-5 h-5 text-slate-400 dark:text-slate-500 shrink-0 ml-1.5" />
          <input
            ref={inputRef}
            type="text"
            placeholder={
              locale === 'no'
                ? 'Søk etter gjenstander, metadata eller tagger... (Esc for å lukke)'
                : 'Search items by name, metadata, or tags... (Esc to close)'
            }
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            className="flex-1 text-sm bg-transparent border-none focus:outline-none text-slate-800 dark:text-slate-100 placeholder-slate-400 dark:placeholder-slate-500"
          />
          {isLoading && <Loader2 className="w-4 h-4 animate-spin text-blue-600 dark:text-blue-400 shrink-0" />}
          {query && (
            <button
              onClick={() => setQuery('')}
              className="p-1 rounded-md text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800"
            >
              <X className="w-4 h-4" />
            </button>
          )}
          <span className="hidden sm:inline-flex items-center text-[10px] font-mono px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-400 border border-slate-200 dark:border-slate-700">
            ESC
          </span>
        </div>

        {/* Quick Filter Badges */}
        <div className="px-4 py-2 bg-slate-50 dark:bg-slate-800/50 border-b border-slate-100 dark:border-slate-800 flex items-center gap-2 overflow-x-auto text-xs shrink-0">
          <span className="text-[11px] font-semibold text-slate-500 dark:text-slate-400 uppercase tracking-wider shrink-0">
            Domene:
          </span>
          {(
            [
              { key: 'NON_FOOD', label: 'Eiendeler & Forbruk', testId: 'search-domain-non-food' },
              { key: 'FOOD', label: 'Kun matvarer', testId: 'search-domain-food' },
              { key: 'ALL', label: 'Inkluder alt', testId: 'search-domain-all' },
            ] as const
          ).map((opt) => (
            <button
              key={opt.key}
              type="button"
              data-testid={opt.testId}
              onClick={() => setDomainScope(opt.key)}
              className={`px-2 py-0.5 rounded-full text-[11px] font-medium border transition-colors shrink-0 ${
                domainScope === opt.key
                  ? 'bg-emerald-600 text-white border-emerald-600'
                  : 'bg-white dark:bg-slate-800 text-slate-600 dark:text-slate-300 border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-700'
              }`}
            >
              {opt.label}
            </button>
          ))}

          <div className="h-4 w-px bg-slate-200 dark:bg-slate-700 mx-1 shrink-0" />

          <span className="text-[11px] font-semibold text-slate-500 dark:text-slate-400 uppercase tracking-wider shrink-0">
            Status:
          </span>
          {['', 'AVAILABLE', 'IN_USE', 'RESERVED', 'MAINTENANCE'].map((status) => (
            <button
              key={status}
              onClick={() => setSelectedStatus(status)}
              className={`px-2 py-0.5 rounded-full text-[11px] font-medium border transition-colors shrink-0 ${
                selectedStatus === status
                  ? 'bg-blue-600 text-white border-blue-600'
                  : 'bg-white dark:bg-slate-800 text-slate-600 dark:text-slate-300 border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-700'
              }`}
            >
              {status || 'All'}
            </button>
          ))}

          {allTags.length > 0 && (
            <>
              <div className="h-4 w-px bg-slate-200 dark:bg-slate-700 mx-1 shrink-0" />
              <span className="text-[11px] font-semibold text-slate-500 dark:text-slate-400 uppercase tracking-wider shrink-0">
                Tag:
              </span>
              {allTags.map((tag) => (
                <button
                  key={tag}
                  onClick={() => setSelectedTag(selectedTag === tag ? '' : tag)}
                  className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[11px] font-medium border transition-colors shrink-0 ${
                    selectedTag === tag
                      ? 'bg-purple-600 text-white border-purple-600'
                      : 'bg-white dark:bg-slate-800 text-slate-600 dark:text-slate-300 border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-700'
                  }`}
                >
                  <Tag className="w-2.5 h-2.5 opacity-60" />
                  {tag}
                </button>
              ))}
            </>
          )}
        </div>

        {/* Search Results List */}
        <div className="flex-1 overflow-y-auto divide-y divide-slate-100 dark:divide-slate-800 p-2">
          {results.length === 0 ? (
            <div className="p-12 text-center text-slate-400 dark:text-slate-500 space-y-2">
              <Package className="w-10 h-10 mx-auto text-slate-300 dark:text-slate-700 stroke-1" />
              <p className="text-sm text-slate-600 dark:text-slate-300 font-medium">
                {query || selectedTag || selectedStatus
                  ? 'No matching items found.'
                  : 'Start typing to find items across all locations and containers.'}
              </p>
              <p className="text-xs text-slate-400 dark:text-slate-500">
                Matches item names, hardware metadata (e.g. manufacturer, model), and tags.
              </p>
            </div>
          ) : (
            results.map((item, index) => {
              const isSelected = selectedIndex === index;
              return (
                <div
                  key={item.id}
                  onClick={() => {
                    onSelectItem(item);
                    onClose();
                  }}
                  onMouseEnter={() => setSelectedIndex(index)}
                  className={`p-3 rounded-xl transition-all cursor-pointer flex items-center justify-between gap-4 group ${
                    isSelected
                      ? 'bg-blue-50/90 dark:bg-blue-950/70 border border-blue-200 dark:border-blue-800/80 shadow-xs'
                      : 'hover:bg-slate-50 dark:hover:bg-slate-800/50'
                  }`}
                >
                  <div className="flex items-start gap-3 min-w-0">
                    {item.thumbnail_url && (
                      <img
                        src={item.thumbnail_url}
                        alt={item.name}
                        className="w-9 h-9 rounded-lg object-cover border border-slate-200 dark:border-slate-700 shrink-0 mt-0.5"
                      />
                    )}
                    <div className="space-y-1 min-w-0">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="font-semibold text-sm text-slate-900 dark:text-slate-100 group-hover:text-blue-700 dark:group-hover:text-blue-400 transition-colors">
                          {item.name}
                        </span>
                        {item.status && item.status.toUpperCase() !== 'AVAILABLE' && (
                          <span
                            className={`text-xs font-medium px-2 py-0.5 rounded-full border ${getStatusBadge(
                              item.status
                            )}`}
                          >
                            {formatItemStatus(item.status)}
                          </span>
                        )}
                        <span className="text-xs text-slate-500 dark:text-slate-400 font-medium">
                          ({item.quantity} {item.unit})
                        </span>
                      </div>

                      {/* Location Path Breadcrumb */}
                      <div className="flex items-center gap-1.5 text-xs text-slate-500 dark:text-slate-400 truncate">
                        <MapPin className="w-3.5 h-3.5 text-blue-500 dark:text-blue-400 shrink-0" />
                        <span className="font-medium text-slate-600 dark:text-slate-300 truncate">{item.path}</span>
                      </div>

                      {/* Tag Pills */}
                      {item.tags && item.tags.length > 0 && (
                        <div className="flex items-center gap-1 flex-wrap pt-0.5">
                          {item.tags.map((t) => (
                            <span
                              key={t}
                              className="text-[10px] px-1.5 py-0.2 rounded bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 border border-slate-200/60 dark:border-slate-700"
                            >
                              #{t}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>
                  </div>

                  <div className="flex items-center gap-2 shrink-0">
                    {isSelected && (
                      <span className="hidden sm:inline-flex items-center gap-0.5 text-[10px] text-blue-600 dark:text-blue-400 font-medium">
                        Jump <CornerDownLeft className="w-3 h-3" />
                      </span>
                    )}
                    <ArrowRight
                      className={`w-4 h-4 transition-transform ${
                        isSelected
                          ? 'text-blue-600 dark:text-blue-400 translate-x-1'
                          : 'text-slate-300 dark:text-slate-600 group-hover:text-slate-500 dark:group-hover:text-slate-400'
                      }`}
                    />
                  </div>
                </div>
              );
            })
          )}
        </div>

        {/* Modal Footer */}
        <div className="px-4 py-2.5 bg-slate-50 dark:bg-slate-800/60 border-t border-slate-100 dark:border-slate-800 flex items-center justify-between text-[11px] text-slate-400 dark:text-slate-500">
          <span>
            Showing <strong className="text-slate-600 dark:text-slate-300">{results.length}</strong> results
          </span>
          <div className="flex items-center gap-3">
            <span>
              <kbd className="font-mono bg-white dark:bg-slate-800 border-slate-200 dark:border-slate-700 px-1.5 py-0.5 border rounded">↑</kbd>{' '}
              <kbd className="font-mono bg-white dark:bg-slate-800 border-slate-200 dark:border-slate-700 px-1.5 py-0.5 border rounded">↓</kbd> navigate
            </span>
            <span>
              <kbd className="font-mono bg-white dark:bg-slate-800 border-slate-200 dark:border-slate-700 px-1.5 py-0.5 border rounded">↵</kbd> select
            </span>
          </div>
        </div>
      </div>
    </div>
  );
};
