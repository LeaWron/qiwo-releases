"""Check the public Wanxiang LTS asset; only update the catalog on a verified change."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import urllib.request
from urllib.parse import unquote

CATALOG = Path(__file__).resolve().parents[1] / "updates/grammar-models.json"
API = "https://api.github.com/repos/amzxyz/RIME-LMDG/releases"
MODEL = "wanxiang-lts-zh-hans"
FILENAME = MODEL + ".gram"


def releases():
    headers = {"Accept": "application/vnd.github+json"}
    if token := os.getenv("GH_TOKEN"):
        headers["Authorization"] = "Bearer " + token
    page = 1
    while True:
        req = urllib.request.Request(f"{API}?per_page=100&page={page}", headers=headers)
        with urllib.request.urlopen(req, timeout=30) as response:
            batch = json.load(response)
        if not isinstance(batch, list):
            raise ValueError("Invalid GitHub releases response")
        yield from batch
        if len(batch) < 100:
            break
        page += 1


def latest():
    candidates = [(r, a) for r in releases()
                  if not r.get("draft") and not r.get("prerelease") and r.get("published_at")
                  for a in r["assets"] if a["name"] == FILENAME and a.get("state", "uploaded") == "uploaded"]
    if not candidates:
        raise ValueError(f"No published {FILENAME} asset")
    return max(candidates, key=lambda pair: pair[0]["published_at"])


def download_hash(url, size):
    digest = hashlib.sha256()
    count = 0
    # Never send the API token to the asset or its redirect target.
    with tempfile.TemporaryFile() as tmp, urllib.request.urlopen(url, timeout=120) as response:
        while chunk := response.read(1024 * 1024):
            count += len(chunk)
            if count > size:
                raise ValueError("Asset exceeds advertised size")
            tmp.write(chunk)
            digest.update(chunk)
    if count != size:
        raise ValueError("Truncated asset")
    return digest.hexdigest()


def asset_tag(url):
    # The API repository redirects to rime-wanxiang-data. Only allow safe installer URLs.
    match = re.fullmatch(
        r"https://github\.com/amzxyz/(?:RIME-LMDG|rime-wanxiang-data)/releases/download/"
        r"([a-zA-Z0-9._%+-]+)/" + re.escape(FILENAME), url, re.I)
    if not match:
        raise ValueError("Unexpected Wanxiang asset URL")
    return unquote(match[1])


def check(catalog, report):
    doc = json.loads(catalog.read_text(encoding="utf-8"))
    model, = [m for m in doc["models"] if m["id"] == MODEL]
    if model["filename"] != FILENAME or not re.fullmatch("[a-f0-9]{64}", model["sha256"]):
        raise ValueError("Invalid local catalog")
    release, asset = latest()
    url, size = asset["browser_download_url"], asset["size"]
    tag = asset_tag(url)
    if tag != release["tag_name"] or type(size) is not int or size <= 0:
        raise ValueError("Invalid upstream asset metadata")
    digest = asset.get("digest") or asset.get("sha256")
    if digest:
        sha = digest.removeprefix("sha256:").lower()
        if not re.fullmatch("[a-f0-9]{64}", sha):
            raise ValueError("Invalid asset SHA-256")
    elif (url, size) != (model["url"], model["size"]):
        sha = download_hash(url, size)
    else:
        sha = model["sha256"]
    if (sha, size, url) == (model["sha256"], model["size"], model["url"]):
        print("万象 LTS 模型已是最新")
        return False

    lines = ["## 万象 LTS 模型更新", "", f"上游发布时间 {release['published_at']}", "",
             "| 项目 | 当前 | 上游 |", "|---|---|---|",
             f"| Tag | `{asset_tag(model['url'])}` | `{tag}` |",
             f"| 字节 | {model['size']} | {size} |",
             f"| SHA-256 | `{model['sha256']}` | `{sha}` |",
             f"| 下载地址 | {model['url']} | {url} |", "",
             "合并后请运行 `python3 tools/sync_grammar_installers.py` 重新生成桌面安装器配置，"
             "并使用 `--check` 核对各端同步结果。", ""]
    report.write_text("\n".join(lines), encoding="utf-8")
    model.update(sha256=sha, size=size, url=url)
    catalog.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"万象 LTS 模型有更新，发布于 {release['published_at']}")
    return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", required=True, type=Path)
    check(CATALOG, parser.parse_args().report)
