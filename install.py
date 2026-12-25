"""Amazon Seller MCP · MaxMax. Download and stage a verified version, never edit host or store settings."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import platform
import re
import stat
import subprocess
import sys
import tempfile
import time
from urllib.request import Request, urlopen
from zipfile import ZipFile

REPO = "MaxMax-98/Amazon-Seller-MCP"
RELEASES = "https://api.github.com/repos/" + REPO + "/releases?per_page=100"
DOWNLOAD = "https://github.com/" + REPO + "/releases/download/"
MINIMUM = (0, 4, 2)
LIMIT = 8 * 1024 * 1024


def require(ok, message):
    if not ok:
        raise ValueError(message)


def version(text):
    if re.fullmatch(r"[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}", text):
        return tuple(map(int, text.split(".")))
    return ()


def fetch(url, limit):
    request = Request(url, headers={"User-Agent": "MaxMax-ShopBridge-installer"})
    for attempt in range(3):
        try:
            with urlopen(request, timeout=25) as response:
                require(response.geturl().startswith("https://"), "下载地址不安全。")
                data = response.read(limit + 1)
                require(0 < len(data) <= limit, "下载文件为空或超过大小限制。")
                return data
        except OSError:
            if attempt == 2:
                raise SystemExit("GitHub 下载失败，请检查网络或限流后重试。不要关闭证书验证。")
            time.sleep(1 + attempt)


def latest(rows):
    candidates = {}
    for row in rows:
        tag = row["tag_name"]
        if row.get("draft") or not tag.startswith("v") or version(tag[1:]) < MINIMUM:
            continue
        name = "Amazon-MCP-" + tag + ".zip"
        assets = {a["name"]: a for a in row["assets"] if a["state"] == "uploaded"}
        if name in assets and name + ".sha256" in assets:
            candidates[version(tag[1:])] = (tag[1:], name, assets[name].get("digest"))
    require(candidates, "找不到含完整附件的 v0.4.2 或更新版本，请检查 Releases。")
    return candidates[max(candidates)]


def verify(blob, name, checksum, digest=None):
    fields = checksum.decode("ascii").split()
    actual = hashlib.sha256(blob).hexdigest()
    require(len(fields) == 2 and fields[1] in (name, "*" + name) and fields[0].lower() == actual,
            "文件名或 SHA256 不符，已停止安装。")
    require(not digest or digest == "sha256:" + actual, "GitHub 附件摘要不符。")


def unpack(blob, root):
    with ZipFile(io.BytesIO(blob)) as archive:
        entries = archive.infolist()
        require(len(entries) <= 200 and sum(e.file_size for e in entries) <= 4 * LIMIT,
                "解压内容超过限制。")
        for entry in entries:
            parts = entry.filename.split("/")
            require(parts[0] == "Amazon-MCP" and len(parts) > 1 and
                    all(re.fullmatch(r"[\w.-]+", s) and not s.endswith(".") and
                        s.split(".")[0].upper() not in {"CON", "NUL", "AUX", "PRN"} and
                        not re.fullmatch(r"(COM|LPT)[0-9]", s.split(".")[0], re.I)
                        for s in parts[1:]) and
                    stat.S_IFMT(entry.external_attr >> 16) in (0, stat.S_IFREG),
                    "安装包内路径或文件类型异常。")
            target = root.joinpath(*parts[1:])
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as out:
                out.write(archive.read(entry))
    for name in ("AGENTS.md", "server.py", "prepare.py", "tests/offline.py", "LICENSE"):
        require((root / name).is_file(), "安装包不完整。")


def run(root, script, *args):
    subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", str(root / script), *args],
                   cwd=root, check=True, timeout=120,
                   stdout=subprocess.DEVNULL if script == "tests/offline.py" else None)


def matches(old, new):
    if any(f.is_symlink() or not (new / f.relative_to(old)).exists() for f in old.rglob("*")):
        return False
    for f in new.rglob("*"):
        rel = f.relative_to(new)
        other = old / rel
        if other.is_symlink() or (f.is_dir() and not other.is_dir()):
            return False
        if f.is_file() and (not other.is_file() or other.read_bytes() != f.read_bytes()):
            return False
    return True


def stage(parent, number, blob):
    require(version(number) >= MINIMUM, "无效版本。")
    parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    dest = parent / number
    previous = [x.name for x in parent.iterdir() if version(x.name) and (x / "server.py").is_file()]
    require(not any(version(x) > version(number) for x in previous), "本地已有更高版本，未降级。")
    require(not dest.is_symlink(), "目标是链接，请核查安装路径。")
    with tempfile.TemporaryDirectory(dir=parent) as tmp:
        work = Path(tmp) / "package"
        unpack(blob, work)
        exists = dest.exists()
        if exists:
            require(matches(dest, work), "同名目录内容不同，请保留原目录并核对文件。")
        run(work, "tests/offline.py")
        run(work, "prepare.py", "--probe-version", number)
        if not exists:
            work.rename(dest)
    status = "已核对现有版本" if exists else ("新版已就绪，旧版已保留" if previous else "首次安装文件已就绪")
    print(status, dest, flush=True)
    run(dest, "prepare.py")
    print("尚未切换客户端。请按安装目录 AGENTS.md 核对原模式、注册并验证。")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="只查版本，不安装")
    args = parser.parse_args()
    require(sys.version_info >= (3, 10), "请使用 Python 3.10 或更高版本。")
    print(platform.system(), platform.python_version(), flush=True)
    number, name, digest = latest(json.loads(fetch(RELEASES, LIMIT)))
    print("最新可安装版本", number, flush=True)
    if args.check:
        return
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
    try:
        ZoneInfo("America/Los_Angeles")
    except ZoneInfoNotFoundError:
        sys.exit("请在专用虚拟环境安装 tzdata，用该环境的 Python 重试。")
    url = DOWNLOAD + "v" + number + "/" + name
    checksum = fetch(url + ".sha256", 512)
    blob = fetch(url, LIMIT)
    verify(blob, name, checksum, digest)
    print("SHA256 已核对", flush=True)
    stage(Path.home() / "ShopBridge", number, blob)


if __name__ == "__main__":
    try:
        main()
    except ValueError as exc:
        sys.exit(str(exc))
    except Exception as exc:
        sys.exit("安装未完成，请检查目录权限、附件和离线测试。错误类型 " + type(exc).__name__)
