# Comprehensive AI, ML, RAG & Vector DB Guide — PIHUB Architecture

This document provides a complete technical guide to all Artificial Intelligence (AI), Machine Learning (ML), Retrieval-Augmented Generation (RAG), Vector Database, and LLM concepts used across the **PIHUB** ecosystem. It explains the theoretical principles, keywords, mathematical metrics, and the exact files in the codebase where each concept is implemented.

---

## Table of Contents
1. [Overview of AI/ML Architecture in PIHUB](#1-overview-of-aiml-architecture-in-pihub)
2. [Retrieval-Augmented Generation (RAG) Deep Dive](#2-retrieval-augmented-generation-rag-deep-dive)
3. [Vector Databases & Embeddings (Qdrant)](#3-vector-databases--embeddings-qdrant)
4. [Document Processing & Layout AI (Docling & Fallbacks)](#4-document-processing--layout-ai-docling--fallbacks)
5. [Local LLM Inference Engines (Ollama & llama.cpp)](#5-local-llm-inference-engines-ollama--llamacpp)
6. [Multilingual & Speech Processing (TTS & WebSockets)](#6-multilingual--speech-processing-tts--websockets)
7. [Comprehensive AI/ML Keyword Dictionary & Project Mapping](#7-comprehensive-aiml-keyword-dictionary--project-mapping)

---

## 1. Overview of AI/ML Architecture in PIHUB

PIHUB is an **edge-first, 100% offline educational AI platform**. Instead of relying on cloud APIs (like OpenAI or Pinecone), PIHUB runs open-source ML models locally across a distributed 2-node infrastructure:

```mermaid
flowchart TD
    subgraph "Main Server AI Compute Cluster (akash-ubuntu.local)"
        DP[PDF Textbooks] --> CP[content-pipeline :8001<br/>Docling / PyMuPDF Layout Parsing]
        CP --> Emb[Sentence-Transformers<br/>bge-small-en-v1.5 / BGE-M3]
        Emb --> Qdrant[(Qdrant Vector DB :6333<br/>384D/1024D HNSW Index)]
        
        InfService[inference-service :8010<br/>TutorOrchestrator] --> Ollama[Ollama / llama.cpp :11434/:8081<br/>Gemma / LLaMA 3 GGUF]
        Qdrant <--> InfService
    end

    subgraph "Edge Node Classroom Server (Raspberry Pi)"
        Gw[FastAPI Gateway :8000] --> Nginx[NGINX Reverse Proxy :80]
        PS[pack-service :8030] --> SharedStorage[/shared/generated_pack NFS]
    end

    subgraph "Client Tier (Flutter Mobile App)"
        Flutter[Flutter Mobile App] -- "Tier 1/2 Online" --> Gw
        Flutter -- "Tier 3 Offline Fallback" --> LocalSQLite[Local SQLite FTS + Local On-Device AI]
    end
```

---

## 2. Retrieval-Augmented Generation (RAG) Deep Dive

### What is RAG?
**Retrieval-Augmented Generation (RAG)** is an AI framework that enhances Large Language Model (LLM) responses by retrieving ground-truth information from an external knowledge base (e.g., textbook vector database) before passing the prompt to the model.

### Why RAG is Essential in PIHUB
1. **Eliminates Hallucinations**: Standard LLMs can generate plausible-sounding but incorrect scientific facts. RAG forces the model to base its answers strictly on verified state curriculum textbooks.
2. **Offline Data Privacy**: Enables querying local private textbooks without sending data to third-party cloud APIs.
3. **Domain & Grade Adaptability**: Allows dynamically swapping textbook context based on student grade (Grade 6 vs Grade 10) and subject (Science vs Math).

### The Complete 8-Stage RAG Pipeline in PIHUB

```mermaid
sequenceDiagram
    autonumber
    actor Student as Flutter App
    participant Gateway as FastAPI Gateway (:8000)
    participant InfService as Inference Service (:8010)
    participant ContentPipe as Content Pipeline (:8001)
    participant Qdrant as Qdrant Vector DB (:6333)
    participant LLM as Ollama / llama.cpp (:11434)

    Student->>Gateway: POST /api/v1/inference/chat {"question": "How do plants make food?", "grade": 8, "subject": "science"}
    Gateway->>InfService: Forward Chat Request to TutorOrchestrator
    InfService->>ContentPipe: POST /api/v1/rag/search (Query + Grade/Subject Filters)
    ContentPipe->>ContentPipe: Compute Query Embedding Vector (bge-small-en-v1.5)
    ContentPipe->>Qdrant: Cosine Search Vector + Payload Filter (grade=8 AND subject="science")
    Qdrant-->>ContentPipe: Top-K Vector Chunks + Payloads + Cosine Similarity Scores
    ContentPipe-->>InfService: Return Context Chunks
    InfService->>InfService: Truncate Prompt to PROMPT_CONTEXT_LIMIT (1800 tokens)
    InfService->>LLM: Pass System Persona + Context Chunks + Question
    LLM-->>InfService: Stream Generated Answer Tokens (SSE)
    InfService-->>Gateway: Forward Stream
    Gateway-->>Student: Render Typewriter UI
```

### Where RAG is Implemented in the Codebase:
* **Ingestion & Indexing**: `backend/content-pipeline/app/textbook_ingest.py` & `backend/content-pipeline/app/main.py`
* **Retrieval Engine**: `backend/content-pipeline/app/retrieval_engine/`
* **Context Assembly & Orchestration**: `backend/inference-service/app/orchestration/tutor_orchestrator.py`
* **Context Loaders**: `backend/inference-service/app/context/pack_context_provider.py` & `experiment_context_provider.py`

---

## 3. Vector Databases & Embeddings (Qdrant)

### What is an Embedding?
An **Embedding** is a mathematical representation of text converted into a dense vector (an array of floating-point numbers, e.g., 384 dimensions). Words or sentences with similar semantic meanings are placed close to each other in vector space.

$$\text{Text: "Photosynthesis in green plants"} \longrightarrow \text{Embedding: } [0.0142, -0.0512, 0.0891, \dots, 0.0034]_{384}$$

### What is a Vector Database?
A **Vector Database** is a specialized database engine built to store, index, and query millions of high-dimensional vectors at sub-millisecond speeds.

### Vector Distance Metric: Cosine Similarity
Qdrant measures vector closeness using **Cosine Similarity**, which calculates the cosine of the angle between two multi-dimensional vectors:

$$\text{Cosine Similarity}(A, B) = \frac{A \cdot B}{\|A\| \|B\|} = \frac{\sum_{i=1}^{n} A_i B_i}{\sqrt{\sum_{i=1}^{n} A_i^2} \sqrt{\sum_{i=1}^{n} B_i^2}}$$

* Score $= 1.0$: Identical semantic meaning.
* Score $= 0.0$: Orthogonal / completely unrelated text.
* Score $< 0.0$: Opposite semantic meaning.

### Vector Indexing Algorithm: HNSW (Hierarchical Navigable Small World)
Qdrant uses **HNSW**, a multi-layer graph-based data structure. Top layers contain long-range links for fast global routing, while lower layers contain dense short-range links for fine-grained local search. This reduces search time from $O(N)$ brute-force comparison to $O(\log N)$ approximate nearest neighbor (ANN) search.

```mermaid
graph TD
    subgraph "HNSW Multi-Layer Graph Index"
        Layer2["Layer 2 (Sparse / Long-Range Navigation Links)"] --> Layer1["Layer 1 (Medium-Density Neighborhoods)"]
        Layer1 --> Layer0["Layer 0 (Dense Layer / All Vectors)"]
    end
```

### Vector Database Comparison Matrix

| Vector DB | Core Engine | Offline Self-Hostable? | In-Graph Payload Filtering? | Native REST API? | PIHUB Usage |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Qdrant (Chosen)** | **Rust** | **YES (Docker Container)** | **YES (Boolean JSON payload filter)** | **YES** | **Primary Vector Engine (`qdrant:6333`)** |
| **Pinecone** | Cloud SaaS | **NO** (Cloud-only) | YES | YES | Unusable (Requires internet) |
| **ChromaDB** | Python / SQLite | YES | Limited | YES | Prototyping only; struggles at scale |
| **FAISS (Meta)** | C++ Library | YES | NO (Manual mapping required) | NO | Raw algorithm library; no DB server |
| **Pgvector** | Postgres C Extension | YES | YES (SQL WHERE) | YES | Higher RAM/storage footprint |

### Where Qdrant is Implemented in the Codebase:
* **Docker Deployment**: `backend/docker-compose.server.yml` (Port 6333 HTTP, 6334 gRPC)
* **Collection Creation & Upsert**: `backend/content-pipeline/app/main.py` (`educational_chunks_bge_m3`)
* **Vector Search Queries**: `backend/content-pipeline/app/retrieval_engine/` & `backend/pack-service/app/pack_generator.py`

---

## 4. Document Processing & Layout AI (Docling & Fallbacks)

PDF textbooks are designed for visual rendering, not structured data processing. Tables, multi-column layouts, and formulas get jumbled when extracted as plain text.

PIHUB uses a **3-Tier Document Extraction Hierarchy**:

```mermaid
graph TD
    PDF[Input PDF Textbook] --> Tier1{Tier 1: IBM Docling}
    Tier1 -- "Success (Structured Document)" --> Blocks[Structured Blocks: Headings, Paragraphs, Tables, Formulas]
    Tier1 -- "Fails / Low Memory" --> Tier2{Tier 2: PyMuPDF fitz}
    Tier2 -- "Success (Raw Text + Layout)" --> Blocks
    Tier2 -- "Scanned Image / Table Failure" --> Tier3[Tier 3: pdfplumber OCR Engine]
    Tier3 --> Blocks
```

### 1. IBM Docling (`docling >= 2.15.0`)
* **Primary Extractor**: Uses deep learning layout models (`DocumentConverter`) to analyze visual boundaries.
* **Outputs**: Classifies blocks with structural labels (`docling_label`: `section_header`, `paragraph`, `table`, `formula`, `picture_caption`).

### 2. PyMuPDF (`fitz`)
* **Secondary Fallback**: Extremely fast raw C-based text stripper. Used when Docling is unavailable or disabled in low-RAM environments.

### 3. `pdfplumber` & Tesseract OCR
* **Tertiary Fallback**: Extracts cell-by-cell bounding boxes $(x,y)$ for complex tabular data and scanned images.

### Chunking Strategy & Overlap Mechanics
* **Chunk Size**: 500 – 1,000 characters.
* **Overlap Window**: 100 characters repeated between adjacent chunks.
* **Why Overlap?** Prevents **semantic context fragmentation**. Overlap ensures that transition sentences and causal relationships across page/paragraph boundaries are not lost during split points.

### Where Document Processing is Implemented:
* `backend/content-pipeline/app/textbook_ingest.py` (`StructuredTextbookIngest`)
* `backend/content_pipeline/` (Underscored standalone repair scripts: `chunk_cleaner.py`, `chunk_merger.py`, `deduplicate_chunks.py`)

---

## 5. Local LLM Inference Engines (Ollama & llama.cpp)

PIHUB executes Large Language Models locally on the server without calling external cloud services.

### 1. Primary Engine: Ollama (`http://ollama:11434`)
* **Framework**: High-level Go/C++ server wrapper.
* **Selected Models**: `gemma4` (Google Gemma 4B/7B) or `llama3`.
* **Automatic VRAM Layer Offloading (`n_gpu_layers`)**: Dynamically places GPU-supported layers onto VRAM and offloads remaining transformer layers to CPU RAM.

### 2. Native Engine: `llama.cpp` (`http://127.0.0.1:8081`)
* **Framework**: Dependency-free bare-metal C/C++ engine.
* **Model Format**: **GGUF (GPT-Generated Unified Format)** quantized weights (`/models/model.gguf`).
* **POSIX `mmap()`**: Memory-maps GGUF files directly from disk into RAM for instant startup.
* **SIMD Optimization**: Uses CPU AVX2, AVX-512, and ARM Neon instructions for fast tensor math without a GPU.

### Concurrency Protection & Memory Safeguards
* **`asyncio.Semaphore(MAX_CONCURRENT_INFERENCE=2)`**: Restricts active LLM generation calls to 2 parallel tasks to prevent server GPU/CPU Out-Of-Memory (OOM) crashes.
* **Context Window Budgeting**: The total context window (`LLAMA_CONTEXT_SIZE=2048`) is budgeted:
  * System Prompt: ~300 tokens
  * RAG Textbook Chunks: ~1,200 tokens
  * Chat History: ~300 tokens
  * Reserved Generation Buffer: **256+ tokens** (`LLAMA_MAX_TOKENS=256`)

### Where LLM Inference is Implemented:
* `backend/inference-service/app/main.py` (`ChatRequest`, `Settings`, `inference_semaphore`)
* `backend/inference-service/app/orchestration/tutor_orchestrator.py`

---

## 6. Multilingual & Speech Processing (TTS & WebSockets)

PIHUB supports regional languages (e.g. Kannada, Hindi, English) and real-time voice interactions.

### 1. Language Adaptation (`LanguageAdapter`)
* Detects target student language code (`kn`, `en`, `hi`).
* Formats LLM system instructions to enforce localized vocabulary and regional tone.
* File: `backend/inference-service/app/language/language_adapter.py`.

### 2. Real-Time Voice WebSockets (`/api/v1/voice/stream`)
* **Protocol**: Full-duplex WebSockets managed by FastAPI (`voice_stream_proxy` in `gateway/app/main.py`).
* **NGINX Unbuffered Streaming**: `proxy_buffering off;` in `nginx.conf` forces NGINX to instantly flush binary audio packets to the client without buffering lag.
* **Text-to-Speech (TTS)**: Uses `gTTS` and `pydub` to convert generated tutor text into streamable audio.

---

## 7. Comprehensive AI/ML Keyword Dictionary & Project Mapping

Below is an exhaustive glossary of every AI/ML concept, metric, algorithm, and keyword used in PIHUB, along with its technical definition and exact codebase location.

| Keyword / Concept | Technical Definition | Codebase Location in PIHUB |
| :--- | :--- | :--- |
| **RAG (Retrieval-Augmented Generation)** | Pattern connecting external retrieved vector context to an LLM prompt to eliminate hallucinations. | `inference-service/app/orchestration/tutor_orchestrator.py`, `content-pipeline/app/main.py` |
| **Dense Embedding Vector** | A 384-dimensional or 1024-dimensional floating-point array representing text semantics. | `content-pipeline/app/main.py` (`bge-small-en-v1.5`, `BGE-M3`) |
| **Cosine Similarity** | Metric measuring the cosine of the angle between two vectors (range $0.0$ to $1.0$). | `qdrant` vector config (`Distance.COSINE`), `retrieval_engine/` |
| **HNSW (Hierarchical Navigable Small World)** | Multi-layer graph algorithm used in vector DBs for sub-millisecond approximate nearest neighbor search. | `qdrant/qdrant:v1.13.4` Docker container, `docker-compose.server.yml` |
| **Payload Filtering** | Executing boolean metadata filters (`grade=8 AND subject='science'`) *during* vector graph traversal. | `content-pipeline/app/retrieval_engine/`, `QdrantClient.search()` |
| **IBM Docling** | AI layout analysis engine converting multi-column PDF textbooks into structured markdown/blocks. | `content-pipeline/app/textbook_ingest.py`, `pack-service/app/content_generation/docling_extractor.py` |
| **PyMuPDF (`fitz`)** | Ultra-fast C-based raw PDF text parser used as a secondary fallback. | `content-pipeline/app/textbook_ingest.py` |
| **`pdfplumber`** | Cell bounding-box PDF extractor used for complex table reconstruction. | `content-pipeline/app/textbook_ingest.py` |
| **Chunk Overlap** | Duplicating a sliding window of text (e.g. 100 chars) between adjacent chunks to preserve boundary context. | `content-pipeline/app/content_pipeline/educational_chunker.py` |
| **Quantization** | Reducing model weight precision from 16-bit float (`FP16`) to 4-bit integer (`INT4`) to save 75% RAM. | `inference-service/models/model.gguf` (`Q4_K_M`) |
| **GGUF** | Single-file binary format for quantized local LLM weights used by `llama.cpp` and Ollama. | `inference-service/app/main.py` (`LLAMA_MODEL_PATH`) |
| **`llama.cpp`** | Dependency-free C/C++ engine running quantized LLMs on CPUs via SIMD instructions. | `inference-service/app/main.py` (`llama_server_port: 8081`) |
| **Ollama** | High-level Go/C++ server managing local LLM execution, VRAM offloading, and REST streaming. | `inference-service/app/main.py` (`OLLAMA_BASE_URL: http://ollama:11434`) |
| **KV-Cache (Key-Value Cache)** | Memory buffer caching past token attention vectors to avoid $O(N^2)$ re-computation slowdown. | `inference-service/app/main.py` (`LLAMA_PROMPT_CACHE_SIZE`) |
| **TTFT (Time To First Token)** | Time in milliseconds from prompt submission until the LLM emits its first output token. | `inference-service/app/monitoring/tutor_monitor.py` |
| **TPS (Tokens Per Second)** | Number of text tokens generated by the LLM per second. | `inference-service/app/monitoring/tutor_monitor.py` |
| **Context Window** | Maximum sequence length (tokens) an LLM can process in one call (2,048 tokens in PIHUB). | `inference-service/app/main.py` (`LLAMA_CONTEXT_SIZE=2048`) |
| **Temperature** | Sampling parameter controlling randomness (0.2 for strict facts, 0.6 for creative summaries). | `inference-service/app/main.py` (`LLAMA_TEMPERATURE=0.4`) |
| **Top-P (Nucleus Sampling)** | Sampling parameter selecting tokens from cumulative probability threshold $P$ (0.9 in PIHUB). | `inference-service/app/main.py` (`LLAMA_TOP_P=0.9`) |
| **`asyncio.Semaphore`** | Concurrency control object throttling active LLM calls to 2 parallel tasks to prevent server OOM. | `inference-service/app/main.py` (`inference_semaphore`) |
| **Server-Sent Events (SSE)** | HTTP streaming protocol used by FastAPI `StreamingResponse` for token-by-token typewriter UI. | `inference-service/app/main.py`, `gateway/app/main.py` |
| **`proxy_buffering off;`** | NGINX directive disabling HTTP buffer holding for real-time unbuffered WebSocket audio streaming. | `backend/nginx/nginx.conf` |
| **LanguageAdapter** | Subservice detecting regional language codes and translating/adapting tutor responses. | `inference-service/app/language/language_adapter.py` |
| **PhET Simulation Context** | Injecting interactive science experiment variables (`gravity`, `length`) directly into LLM prompts. | `inference-service/app/context/experiment_context_provider.py` |
