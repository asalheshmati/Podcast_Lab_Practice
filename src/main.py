from __future__ import annotations

import html
import os
import shutil
import sys
import threading
import time
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import socket
from urllib.parse import parse_qs
from typing import Optional

try:
    import gradio as gr
except ImportError:  # pragma: no cover
    gr = None

from .data_processor import process_input
from .llm_processor import build_podcast_script
from .tts_generator import generate_audio


def _load_env_file(path: Path = Path(".env")) -> None:
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_env_file()


def create_podcast(
    pdf_file: Optional[str],
    article_url: str,
    audience: str,
    tone: str,
):
    try:
        payload = process_input(
            pdf_file=pdf_file,
            article_url=article_url or "",
        )
        script = build_podcast_script(payload, audience=audience, tone=tone)
        audio_path = generate_audio(script, title=payload.title)
        return script, audio_path, f"Generated podcast from {payload.source_type}."
    except Exception as exc:
        return "", None, f"{type(exc).__name__}: {exc}"


def build_ui():
    if gr is None or os.getenv("ENABLE_GRADIO", "").strip() != "1":
        return None

    with gr.Blocks(title="Podcast Studio") as demo:
        gr.Markdown(
            "# Article-to-Podcast Converter\n"
            "Adapt a PDF or article URL into a short podcast script and audio."
        )

        with gr.Row():
            with gr.Column():
                pdf_file = gr.File(label="Upload PDF", file_types=[".pdf"], type="filepath")
                article_url = gr.Textbox(
                    label="Article URL",
                    placeholder="https://example.com/article",
                )
                audience = gr.Dropdown(
                    choices=["general audience", "students", "professionals"],
                    value="general audience",
                    label="Target audience",
                )
                tone = gr.Dropdown(
                    choices=["clear and friendly", "educational", "calm and reflective"],
                    value="clear and friendly",
                    label="Tone",
                )
                submit = gr.Button("Generate podcast")

            with gr.Column():
                script_output = gr.Textbox(label="Generated script", lines=18)
                audio_output = gr.Audio(label="Generated audio", type="filepath")
                status = gr.Textbox(label="Status")

        submit.click(
            fn=create_podcast,
            inputs=[pdf_file, article_url, audience, tone],
            outputs=[script_output, audio_output, status],
        )

    return demo


def _render_html(
    *,
    script: str = "",
    audio_path: str = "",
    status: str = "Ready.",
) -> str:
    script_html = html.escape(script)
    status_html = html.escape(status)
    audio_link = ""
    if audio_path:
        audio_name = Path(audio_path).name
        audio_link = f'<p><a href="/outputs/{html.escape(audio_name)}">Download generated audio</a></p>'
    return f"""<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Podcast Studio</title>
  <style>
    body {{ font-family: Arial, sans-serif; margin: 2rem auto; max-width: 960px; padding: 0 1rem; }}
    textarea, input, select {{ width: 100%; box-sizing: border-box; margin: 0.4rem 0 1rem; padding: 0.6rem; }}
    textarea {{ min-height: 180px; }}
    .row {{ display: grid; grid-template-columns: 1fr 1fr; gap: 1rem; }}
    .card {{ background: #f7f7f7; padding: 1rem; border-radius: 12px; }}
    button {{ padding: 0.8rem 1.2rem; }}
    pre {{ white-space: pre-wrap; word-wrap: break-word; background: #111; color: #eee; padding: 1rem; border-radius: 12px; }}
  </style>
</head>
<body>
  <h1>Podcast Studio</h1>
  <p>Convert a PDF or article URL into a short podcast with a host and Sabrina.</p>
  <p><strong>Status:</strong> {status_html}</p>
  <form action="/generate" method="post" enctype="multipart/form-data">
    <div class="row">
      <div class="card">
        <label>Upload PDF</label>
        <input type="file" name="pdf_file" accept=".pdf">
      </div>
      <div class="card">
        <label>Article URL</label>
        <input type="url" name="article_url" placeholder="https://example.com/article">
      </div>
    </div>
    <div class="row">
      <div class="card">
        <label>Target audience</label>
        <select name="audience">
          <option value="general audience">general audience</option>
          <option value="students">students</option>
          <option value="professionals">professionals</option>
        </select>
      </div>
      <div class="card">
        <label>Tone</label>
        <select name="tone">
          <option value="clear and friendly">clear and friendly</option>
          <option value="educational">educational</option>
          <option value="calm and reflective">calm and reflective</option>
        </select>
      </div>
    </div>
    <button type="submit">Generate podcast</button>
  </form>
  <h2>Generated Script</h2>
  <pre>{script_html}</pre>
  {audio_link}
</body>
</html>"""


class _FallbackHandler(BaseHTTPRequestHandler):
    def _send_html(self, html_text: str, status: int = 200) -> None:
        body = html_text.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802
        if self.path.startswith("/outputs/"):
            path = Path("outputs") / self.path.removeprefix("/outputs/")
            if path.exists() and path.is_file():
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Disposition", f'attachment; filename="{path.name}"')
                self.send_header("Content-Length", str(path.stat().st_size))
                self.end_headers()
                with path.open("rb") as fh:
                    shutil.copyfileobj(fh, self.wfile)
                return
            self.send_error(404, "File not found")
            return
        self._send_html(_render_html())

    def do_POST(self):  # noqa: N802
        if self.path != "/generate":
            self.send_error(404, "Not found")
            return

        content_type = self.headers.get_content_type()
        fields: dict[str, str] = {}
        pdf_temp_path: Optional[str] = None

        if content_type == "multipart/form-data":
            import cgi

            form = cgi.FieldStorage(fp=self.rfile, headers=self.headers, environ={"REQUEST_METHOD": "POST"})
            for key in ("article_url", "audience", "tone"):
                if key in form and form.getfirst(key):
                    fields[key] = form.getfirst(key, "")
            file_item = form["pdf_file"] if "pdf_file" in form else None
            if file_item and getattr(file_item, "filename", ""):
                upload_dir = Path("outputs")
                upload_dir.mkdir(parents=True, exist_ok=True)
                pdf_temp_path = str(upload_dir / Path(file_item.filename).name)
                with open(pdf_temp_path, "wb") as out_file:
                    out_file.write(file_item.file.read())
        else:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length).decode("utf-8")
            parsed = parse_qs(raw)
            for key in ("article_url", "audience", "tone"):
                fields[key] = parsed.get(key, [""])[0]

        try:
            payload = process_input(
                pdf_file=pdf_temp_path,
                article_url=fields.get("article_url", ""),
            )
            script = build_podcast_script(
                payload,
                audience=fields.get("audience", "general audience"),
                tone=fields.get("tone", "clear and friendly"),
            )
            audio_path = generate_audio(script, title=payload.title)
            status = f"Generated podcast from {payload.source_type}."
            self._send_html(_render_html(script=script, audio_path=audio_path, status=status))
        except Exception as exc:
            self._send_html(_render_html(status=f"{type(exc).__name__}: {exc}"), status=HTTPStatus.OK)

    def log_message(self, format: str, *args) -> None:  # noqa: A003
        return


class _ReusableThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True


def _pick_port(preferred: int, max_tries: int = 10) -> int:
    for port in range(preferred, preferred + max_tries):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            if sock.connect_ex(("127.0.0.1", port)) != 0:
                return port
    return preferred


def _open_browser(url: str) -> None:
    def _worker() -> None:
        time.sleep(1.5)
        webbrowser.open(url)

    threading.Thread(target=_worker, daemon=True).start()


def main():
    demo = build_ui()
    preferred_port = int(os.getenv("GRADIO_SERVER_PORT", "8001"))
    port = _pick_port(preferred_port)
    url = f"http://127.0.0.1:{port}"
    if demo is not None:
        print(f"Open the app at {url}", flush=True)
        _open_browser(url)
        demo.launch(server_name="127.0.0.1", server_port=port, share=False)
        return

    server = _ReusableThreadingHTTPServer(("127.0.0.1", port), _FallbackHandler)
    print(f"Open the app at {url}", flush=True)
    _open_browser(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
