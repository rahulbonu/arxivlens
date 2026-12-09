# Python 3.12 rather than 3.14: wheel coverage for torch, chromadb and
# onnxruntime is better, so the build does not fall back to compiling.
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    # Keep the model cache inside the image layer, not in a user home that
    # may not be writable on the host.
    HF_HOME=/app/.cache/huggingface \
    # The embedder runs one short text at a time; worker threads only add
    # contention and memory on a shared-CPU host.
    TOKENIZERS_PARALLELISM=false \
    OMP_NUM_THREADS=1

WORKDIR /app

# CPU-only torch first. The default Linux wheel pulls CUDA libraries and
# pushes the image past 2 GB for no benefit on a CPU host. Installing it
# before requirements.txt means sentence-transformers finds its dependency
# already satisfied and never fetches the GPU build.
RUN pip install --no-cache-dir \
        torch==2.*  --index-url https://download.pytorch.org/whl/cpu

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Bake in the embedding model (~90 MB) so the first request after a cold
# start does not pay to download it.
RUN python -c "from sentence_transformers import SentenceTransformer; \
               SentenceTransformer('all-MiniLM-L6-v2')"

COPY . .

# Documentation only; the platform supplies $PORT at runtime.
EXPOSE 8000

# Keep the index out of the image so a mounted volume can own it.
VOLUME ["/app/chroma_db"]

HEALTHCHECK --interval=30s --timeout=10s --start-period=180s --retries=3 \
  CMD python -c "import os,urllib.request; \
      urllib.request.urlopen(f\"http://127.0.0.1:{os.environ.get('PORT','8000')}/api/health\", timeout=8)"

CMD ["./start.sh"]
