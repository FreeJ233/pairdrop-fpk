#!/usr/bin/env python3
"""为 PairDrop 新版本生成 CHANGELOG.md 条目与 GitHub Release 说明文件。

由 .github/workflows/build-fpk.yml 的 publish job 调用：

  python3 scripts/update_changelog.py --version 1.11.5

会做三件事：
  1. 拉取上游 schlagmichdoch/PairDrop 对应 tag 的 release 说明；
  2. 更新 fpk/manifest 的 version 与 changelog 字段；
  3. 生成 CHANGELOG.md 新条目（若已存在同版本条目则跳过）和 release-notes.md（用作 Release 正文）。
"""

import argparse
import datetime
import json
import os
import re
import urllib.request
from pathlib import Path

UPSTREAM_REPO = "schlagmichdoch/PairDrop"
MAX_BODY_CHARS = 4000
CHANGELOG_HEADER = """# 更新日志

本文件由 GitHub Actions 自动维护：每次检测到 PairDrop 上游发布新版本并成功打包后，`publish` job 会追加一条记录，并同步创建对应版本的 GitHub Release。
"""


def api_release(tag: str) -> dict | None:
    url = f"https://api.github.com/repos/{UPSTREAM_REPO}/releases/tags/{tag}"
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "pairdrop-fpk-builder",
        },
    )
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.load(resp)
    except Exception as exc:  # noqa: BLE001 - 上游说明拉取失败时降级生成
        print(f"未能获取上游 {tag} 的 release 说明: {exc}")
        return None


def blockquote(text: str) -> str:
    lines = text.strip().splitlines()
    return "\n".join(f"> {line}".rstrip() for line in lines)


def build_section(version: str, release: dict | None, today: str) -> str:
    tag = f"v{version}"
    if release:
        upstream_url = release.get("html_url", f"https://github.com/{UPSTREAM_REPO}/releases/tag/{tag}")
        published = (release.get("published_at") or "")[:10] or today
        body = (release.get("body") or "").strip()
    else:
        upstream_url = f"https://github.com/{UPSTREAM_REPO}/releases/tag/{tag}"
        published = today
        body = ""

    if len(body) > MAX_BODY_CHARS:
        body = body[:MAX_BODY_CHARS].rstrip() + "\n\n（上游说明过长，已截断，完整内容请查看上游 release 页面）"
    if not body:
        body = "（上游未提供更新说明）"

    return f"""## {version}（{today}）

- 上游版本：[{tag}]({upstream_url})（上游发布于 {published}）
- 产物：`pairdrop-arm-{version}.fpk` / `pairdrop-x86-{version}.fpk`（含 `.sha256`）

### 上游更新说明

{blockquote(body)}
"""


def patch_manifest(path: Path, version: str) -> None:
    text = path.read_text(encoding="utf-8")
    text = re.sub(r"(?m)^version\s*=.*$", f"version={version}", text)
    text = re.sub(
        r"(?m)^changelog\s*=.*$",
        f"changelog=基于 PairDrop v{version} 上游源码适配 fnOS，支持 arm/x86。",
        text,
    )
    path.write_text(text, encoding="utf-8")


def update_changelog(path: Path, version: str, section: str) -> bool:
    text = path.read_text(encoding="utf-8") if path.exists() else CHANGELOG_HEADER + "\n"
    pattern = re.compile(rf"(?m)^## {re.escape(version)}（")
    if pattern.search(text):
        print(f"CHANGELOG.md 已包含 {version} 条目，跳过追加")
        return False
    body = text
    idx = body.find("\n## ")
    if idx == -1:
        body = body.rstrip("\n") + "\n\n" + section + "\n"
    else:
        head, rest = body[:idx].rstrip("\n"), body[idx:].lstrip("\n")
        body = head + "\n\n" + section + "\n" + rest
    path.write_text(body, encoding="utf-8")
    return True


def build_release_notes(version: str, section: str) -> str:
    return f"""# PairDrop FPK for fnOS · {version}

- 架构：`arm`（arm64，OECT 实测可用）、`x86`（x86_64，未实测，欢迎反馈）
- 下载：`pairdrop-arm-{version}.fpk`、`pairdrop-x86-{version}.fpk` 及对应 `.sha256`
- 安装：fnOS 应用中心 → 手动安装 → 选择 `.fpk`。未签名包会提示「该安装文件缺少可信签名信息，无法确认来源和完整性」，属于正常安全确认，点「同意」继续即可。
- 使用：桌面图标或 `http://<NAS_IP>:3000` 打开 PairDrop，同一网络下的设备互相可见即可传输；详细说明见仓库 README。

{section}
"""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", required=True, help="不带 v 的 PairDrop 版本号，例如 1.11.5")
    ap.add_argument("--manifest", default="fpk/manifest")
    ap.add_argument("--changelog", default="CHANGELOG.md")
    ap.add_argument("--notes", default="release-notes.md")
    args = ap.parse_args()

    version = args.version.lstrip("v")
    tag = f"v{version}"
    today = datetime.date.today().isoformat()

    release = api_release(tag)
    section = build_section(version, release, today)

    patch_manifest(Path(args.manifest), version)

    changelog = Path(args.changelog)
    added = update_changelog(changelog, version, section)
    Path(args.notes).write_text(build_release_notes(version, section), encoding="utf-8")

    print(f"manifest 已更新为 {version}；CHANGELOG {'已追加' if added else '未变更'}；{args.notes} 已生成")


if __name__ == "__main__":
    main()
