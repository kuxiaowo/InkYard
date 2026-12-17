# InkYard deployment

The portal defaults to Server on every load and checks the gateway status. It starts in Simplified Chinese and remembers the language selected in the header on this browser. Direct IPP is temporarily disabled in the browser. This does not affect the gateway protocol.

## Host configuration

The host serves the page, JavaScript, font resources and optional WebAssembly decoders. It does not run the document converter or ink-saving algorithms. Install the packages in `requirements.txt` and run `python setup_runtime.py` before starting a WSGI server. Running `python server.py` performs the same asset preparation automatically.

The first preparation requires access to registry.npmjs.org. The installer verifies npm archives and individual files. Browsers load all dependencies from the portal origin. For an offline campus host, stage `static/runtime/` on a connected machine from the same checkout and copy it to the host. The manifest in `runtime-lock.json` pins the assets. Do not commit the downloaded runtime. Flask compresses JavaScript modules for gzip clients and caches versioned assets for a year. Keep the versioned asset directories and the module paths in static/js in sync when upgrading libraries.

| Environment variable | Purpose |
| --- | --- |
| `INKYARD_IPP_URI` | Reserved for browser IPP when enabled. Never include credentials. |
| `INKYARD_STATIC_ORIGIN` | Optional trusted static front-end origin, including scheme and non-default port, e.g. `https://portal.example.edu`. Allows that site to query gateway status and submit print jobs. |
| `INKYARD_PRINTER_IP` | Fixed printer IPv4 address configured by the administrator. Leave unset for local processing only. |
| `INKYARD_PRINT_TOKENS` | Legacy variable for notice publishing only. POST /api/ads requires a matching bearer token. Leave empty to disable publishing. |
| `INKYARD_PROTOCOL` | One of `auto`, `lpd`, `ipp`, `socket` or `cups`. Auto selects a reachable port before sending. |
| `INKYARD_PORTAL_URL` | Optional public URL for the homepage, QR code, copied link, poster and /api/network_info. When opened via a different IPv4 host, the dialog and poster also show the current directory as a text fallback. Without a configured URL, sharing uses the current directory. Query parameters and fragments are excluded from shared links. |
| `PORT` | Port for the built-in development server. Defaults to the first available port starting at 5000. |
| `INKYARD_NO_BROWSER` | Set to `1` to prevent automatic browser launch on Windows. |

Use an environment file readable only by the service account or set the variables in its service manager. The app reads process environment variables at startup. Keep notice credentials outside the project. Anyone who can reach the gateway can submit prints when the printer is configured. The display name is a user-supplied label.

Optional site artwork belongs in `static/images/signature.png`. The server displays it after five clicks on the wordmark. Any visitor with site access can retrieve this file. Keep it out of Git and distribution packages and preserve it separately when redeploying.

## Ubuntu

From the project root with the Conda environment active, install the gateway and prepare its static files.

```sh
python -m pip install -r requirements.txt gunicorn
python setup_runtime.py
gunicorn --bind 127.0.0.1:8000 --workers 1 --threads 4 --timeout 120 server:app
```

Use a service manager and a trusted HTTPS reverse proxy. Forward the authorization header and allow the desired request size up to 100 MiB. Disable request-body disk buffering and body/header logging at the proxy. Restrict access to the intended campus network. Serve only the public static tree and application routes. Keep the writable `logs/` directory private.

To mount the portal under a path such as `/print.example.edu/`, redirect the URL without its trailing slash to the directory URL. Strip the prefix before forwarding requests to Flask. For Nginx use `location /print.example.edu/ { proxy_pass http://127.0.0.1:18765/; }` with your gateway's port and the proxy settings above. The trailing slash on both paths matters. Assets and API requests follow the directory automatically. Set `INKYARD_PORTAL_URL` to share a stable domain that redirects to this directory.

## Direct IPP and static hosting

Run `python build_static.py` and extract the ZIP to a static web host. The worker needs HTTP(S), JavaScript module and WASM MIME types. Printing requires a gateway while browser IPP is disabled. Configure a separate gateway with `--gateway`. Only a trusted operator should configure the gateway origin. Without that flag, server mode expects the portal directory to serve `./api/printer_status` and `./api/print`.

On shared networks, use trusted HTTPS and IPPS to protect document contents.

## Server mode

The relay limits concurrent PDF submissions to two per process. Device status is shared for 15 seconds within a process. SQLite transactions reserve job IDs across workers on the same local filesystem.

When the configured printer offers IPP on port 631, the status endpoint also reads Get-Printer-Attributes at `/ipp/print`. A failed diagnostic leaves the print route available. The Status dialog shows device alerts, queue depth, job acceptance and black toner when reported. History shows the shared submission totals.

Paper level display is disabled via `show_paper_levels` in the template because the campus printer reports zero even with paper loaded. Device-wide alerts remain visible.

Paper bars approximate thirds of a positive input level relative to tray capacity. An explicit low or empty tray status can also set the meter. A question mark means the level is unknown, including a zero without a matching empty status. A device-wide paper warning cannot identify a particular empty drawer. Auto sizing may use different paper per page, so it has no single meter.

## Windows and macOS

On Windows, use the Conda instructions in the README or launch `run_server_windows.bat` from a configured shell. The launcher can create a venv and install gateway dependencies. For an offline bundle, run `python setup_runtime.py`, then `python package_for_windows.py`. The ZIP contains staged runtime files when present. Python and installed gateway dependencies are still required. The package excludes print records and user documents. Review any system configuration scripts before running them.

On macOS, install gateway dependencies and run `./run_server_mac.sh` from the configured environment. Use a production WSGI deployment behind HTTPS for shared access on either platform.

## Device verification

1. With printing disabled, open a sample document. Confirm the preview and PDF download work.
2. Configure a printer, restart and reload the page. The display shows reachability of a print port. This does not verify PDF support, paper availability or printer authentication.
3. Use a non-confidential test sheet to verify the intended queue, username, copies, binding, duplex and release behavior. LPD and RAW request hold using PJL. IPP and CUPS can print immediately. A printer may ignore hold, so require device-side release settings for confidential jobs.
4. For CUPS, provide one unique queue whose device URI contains the exact configured IP as host. The gateway never substitutes the default printer. IPP uses HTTP on port 631 at `/ipp/print`. Protect the printer network separately from the browser HTTPS connection.

Delivery is attempted once per job ID. A timeout after sending leaves delivery uncertain. Check the printer before retrying. Only successful submissions enter the sustainability estimates. The gateway stores job IDs, state, date and counters for duplicate detection and statistics in `logs/jobs.sqlite3`. Notices are also stored there. Printer queues and device logs have their own retention rules.

## Migrating an existing installation

Retire the old document endpoints and update the browser files together. Old `spool/` files and CSV logs are not imported or deleted. Archive or remove those separately according to school policy. Existing users should reload the page. Keep an independent backup before upgrading.
