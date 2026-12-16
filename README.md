# InkYard

InkYard prepares a document in the student's browser. A Web Worker runs the original Python ink-saving functions with Pyodide, PyMuPDF, Pillow, NumPy and OpenCV. The Flask gateway serves the app and forwards finished PDF jobs to a configured printer.

## Run locally

Use Python 3.12 and a current desktop browser with WebAssembly and module workers.

```sh
conda create -n inkyard python=3.12 -y
conda activate inkyard
python -m pip install -r requirements.txt
python server.py
```

Open [localhost:5000](http://localhost:5000) or the address shown in the terminal. On first startup the host downloads about 50 MB of pinned, SHA-256 checked runtime assets. It serves these from the same origin. The browser loads about 46 MB on the first open and additional packages for Office files. Processing continues in the open tab after the required assets load. Reloading the page requires the web host.

Without printer settings you can preview, select pages, arrange two or four pages per side, and download a PDF. To enable printing, configure `INKYARD_PRINTER_IP` and `INKYARD_PRINT_TOKENS` on the host. See the [deployment guide](DEPLOYMENT_GUIDE.md).

## What leaves the browser

Opening a document, changing settings, rendering thumbnails and downloading a PDF require no file upload. The worker keeps documents in memory. Remove files from the queue or close the tab when done.

Each print request sends the final PDF, a job ID, title, alias, access code and printing parameters. A normal, all-pages print can contain the full original content and metadata. The gateway validates PDF structure and page counts, then relays the job in memory. SQLite keeps submission and quota data. System queues, proxies and printers may retain copies. Use a trusted HTTPS deployment.

## Formats and limits

- PDF, JPEG, PNG, WebP and UTF-8 TXT. Normal mode without inversion preserves vector PDF pages. Ink-saving modes retain the existing 180 DPI rendering, which can increase file size.
- DOCX and PPTX use the portable conversion routines. Complex layouts, images or fonts can be lost. Pages requires an embedded PDF preview. For fidelity or older DOC/PPT files, export to PDF in the original app first.
- Up to 20 files and 100 MiB combined in the queue, 500 pages per document, 12 megapixels per rendered page and 100 MiB per output. Mobile browsers may need smaller batches.
- The on-screen savings are estimates. A successful submission does not confirm physical printing or secure hold.

## Tests

```sh
python -m pip install -r requirements-dev.txt
python -m unittest discover tests
python -m unittest discover -s tests -p browser_smoke.py
```

The browser test starts a loopback gateway, uses installed Chrome through Playwright and mocks printer delivery. It checks local processing, offline export, page selection, result reuse, partial batch failures and small viewports.

The previous server-side pipeline is archived on [archive/original-server](https://github.com/kuxiaowo/InkYard/tree/archive/original-server).
