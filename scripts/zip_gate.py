#!/usr/bin/env python3
"""zip_gate.py - .hwpx(zip)를 열기 전에 압축 폭탄·이상한 파트 이름을 걸러 낸다 (표준 라이브러리만 사용).

zip 헤더에 적힌 크기는 믿지 않는다. 파트마다 실제로 풀면서 나온 바이트를 세다가 상한을 넘으면
그 자리에서 멈춘다. 그래서 헤더를 속인 압축 폭탄도 메모리를 다 먹기 전에 잡힌다.

막는 것:
  - 파트 수가 너무 많음                  (기본 4096개)
  - 파트 하나를 푼 크기가 너무 큼          (기본 256 MiB)
  - 모든 파트를 푼 크기의 합이 너무 큼      (기본 1024 MiB)
  - 압축률이 비정상(풀어서 16 MiB를 넘는데 압축의 200배 이상)
  - 헤더에 적힌 크기와 실제 푼 크기가 다름
  - 경로 탈출·절대 경로(../, /, C:, 역슬래시), 같은 이름의 파트가 두 번
  - CRC 오류(손상된 파트)

상한은 환경 변수로 바꾼다: HWPX_ZIP_MAX_ENTRIES, HWPX_ZIP_MAX_ENTRY_MB, HWPX_ZIP_MAX_TOTAL_MB.

사용:
  python3 zip_gate.py FILE.hwpx        문제 없으면 exit 0, 있으면 JSON으로 알리고 exit 1

다른 도구에서는 zipfile.ZipFile(path) 대신 zip_gate.open_zip(path)를 쓴다. 걸리면
UnsafeArchive(zipfile.BadZipFile의 하위 클래스)를 던지므로 기존의 BadZipFile 처리로 잡힌다.
"""
import json
import os
import re
import sys
import zipfile

MiB = 1024 * 1024
CHUNK = 64 * 1024
RATIO_MIN_SIZE = 16 * MiB
RATIO_MAX = 200


class UnsafeArchive(zipfile.BadZipFile):
    """안전하지 않거나 손상된 zip. problems에 찾은 문제를 모두 담는다."""

    def __init__(self, problems):
        self.problems = list(problems)
        super().__init__("안전하지 않은 zip: " + "; ".join(self.problems))


def limits():
    def env(name, default):
        try:
            value = int(os.environ.get(name, ""))
            return value if value > 0 else default
        except ValueError:
            return default
    return {
        "max_entries": env("HWPX_ZIP_MAX_ENTRIES", 4096),
        "max_entry": env("HWPX_ZIP_MAX_ENTRY_MB", 256) * MiB,
        "max_total": env("HWPX_ZIP_MAX_TOTAL_MB", 1024) * MiB,
    }


_DRIVE = re.compile(r"^[A-Za-z]:")


def name_problem(name):
    """파트 이름이 패키지 밖을 가리키거나 이상하면 이유를, 괜찮으면 None."""
    if not name:
        return "이름 없는 파트"
    if "\x00" in name:
        return f"이름에 NUL 문자가 있는 파트: {name!r}"
    if "\\" in name:
        return f"역슬래시가 든 파트 이름: {name}"
    if name.startswith("/") or _DRIVE.match(name):
        return f"절대 경로 파트: {name}"
    if ".." in name.split("/"):
        return f"경로 탈출(..) 파트: {name}"
    return None


def inspect(source, lim=None):
    """source(경로나 파일 객체)를 실제로 풀며 검사한다. 찾은 문제 목록(없으면 빈 목록)."""
    lim = lim or limits()
    problems = []
    try:
        z = zipfile.ZipFile(source)
    except (zipfile.BadZipFile, OSError) as e:
        return [f"zip으로 열 수 없음: {e}"]
    with z:
        infos = z.infolist()
        if len(infos) > lim["max_entries"]:
            return [f"파트가 너무 많음: {len(infos)}개 (상한 {lim['max_entries']}개)"]
        seen = set()
        for info in infos:
            name = info.filename
            # Windows의 zipfile은 읽을 때 역슬래시를 /로 바꾼다. 어느 OS에서나 같게 보려고 원래 이름을 본다
            bad = name_problem(getattr(info, "orig_filename", name)) or name_problem(name)
            if bad:
                problems.append(bad)
            if name in seen:
                problems.append(f"같은 이름의 파트가 두 번: {name}")
            seen.add(name)
        if problems:
            return problems
        total = 0
        for info in infos:
            if info.is_dir():
                continue
            size = 0
            try:
                with z.open(info) as stream:
                    while True:
                        chunk = stream.read(CHUNK)
                        if not chunk:
                            break
                        size += len(chunk)
                        total += len(chunk)
                        if size > lim["max_entry"]:
                            problems.append(f"파트를 푼 크기가 너무 큼: {info.filename} "
                                            f"(상한 {lim['max_entry'] // MiB} MiB 초과)")
                            return problems
                        if total > lim["max_total"]:
                            problems.append(f"모든 파트를 푼 크기가 너무 큼 "
                                            f"(상한 {lim['max_total'] // MiB} MiB 초과)")
                            return problems
            except zipfile.BadZipFile as e:
                problems.append(f"손상된 파트: {info.filename} ({e})")
                continue
            except (NotImplementedError, RuntimeError, OSError, EOFError, ValueError) as e:
                problems.append(f"풀 수 없는 파트: {info.filename} ({e})")
                continue
            except Exception as e:  # noqa: BLE001 - zlib.error 등 압축 해제 오류를 모두 문제로 본다
                problems.append(f"풀 수 없는 파트: {info.filename} ({e.__class__.__name__}: {e})")
                continue
            if size != info.file_size:
                problems.append(f"헤더의 크기와 실제 크기가 다름: {info.filename} "
                                f"(헤더 {info.file_size}, 실제 {size})")
            if size > RATIO_MIN_SIZE and size > RATIO_MAX * max(info.compress_size, 1):
                problems.append(f"압축률이 비정상: {info.filename} "
                                f"({info.compress_size} → {size} 바이트)")
    return problems


_checked = {}


def guard(path):
    """문제가 있으면 UnsafeArchive를 던진다. 같은 파일(경로·크기·수정 시각)은 한 번만 푼다."""
    key = None
    if isinstance(path, (str, os.PathLike)):
        try:
            st = os.stat(path)
            key = (os.path.abspath(path), st.st_size, st.st_mtime_ns)
        except OSError:
            key = None
    if key is not None and key in _checked:
        return
    problems = inspect(path)
    if problems:
        raise UnsafeArchive(problems)
    if key is not None:
        _checked[key] = True


def open_zip(path):
    """검사를 통과한 경우에만 zipfile.ZipFile(path)을 돌려준다(읽기 전용)."""
    guard(path)
    if hasattr(path, "seek"):
        path.seek(0)
    return zipfile.ZipFile(path)


def main():
    if sys.argv[1:] in (["-h"], ["--help"]) or len(sys.argv) != 2:
        print(__doc__.strip())
        return 0 if len(sys.argv) == 2 else 2
    problems = inspect(sys.argv[1])
    print(json.dumps({"file": sys.argv[1], "ok": not problems, "problems": problems},
                     ensure_ascii=False, indent=2))
    return 0 if not problems else 1


if __name__ == "__main__":
    from hwpx_common import utf8_stdio   # Windows 코드 페이지(cp949·cp1252)에서도 한글 출력이 멈추지 않게
    utf8_stdio()
    sys.exit(main())
