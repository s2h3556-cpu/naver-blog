"""Bundle the offline writer and any supplied UTF-8 JSON drafts in one HTML file."""
import argparse
import base64
import json
from pathlib import Path

ASSETS = Path(__file__).resolve().parents[1] / "assets"


def load_draft(path):
    draft = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(draft, dict):
        raise ValueError(f"{path} 파일에 원고 한 편을 입력하세요.")
    for photo in draft.get("photos", []):
        if not photo.get("file"):
            continue
        file = (path.parent / photo.pop("file")).resolve()
        if not file.is_relative_to(path.parent.resolve()):
            raise ValueError("사진은 원고 폴더 또는 그 하위에 두세요.")
        mime = {".jpg":"jpeg", ".jpeg":"jpeg", ".png":"png", ".gif":"gif", ".webp":"webp", ".bmp":"bmp"}.get(file.suffix.lower())
        if not mime or file.stat().st_size > 20*1024*1024:
            raise ValueError(f"사진 형식 또는 크기 확인 필요 {file.name}")
        photo["src"] = f"data:image/{mime};base64," + base64.b64encode(file.read_bytes()).decode("ascii")
    return draft


def build(drafts, rules=None, *, live=False):
    content = json.dumps(drafts, ensure_ascii=False).replace("<", r"\u003c").replace(">", r"\u003e")
    html = (ASSETS/"writer.html").read_text("utf-8")
    cfg = json.dumps(rules or {}, ensure_ascii=False).replace("<", r"\u003c")
    if live:
        html = html.replace("script-src 'unsafe-inline'", "script-src 'self' 'unsafe-inline'")
    extra = '<script src="writer-options.js"></script>' if live else ''
    html = html.replace("<!-- RULES -->", '<script>window.blogRules='+cfg+';</script>'+extra)
    html = html.replace("/* STYLE */", (ASSETS/"writer.css").read_text("utf-8"))
    html = html.replace("/* SCRIPT */", (ASSETS/"writer.js").read_text("utf-8"))
    return html.replace("<!-- DRAFTS -->", content)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="오프라인 기사 작성기를 만듭니다.")
    parser.add_argument("output", type=Path)
    parser.add_argument("draft", type=Path, nargs="*")
    args = parser.parse_args()
    if args.output.suffix.lower() != ".html":
        parser.error("출력 파일은 .html 확장자로 지정하세요.")
    args.output.write_text(build([load_draft(p) for p in args.draft]), encoding="utf-8")
