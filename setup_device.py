"""Post-install checks for a new device. No login or scheduling."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
SKILLS = ('naver-blog-benchmark', 'naver-blog-design', 'naver-blog-stats',
          'naver-mutual-neighbors', 'naver-news-writing')


def desktop_shortcut(directory):
    # Pass paths as environment values so spaces, quotes and Korean names stay intact.
    pythonw = Path(sys.executable).with_name('pythonw.exe')
    if not pythonw.is_file():
        raise FileNotFoundError(pythonw)
    env = dict(os.environ, BLOG_PYTHONW=str(pythonw), BLOG_PROJECT=str(ROOT),
               BLOG_DESKTOP=str(directory.resolve()) if directory else '')
    command = r"""
$ErrorActionPreference = 'Stop'
$folder = $env:BLOG_DESKTOP
if (-not $folder) { $folder = [Environment]::GetFolderPath('DesktopDirectory') }
$file = Join-Path $folder '블로그 설정 확인.lnk'
$editor = Join-Path $env:BLOG_PROJECT '블로그 설정 확인.pyw'
$arguments = '-B -X utf8 "' + $editor + '"'
$shell = New-Object -ComObject WScript.Shell
if (-not (Test-Path -LiteralPath $file)) {
    $link = $shell.CreateShortcut($file)
    $link.TargetPath = $env:BLOG_PYTHONW
    $link.Arguments = $arguments
    $link.WorkingDirectory = $env:BLOG_PROJECT
    $link.Save()
}
$saved = $shell.CreateShortcut($file)
if ($saved.TargetPath -ne $env:BLOG_PYTHONW -or $saved.Arguments -ne $arguments) { exit 2 }
"""
    ps = Path(os.environ['SystemRoot']) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
    result = subprocess.run([ps, '-NoProfile', '-NonInteractive', '-Command', command], env=env)
    if result.returncode == 2:
        print('기존 바로가기가 다른 경로를 가리켜 보존했습니다. 대상 확인이 필요합니다.')
        return False
    result.check_returncode()
    print('블로그 설정 확인 바로가기 확인 완료')
    return True


def check(directory=None):
    errors = []
    for name in SKILLS:
        spec = Path('skills') / name / 'SKILL.md'
        copy = ROOT / '.agents' / spec
        if not copy.is_file() or copy.read_bytes() != (ROOT / spec).read_bytes():
            errors.append(str(spec))
    for name in ('블로그 설정 확인.pyw', '기사작성기.html', 'writer-options.js'):
        if not (ROOT / name).is_file():
            errors.append(name)
    if not errors:
        print('프로젝트 스킬 5개와 작성기 확인 완료')
    if os.name == 'nt':
        try:
            if not desktop_shortcut(directory):
                errors.append('기존 바로가기 경로')
        except (OSError, subprocess.CalledProcessError) as exc:
            print('바로가기 확인 실패', exc)
            errors.append('바탕화면 바로가기')
    for command in ('-m pip check', 'newsroom.py settings', 'newsroom.py plan',
                    'daily_review.py status', 'newsroom.py check examples/son/기사.json',
                    '-m unittest discover -s tests'):
        # Real settings and analytics are local. Only show their exit status.
        private = command in ('newsroom.py settings', 'newsroom.py plan', 'daily_review.py status')
        result = subprocess.run([sys.executable, '-B', '-X', 'utf8', *command.split()],
                                cwd=ROOT, stdout=subprocess.DEVNULL if private else None)
        if result.returncode:
            errors.append(command)
        else:
            print('통과',command,flush=True)
    if errors:
        raise SystemExit('확인 필요 · ' + ', '.join(errors))
    print('새 기기 점검 완료. 로그인과 예약은 변경하지 않았습니다.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--shortcut-directory', type=Path, help='바로가기를 둘 기존 폴더')
    check(parser.parse_args().shortcut_directory)
