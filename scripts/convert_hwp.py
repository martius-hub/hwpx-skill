#!/usr/bin/env python3
"""HWP → HWPX 변환 스크립트(.hwp 변환의 단일 진입점).

사용법:
    python3 convert_hwp.py input.hwp [-o output.hwpx] [--force] [--engine auto|hancom|python-hwpx|kordoc|rhwp]
        (출력 .hwpx가 이미 있으면 멈춘다. --force를 주면 덮어쓴다.)
    python3 convert_hwp.py input.hwp --info   # 문서 정보만 출력(rhwp)

엔진:
    hancom       Windows의 한컴 한글(COM, convert_hwp_hancom.ps1). 가장 정확하다.
    python-hwpx  python-hwpx 패키지(pip install python-hwpx).
    kordoc       설치된 kordoc CLI(`kordoc to-hwpx`, chrisryugj/kordoc, MIT)를 부른다. 저장소에 넣지 않은
                 선택 엔진이라 kordoc·Node.js가 없으면 건너뛴다. 외부 통신 없이 돌도록 KORDOC_OFFLINE=1로
                 부르고(환경 변수로 다른 값을 주면 그대로), npx가 패키지를 내려받지 않게 한다(kordoc_bridge.py).
    rhwp         저장소의 rhwp WASM(scripts/vendor/rhwp). Node.js 18+ 필요.
    auto(기본)   hancom → python-hwpx → kordoc → rhwp 차례로, 쓸 수 있는 첫 엔진. 변환에 실패하면 다음 엔진으로 넘어가고
                 고른 엔진과 건너뛴 이유를 알려 준다. 엔진을 직접 고르면 넘어가지 않는다.
어느 엔진이든 validate.py·verify_hwpx.py 구조 검증과 check_hwpx.py 참조 검사(서식 번호·표 칸, {{…}} 자리는 제외)를
통과해야 결과를 쓴다.
"""

from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
from importlib import import_module
from pathlib import Path
from typing import BinaryIO, NamedTuple, Protocol, TypedDict, cast
from atomic_io import replace_file
from kordoc_bridge import find_kordoc, kordoc_env, kordoc_unavailable


SCRIPT_DIR = Path(__file__).resolve().parent
RHWP_CONVERTER = SCRIPT_DIR / "rhwp_convert.mjs"
RHWP_WASM = SCRIPT_DIR / "vendor" / "rhwp" / "rhwp_bg.wasm"
HANCOM_CONVERTER = SCRIPT_DIR / "convert_hwp_hancom.ps1"
LOST_MARK = "옮기지 못한 내용:"      # hwp2hwpx.py가 찍는 줄
LOST_FILE = "lost.txt"
PYTHON_HWPX_CONVERTER = SCRIPT_DIR / "gosu" / "tools" / "hwp2hwpx.py"
# rhwp는 맨 뒤: 샘플 .hwp 비교에서 python-hwpx·kordoc보다 차트를 빠뜨리거나 qa(borderFillIDRef=0)에서 실패한 일이 있었다.
ENGINES = ("hancom", "python-hwpx", "kordoc", "rhwp")
# 가벼운 클론(README)에서 scripts/vendor를 빼고 받았을 때 알려 줄 명령
VENDOR_HINT = ("scripts/vendor가 없습니다(가벼운 클론). 저장소 폴더에서 "
               "`git sparse-checkout add scripts/vendor`로 받으세요")
VALIDATOR = SCRIPT_DIR / "validate.py"
# martius-hub/hwpx-skill adaptation: upstream ran its own fill_hwpx.py
# `check --strict` here. This repo's fill_hwpx.py has a different CLI, so the
# post-conversion structural check uses verify_hwpx.py instead.
STRICT_CHECKER = SCRIPT_DIR / "verify_hwpx.py"
REFERENCE_CHECKER = SCRIPT_DIR / "check_hwpx.py"


class NormalizeFunction(Protocol):
    def __call__(
        self,
        source_file: BinaryIO,
        destination_path: Path,
        page_defs: list[PageDef] | None = None,
    ) -> None: ...


NORMALIZE_EXPORTED_HWPX = cast(
    NormalizeFunction,
    import_module(
        "scripts.hwpx_export_patch" if __package__ else "hwpx_export_patch"
    ).normalize_exported_hwpx,
)


class ConversionError(RuntimeError):
    pass


class PageDef(TypedDict):
    width: int
    height: int
    marginLeft: int
    marginRight: int
    marginTop: int
    marginBottom: int
    marginHeader: int
    marginFooter: int
    marginGutter: int
    landscape: bool
    binding: int


class CliArgs(NamedTuple):
    input_path: str
    output_path: str | None
    show_info: bool
    as_json: bool
    keep_char_borders: bool
    force: bool
    engine: str


class InfoResult(TypedDict):
    title: str | None
    author: str | None
    subject: str | None
    keywords: str | None
    version: str
    format: str
    section_count: int
    page_count: int
    paragraph_count: int
    embedded_bindata_count: int | None
    validation_warning_count: int
    metadata_available: bool


def _run_checked(command: list[str]) -> str:
    # node·python 도구는 UTF-8로 쓴다. 지역 코드 페이지(cp949·cp1252)로 읽으면 Windows에서 깨진다.
    completed = subprocess.run(command, capture_output=True, encoding="utf-8", errors="replace")
    if completed.returncode != 0:
        message = completed.stderr.strip() or completed.stdout.strip()
        raise ConversionError(message)
    return completed.stdout


def _check_references(hwpx: Path) -> None:
    """check_hwpx.py로 서식 번호 참조(borderFillIDRef 등)·itemCnt·표 칸을 본다.

    validate·verify는 통과하지만 한글에서 모양이 깨지는 결과(예: 없는 borderFill을 가리킴)를 걸러 auto가
    다음 엔진으로 넘어가게 한다. 원본에 든 {{…}} 자리는 변환 잘못이 아니므로 여기서는 보지 않는다.
    """
    completed = subprocess.run([sys.executable, str(REFERENCE_CHECKER), str(hwpx), "--json"],
                               capture_output=True, encoding="utf-8", errors="replace")
    try:
        report = json.loads(completed.stdout)
    except json.JSONDecodeError as e:
        raise ConversionError(completed.stderr.strip() or "check_hwpx.py 결과를 읽지 못했습니다") from e
    problems = [m for m in report.get("errors", []) if not m.startswith("채우지 않은 템플릿 자리")]
    if problems:
        more = f" 외 {len(problems) - 3}건" if len(problems) > 3 else ""
        raise ConversionError("check_hwpx: " + "; ".join(problems[:3]) + more)


def _export_hwpx(source: Path, destination: BinaryIO) -> None:
    completed = subprocess.run(
        ["node", str(RHWP_CONVERTER), "--stdout", str(source)],
        stdout=destination,
        stderr=subprocess.PIPE,
    )
    if completed.returncode != 0:
        message = completed.stderr.decode("utf-8", "replace").strip()
        raise ConversionError(message)
    destination.flush()
    os.fsync(destination.fileno())


def _page_defs(source: Path) -> list[PageDef]:
    raw = _run_checked(["node", str(RHWP_CONVERTER), "--layout-info", str(source)])
    result = json.loads(raw)
    if not isinstance(result, list) or not result:
        raise ConversionError("rhwp returned malformed page geometry")
    return cast(list[PageDef], result)


def _output_mode(destination: Path) -> int:
    if destination.exists():
        return stat.S_IMODE(destination.stat().st_mode)
    previous_umask = os.umask(0)
    _ = os.umask(previous_umask)
    return 0o666 & ~previous_umask


def _hancom_unavailable() -> str | None:
    """한컴 COM 변환을 쓸 수 없으면 그 이유, 쓸 수 있으면 None."""
    if os.name != "nt":
        return "Windows가 아닙니다"
    powershell = shutil.which("powershell") or shutil.which("pwsh")
    if not powershell:
        return "PowerShell이 없습니다"
    try:
        import winreg

        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, r"HWPFrame.HwpObject"))
    except OSError:
        return "한컴 한글(HWPFrame.HwpObject)이 설치되어 있지 않습니다"
    try:
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\HNC\HwpAutomation\Modules"))
    except OSError:
        return "한컴 자동화 보안 모듈(FilePathCheckDLL)이 등록되어 있지 않습니다"
    return None


def _rhwp_unavailable() -> str | None:
    if not RHWP_WASM.is_file():
        return VENDOR_HINT
    if not shutil.which("node"):
        return "Node.js 18+가 없습니다"
    return None


def _python_hwpx_unavailable() -> str | None:
    # 저장소의 gosu/engine/hwpx.py와 이름이 같으므로 경로만 찾고 불러오지는 않는다
    from importlib.util import find_spec

    return None if find_spec("hwpx") else "python-hwpx가 없습니다(pip install python-hwpx)"


def _kordoc_unavailable() -> str | None:
    return kordoc_unavailable()


UNAVAILABLE = {"hancom": _hancom_unavailable, "rhwp": _rhwp_unavailable,
               "python-hwpx": _python_hwpx_unavailable, "kordoc": _kordoc_unavailable}


def _export_rhwp(source: Path, staging: Path) -> Path:
    page_defs = _page_defs(source)
    exported_path = staging / "exported.hwpx"
    temporary = staging / "normalized.hwpx"
    with exported_path.open("x+b") as exported_file:
        _export_hwpx(source, exported_file)
        NORMALIZE_EXPORTED_HWPX(exported_file, temporary, page_defs)
    return temporary


def _export_hancom(source: Path, staging: Path) -> Path:
    out_dir = staging / "hancom"
    powershell = shutil.which("powershell") or shutil.which("pwsh") or "powershell"
    _ = _run_checked([powershell, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                      "-File", str(HANCOM_CONVERTER), str(source.resolve()),
                      "-OutputDirectory", str(out_dir)])
    produced = out_dir / (source.stem + ".hwpx")
    if not produced.is_file():
        raise ConversionError("한컴 변환이 결과 파일을 만들지 않았습니다")
    return produced


def _export_python_hwpx(source: Path, staging: Path) -> Path:
    produced = staging / "python-hwpx.hwpx"
    log = _run_checked([sys.executable, str(PYTHON_HWPX_CONVERTER), str(source.resolve()), str(produced)])
    if not produced.is_file():
        raise ConversionError("python-hwpx 변환이 결과 파일을 만들지 않았습니다")
    for line in log.splitlines():
        if line.startswith(LOST_MARK):
            (staging / LOST_FILE).write_text(line[len(LOST_MARK):].strip(), encoding="utf-8")
    return produced


def _export_kordoc(source: Path, staging: Path) -> Path:
    """kordoc to-hwpx(kordoc 자체 엔진). 한컴은 hancom 엔진이 따로 맡으므로 --engine kordoc으로 고정한다."""
    command, reason = find_kordoc()
    if not command:
        raise ConversionError(reason)
    produced = staging / "kordoc.hwpx"
    # to-hwpx는 외부 통신이 필요 없다. 사용자가 KORDOC_OFFLINE을 따로 주지 않았으면 1로 막는다.
    env = kordoc_env()
    env.setdefault("KORDOC_OFFLINE", "1")
    try:
        completed = subprocess.run(
            [*command, "to-hwpx", str(source.resolve()), "-o", str(produced), "--engine", "kordoc"],
            capture_output=True, encoding="utf-8", errors="replace", timeout=600, env=env)
    except subprocess.TimeoutExpired as e:
        raise ConversionError("kordoc to-hwpx가 600초 안에 끝나지 않았습니다") from e
    if completed.returncode != 0:
        raise ConversionError(completed.stderr.strip() or completed.stdout.strip() or "kordoc to-hwpx 실패")
    if not produced.is_file():
        raise ConversionError("kordoc 변환이 결과 파일을 만들지 않았습니다")
    return produced


EXPORTERS = {"hancom": _export_hancom, "rhwp": _export_rhwp, "python-hwpx": _export_python_hwpx,
             "kordoc": _export_kordoc}


def convert_report(
    input_path: str | os.PathLike[str],
    output_path: str | os.PathLike[str] | None = None,
    engine: str = "auto",
) -> dict[str, object]:
    """HWP 파일을 HWPX로 변환하고 {"output", "engine", "skipped": [[엔진, 이유], ...], "lost"}를 돌려준다.

    lost: 원본에서 옮기지 못한 내용(python-hwpx 엔진만 안다. 없으면 빈 글, 다른 엔진은 None).

    engine="auto"면 hancom → python-hwpx → kordoc → rhwp 차례로 쓸 수 있는 엔진을 고르고, 변환이나 구조 검증에
    실패하면 다음 엔진으로 넘어간다. 엔진을 직접 고르면 넘어가지 않고 ConversionError를 낸다.
    """
    if engine != "auto" and engine not in ENGINES:
        raise ConversionError(f"unknown engine: {engine} (auto, {', '.join(ENGINES)})")
    source = Path(input_path)
    destination = Path(output_path) if output_path else source.with_suffix(".hwpx")
    if source.resolve() == destination.resolve():
        raise ConversionError("output path must differ from the input HWP path")
    mode = _output_mode(destination)
    skipped: list[list[str]] = []
    for name in ENGINES if engine == "auto" else (engine,):
        reason = UNAVAILABLE[name]()
        if reason:
            if engine != "auto":
                raise ConversionError(f"{name} 엔진을 쓸 수 없습니다: {reason}")
            skipped.append([name, reason])
            continue
        try:
            with tempfile.TemporaryDirectory(
                dir=destination.parent,
                prefix=f".{destination.name}.",
            ) as staging_name:
                temporary = EXPORTERS[name](source, Path(staging_name))
                _ = _run_checked([sys.executable, str(VALIDATOR), str(temporary)])
                _ = _run_checked([sys.executable, str(STRICT_CHECKER), str(temporary)])
                _check_references(temporary)
                note = Path(staging_name) / LOST_FILE
                lost = note.read_text(encoding="utf-8") if note.exists() else "" if name == "python-hwpx" else None
                os.chmod(temporary, mode)
                replace_file(temporary, destination)
        except (ConversionError, OSError, ValueError) as e:
            if engine != "auto":
                raise
            last = (str(e).strip().splitlines() or [""])[-1]
            skipped.append([name, f"변환 실패: {last}"[:300]])
            continue
        return {"output": str(destination), "engine": name, "skipped": skipped, "lost": lost}
    detail = "; ".join(f"{n}: {r}" for n, r in skipped)
    raise ConversionError(f"쓸 수 있는 변환 엔진이 없습니다 ({detail}). "
                          "한글에서 '다른 이름으로 저장 → HWPX'로 저장해 달라고 하세요")


def convert(
    input_path: str | os.PathLike[str],
    output_path: str | os.PathLike[str] | None = None,
    fix_char_borders: bool = True,
    fix_text_direction: bool = True,
    engine: str = "auto",
) -> str:
    """HWP 파일을 HWPX로 변환.

    Args:
        input_path: 입력 .hwp 파일 경로
        output_path: 출력 .hwpx 파일 경로 (기본: 같은 이름 .hwpx)
        fix_char_borders: 이전 API 호환용. 별도 보정을 하지 않음.
        fix_text_direction: 이전 API 호환용. 별도 보정을 하지 않음.
        engine: auto(기본)·hancom·python-hwpx·kordoc·rhwp
    Returns:
        출력 파일 경로
    """
    _ = fix_char_borders, fix_text_direction
    return str(convert_report(input_path, output_path, engine)["output"])


def info(input_path: str | os.PathLike[str]) -> InfoResult:
    """HWP 파일의 메타데이터를 딕셔너리로 반환(rhwp)."""
    reason = _rhwp_unavailable()
    if reason:
        raise ConversionError(f"--info는 rhwp 엔진을 씁니다: {reason}")
    raw = _run_checked(["node", str(RHWP_CONVERTER), "--info", str(input_path)])
    fields = raw.splitlines()
    if len(fields) != 6:
        raise ConversionError("rhwp returned malformed document information")
    return InfoResult(
        title=None,
        author=None,
        subject=None,
        keywords=None,
        version=fields[1],
        format=fields[0],
        section_count=int(fields[2]),
        page_count=int(fields[3]),
        paragraph_count=int(fields[4]),
        embedded_bindata_count=None,
        validation_warning_count=int(fields[5]),
        metadata_available=False,
    )


def _usage() -> str:
    return (
        "usage: convert_hwp.py INPUT [-o OUTPUT] [--force] [--info] [--json] "
        "[--keep-char-borders] [--engine auto|hancom|python-hwpx|kordoc|rhwp]\n"
        "\nHWP(바이너리) → HWPX(개방형 XML) 변환\n"
        "출력 .hwpx가 이미 있으면 덮어쓰지 않고 멈춘다(--force: 덮어쓰기).\n"
        "--engine auto(기본)는 hancom → python-hwpx → kordoc → rhwp 차례로 쓸 수 있는 엔진을 고른다.\n"
        "kordoc은 설치돼 있을 때만 쓰는 선택 엔진이다(KORDOC_OFFLINE=1로 외부 통신 없이 부른다).\n"
    )


def _parse_cli(argv: list[str]) -> CliArgs | None:
    if "-h" in argv or "--help" in argv:
        print(_usage(), end="")
        return None

    output_path: str | None = None
    input_path: str | None = None
    show_info = False
    as_json = False
    keep_char_borders = False
    force = False
    engine = "auto"
    index = 0
    while index < len(argv):
        argument = argv[index]
        if argument.startswith("--output="):
            output_path = argument.split("=", 1)[1]
            if not output_path:
                raise ConversionError("--output requires a path")
        elif argument in ("-o", "--output"):
            index += 1
            if index >= len(argv):
                raise ConversionError(f"{argument} requires a path")
            output_path = argv[index]
        elif argument == "--info":
            show_info = True
        elif argument == "--json":
            as_json = True
        elif argument == "--keep-char-borders":
            keep_char_borders = True
        elif argument == "--force":
            force = True
        elif argument.startswith("--engine="):
            engine = argument.split("=", 1)[1]
        elif argument == "--engine":
            index += 1
            if index >= len(argv):
                raise ConversionError("--engine requires a value")
            engine = argv[index]
        elif argument.startswith("-"):
            raise ConversionError(f"unknown option: {argument}")
        elif input_path is None:
            input_path = argument
        else:
            raise ConversionError("multiple input files are not supported")
        index += 1

    if input_path is None:
        raise ConversionError("input HWP path is required")
    if engine != "auto" and engine not in ENGINES:
        raise ConversionError(f"unknown engine: {engine} (auto, {', '.join(ENGINES)})")
    return CliArgs(
        input_path, output_path, show_info, as_json, keep_char_borders, force, engine
    )


def main() -> int:
    try:
        args = _parse_cli(sys.argv[1:])
        if args is None:
            return 0
        if not os.path.exists(args.input_path):
            raise ConversionError(f"파일을 찾을 수 없습니다: {args.input_path}")
        if not args.input_path.lower().endswith(".hwp"):
            print(f"경고: .hwp 파일이 아닙니다: {args.input_path}", file=sys.stderr)

        if args.show_info:
            result = info(args.input_path)
            if args.as_json:
                print(json.dumps(result, ensure_ascii=False, indent=2))
            else:
                for k, v in result.items():
                    print(f"  {k}: {v}")
        else:
            target = (
                Path(args.output_path)
                if args.output_path
                else Path(args.input_path).with_suffix(".hwpx")
            )
            if target.exists() and target.resolve() == Path(args.input_path).resolve():
                raise ConversionError("output path must differ from the input HWP path")
            if target.exists() and not args.force:
                raise ConversionError(
                    f"출력 파일이 이미 있습니다: {target}\n"
                    "  덮어쓰지 않았습니다. 다른 출력 경로를 -o로 주거나, "
                    "덮어쓰려면 --force를 붙이세요."
                )
            report = convert_report(args.input_path, args.output_path, args.engine)
            output = str(report["output"])
            if args.as_json:
                print(
                    json.dumps(
                        {
                            "input": args.input_path,
                            "output": output,
                            "size": os.path.getsize(output),
                            "engine": report["engine"],
                            "skipped": report["skipped"],
                            "lost": report["lost"],
                        },
                        ensure_ascii=False,
                    )
                )
            else:
                print(f"변환 완료: {args.input_path} → {output}")
                print(f"  엔진: {report['engine']}")
                for name, reason in cast(list, report["skipped"]):
                    print(f"  건너뜀 {name}: {reason}")
                if report["lost"]:
                    print(f"  {LOST_MARK} {report['lost']} (원본 .hwp와 견주어 보세요)")
                print(f"  크기: {os.path.getsize(output):,} bytes")
    except (ConversionError, OSError) as e:
        print(f"오류: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    from hwpx_common import utf8_stdio  # Windows 코드 페이지에서도 한글 출력이 멈추지 않게
    utf8_stdio()
    sys.exit(main())
