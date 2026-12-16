# InkYard

InkYard accepts **PDF only**. Page previews, page selection, two-up and four-up layout and PDF export run on the user's device. Ink-saving, color inversion and Office conversion are disabled.

## Choose a print route

The portal starts in Simplified Chinese. Use the language menu in the header for English. The browser remembers the language. Switching languages keeps the current queue and settings in place.

- **Server** is selected on every page load and uses the configured InkYard gateway. Enter a name or alias. Anyone who can reach the gateway can print, so restrict it to a trusted network. This route retains LPD, RAW, IPP and CUPS support. The server's default `auto` protocol selection is independent of the browser's route.
- **Direct IPP** can be selected manually. Enter the printer's full URI, for example `ipp://printer.local:631/ipp/print`. **Check connection** sends a read-only Get-Printer-Attributes request. Printing checks for PDF support again, then sends the PDF and print options from the browser directly to the printer. Direct jobs bypass the gateway and its statistics.

Each job is submitted once. If delivery is uncertain, check the printer queue before submitting again. Acceptance does not confirm release or physical printing.

## Static site

```sh
conda create -n inkyard python=3.12 -y
conda activate inkyard
python -m pip install -r requirements.txt
python build_static.py
```

Extract `InkYard-PDF.zip` on a static web host. Serve the files over HTTP(S) with JavaScript MIME types for `.js` and `.mjs`, and `application/wasm` for `.wasm`. Keep the directory structure. Opening the HTML via `file://` does not work with module workers. Python is needed for building the bundle only. The browser downloads about 31 MB of pinned runtime files on first use.

For an optional initial printer and a separate gateway, build with `python build_static.py --ipp-uri ipp://printer.local:631/ipp/print --gateway https://print.example.edu`. The gateway defaults to the site's own origin. A static site without a gateway will show Server unavailable on startup. Select Direct IPP to print without a gateway. For a separate origin configure `INKYARD_STATIC_ORIGIN` on that gateway.

## Browser compatibility

Direct IPP requires a reachable printer accepting `application/pdf` through IPP Print-Job. The browser sends `application/ipp` over HTTP or HTTPS (IPPS), default port 631. A cross-origin printer must allow browser OPTIONS preflight, POST and the Content-Type header, and expose the response via CORS. LAN permissions, insecure mixed content and untrusted certificates can block access. Prefer IPPS with a trusted certificate. Server printing remains available on configured installations. Switching is always manual.

## Gateway deployment

Install the dependencies as above and run `python server.py`. The portal also works from Flask, with Server selected initially. Configure `INKYARD_PRINTER_IP` to enable server printing. See the [deployment guide](DEPLOYMENT_GUIDE.md).

## Files and privacy

Opening, previewing and downloading PDFs do not upload them. Direct printing sends the PDF, title, alias and settings to the selected printer. Server printing sends the PDF and job details to the gateway, which validates the job and relays it in memory. The gateway records submission statistics in SQLite. Printers, proxies and system queues may retain copies.

Select up to 20 PDFs totaling 100 MiB, up to 500 pages per file. Encrypted files are unsupported. Printing all pages one-up preserves the original PDF bytes, including metadata. The preview shows individual pages. Download the output to inspect imposed A4 sheets.

## Tests

```sh
python -m pip install -r requirements-dev.txt
python -m unittest discover tests
python -m unittest discover -s tests -p browser_smoke.py
```

Browser tests use Chrome, a mock printer on a separate origin, a static site, and a loopback gateway with simulated delivery. No physical printer is required.

The previous server-side pipeline is archived on [archive/original-server](https://github.com/kuxiaowo/InkYard/tree/archive/original-server).
