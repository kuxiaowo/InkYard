# InkYard

InkYard accepts **PDF only**. Page previews, page selection, two-up and four-up layout and PDF export run on the user's device. Ink-saving, color inversion and Office conversion are disabled.

## Choose a print route

The portal starts in Simplified Chinese. Use the language menu in the header for English. The browser remembers the language. Switching languages keeps the current queue and settings in place.

- **Server** is selected on every page load and uses the configured InkYard gateway. Enter a name or alias. Anyone who can reach the gateway can print, so restrict it to a trusted network. This route retains LPD, RAW, IPP and CUPS support. The server's default `auto` protocol selection is independent of the browser's route.
- **Direct IPP** is temporarily disabled in the browser. The gateway can still use IPP to reach the printer.

Each job is submitted once. If delivery is uncertain, check the printer queue before submitting again. Acceptance does not confirm release or physical printing.

## Static site

```sh
conda create -n inkyard python=3.12 -y
conda activate inkyard
python -m pip install -r requirements.txt
python build_static.py
```

Extract `InkYard-PDF.zip` on a static web host. Serve the files over HTTP(S) with JavaScript MIME types for `.js` and `.mjs`, and `application/wasm` for `.wasm`. Keep the directory structure. Opening the HTML via `file://` does not work with module workers. Python is needed for building the bundle only. The first PDF loads PDF.js and its parser worker (1.87 MB before HTTP compression). Fonts, CMaps and special image decoders load on demand from the same host. Editing a PDF loads a separate worker and pdf-lib (0.52 MB before compression). The portal does not load Python in the browser.

To use a separate gateway, build with `python build_static.py --gateway https://print.example.edu` and configure `INKYARD_STATIC_ORIGIN` on the gateway. By default the portal looks for the gateway in its own directory. Without a gateway, the static site supports local PDF processing and download only.

## Gateway deployment

Install the dependencies as above and run `python server.py`. The portal also works from Flask, with Server selected initially. Configure `INKYARD_PRINTER_IP` to enable server printing. See the [deployment guide](DEPLOYMENT_GUIDE.md).

## Files and privacy

Opening, previewing and downloading PDFs do not upload them. Server printing sends the PDF and job details to the gateway, which validates the job and relays it in memory. The gateway records submission statistics in SQLite. Printers, proxies and system queues may retain copies.

Select up to 20 PDFs totaling 100 MiB, up to 500 pages per file. Encrypted files are unsupported. With automatic paper sizing, printing all pages one-up preserves the original PDF bytes, including metadata. Multi-page layouts default to A4. Selecting A4 or A3 fits pages proportionally on the selected paper and requests matching media from the printer. Two-up and four-up keep vector page content where possible. Pages with printable annotations are rendered to an image during imposition so the annotations are included. The preview shows individual pages. Download the output to inspect the final sheets.

The QR poster button generates an English PDF locally and sends one single-sided copy through the gateway. Automatic sizing uses A4 for posters. The button works without an uploaded document or local printer driver.

## Tests

```sh
python -m pip install -r requirements-dev.txt
python -m unittest discover tests
python -m unittest discover -s tests -p browser_smoke.py
```

Browser tests use Chrome, a mock printer on a separate origin, a static site, and a loopback gateway with simulated delivery. No physical printer is required.

The previous server-side pipeline is archived on [archive/original-server](https://github.com/kuxiaowo/InkYard/tree/archive/original-server).
