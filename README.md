# Design Management Library

Design Management Library is a local architecture and interior design search system. It ingests design images, extracts visual and textual metadata, stores searchable vectors and BM25 text indexes, and provides a browser-based interface for search, gallery browsing, ingestion, and inventory administration.

## Features

- Hybrid search using text queries, image queries, or both together
- Gallery view for all ingested design assets
- Admin inventory controls to edit item metadata or remove indexed items
- Folder ingestion for bulk image indexing
- Single-image ingestion from the web interface
- Thumbnail previews and detailed item metadata
- Vector search backed by Qdrant local storage
- Keyword search backed by BM25
- CLIP-style semantic retrieval with structural reranking support

## Project Structure

```text
design_management_library/
├── agent/
│   └── router_agent.py          # Query routing and hybrid result merging
├── pipeline/
│   ├── image_parser.py          # Image embedding and description generation
│   ├── quality_enhancer.py      # EXIF handling and image enhancement
│   ├── threshold_gate.py        # Image quality validation
│   └── gpu_manager.py           # GPU/runtime helper logic
├── storage/
│   ├── vector_store.py          # Qdrant vector storage and retrieval
│   └── bm25_store.py            # BM25 keyword index storage
├── ui/
│   └── index.html               # Web UI for search, gallery, and ingestion
├── bm25_storage/                # Local BM25 index data
├── qdrant_storage/              # Local Qdrant vector database
├── test_images/                 # Sample or local image input folder
├── ingest.py                    # Folder ingestion pipeline
├── main_api.py                  # FastAPI application
├── main.py                      # Optional local entry point
└── requirements.txt             # Python dependencies
```

## Requirements

- Python 3.10 or newer
- Windows, macOS, or Linux
- Sufficient disk space for image indexes and model cache
- Optional GPU support for faster model inference

Install dependencies:

```bash
pip install -r requirements.txt
```

If you use a virtual environment:

```bash
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

On Linux or macOS:

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Running the Application

Start the FastAPI server:

```bash
uvicorn main_api:app --host 127.0.0.1 --port 8000
```

Open the application in a browser:

```text
http://127.0.0.1:8000
```

The API will load the parser, vector store, and BM25 store during startup. First startup can take longer because model files may need to load into memory.

## Using the Web Interface

### Search

Use the Search tab to find matching design assets by:

- Text description
- Uploaded reference image
- Text and image together

The result cards show a thumbnail, match score, confidence label, title, and description. Selecting a card opens the detailed metadata view.

### Gallery

Use the Gallery tab to view all ingested items in the inventory. Each item includes a preview, category, title, and description.

Admin actions are available from gallery cards:

- Edit item display name, category, and description
- Remove an item from the inventory

Edits update both the vector metadata and the BM25 text index so future searches reflect the new metadata.

### Ingestion

Use the Ingestion tab to add new assets.

Supported ingestion modes:

- Paste a local folder path to ingest all supported images in that folder
- Upload a single image directly from the interface

Supported image extensions include:

```text
.jpg, .jpeg, .jfif, .png, .bmp, .tif, .tiff, .gif, .webp, .svg
```

## API Endpoints

### Status

```http
GET /status
```

Returns system readiness, model status, vector index count, and BM25 index count.

```http
GET /diagnostics
```

Returns detailed diagnostic information for model and storage components.

### Search

```http
POST /search/hybrid
```

Form fields:

- `query`: text query, optional when an image is provided
- `file`: image file, optional when a text query is provided
- `top_k`: number of results to return

```http
POST /search/text
```

Form fields:

- `query`: text query
- `top_k`: number of results to return

```http
POST /search/image
```

Form fields:

- `file`: image file
- `top_k`: number of results to return

### Ingestion

```http
POST /ingest/folder
```

Form fields:

- `folder_path`: local folder or image path

```http
GET /ingest/status/{job_id}
```

Returns background ingestion job status.

```http
POST /ingest/image
```

Form fields:

- `file`: image file

### Inventory

```http
GET /inventory
```

Returns all indexed inventory items.

```http
POST /inventory/{unique_id}
```

Updates metadata for an indexed item.

Form fields:

- `original_file`: display name
- `category`: item category
- `description`: item description

```http
DELETE /inventory/{unique_id}
```

Removes an indexed item from the vector store and BM25 index.

## Ingesting Images from the Command Line

You can run ingestion directly:

```bash
python ingest.py
```

By default, `ingest.py` uses the `test_images` folder. To ingest another folder through the API, use the web interface or call `/ingest/folder`.

## Storage

The project stores local indexes in:

- `qdrant_storage/` for vector data
- `bm25_storage/` for keyword index data

These folders are generated and updated during ingestion. Keep them if you want to preserve indexed inventory between runs.

## Development Notes

- The web UI is a single HTML file served by FastAPI.
- Qdrant runs in local embedded storage mode through `qdrant-client`.
- BM25 metadata is stored as JSON under `bm25_storage`.
- Search combines semantic vector retrieval, structural image reranking, and BM25 keyword matching depending on query type.
- Uploaded single images are indexed with generated metadata and may not have a local file path thumbnail unless stored separately.

## Troubleshooting

### Server starts but search does not work

Check `/status` and confirm:

- `clip_ready` is true
- `vector_ready` is true
- `bm25_indexed` is greater than zero after ingestion

### Ingestion skips files

Files can be skipped when:

- The image is too small
- The file is blank or corrupted
- The image format is unsupported
- The same file path was already indexed
- Vector generation failed

### Vector database is locked or unavailable

Make sure only one application process is using the local Qdrant storage folder at a time.

## License

Add the appropriate license for your project before publishing this repository.

