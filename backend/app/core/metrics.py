import os
import time
import threading
from collections import deque
from dataclasses import dataclass, asdict, field
from typing import Dict, Any, List, Optional


@dataclass
class IngestionMetric:
    timestamp: float
    document_id: str
    file_type: str
    page_count: int
    chunk_count: int
    pdf_extraction_ms: float = 0.0
    chunking_ms: float = 0.0
    embedding_ms: float = 0.0
    vector_indexing_ms: float = 0.0
    total_ms: float = 0.0
    ram_rss_mb: float = 0.0


@dataclass
class QueryMetric:
    timestamp: float
    ai_mode: str
    model: str
    language: str
    response_style: str
    performance_mode: str
    query_embedding_ms: float = 0.0
    vector_search_ms: float = 0.0
    bm25_search_ms: float = 0.0
    reranking_ms: float = 0.0
    context_prep_ms: float = 0.0
    model_load_ms: float = 0.0
    ttft_ms: float = 0.0
    total_response_ms: float = 0.0
    tokens_per_second: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    duplicate_chunks_removed: int = 0
    retrieved_chunks_count: int = 0
    ram_rss_mb: float = 0.0
    system_ram_percent: float = 0.0
    cpu_percent: float = 0.0
    cache_hit: bool = False
    repetition_guarded: bool = False


def sample_system_resources() -> Dict[str, float]:
    """Safely samples current process RSS, system RAM %, and CPU utilization."""
    try:
        import psutil
        proc = psutil.Process(os.getpid())
        rss_mb = round(proc.memory_info().rss / (1024 ** 2), 1)
        vm = psutil.virtual_memory()
        cpu_pct = round(psutil.cpu_percent(interval=None), 1)
        return {
            "ram_rss_mb": rss_mb,
            "system_ram_percent": round(vm.percent, 1),
            "cpu_percent": cpu_pct,
        }
    except Exception:
        return {"ram_rss_mb": 0.0, "system_ram_percent": 0.0, "cpu_percent": 0.0}


class MetricsCollector:
    """Thread-safe ring-buffer metrics collector for RAG ingestion and generation.

    Strictly avoids storing private document content, filenames, or user queries.
    """

    def __init__(self, max_entries: int = 100):
        self._lock = threading.Lock()
        self._ingestion_metrics: deque = deque(maxlen=max_entries)
        self._query_metrics: deque = deque(maxlen=max_entries)

    def record_ingestion(self, metric: IngestionMetric) -> None:
        res = sample_system_resources()
        metric.ram_rss_mb = res["ram_rss_mb"]
        with self._lock:
            self._ingestion_metrics.append(asdict(metric))

    def record_query(self, metric: QueryMetric) -> None:
        res = sample_system_resources()
        metric.ram_rss_mb = res["ram_rss_mb"]
        metric.system_ram_percent = res["system_ram_percent"]
        metric.cpu_percent = res["cpu_percent"]
        with self._lock:
            self._query_metrics.append(asdict(metric))

    def get_summary(self) -> Dict[str, Any]:
        with self._lock:
            ingestions = list(self._ingestion_metrics)
            queries = list(self._query_metrics)

        avg_tps = 0.0
        avg_ttft = 0.0
        avg_total = 0.0
        total_dups_removed = sum(q.get("duplicate_chunks_removed", 0) for q in queries)
        if queries:
            tps_vals = [q["tokens_per_second"] for q in queries if q.get("tokens_per_second", 0) > 0]
            avg_tps = round(sum(tps_vals) / len(tps_vals), 2) if tps_vals else 0.0
            ttft_vals = [q["ttft_ms"] for q in queries if q.get("ttft_ms", 0) > 0]
            avg_ttft = round(sum(ttft_vals) / len(ttft_vals), 1) if ttft_vals else 0.0
            avg_total = round(sum(q.get("total_response_ms", 0) for q in queries) / len(queries), 1)

        return {
            "system_resources": sample_system_resources(),
            "ingestion_count": len(ingestions),
            "query_count": len(queries),
            "avg_tokens_per_second": avg_tps,
            "avg_ttft_ms": avg_ttft,
            "avg_total_response_ms": avg_total,
            "total_duplicate_chunks_removed": total_dups_removed,
            "recent_ingestions": ingestions[-10:],
            "recent_queries": queries[-10:],
        }


metrics_collector = MetricsCollector()
