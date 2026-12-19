import React, { useState, useEffect } from 'react';
import { 
  Search, 
  Sparkles, 
  Database, 
  Clock, 
  FileText, 
  SlidersHorizontal,
  ChevronRight,
  AlertCircle,
  Binary,
  AlignLeft,
  ArrowUpDown
} from 'lucide-react';
import { useAuth } from '../../contexts/AuthContext';
import { searchAPI } from '../../services/api';
import { SearchResultItem, SearchResponse } from '../../types';

export const SemanticSearchTester: React.FC = () => {
  const { activeWorkspace } = useAuth();
  const [query, setQuery] = useState('');
  const [topK, setTopK] = useState(4);
  const [minScore, setMinScore] = useState(0.0);
  const [searchMode, setSearchMode] = useState<'hybrid' | 'dense' | 'sparse'>('hybrid');
  const [enableRerank, setEnableRerank] = useState(false);
  const [loading, setLoading] = useState(false);
  const [resultsData, setResultsData] = useState<SearchResponse | null>(null);
  const [indexedCount, setIndexedCount] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [hasSearched, setHasSearched] = useState(false);

  useEffect(() => {
    if (!activeWorkspace) return;
    const fetchCount = async () => {
      try {
        const res = await searchAPI.count(activeWorkspace.id);
        setIndexedCount(res.indexed_vectors);
      } catch (e) {
        // Silently handle if not ready
      }
    };
    fetchCount();
  }, [activeWorkspace]);

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeWorkspace || !query.trim()) return;

    setLoading(true);
    setError(null);
    setHasSearched(true);

    try {
      const response = await searchAPI.semantic({
        query: query.trim(),
        workspace_id: activeWorkspace.id,
        top_k: topK,
        min_score: minScore,
        search_mode: searchMode,
        enable_rerank: enableRerank,
      });
      setResultsData(response);
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to execute hybrid search.');
      setResultsData(null);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="bg-slate-900/90 border border-slate-800/80 rounded-xl p-5 shadow-xl backdrop-blur-md">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-4 border-b border-slate-800">
        <div className="flex items-center gap-2.5">
          <div className="w-8 h-8 rounded-lg bg-indigo-500/10 border border-indigo-500/20 flex items-center justify-center text-indigo-400">
            <Sparkles className="w-4 h-4" />
          </div>
          <div>
            <h2 className="text-sm font-semibold text-white flex items-center gap-2">
              Hybrid Search & Reranking Tester
              <span className="px-1.5 py-0.5 rounded text-[10px] font-mono font-medium bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                Dense + BM25 + RRF
              </span>
            </h2>
            <p className="text-xs text-slate-400">
              Query dense embeddings & sparse keywords across indexed document chunks with Reciprocal Rank Fusion.
            </p>
          </div>
        </div>

        {indexedCount !== null && (
          <div className="flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-slate-800/80 border border-slate-700/60 text-xs text-slate-300">
            <Database className="w-3.5 h-3.5 text-indigo-400" />
            <span className="font-mono text-indigo-300 font-semibold">{indexedCount}</span>
            <span className="text-slate-400">vectors indexed</span>
          </div>
        )}
      </div>

      {/* Mode Selection Tabs */}
      <div className="mt-3.5 flex flex-wrap items-center gap-2">
        <span className="text-xs font-medium text-slate-400 mr-1">Search Engine:</span>
        <button
          type="button"
          onClick={() => setSearchMode('hybrid')}
          className={`px-3 py-1 rounded-lg text-xs font-medium flex items-center gap-1.5 transition-all border ${
            searchMode === 'hybrid'
              ? 'bg-indigo-600/20 border-indigo-500 text-indigo-300 shadow-sm'
              : 'bg-slate-800/60 border-slate-700/80 text-slate-400 hover:text-slate-200'
          }`}
        >
          <Sparkles className="w-3.5 h-3.5 text-indigo-400" />
          Hybrid RRF (Dense + BM25)
        </button>

        <button
          type="button"
          onClick={() => setSearchMode('dense')}
          className={`px-3 py-1 rounded-lg text-xs font-medium flex items-center gap-1.5 transition-all border ${
            searchMode === 'dense'
              ? 'bg-cyan-600/20 border-cyan-500 text-cyan-300 shadow-sm'
              : 'bg-slate-800/60 border-slate-700/80 text-slate-400 hover:text-slate-200'
          }`}
        >
          <Binary className="w-3.5 h-3.5 text-cyan-400" />
          Dense Vector (e5-small)
        </button>

        <button
          type="button"
          onClick={() => setSearchMode('sparse')}
          className={`px-3 py-1 rounded-lg text-xs font-medium flex items-center gap-1.5 transition-all border ${
            searchMode === 'sparse'
              ? 'bg-amber-600/20 border-amber-500 text-amber-300 shadow-sm'
              : 'bg-slate-800/60 border-slate-700/80 text-slate-400 hover:text-slate-200'
          }`}
        >
          <AlignLeft className="w-3.5 h-3.5 text-amber-400" />
          Sparse BM25 (Okapi)
        </button>

        <div className="ml-auto flex items-center gap-2">
          <label className="flex items-center gap-1.5 cursor-pointer text-xs text-slate-300 hover:text-white select-none">
            <input
              type="checkbox"
              checked={enableRerank}
              onChange={(e) => setEnableRerank(e.target.checked)}
              className="rounded bg-slate-800 border-slate-700 text-indigo-600 focus:ring-0 focus:ring-offset-0 cursor-pointer"
            />
            <span className="flex items-center gap-1 text-[11px] font-medium text-slate-300">
              <ArrowUpDown className="w-3 h-3 text-emerald-400" />
              Enable Reranker
            </span>
          </label>
        </div>
      </div>

      {/* Search Input Form */}
      <form onSubmit={handleSearch} className="mt-3 space-y-3">
        <div className="relative">
          <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Type a query in English or Hindi (e.g. 'What is the system architecture?' or 'दस्तावेज़ प्रसंस्करण कैसे होता है?')..."
            className="w-full pl-10 pr-28 py-2.5 bg-slate-950 border border-slate-700/80 rounded-lg text-sm text-white placeholder-slate-500 focus:outline-none focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500 transition-all shadow-inner"
          />
          <button
            type="submit"
            disabled={loading || !query.trim()}
            className="absolute right-1.5 top-1/2 -translate-y-1/2 px-3.5 py-1.5 rounded-md bg-indigo-600 hover:bg-indigo-500 disabled:opacity-40 text-xs font-medium text-white transition-all flex items-center gap-1.5 shadow-sm"
          >
            {loading ? (
              <span className="flex items-center gap-1.5">
                <span className="w-3 h-3 border-2 border-white/20 border-t-white rounded-full animate-spin" />
                Searching...
              </span>
            ) : (
              <>
                <span>Search</span>
                <ChevronRight className="w-3.5 h-3.5" />
              </>
            )}
          </button>
        </div>

        {/* Controls Bar */}
        <div className="flex flex-wrap items-center justify-between gap-3 text-xs text-slate-400 px-1">
          <div className="flex items-center gap-4">
            <div className="flex items-center gap-1.5">
              <SlidersHorizontal className="w-3.5 h-3.5 text-slate-400" />
              <span>Top K:</span>
              <select
                value={topK}
                onChange={(e) => setTopK(Number(e.target.value))}
                className="bg-slate-800 border border-slate-700 text-slate-200 rounded px-2 py-0.5 text-xs focus:outline-none focus:border-indigo-500"
              >
                <option value={3}>3</option>
                <option value={4}>4</option>
                <option value={6}>6</option>
                <option value={10}>10</option>
              </select>
            </div>

            {searchMode === 'dense' && (
              <div className="flex items-center gap-1.5">
                <span>Min Score:</span>
                <select
                  value={minScore}
                  onChange={(e) => setMinScore(Number(e.target.value))}
                  className="bg-slate-800 border border-slate-700 text-slate-200 rounded px-2 py-0.5 text-xs focus:outline-none focus:border-indigo-500"
                >
                  <option value={0.0}>None (0.0)</option>
                  <option value={0.5}>0.50</option>
                  <option value={0.65}>0.65</option>
                  <option value={0.75}>0.75</option>
                </select>
              </div>
            )}
          </div>

          {resultsData && (
            <div className="flex items-center gap-3 text-slate-400 font-mono text-[11px]">
              <span className="flex items-center gap-1">
                <Clock className="w-3 h-3 text-cyan-400" />
                {resultsData.elapsed_ms}ms
              </span>
              <span>•</span>
              <span className="text-slate-300 font-medium">
                {resultsData.total_results} chunks retrieved
              </span>
            </div>
          )}
        </div>
      </form>

      {/* Error alert */}
      {error && (
        <div className="mt-3 p-3 rounded-lg bg-rose-500/10 border border-rose-500/20 text-rose-300 text-xs flex items-center gap-2">
          <AlertCircle className="w-4 h-4 shrink-0 text-rose-400" />
          <span>{error}</span>
        </div>
      )}

      {/* Results Section */}
      {hasSearched && !loading && resultsData && (
        <div className="mt-4 space-y-2.5">
          {resultsData.results.length === 0 ? (
            <div className="text-center py-8 rounded-lg border border-dashed border-slate-800 bg-slate-950/40 text-slate-400 text-xs">
              No chunks matched the query in {searchMode} mode.
            </div>
          ) : (
            resultsData.results.map((hit: SearchResultItem, idx: number) => (
              <div 
                key={hit.chunk_id || idx}
                className="p-3.5 rounded-lg bg-slate-950/60 border border-slate-800 hover:border-slate-700 transition-all space-y-2"
              >
                {/* Chunk Meta Badges */}
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="font-mono text-slate-500 text-[11px]">#{idx + 1}</span>
                    <span className="flex items-center gap-1 text-slate-300 font-medium">
                      <FileText className="w-3.5 h-3.5 text-indigo-400" />
                      {hit.document_name}
                    </span>
                    <span className="px-1.5 py-0.5 rounded bg-slate-800 text-slate-300 text-[10px] font-mono border border-slate-700">
                      Page {hit.page_number}
                    </span>
                    <span className="text-slate-500 text-[11px] font-mono">
                      {hit.token_count} tokens
                    </span>
                  </div>

                  {/* Multi-score breakdown pills */}
                  <div className="flex items-center gap-1.5 flex-wrap">
                    {hit.hybrid_score !== undefined && hit.hybrid_score !== null && (
                      <span className="px-2 py-0.5 rounded-md text-[11px] font-mono font-medium bg-indigo-500/10 text-indigo-400 border border-indigo-500/20">
                        RRF: {hit.hybrid_score.toFixed(4)}
                      </span>
                    )}
                    {hit.dense_score !== undefined && hit.dense_score !== null && (
                      <span className="px-2 py-0.5 rounded-md text-[11px] font-mono font-medium bg-cyan-500/10 text-cyan-400 border border-cyan-500/20">
                        Dense: {(hit.dense_score * 100).toFixed(1)}%
                      </span>
                    )}
                    {hit.bm25_score !== undefined && hit.bm25_score !== null && (
                      <span className="px-2 py-0.5 rounded-md text-[11px] font-mono font-medium bg-amber-500/10 text-amber-400 border border-amber-500/20">
                        BM25: {hit.bm25_score.toFixed(2)}
                      </span>
                    )}
                    {hit.rerank_score !== undefined && hit.rerank_score !== null && (
                      <span className="px-2 py-0.5 rounded-md text-[11px] font-mono font-medium bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                        Rerank: {hit.rerank_score.toFixed(3)}
                      </span>
                    )}
                  </div>
                </div>

                {/* Chunk Passage */}
                <p className="text-xs text-slate-300 leading-relaxed font-sans bg-slate-900/60 p-2.5 rounded border border-slate-800/80 whitespace-pre-wrap">
                  {hit.content}
                </p>
              </div>
            ))
          )}
        </div>
      )}
    </div>
  );
};
