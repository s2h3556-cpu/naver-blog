"""Check matched, completed Korean reporting days. Offline, standard library only."""
import argparse
import csv
import io
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

COLUMNS = "블로그,날짜,근거,순방문자수,평균사용시간,증빙,참고수치".split(",")
PRIMARY = {"관리자통계", "공개통계"}
OTHER = {"공개카운터", "외부참고"}


def parse_visitors(value):
    if not value:
        return None
    if not re.fullmatch(r"(?:\d+|\d{1,3}(?:,\d{3})+)명?", value):
        raise ValueError("순방문자 수의 단위 또는 자릿수 확인")
    return int(value.replace(",", "").rstrip("명"))


def parse_seconds(value):
    value = re.sub(r"\s+", "", value)
    if not value:
        return None
    if re.fullmatch(r"\d+초?", value):
        return int(value.rstrip("초"))
    m = re.fullmatch(r"(\d+)분(?:(\d{1,2})초)?", value)
    if m and int(m[2] or 0) < 60:
        return int(m[1])*60 + int(m[2] or 0)
    m = re.fullmatch(r"(?:(\d+):)?(\d+):(\d{2})", value)
    if m and int(m[3]) < 60 and (m[1] is None or int(m[2]) < 60):
        return int(m[1] or 0)*3600 + int(m[2])*60 + int(m[3])
    raise ValueError("평균 사용 시간을 3:00 또는 180초 형식으로 확인")


def read_data(path):
    raw = path.read_bytes()
    try:
        s = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        s = raw.decode("cp949")
    reader = csv.DictReader(io.StringIO(s))
    if sorted(reader.fieldnames or []) != sorted(COLUMNS):
        raise ValueError("필요한 열 — " + ", ".join(COLUMNS))
    data = {}
    for line, r in enumerate(reader, 2):
        try:
            if None in r or None in r.values():
                raise ValueError("열 개수 오류. 쉼표 포함 숫자는 따옴표 필요")
            blog, day, source, uv, usage, evidence, ref = (r[k].strip() for k in COLUMNS)
            if not any([blog, day, source, uv, usage, evidence, ref]):
                continue
            if not blog or source not in PRIMARY | OTHER:
                raise ValueError("블로그 또는 근거 확인")
            day = date.fromisoformat(day)
            by_date = data.setdefault(blog, {})
            if day in by_date:
                raise ValueError("동일 블로그와 날짜가 중복됨")
            if source in OTHER and (uv or usage):
                raise ValueError("카운터와 외부 추정은 참고수치 열만 사용")
            by_date[day] = (parse_visitors(uv), parse_seconds(usage), source, evidence, ref)
        except ValueError as e:
            raise ValueError(f"{line}행 — {e}") from e
    return data


def report(data, end, days=7, visitors=5000, seconds=180):
    start = end - timedelta(days=days-1)
    result = [f"{start} ~ {end} KST | 일간 순방문자 {visitors:,}명 이상 · 전체 평균 사용 시간 {seconds}초 이상"]
    for name, rows in sorted(data.items()):
        known, met, notes = 0, 0, []
        for i in range(days):
            day = start + timedelta(days=i)
            if day not in rows:
                continue
            uv, t, source, evidence, ref = rows[day]
            status = "미확인"
            if source in PRIMARY and evidence and uv is not None and t is not None:
                known += 1
                passes = uv >= visitors and t >= seconds
                met += int(passes)
                status = "동시 충족" if passes else "미달"
            v = f"{uv:,}명" if uv is not None else "—"
            u = f"{t//60}:{t%60:02}" if t is not None else "—"
            extra = f" · 참고 {ref}" if ref else ""
            notes.append(f"  {day} | {v} · {u} | {status} | {source} · {evidence or '증빙 없음'}{extra}")
        result.append(f"{name} | 동시 충족 {met}일 · 미달 {known-met}일 · 미확인 {days-known}일")
        result.extend(notes)
    return "\n".join(result)


def main():
    yesterday = datetime.now(timezone(timedelta(hours=9))).date() - timedelta(days=1)
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("csv", type=Path)
    p.add_argument("--end", type=date.fromisoformat, default=yesterday)
    p.add_argument("--days", type=int, default=7)
    p.add_argument("--visitors", type=int, default=5000)
    p.add_argument("--seconds", type=int, default=180)
    args = p.parse_args()
    if args.end > yesterday or min(args.days, args.visitors, args.seconds) <= 0:
        p.error("종료일은 한국시간 어제까지, 기간과 기준은 양수로 지정하세요.")
    try:
        data = read_data(args.csv)
        if not data:
            p.error("분석할 행이 없습니다.")
        print(report(data, args.end, args.days, args.visitors, args.seconds))
    except (ValueError, OSError, OverflowError, csv.Error) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
