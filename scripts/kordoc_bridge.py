#!/usr/bin/env python3
"""kordoc(chrisryugj/kordoc, MIT) CLI를 '선택 엔진'으로 부르는 다리.

kordoc 코드는 옮기지 않는다. 설치돼 있을 때만 그 CLI를 부르고, 없으면 이유를 돌려준다.
kordoc이나 Node.js가 없어도 이 저장소의 다른 도구는 그대로 돈다.

찾는 차례:
    1. 환경 변수 KORDOC_BIN — kordoc 실행 파일 또는 dist/cli.js 경로
    2. PATH의 kordoc (npm i -g kordoc)
    3. npx --no -- kordoc — 지금 폴더(위로 올라가며)의 node_modules나 전역에 깔린 kordoc.
       --no와 npm_config_offline=true로 부르므로 npx가 패키지를 내려받지 않는다.

외부 통신: kordoc의 문서 변환·파싱은 로컬에서 끝난다. KORDOC_OFFLINE=1이면 kordoc이 OCR 모델
다운로드 같은 외부 요청을 보내기 전에 막는다(kordoc docs/offline-deployment.md).
"""

from __future__ import annotations

import os
import shutil
import subprocess
from functools import lru_cache
from pathlib import Path

INSTALL_HINT = "kordoc이 없습니다(npm i -g kordoc 또는 작업 폴더에서 npm i kordoc)"


def offline_requested() -> bool:
    return os.environ.get("KORDOC_OFFLINE", "").strip().lower() in ("1", "true", "yes", "on")


def kordoc_env(offline: bool | None = None) -> dict[str, str]:
    """kordoc을 부를 때 쓸 환경. npx가 레지스트리에 묻지 않게 하고, offline=True면 KORDOC_OFFLINE=1."""
    env = dict(os.environ)
    env["npm_config_offline"] = "true"  # npx가 패키지를 찾으러 레지스트리에 가지 않게
    env.setdefault("NO_UPDATE_NOTIFIER", "1")
    if offline:
        env["KORDOC_OFFLINE"] = "1"
    return env


def _candidates() -> list[list[str]]:
    found: list[list[str]] = []
    explicit = os.environ.get("KORDOC_BIN", "").strip()
    if explicit:
        path = Path(explicit)
        if path.suffix in (".js", ".mjs", ".cjs"):
            node = shutil.which("node")
            if node:
                found.append([node, str(path)])
        else:
            found.append([str(path)])
    on_path = shutil.which("kordoc")
    if on_path:
        found.append([on_path])
    npx = shutil.which("npx")
    if npx:
        found.append([npx, "--no", "--", "kordoc"])
    return found


def _probe(command: tuple[str, ...]) -> str | None:
    try:
        done = subprocess.run([*command, "--version"], capture_output=True, encoding="utf-8",
                              errors="replace", timeout=60, env=kordoc_env())
    except (OSError, subprocess.TimeoutExpired):
        return None
    version = done.stdout.strip().splitlines()[-1:] if done.returncode == 0 else []
    return version[0].strip() if version and version[0][:1].isdigit() else None


@lru_cache(maxsize=1)
def find_kordoc() -> tuple[tuple[str, ...] | None, str]:
    """(명령, 버전) 또는 (None, 쓸 수 없는 이유)."""
    if not shutil.which("node") and not os.environ.get("KORDOC_BIN"):
        return None, "Node.js가 없습니다(kordoc은 Node.js 18+ CLI)"
    for command in _candidates():
        version = _probe(tuple(command))
        if version:
            return tuple(command), version
    return None, INSTALL_HINT


def kordoc_unavailable() -> str | None:
    command, reason = find_kordoc()
    return None if command else reason


def run_kordoc(args: list[str], *, offline: bool | None = None,
               timeout: float | None = 600) -> subprocess.CompletedProcess[str]:
    """kordoc ARGS를 부른다. kordoc이 없으면 RuntimeError."""
    command, reason = find_kordoc()
    if not command:
        raise RuntimeError(reason)
    return subprocess.run([*command, *args], capture_output=True, encoding="utf-8", errors="replace",
                          timeout=timeout, env=kordoc_env(offline))


if __name__ == "__main__":
    import sys

    from hwpx_common import utf8_stdio  # Windows 코드 페이지에서도 한글 출력이 멈추지 않게
    utf8_stdio()
    if len(sys.argv) > 1:
        print("usage: kordoc_bridge.py   # 설치된 kordoc CLI를 찾아 명령·버전(또는 없는 이유)을 알려 준다\n"
              "  찾는 차례: KORDOC_BIN → PATH의 kordoc → npx --no -- kordoc(내려받지 않음)")
        sys.exit(0 if sys.argv[1] in ("-h", "--help") else 2)
    cmd, detail = find_kordoc()
    print(f"kordoc {detail}: {' '.join(cmd)}" if cmd else f"kordoc 없음: {detail}")
