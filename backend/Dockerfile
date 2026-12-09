FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    TESSDATA_PREFIX=/usr/share/tesseract-ocr/5/tessdata \
    PADDLEOCR_HOME=/root/.paddleocr \
    EASYOCR_MODULE_PATH=/root/.EasyOCR \
    HF_HOME=/root/.cache/huggingface \
    OMP_NUM_THREADS=1 \
    MKL_NUM_THREADS=1

# System dependencies for Tesseract, OpenCV, PaddleOCR, EasyOCR, and psycopg
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr \
    tesseract-ocr-eng \
    libgl1 \
    libglib2.0-0 \
    libsm6 \
    libxext6 \
    libxrender1 \
    libgomp1 \
    curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt /app/requirements.txt

RUN pip install --upgrade pip && \
    pip install -r /app/requirements.txt && \
    # PaddleOCR pulls opencv-contrib-python; remove GUI variant if headless is installed or verify cv2 works
    python -c "import fastapi, sqlalchemy, alembic, pydantic, fitz, pdfplumber, cv2, pytesseract, easyocr, paddleocr, torch, paddle, sentence_transformers, llama_index.core, google.genai; print('All Phase 1 and Phase 2 imports succeeded')"

COPY . /app

RUN mkdir -p /app/local_storage /app/evaluation/reports

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
