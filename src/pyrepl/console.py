import base64
import io
import json
import os
import tempfile
import webbrowser
from argparse import ArgumentParser
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from queue import Queue
from threading import Event, Thread
from typing import Any

import pynvim
from bridge import kernel_call, register_cell_magic
from jupyter_client.blocking.client import BlockingKernelClient
from jupyter_console.app import ZMQTerminalIPythonApp
from jupyter_console.ptshell import ZMQTerminalInteractiveShell
from prompt_toolkit.styles import defaults as ptk_defaults
from traitlets.config import Config

PNG = "image/png"
JPG = "image/jpeg"
SVG = "image/svg+xml"
HTML = "text/html"
KERNEL_TIMEOUT_SECONDS = 10.0


def log(msg: str):
    return f"[pyrepl] {msg}"


def normalize_payload(payload: Any) -> str | None:
    """Normalize image payload to a single string."""
    if isinstance(payload, str) and payload:
        return payload

    if (
        isinstance(payload, list)
        and payload
        and all(isinstance(item, str) for item in payload)
    ):
        combined = "".join(payload)
        if combined:
            return combined

    return None


def pick_image_payload(data: dict[str, Any]) -> tuple[str, str] | None:
    """Pick first supported image payload in preferred order."""
    for image_mime in (PNG, JPG, SVG):
        payload = normalize_payload(data.get(image_mime))
        if payload:
            return image_mime, payload

    return None


def convert_image_to_png_base64(image_mime: str, image_data: str) -> str | None:
    """Convert supported image payloads to base64-encoded PNG."""
    if image_mime == PNG:
        return image_data

    if image_mime == SVG:
        try:
            import cairosvg

            raw = image_data.encode("utf-8")
            png_bytes = cairosvg.svg2png(bytestring=raw)
            return base64.b64encode(png_bytes).decode("utf-8")
        except Exception:
            return None

    if image_mime == JPG:
        try:
            from PIL import Image

            raw = base64.b64decode(image_data)
            img = Image.open(io.BytesIO(raw)).convert("RGBA")
            output = io.BytesIO()
            img.save(output, format="PNG")
            return base64.b64encode(output.getvalue()).decode("utf-8")

        except Exception:
            return None

    return None


def image_pipeline(data: Any):
    """Handle Jupyter image output and forward it to Neovim."""
    if not isinstance(data, dict):
        return None

    selected = pick_image_payload(data)
    if selected is None:
        return None
    image_mime, image_data = selected

    return convert_image_to_png_base64(image_mime, image_data)


# Markers that indicate live/interactive HTML (plots, widgets, media) rather
# than a static table such as a polars/pandas DataFrame repr.
INTERACTIVE_HTML_MARKERS = (
    "<script",
    "<video",
    "<audio",
    "<iframe",
    "<canvas",
)


def is_interactive_html(html: str) -> bool:
    """Return True for interactive plots/widgets/media, False for static HTML.

    DataFrames and similar static tables render as plain `<table>` markup with
    no embedded script or media, so they are kept in the terminal instead of
    being opened in the browser.
    """
    lowered = html.lower()
    return any(marker in lowered for marker in INTERACTIVE_HTML_MARKERS)


def open_html_in_browser(html: str) -> None:
    """Write rich HTML output to a temp file and open it in the browser."""
    lowered = html.lower()
    if "<html" not in lowered and "<!doctype" not in lowered:
        # wrap bare fragments (e.g. pandas tables) so charset/styling render
        html = (
            '<!DOCTYPE html>\n<html>\n<head>\n<meta charset="utf-8">\n'
            "</head>\n<body>\n" + html + "\n</body>\n</html>"
        )

    fd, path = tempfile.mkstemp(prefix="pyrepl-", suffix=".html")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(html)

    url = "file://" + path

    def worker():
        try:
            webbrowser.open(url)
        except Exception as e:
            print(log(f"failed to open browser: {e}"))

    # open without blocking the REPL message loop
    Thread(target=worker, daemon=True).start()


def install_html_handler() -> None:
    """Route rich HTML output to the browser, keeping the image path intact."""
    original = ZMQTerminalInteractiveShell.handle_rich_data

    def handle_rich_data(self, data):
        # prefer inline images when present (e.g. plotly with the png renderer)
        if original(self, data):
            return True

        # only divert interactive content (plots, widgets, video) to the
        # browser; static HTML such as DataFrame tables stays in the terminal
        html = normalize_payload(data.get(HTML))
        if html and is_interactive_html(html):
            open_html_in_browser(html)
            print(log("opened interactive HTML output in browser"))
            return True

        return False

    ZMQTerminalInteractiveShell.handle_rich_data = handle_rich_data


def kernel_has_cell_magic(client: BlockingKernelClient) -> bool:
    """Register `%%pyrepl_cell` in the kernel and return True when it worked."""
    try:
        reply = client.execute_interactive(
            code=kernel_call(function=register_cell_magic),
            silent=True,
            store_history=False,
            timeout=KERNEL_TIMEOUT_SECONDS,
        )
    except TimeoutError:
        return False
    return reply["content"]["status"] == "ok"


def install_cell_mapping(call_nvim: Callable[..., Any]) -> None:
    """Run cells sent from a file as lines of that file, for breakpoints and tracebacks."""
    original_run_cell = ZMQTerminalInteractiveShell.run_cell

    def run_cell(self, cell, store_history=True):
        sent_cell = call_nvim("return require('pyrepl.send').take_sent_cell(...)", cell)
        if sent_cell and "await" not in sent_cell["source"]:
            location = f"{sent_cell['line']} {sent_cell['path']}"
            cell = f"%%pyrepl_cell {location}\n{sent_cell['source']}"
        return original_run_cell(self, cell, store_history=store_history)

    ZMQTerminalInteractiveShell.run_cell = run_cell


def image_worker(queue: Queue, dead: Event, call_nvim: Callable[..., Any]):
    """Main thread worker to handle image display in nvim."""
    try:
        while True:
            data = queue.get()

            try:
                call_nvim("require('pyrepl.image').console_endpoint(...)", data)
            except Exception as e:
                print(log(f"failed to display image: {e}"))
            finally:
                queue.task_done()

    except Exception as e:
        print(log(f"image worker is dead {e}"))
        dead.set()


def main() -> None:
    """Run the Jupyter console with pyrepl integration."""
    path = os.environ.get("NVIM")
    assert path is not None

    nvim = pynvim.attach("socket", path=path)
    nvim_thread = ThreadPoolExecutor(max_workers=1)

    def call_nvim(code: str, *args: Any) -> Any:
        """Run Lua in nvim on one thread, as pynvim cannot run in the console event loop."""
        return nvim_thread.submit(nvim.exec_lua, code, *args).result()

    queue = Queue()
    dead = Event()
    thread = Thread(target=image_worker, args=(queue, dead, call_nvim), daemon=True)

    def image_handler(data):
        if dead.is_set():
            return False

        data = image_pipeline(data)
        if data is None:
            return False

        queue.put(data)
        return True

    config = Config()
    config.ZMQTerminalInteractiveShell.image_handler = "callable"
    config.ZMQTerminalInteractiveShell.callable_image_handler = image_handler
    install_html_handler()
    app = ZMQTerminalIPythonApp.instance(config=config)

    parser = ArgumentParser("Pyrepl console.", add_help=False)
    parser.add_argument("--prompt-toolkit-overrides", type=str, default=None)
    known, args = parser.parse_known_args()

    try:
        app.initialize(args)
        call_nvim(
            "require('pyrepl.core').set_connection_file(...)", app.connection_file
        )
        if kernel_has_cell_magic(app.kernel_client):
            install_cell_mapping(call_nvim=call_nvim)

        if known.prompt_toolkit_overrides is not None:
            overrides = dict(ptk_defaults.PROMPT_TOOLKIT_STYLE)
            overrides.update(json.loads(known.prompt_toolkit_overrides))
            ptk_defaults.PROMPT_TOOLKIT_STYLE[:] = list(overrides.items())

        thread.start()
        app.start()  # type: ignore

    except Exception as e:
        nvim.exec_lua("vim.notify(..., vim.log.levels.ERROR)", log(str(e)))


if __name__ == "__main__":
    main()
