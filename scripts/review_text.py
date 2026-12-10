"""Shared HWPX body/text input for the optional text review commands."""
from pathlib import Path
import subprocess
import sys

DUMP = Path(__file__).with_name('gosu') / 'tools' / 'dumptext.py'


def read_text(path):
    path = Path(path)
    if path.suffix.lower() != '.hwpx':
        return path.read_text(encoding='utf-8-sig')
    result = subprocess.run([sys.executable, str(DUMP), str(path)],
                            capture_output=True, encoding='utf-8')
    if result.returncode:
        raise ValueError(f'{path}: HWPX 텍스트 추출 실패\n{result.stderr.strip()}')
    return result.stdout
