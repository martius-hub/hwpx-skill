# -*- coding: utf-8 -*-
"""HWP(5.0) 파일을 HWPX로 바꾼다. 받은 양식·예시가 .hwp일 때 채우기(fill_form.py)·따라 쓰기(like.py) 전에 쓴다.

    python3 tools/hwp2hwpx.py 양식.hwp [양식.hwpx] [--force]

- 출력 .hwpx가 이미 있으면 덮어쓰지 않고 멈춘다. 덮어쓰려면 --force를 붙인다.

- python-hwpx(Apache-2.0)의 HWP 5.0 읽기를 쓴다(pip install python-hwpx, requirements.txt에 있다). 꾸러미 이름이 이 스킬의
  engine/hwpx.py와 같아서 이 도구는 엔진 폴더를 경로에 넣지 않고 따로 돈다.
- 배포용·암호 문서는 못 바꾼다. 바꾼 파일도 한글에서 한 번 열어 모양이 같은지 본다.
- 바꾸지 못하면 한글에서 '다른 이름으로 저장 → HWPX'로 저장해 달라고 한다. 그 전에 양식을 버리고 새로 짜지 않는다.
"""
import json, sys, os
import utf8io      # 윈도 기본 코드 페이지(cp949)에서도 다른 도구와 UTF-8로 주고받게


# 변환 보고서의 종류 이름 → 사람이 읽을 이름. 없는 종류는 이름 그대로 적는다.
LOST = {'control-pgct': '홀수·짝수 쪽 조정', 'master-page': '바탕쪽', 'memo-body': '메모 내용', 'memo-replies': '메모 답글', 'track-changes': '변경 추적', 'doc-history': '문서 이력',
        'picture-effects': '그림 효과', 'equation-caption': '수식 캡션', 'control-eqed': '수식', 'control-form': '양식 개체', 'control-gso': '그리기 개체',
        'presentation': '프레젠테이션 설정', 'bibliography': '참고 문헌', 'scripts': '스크립트', 'textart-code': '글맵시 글자',
        'malformed-controls': '손상된 조판 부호', 'paragraph-text-short': '글이 모자란 문단', 'section-count-mismatch': '구역 수 어긋남'}
# HWPX에 적을 자리가 없고 문서 모양·글에도 나타나지 않는 정보는 알리지 않는다.
UNSEEN = ('range-tag-0', 'label-item', 'table-name', 'print-setting', 'doc-data')


def lost_text(counts):
    """{'master-page': 1} → '바탕쪽 1'. 알릴 것이 없으면 빈 글."""
    return ', '.join(f'{LOST.get(k, k)} {n}' for k, n in sorted(counts.items()) if n and k not in UNSEEN)


def convert(src, dst=None):
    return convert_report(src, dst)[0]


def convert_report(src, dst=None):
    """(만든 경로, 옮기지 못한 내용을 적은 글)을 돌려준다."""
    dst = dst or os.path.splitext(src)[0] + '.hwpx'
    here = os.path.dirname(os.path.abspath(__file__))
    code = ('import sys\n'
            'sys.path = [p for p in sys.path if not p.rstrip("/").endswith(("engine", "tools")) and p not in ("", ".")]\n'
            'from hwpx.document import HwpxDocument\n'
            'd = HwpxDocument.open(sys.argv[1]); d.save(sys.argv[2])\n'
            'import json; r = getattr(d, "conversion_report", None); lost = {}\n'
            'for part in ("unconverted", "dropped", "damaged"): lost.update(getattr(r, part, None) or {})\n'
            'print("LOST " + json.dumps(lost))\n')
    r = utf8io.run([sys.executable, '-c', code, os.path.abspath(src), os.path.abspath(dst)], cwd='/')
    if r.returncode or not os.path.exists(dst):
        err = (r.stderr or r.stdout).strip().splitlines()[-1:] or ['']
        hint = ('python-hwpx가 없습니다: pip install python-hwpx(인터넷이 없으면 오프라인 묶음 폴더에서 pip install --no-index --find-links wheels python-hwpx)' if 'No module named' in err[0] else err[0][:200])
        raise RuntimeError(f'HWP를 HWPX로 바꾸지 못했습니다({hint}). 한글에서 HWPX로 저장해 달라고 하고, 그 전에 양식을 버리고 새로 짜지 않습니다.')
    lost = [l[5:] for l in r.stdout.splitlines() if l.startswith('LOST ')]
    return dst, lost_text(json.loads(lost[-1])) if lost else ''


def ensure_hwpx(path, workdir=None):
    """.hwp면 HWPX로 바꾼 경로를, 아니면 그대로 돌려준다."""
    if path.lower().endswith('.hwp'):
        out = os.path.join(workdir or os.path.dirname(os.path.abspath(path)), os.path.splitext(os.path.basename(path))[0] + '.hwpx')
        return convert(path, out)
    return path


if __name__ == '__main__':
    utf8io.stdio()
    args = sys.argv[1:]
    force = '--force' in args
    args = [a for a in args if a != '--force']
    if not args or len(args) > 2: sys.exit(__doc__)
    src = args[0]
    dst = args[1] if len(args) > 1 else os.path.splitext(src)[0] + '.hwpx'
    if os.path.exists(dst):
        if os.path.exists(src) and os.path.samefile(src, dst):
            sys.exit(f'출력 경로가 입력 HWP와 같습니다: {dst}\n  다른 출력 경로를 주세요.')
        if not force:
            sys.exit(f'출력 파일이 이미 있습니다: {dst}\n'
                     '  덮어쓰지 않았습니다. 다른 출력 경로를 주거나, 덮어쓰려면 --force를 붙이세요.')
    try:
        out, lost = convert_report(src, dst)
        print('바꿈 →', out)
        if lost: print('옮기지 못한 내용:', lost)
    except RuntimeError as e:
        sys.exit(str(e))
