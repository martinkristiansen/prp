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
      return 'bg-emerald-50 text-emerald-700 border-emerald-200';
    case 'IN_USE':
      return 'bg-blue-50 text-blue-700 border-blue-200';
    case 'RESERVED':
      return 'bg-amber-50 text-amber-700 border-amber-200';
    case 'MAINTENANCE':
      return 'bg-rose-50 text-rose-700 border-rose-200';
    default:
      return 'bg-slate-100 text-slate-700 border-slate-200';
  }
}

export const GlobalSearchModal: React.FC<GlobalSearchModalProps> = ({
  isOpen,
  onClose,
  spaceId,
  onSelectItem,
}) => {
  const [query, setQuery] = useState('');
  const [selectedTag, setSelectedTag] = useState<string>('');
  const [selectedStatus, setSelectedStatus] = useState<string>('');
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
      setResults([]);
    }
  }, [isOpen]);

  // Execute search API call
  const performSearch = useCallback(
    async (q: string, tag: string, status: string) => {
      setIsLoading(true);
      try {
        const data = await searchItems(spaceId, {
          q: q.trim() || undefined,
          tag: tag.trim() || undefined,
          status: status.trim() || undefined,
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
      performSearch(query, selectedTag, selectedStatus);
    }, 200);

    return () => {
      if (searchTimeoutRef.current) clearTimeout(searchTimeoutRef.current);
    };
  }, [query, selectedTag, selectedStatus, isOpen, performSearch]);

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
      className="fixed inset-0 z-50 flex items-start justify-center bg-slate-900/50 backdrop-blur-xs p-4 pt-16 sm:pt-24"
      onClick={onClose}
    >
      <div
        className="bg-white rounded-2xl shadow-2xl w-full max-w-2xl overflow-hidden border border-slate-200 animate-in fade-in zoom-in-95 duration-150 flex flex-col max-h-[75vh]"
        onClick={(e) => e.stopPropagation()}
        onKeyDown={handleKeyDown}
      >
        {/* Search Header Bar */}
        <div className="p-3.5 border-b border-slate-100 flex items-center gap-3">
          <Search className="w-5 h-5 text-slate-400 shrink-0 ml-1.5" />
          <input
            ref={inputRef}
            type="text"
            placeholder="Search items by name, metadata, or tags... (Esc to close)"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            className="flex-1 text-sm bg-transparent border-none focus:outline-none text-slate-800 placeholder-slate-400"
          />
          {isLoading && <Loader2 className="w-4 h-4 animate-spin text-blue-600 shrink-0" />}
          {query && (
            <button
              onClick={() => setQuery('')}
              className="p-1 rounded-md text-slate-400 hover:text-slate-600 hover:bg-slate-100"
            >
              <X className="w-4 h-4" />
            </button>
          )}
          <span className="hidden sm:inline-flex items-center text-[10px] font-mono px-1.5 py-0.5 rounded bg-slate-100 text-slate-500 border border-slate-200">
            ESC
          </span>
        </div>

        {/* Quick Filter Badges */}
        <div className="px-4 py-2 bg-slate-50 border-b border-slate-100 flex items-center gap-2 overflow-x-auto text-xs shrink-0">
          <span className="text-[11px] font-semibold text-slate-500 uppercase tracking-wider shrink-0">
            Status:
          </span>
          {['', 'AVAILABLE', 'IN_USE', 'RESERVED', 'MAINTENANCE'].map((status) => (
            <button
              key={status}
              onClick={() => setSelectedStatus(status)}
              className={`px-2 py-0.5 rounded-full text-[11px] font-medium border transition-colors shrink-0 ${
                selectedStatus === status
                  ? 'bg-blue-600 text-white border-blue-600'
                  : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-100'
              }`}
            >
              {status || 'All'}
            </button>
          ))}

          {allTags.length > 0 && (
            <>
              <div className="h-4 w-px bg-slate-200 mx-1 shrink-0" />
              <span className="text-[11px] font-semibold text-slate-500 uppercase tracking-wider shrink-0">
                Tag:
              </span>
              {allTags.map((tag) => (
                <button
                  key={tag}
                  onClick={() => setSelectedTag(selectedTag === tag ? '' : tag)}
                  className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[11px] font-medium border transition-colors shrink-0 ${
                    selectedTag === tag
                      ? 'bg-purple-600 text-white border-purple-600'
                      : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-100'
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
        <div className="flex-1 overflow-y-auto divide-y divide-slate-100 p-2">
          {results.length === 0 ? (
            <div className="p-12 text-center text-slate-400 space-y-2">
              <Package className="w-10 h-10 mx-auto text-slate-300 stroke-1" />
              <p className="text-sm text-slate-600 font-medium">
                {query || selectedTag || selectedStatus
                  ? 'No matching items found.'
                  : 'Start typing to find items across all locations and containers.'}
              </p>
              <p className="text-xs text-slate-400">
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
                    isSelected ? 'bg-blue-50/90 border border-blue-200 shadow-xs' : 'hover:bg-slate-50'
                  }`}
                >
                  <div className="space-y-1 min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="font-semibold text-sm text-slate-900 group-hover:text-blue-700 transition-colors">
                        {item.name}
                      </span>
                      <span
                        className={`text-[10px] font-semibold px-2 py-0.5 rounded-full border ${getStatusBadge(
                          item.status
                        )}`}
                      >
                        {item.status}
                      </span>
                      <span className="text-xs text-slate-500 font-medium">
                        ({item.quantity} {item.unit})
                      </span>
                    </div>

                    {/* Location Path Breadcrumb */}
                    <div className="flex items-center gap-1.5 text-xs text-slate-500 truncate">
                      <MapPin className="w-3.5 h-3.5 text-blue-500 shrink-0" />
                      <span className="font-medium text-slate-600 truncate">{item.path}</span>
                    </div>

                    {/* Tag Pills */}
                    {item.tags && item.tags.length > 0 && (
                      <div className="flex items-center gap-1 flex-wrap pt-0.5">
                        {item.tags.map((t) => (
                          <span
                            key={t}
                            className="text-[10px] px-1.5 py-0.2 rounded bg-slate-100 text-slate-600 border border-slate-200/60"
                          >
                            #{t}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>

                  <div className="flex items-center gap-2 shrink-0">
                    {isSelected && (
                      <span className="hidden sm:inline-flex items-center gap-0.5 text-[10px] text-blue-600 font-medium">
                        Jump <CornerDownLeft className="w-3 h-3" />
                      </span>
                    )}
                    <ArrowRight
                      className={`w-4 h-4 transition-transform ${
                        isSelected
                          ? 'text-blue-600 translate-x-1'
                          : 'text-slate-300 group-hover:text-slate-500'
                      }`}
                    />
                  </div>
                </div>
              );
            })
          )}
        </div>

        {/* Modal Footer */}
        <div className="px-4 py-2.5 bg-slate-50 border-t border-slate-100 flex items-center justify-between text-[11px] text-slate-400">
          <span>
            Showing <strong className="text-slate-600">{results.length}</strong> results
          </span>
          <div className="flex items-center gap-3">
            <span>
              <kbd className="font-mono bg-white px-1.5 py-0.5 border rounded">↑</kbd>{' '}
              <kbd className="font-mono bg-white px-1.5 py-0.5 border rounded">↓</kbd> navigate
            </span>
            <span>
              <kbd className="font-mono bg-white px-1.5 py-0.5 border rounded">↵</kbd> select
            </span>
          </div>
        </div>
      </div>
    </div>
  );
};
