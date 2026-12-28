"""Modal worker: the slow work, in a Linux container.

    modal deploy modal_app.py

Needs a Modal secret named `cricreel` with R2_ACCOUNT_ID, R2_ACCESS_KEY_ID,
R2_SECRET_ACCESS_KEY and R2_BUCKET. YouTube blocks datacenter addresses until
it looks like a normal viewer, so the secret also needs one of: YT_PROXY (a
residential proxy, http://user:pass@host:port) or YT_COOKIES_B64 (a Netscape
cookies file, base64 encoded).

The API hands this one function a task name and its arguments. The task reads
and writes the bucket, so nothing has to come back but a small result.
"""
from pathlib import Path

import modal

REPO = Path(__file__).resolve().parent

image = (
    modal.Image.debian_slim(python_version="3.12")
    .apt_install("ffmpeg", "curl", "ca-certificates", "fonts-liberation", "fonts-dejavu-core")
    # yt-dlp-ejs and deno: YouTube's player challenge needs a JavaScript runtime.
    .pip_install(
        "yt-dlp", "yt-dlp-ejs", "curl_cffi", "pillow", "boto3", "fastapi", "python-multipart",
        "rapidocr", "onnxruntime", "numpy", "cursor-sdk", "anthropic",
    )
    .run_commands(
        "curl -fsSL -o /tmp/deno.zip https://github.com/denoland/deno/releases/download/v2.9.8/deno-x86_64-unknown-linux-gnu.zip",
        "python3 -c \"import zipfile; zipfile.ZipFile('/tmp/deno.zip').extract('deno', '/usr/local/bin')\"",
        "chmod +x /usr/local/bin/deno && rm -f /tmp/deno.zip && deno --version",
    )
    .env({
        "STORE": "r2",
        "RUNNER": "modal",          # so a scan can spread its windows over more containers
        "CRICREEL_READER": "rapid",
        "CRICREEL_WORKSPACES": "/tmp/workspaces",
        "CRICREEL_TOOL_PATH": "/usr/local/bin",
    })
    .add_local_python_source("cricreel", "api")
    # The logo on a reel's end card. cricreel/config.py takes the folder above the package as the repo.
    .add_local_dir(REPO / "assets", "/root/assets")
)

app = modal.App("cricreel-worker", image=image)


@app.function(cpu=4.0, memory=6144, timeout=7200, max_containers=30,
              secrets=[modal.Secret.from_name("cricreel")])
def run(name: str, args: list):
    from api import store
    return store.TASKS[name](*args)
