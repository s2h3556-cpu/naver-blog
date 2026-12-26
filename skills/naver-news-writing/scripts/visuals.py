"""Preflight for the article body and the actual files to be uploaded."""
import base64
import hashlib
import io
import re
from urllib.parse import urlsplit

PHOTO = re.compile(r'\[사진([1-9][0-9]*)\]')
UNKNOWN = {'미확인', '없음', '출처 확인 필요', '확인 필요', 'unknown', 'n/a', '-'}


def visible_chars(line):
    line = re.sub(r'^(?:##|>|!|※)\s+', '', line)
    line = re.sub(r'\[([^\]]+)\]\([^)]*\)', r'\1', line)
    return len(re.sub(r'https?://\S+', '', line).replace('**', '').strip())


def layout(body, rules=None):
    rules=rules or {}
    per=rules.get('image_chars',450)
    first=rules.get('first_image',250)
    gap=rules.get('image_gap',550)
    ids, gaps = [], [0]
    for raw in body.splitlines():
        line = raw.strip()
        if line in ('', '---', '[경기영상]'):
            continue
        marker = PHOTO.fullmatch(line)
        if marker:
            ids.append(int(marker[1]))
            gaps.append(0)
        elif re.search(r'\[사진\d+\]', line):
            raise ValueError('사진 번호는 [사진1]처럼 한 줄에 하나씩 입력하세요.')
        else:
            gaps[-1] += visible_chars(line)
    count = sum(gaps)
    minimum = max(rules.get('min_images',1), (count + per - 1) // per)
    if not count:
        raise ValueError('본문을 입력하세요.')
    if len(ids) < minimum:
        raise ValueError(f'본문 {count}자에는 이미지 {minimum}장 이상 필요 (현재 {len(ids)}장)')
    if len(set(ids)) != len(ids):
        raise ValueError('같은 사진 번호를 반복하지 마세요.')
    if gaps[0] > first:
        raise ValueError(f'첫 사진을 도입 {first}자 안에 배치하세요.')
    if 0 in gaps[1:-1] or max(gaps) > gap:
        raise ValueError(f'사진을 몰아넣지 말고 연속 본문 {gap}자 이내로 나눠 배치하세요.')
    return ids, count, minimum


def image_hash(src):
    from PIL import Image
    match = re.fullmatch(r'data:image/(jpeg|png|gif|webp|bmp);base64,(.+)', src, re.I)
    if not match or len(match[2]) > 28_000_000:
        raise ValueError('업로드할 사진 파일을 원고 폴더에 저장하세요. 사진당 최대 20MB입니다.')
    try:
        data = base64.b64decode(match[2], validate=True)
        if len(data) > 20 * 1024 * 1024:
            raise ValueError
        with Image.open(io.BytesIO(data)) as image:
            if image.format.lower() != match[1].lower():
                raise ValueError
            image.verify()
        with Image.open(io.BytesIO(data)) as image:
            image.load()
            if min(image.size) <= 1:
                raise ValueError
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
        raise ValueError('파일이 손상됐거나 지원하지 않는 이미지입니다.') from exc
    return hashlib.sha256(data).digest()


def check_visuals(d, rules=None):
    ids, count, minimum = layout(d['body'],rules)
    photos = d.get('photos')
    if not isinstance(photos, list) or len(photos) != len(ids):
        raise ValueError('본문 사진 번호와 실제 사진 수가 다릅니다.')
    remaining, seen = set(ids), set()
    for p in photos:
        if not isinstance(p, dict) or type(p.get('id')) is not int or p['id'] not in remaining:
            raise ValueError('사진 ID와 위치를 확인하세요.')
        num = p['id']
        remaining.remove(num)
        kind = p.get('kind', 'source')
        if kind not in ('source', 'own', 'graphic', 'ai'):
            raise ValueError(f'사진 {num}의 종류 확인 필요')
        if kind == 'source':
            for field, label in [('credit', '출처'), ('license', '이용 조건')]:
                value = p.get(field)
                if not isinstance(value, str) or value.strip().lower() in UNKNOWN | {''}:
                    raise ValueError(f'사진 {num}의 {label} 확인 필요')
            url = str(p.get('page', '')).strip()
            page = urlsplit(url)
            if (page.scheme not in ('https', 'http') or not page.hostname
                    or page.username or page.password or re.search(r'\s', url)):
                raise ValueError(f'사진 {num}의 원출처 페이지 확인 필요')
        if kind == 'graphic' and (not isinstance(p.get('credit'), str)
                                  or p['credit'].strip().lower() in UNKNOWN | {''}):
            raise ValueError(f'도표 {num}의 제작자와 자료 출처를 적으세요.')
        digest = image_hash(str(p.get('src', '')))
        if digest in seen:
            raise ValueError('같은 이미지 파일을 여러 번 넣지 마세요.')
        seen.add(digest)
    # Source and own are candidates only. Check the actual subject in the editor.
    candidates = {p['id'] for p in photos if p.get('kind', 'source') in ('source', 'own')}
    cover = next((num for num in ids if num in candidates), None)
    if cover is None:
        hint = '관련 실사진을 먼저 찾고, 확보하기 어려울 때만 대체 이미지를 검토하세요.'
    else:
        hint = f'[사진{cover}]이 실제 촬영 사진인지 확인하고 첫 이미지와 네이버 대표 사진으로 우선 지정하세요.'
    return {'characters': count, 'minimum': minimum, 'images': len(ids),
            'cover': {'candidate': cover, 'hint': hint}}
