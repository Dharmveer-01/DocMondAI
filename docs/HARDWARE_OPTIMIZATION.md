# Hardware Optimization Strategy: 16 GB RAM & CPU-Only Inference

## 1. Laptop Hardware Profile
- **RAM**: 16 GB DDR4/DDR5
- **GPU**: Integrated Graphics (No dedicated CUDA/NVIDIA GPU)
- **CPU**: Intel Core i5/i7 or AMD Ryzen 5/7 (typically 6-8 cores, 12-16 threads)
- **OS**: Windows 10/11 (x64)

---

## 2. RAM Budgeting Breakdown

| Component | Technology | Quantization / Mode | Peak RAM Usage |
| :--- | :--- | :--- | :--- |
| **Windows OS & Desktop Apps** | Windows 10/11 | Standard background processes | ~4.50 GB |
| **Local LLM Engine** | Ollama (`qwen2.5:3b`) | 4-bit Quantization (`Q4_K_M`) | ~2.10 GB |
| **Local Embeddings** | `intfloat/multilingual-e5-small` | FP32 / ONNX (384-dim) | ~0.35 GB |
| **Vector Database** | Qdrant | Local Embedded Disk (`storage/qdrant`) | ~0.30 GB |
| **Main Relational Database** | PostgreSQL / SQLite | Local process / WAL journal | ~0.35 GB |
| **FastAPI Backend Server** | Uvicorn (1 worker) | Async Python 3.11 | ~0.20 GB |
| **Frontend Dev Server & Chrome** | Vite + React + DevTools | 1-2 active browser tabs | ~1.50 GB |
| **Safety Headroom** | Available System Buffer | Prevents pagefile thrashing | **~6.70 GB** |
| **Total System Memory** | — | — | **16.00 GB** |

---

## 3. CPU-Only Inference Optimizations

### A. Model Selection: Qwen 2.5 3B (`qwen2.5:3b`)
- **Why 3B instead of 7B or 14B?**
  - A 7B parameter model at Q4 requires ~4.8 GB RAM and generates at ~5-8 tokens/sec on CPU.
  - `qwen2.5:3b` at `Q4_K_M` takes only ~1.9 to 2.1 GB RAM and achieves **18-28 tokens/sec** on a 6-core CPU.
  - Matches or exceeds the reasoning benchmarks of older 7B models (such as LLaMA-2 7B) on document comprehension, extraction, and multilingual Hindi/English understanding.

### B. Thread Affinity & Concurrency Control
- Set `OLLAMA_NUM_THREADS=4` (or 6 on an 8-core CPU).
- Leaving 2 physical cores unallocated guarantees:
  - Windows UI remains fluid without cursor stutter or audio glitches.
  - FastAPI web server and Vite dev server remain fully responsive during LLM generation.

### C. Context Window Sizing
- Default Ollama context window is capped at `4096` tokens.
- RAG retrieval Top-K is set to 5 chunks of ~600 tokens (~3000 tokens of context max).
- Keeps memory footprint stable without spikes.

### D. Local Vector Database (Qdrant Embedded Mode)
- Qdrant supports embedded disk mode via `QdrantClient(path="./storage/qdrant")`.
- Eliminates the need to run Docker Desktop on Windows, saving an immediate ~2 GB of background Docker daemon overhead.
- Uses memory-mapped files (`mmap`) for vector search, keeping active RAM consumption under 300 MB even with 50,000 document chunks.

### E. Chunk Ingestion Batching
- During document upload and embedding generation:
  - Batch size is restricted to 16 chunks per forward pass.
  - Prevents PyTorch / HuggingFace memory spikes.
