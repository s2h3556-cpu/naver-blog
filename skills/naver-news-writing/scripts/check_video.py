"""Inspect public YouTube metadata. This script does not play or download video."""
import argparse
import json
import re
from urllib.parse import urlsplit, parse_qs, unquote

import requests


def inspect(url, handle):
    link = urlsplit(url)
    if link.hostname == "youtu.be":
        video_id = link.path[1:]
    elif link.hostname in {"youtube.com", "www.youtube.com", "m.youtube.com"} and link.path == "/watch":
        video_id = parse_qs(link.query).get("v", [""])[0]
    else:
        video_id = ""
    if not re.fullmatch(r"[\w-]{11}", video_id, re.ASCII):
        raise ValueError("유튜브 개별 영상 주소를 확인하세요.")
    video_url = f"https://www.youtube.com/watch?v={video_id}"
    response = requests.get("https://www.youtube.com/oembed",
                            params={"url": video_url, "format": "json"}, timeout=15)
    if response.status_code != 200:
        return dict(videoUrl=video_url, http=response.status_code, embedMetadata=False,
                    notice="외부 재생 정보 미확인. 원문과 동일 경기의 다른 공식 영상도 확인하세요.")
    data = response.json()
    author = urlsplit(data.get("author_url", ""))
    channel = unquote(author.path).strip("/")
    match = (author.hostname in ("youtube.com", "www.youtube.com")
             and channel.casefold() == handle.strip("/").casefold())
    embed = data.get("type") == "video" and "/embed/"+video_id in data.get("html", "")
    return dict(videoUrl=video_url, title=data.get("title"), channel=data.get("author_name"),
                channelUrl=data.get("author_url"), channelMatch=match, embedMetadata=embed,
                notice="경기와 공식 채널을 대조하고 네이버에서 동영상으로 표시되는지 확인하세요.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="유튜브 공개 정보와 구단 공식 채널 핸들을 비교합니다.")
    parser.add_argument("url")
    parser.add_argument("handle", help="구단 홈페이지 등에서 확인한 채널 핸들(@포함)")
    args = parser.parse_args()
    print(json.dumps(inspect(args.url, args.handle), ensure_ascii=False, indent=2))
