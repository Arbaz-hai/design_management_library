# Design Management Library

DML is a local visual search library for architecture drawings and interior photographs. Upload a floor plan or room photo, search by text or voice, and open a result to inspect its metadata and download the original.

## Library and search results

The React library shows 15,483 indexed assets at the time of capture. Use the group selector to browse by room category or visual cluster.

![DML library home with a featured living room, search controls and a gallery of interior photographs](docs/screenshots/library.png)

The query **“I need a red carpet house”** returned five residential interiors. Each card shows the room category and the original filename.

![Live search results showing five bedroom and living-room photographs with red rugs or carpeting](docs/screenshots/red-carpet-results.png)

<details>
<summary>Inspect the first result</summary>

The preview for `int757.jpg` shows the photograph alongside its description, dimensions, source, file size and download control.

![Bedroom preview for int757.jpg with its red rug, source metadata and Download original button](docs/screenshots/asset-detail.png)

</details>

## Architecture

The local FastAPI service handles import, search and file delivery for the React client. The diagram follows an upload into the catalogue and a query back to its result cards.

```mermaid
flowchart TB
    subgraph intake["Import and analysis"]
        direction TB
        upload["React file upload"] --> readers["Format readers<br/>Images, CAD, PDF, DOCX, CSV and ZIP"]
        readers -->|Raster or rendered view| vision["Normalize pixels<br/>CLIP scene and embedding · YOLOv10 objects"]
        readers -->|Document text, rows and layers| catalog
        vision --> catalog
        readers --> files[("Local files<br/>Originals and JPEG previews")]
    end
    catalog[("SQLite catalogue<br/>Metadata, FTS5 captions and CLIP vectors")]
    catalog -->|Image vectors| groups["MiniBatchKMeans<br/>Visual cluster membership"]
    subgraph retrieval["Search and review"]
        direction TB
        mic["React microphone"] --> whisper["Local Whisper transcription"]
        whisper --> query["Text query"]
        typed["React search box"] --> query
        query --> rank["Rank by FTS5 matches and CLIP similarity<br/>Apply filters and deduplicate views"]
        rank --> cards["Up to five result cards"]
        cards --> detail["Preview, metadata and original download"]
    end
    catalog --> rank
    groups -->|Cluster filter| rank
    files --> detail
    classDef store fill:#e7efea,stroke:#477257,color:#162b20
    classDef client fill:#f7f1e7,stroke:#92724a,color:#322619
    class catalog,files store
    class upload,mic,typed,cards,detail client
```

The seed importer uses the dataset's supplied captions and room labels. A separate pass computes CLIP embeddings for those images before clustering. New image uploads generate their descriptions locally and join the nearest stored cluster.

## Local React architecture library

On the prepared Windows machine, open [the local library](http://127.0.0.1:8765). After restarting Windows, double-click `start-library.cmd` in the project folder. The browser, models, search index and originals all run locally. English voice search requires browser microphone access.

The seeded catalogue contains 15,482 records from 15,431 byte-distinct images covering 67 residential, public and commercial interior categories. The indexed records retain the supplied captions and filenames. Every image also has a locally computed CLIP embedding. The indoor-scene photographs are provided for research use. [Captioned dataset](https://huggingface.co/datasets/FatimaSaadNaik/indoor-scenes-dataset) · [Original collection and terms](https://web.mit.edu/torralba/www/indoor.html)

Use **Import files** to select or drop files and then **Process files**. Try **I need a red carpet house** in the search box, or use the microphone and press stop after speaking. Search displays up to five distinct matching views. Select a card to read its metadata, inspect its preview and download its original. **Groups** exposes both room categories and 36 clusters learned from the image embeddings.

| Architecture input | Local processing |
| --- | --- |
| JPEG, PNG, WebP, TIFF and other Pillow-readable raster files | Identify the decoded format, check dimensions and blank pixels, correct EXIF rotation, resize and normalize RGB pixels. CLIP assigns a scene title and YOLOv10 detects visible objects. The description distinguishes detected objects from suggested visual attributes. |
| DWG and DXF | Convert DWG with LibreDWG, read DXF entities and layers with ezdxf, then render model space for visual analysis. Complex proprietary entities and paper-space layouts can require a PDF export from the authoring application. |
| PDF | Render each page separately, analyze its pixels and extract available text. |
| DOCX | Index the document text and analyze each readable embedded image. |
| CSV, TXT, IFC text | Index CSV rows, or the first 20,000 characters of text. IFC support covers searchable text only. |
| ZIP | Dispatch individual members to the relevant reader, preserve their names and report skipped entries. Nested ZIP archives and encrypted archives are unsupported. |

The upload limit is 100 MB per file and 150 indexed views per upload. Archive processing allows up to 1,000 members and 300 MB expanded. The catalogue stores filenames, view identifiers, descriptions, formats, dimensions and source sizes in SQLite. FTS5 caption matches and CLIP similarity rank results. MiniBatchKMeans groups images visually and new uploads join the nearest cluster. Text-only records remain searchable. The architecture uses a local relational index for the asset, category and cluster relationships. [CAD format reference](https://aps.autodesk.com/en/docs/model-derivative/v2/overview/supported-translations) · [LibreDWG](https://www.gnu.org/software/libredwg/) · [CLIP weights](https://huggingface.co/Xenova/clip-vit-base-patch32) · [YOLOv10 weights](https://huggingface.co/onnx-community/yolov10n) · [Whisper weights](https://huggingface.co/Systran/faster-whisper-tiny.en)

### Rebuild on another Windows machine

Use Python 3.11 and run these commands from the project root. Setup and seeding require internet access. The checked-in React bundle works offline. Generated files live under `library_data/`. To relocate them, set `DML_LIBRARY` to an absolute directory before running the commands or launching the server.

```powershell
py -3.11 -m venv venv
.\venv\Scripts\python -m pip install -r requirements-studio.txt
.\venv\Scripts\python -m studio.setup
.\venv\Scripts\python -m studio.seed
.\venv\Scripts\python -m studio.vision
.\venv\Scripts\python -m studio.cluster
.\start-library.cmd
```

To repeat the catalogue and format checks, install `httpx` in the same environment and run `python -m studio.verify` with that environment active. To change the React client, run `npm ci` and `npm run build` in `ui/`.

## Original DINOv2 and Qdrant application

The following sections describe the original image, hybrid-search and inventory workflows. When running `main_api:app` with the full requirements, open `/classic` for those controls. The React library is at `/`. The classic and React catalogues use separate indexes.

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
