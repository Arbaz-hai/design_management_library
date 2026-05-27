# Design Management Library

Design Management Library is a local architecture and interior design search system. It ingests design images, extracts visual and text metadata, stores searchable vector and BM25 indexes, and provides a browser-based interface for search, gallery browsing, ingestion, and inventory administration.

## Features

- Text, image, and hybrid search for design assets
- Gallery view for all ingested inventory items
- Admin controls to edit or remove inventory records
- Bulk folder ingestion for local image collections
- Single-image ingestion from the web interface
- Thumbnail previews and detailed metadata views
- Vector search using local Qdrant storage
- Keyword search using BM25
- Semantic retrieval with structural image reranking support

## Tech Stack

- Python
- FastAPI
- Qdrant Client
- BM25 / rank-bm25
- PyTorch
- Transformers
- Pillow
- HTML, CSS, and JavaScript

## Project Structure

```text
design_management_library/
|-- agent/
|   |-- router_agent.py
|-- pipeline/
|   |-- gpu_manager.py
|   |-- image_parser.py
|   |-- quality_enhancer.py
|   |-- threshold_gate.py
|-- storage/
|   |-- bm25_store.py
|   |-- vector_store.py
|-- ui/
|   |-- index.html
|-- test_images/
|-- ingest.py
|-- main.py
|-- main_api.py
|-- requirements.txt
|-- .gitignore
|-- README.md
```

## Folder Description

| Path | Description |
| --- | --- |
| `agent/` | Query routing and hybrid result merging logic |
| `pipeline/` | Image processing, quality validation, model parsing, and enhancement |
| `storage/` | Vector database and BM25 keyword index storage code |
| `ui/` | Frontend interface for search, gallery, ingestion, and admin actions |
| `test_images/` | Sample images for local ingestion and testing |
| `ingest.py` | Command-line ingestion pipeline |
| `main_api.py` | FastAPI server and API endpoints |
| `requirements.txt` | Python dependency list |

## Requirements

- Python 3.10 or newer
- Git
- Sufficient disk space for local indexes and model files
- Optional GPU support for faster inference

## Installation

Clone the repository:

```bash
git clone https://github.com/Arbaz-hai/design_management_library.git
cd design_management_library
```

Create and activate a virtual environment:

```bash
python -m venv venv
```

On Windows:

```bash
venv\Scripts\activate
```

On Linux or macOS:

```bash
source venv/bin/activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

## Running the Application

Start the FastAPI server:

```bash
uvicorn main_api:app --host 127.0.0.1 --port 8000
```

Open the application in your browser:

```text
http://127.0.0.1:8000
```

The first startup can take longer because the application loads model and storage components.

## Web Interface

### Search

The Search tab supports:

- Text-based design search
- Image-based reverse search
- Combined text and image search

Search results include preview thumbnails, match confidence, file information, and generated descriptions.

### Gallery

The Gallery tab shows all ingested inventory items. It provides a complete visual overview of the indexed design library.

### Inventory Administration

Admin controls are available in the Gallery tab:

- Edit item display name
- Edit item category
- Edit item description
- Remove item from inventory

Metadata updates are applied to both vector metadata and the BM25 search index.

### Ingestion

The Ingestion tab supports:

- Adding a folder path for bulk ingestion
- Uploading a single image for indexing

Supported image formats:

```text
.jpg, .jpeg, .jfif, .png, .bmp, .tif, .tiff, .gif, .webp, .svg
```

## API Endpoints

### System

```http
GET /status
```

Returns application readiness and index counts.

```http
GET /diagnostics
```

Returns diagnostic information for model and storage components.

### Search

```http
POST /search/hybrid
```

Form fields:

- `query`: optional text query
- `file`: optional image file
- `top_k`: number of results

```http
POST /search/text
```

Form fields:

- `query`: text query
- `top_k`: number of results

```http
POST /search/image
```

Form fields:

- `file`: image file
- `top_k`: number of results

### Ingestion

```http
POST /ingest/folder
```

Form fields:

- `folder_path`: local folder path or image path

```http
GET /ingest/status/{job_id}
```

Returns the status of a background ingestion job.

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

Updates metadata for an inventory item.

Form fields:

- `original_file`: display name
- `category`: category name
- `description`: item description

```http
DELETE /inventory/{unique_id}
```

Removes an item from the vector store and BM25 index.

## Command-Line Ingestion

Run ingestion from the command line:

```bash
python ingest.py
```

By default, `ingest.py` uses the `test_images` folder. You can also ingest folders from the web interface through the Ingestion tab.

## Local Storage

The application generates local storage folders during ingestion:

```text
qdrant_storage/
bm25_storage/
```

These folders contain generated index data and are ignored by Git. They are not required in the GitHub repository because they can be recreated by running ingestion again.

## Git Ignore Policy

The repository excludes generated and local-only files such as:

```text
__pycache__/
*.pyc
.vscode/
Microsoft/
qdrant_storage/
bm25_storage/
venv/
.env
```

This keeps the repository clean and focused on source code.

## Troubleshooting

### Search does not return results

Check the application status:

```text
http://127.0.0.1:8000/status
```

Confirm that:

- The parser is ready
- The vector database is ready
- Images have been ingested
- BM25 index count is greater than zero after ingestion

### Ingestion skips images

Images may be skipped when:

- The image is too small
- The file is blank or corrupted
- The format is unsupported
- The file path was already indexed
- Vector generation failed

### Vector database is locked

Only one running process should use the local Qdrant storage folder at a time. Stop other running server processes and start the application again.

## Repository

GitHub repository:

```text
https://github.com/Arbaz-hai/design_management_library
```

## License

No license has been added yet. Add a license before publishing this project for public or commercial use.
