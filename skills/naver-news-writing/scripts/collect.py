"""Read the public article and pair every image with its own credit. No image downloads."""
import argparse
import json
import re
from urllib.parse import urljoin, urlsplit

import requests
from bs4 import BeautifulSoup


def absolute(base, value):
    url = urljoin(base, value.strip()) if value else ""
    return url if urlsplit(url).scheme in ("http", "https") else ""


def clean(node):
    return " ".join(node.stripped_strings) if node else ""


def inspect(html, url):
    soup = BeautifulSoup(html, "html.parser")
    root = soup.find("article") or soup.find("main") or soup

    def meta(name):
        tag = soup.find("meta", property=name) or soup.find("meta", attrs={"name": name})
        return (tag.get("content") or "").strip() if tag else ""

    media = meta("og:site_name") or urlsplit(url).hostname
    article = {
        "url": url, "media": media,
        "originalTitle": meta("og:title") or clean(root.find("h1")) or clean(soup.title),
        "date": meta("article:published_time")[:10], "candidates": []
    }
    by_url = {}

    def add(src, context, credit, method):
        src = absolute(url, src)
        if not src or src in by_url:
            return
        item = {"src": src, "context": context, "credit": credit.strip(), "method": method,
                "page": url, "check": "원문 대조" if credit else "별도 크레디트 미확인"}
        by_url[src] = item
        article["candidates"].append(item)

    for fig in root.select("figure"):
        if fig.find_parent(["aside", "nav", "footer", "template"]):
            continue
        if fig.select_one('video') or fig.find_parent(class_=re.compile(r'sdc-site-tile|related-articles|promo-card|advertisement')):
            continue
        cap = fig.find("figcaption")
        signature = fig.select_one('[class*="media__signature"], [itemprop="creditText"], '
                                   '[itemprop="copyrightHolder"], [data-testid="image-credit"]')
        # On Mundo Deportivo the element called "credit" is the description.
        if not signature:
            signature = fig.select_one('.credit, .image-credit, .photo-credit, .photographer, '
                                       '[class*="caption__credit"], [class*="copyright"]')
        for image in fig.select("img"):
            if image.find_parent("figure") != fig:
                continue
            src = next((image.get(k) for k in ("data-full-src","data-original","data-src","src")
                        if image.get(k) and not image.get(k).startswith("data:")), "")
            if not (cap or signature or image.get("data-credit")) and int(re.sub(r"\D","",image.get("width","")) or "0") < 180:
                continue
            credit = image.get("data-credit") or (clean(signature) if len(fig.select("img")) == 1 else "")
            if not credit and cap and len(fig.select("img")) == 1:
                match = re.search(r"(?:\b(?:photo by|photo credit|image credit|출처|사진 제공)\s*[:：]?\s+|©\s*)(.{2,120})$", clean(cap), re.I)
                if match:
                    credit = match.group(1)
            add(src, clean(cap) or image.get("alt",""), credit, "figure")

    def schemas(item):
        if isinstance(item, list):
            for v in item:
                yield from schemas(v)
        elif isinstance(item, dict):
            yield item
            if "@graph" in item:
                yield from schemas(item["@graph"])

    have_figures = bool(by_url)
    for tag in soup.select('script[type="application/ld+json"]'):
        try:
            nodes = json.loads(tag.string or "")
        except ValueError:
            continue
        for node in schemas(nodes):
            if not re.search(r"Article|BlogPosting", str(node.get("@type",""))):
                continue
            if not article["date"]:
                article["date"] = str(node.get("datePublished") or "")[:10]
            if have_figures:
                continue
            for obj in schemas(node.get("image")):
                credit = obj.get("creditText") or obj.get("copyrightNotice") or obj.get("creator") or ""
                if isinstance(credit, dict):
                    credit = credit.get("name", "")
                src = obj.get("contentUrl") or obj.get("url")
                if isinstance(src, str):
                    add(src, str(obj.get("caption") or ""), credit if isinstance(credit,str) else "", "ImageObject")
    if not by_url or not any(c["method"] == "ImageObject" for c in by_url.values()):
        representative = absolute(url, meta("og:image"))
        if representative and representative not in by_url:
            add(representative, meta("og:image:alt"), "", "og:image")
            article['candidates'].insert(0,article['candidates'].pop())
    return article


def collect(url):
    if not absolute("", url) or not urlsplit(url).hostname:
        raise ValueError("http 또는 https 공개 기사 주소를 입력하세요.")
    response = requests.get(url, timeout=20)
    response.raise_for_status()
    return inspect(response.content, response.url)


def main():
    parser = argparse.ArgumentParser(description="원본 기사에서 사진별 설명과 출처 후보를 찾아 JSON으로 저장합니다.")
    parser.add_argument("url")
    parser.add_argument("output")
    args = parser.parse_args()
    info = collect(args.url)
    with open(args.output, "x", encoding="utf-8") as fp:
        json.dump(info, fp, ensure_ascii=False, indent=2)
    print(f'사진 후보 {len(info["candidates"])}개. 각 사진의 원문 크레디트와 이용 조건을 확인하세요.')


if __name__ == "__main__":
    main()
