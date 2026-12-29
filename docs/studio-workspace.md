# DML Studio

Studio serves the React build from FastAPI. Run `npm ci` and `npm run build` inside ui, then start `python -m uvicorn studio.api:app --host 127.0.0.1 --port 8765` from the project root using the prepared Python environment. The build copies the browser speech worker and WebAssembly runtime. Keep the local service bound to loopback for private projects. All users with access to that service can read its files.

## Search and inspection

Use Ctrl+K or Cmd+K to open navigation. Select a thumbnail for the inspector. Use checkboxes for side-by-side comparison and collection actions. Favorites, collections, tags, recent asset metadata and search phrases live in the browser profile. They are visible to other users of that profile. Session analytics measure up to the last 100 successful searches, including network overhead.

The default /library/assets response remains an array. With explain=true, callers receive items, total and method. Catalogue pages contain up to 18 views. Ranked queries return at most five distinct source views. The total for ranked searches describes the returned shortlist. FTS5 uses BM25 rank with additional keyword and phrase weighting. The CLIP component is cosine similarity. Neither is a calibrated probability.

Studio uses local quantized CLIP ViT-B/32 and SQLite when the model files and vectors exist. The classic API has its own retrieval stack and is unchanged. Reference files sent to /library/similarity are decoded in memory and are not added to the catalogue. Choose PNG, JPEG or WebP up to 12 MiB and 25 megapixels.

The shared hosted catalogue opens directly on the MIT Indoor Scenes index in a white workspace. It disallows uploads and reference file searches. Its API pages through 18 records at a time, rotating categories for discovery. Research results use derived keywords and original source links and require research-only use. No 3D CAD viewer is included. DXF and compatible DWG imports generate 2D snapshots. IFC is indexed as text.

## Verification

Run `python -m studio.verify` with the complete, prepared local catalogue and model files. This validates existing source hashes, search modes, similarity, invalid input, repeat imports and original downloads. Upload checks use a temporary database.
