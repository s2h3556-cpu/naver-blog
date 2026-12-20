"""Create local files without scheduling, logging in or posting."""
from pathlib import Path
from shutil import copyfile
import sys

if sys.version_info < (3, 11):
    sys.exit("Python 3.11 이상이 필요합니다.")

import blog_settings as cfg


def install_skills(root):
    source = root / 'skills'
    target = root / '.agents' / 'skills'
    count = 0
    for spec in sorted(source.glob('naver-*/SKILL.md')):
        for file in spec.parent.rglob('*'):
            if not file.is_file() or '__pycache__' in file.parts:
                continue
            local = target / file.relative_to(source)
            if local.exists():
                if file.read_bytes() != local.read_bytes():
                    print('기존 스킬 파일 유지 ·', local.relative_to(root))
                continue
            local.parent.mkdir(parents=True, exist_ok=True)
            copyfile(file, local)
        count += 1
    return count


def initialize():
    root = cfg.ROOT
    templates = root / 'templates'
    (root / '원고').mkdir(exist_ok=True)
    for file in templates.glob('*.csv'):
        if not (root / file.name).exists():
            copyfile(file, root / file.name)
    connections = root / 'connections.local.json'
    if not connections.exists():
        copyfile(templates / 'connections.example.json', connections)
    if cfg.CONFIG.exists():
        settings, revision = cfg.snapshot()
    else:
        snapshot, _ = cfg.snapshot(templates / cfg.CONFIG.name)
        settings = dict(snapshot, enabled=False, schedule_request=None)
        revision = None
    cfg.save(settings, revision)
    count = install_skills(root)
    print('프로젝트 스킬', count, '개 · 네이버 발행', '허용' if settings['enabled'] else '중지')
    print('예약과 로그인은 변경하지 않았습니다.')


if __name__ == '__main__':
    try:
        initialize()
    except (ValueError, OSError) as exc:
        sys.exit(str(exc))
