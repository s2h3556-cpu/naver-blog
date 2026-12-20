"""Open the writer prefilled with source metadata from a public article."""
import sys
import tkinter as tk
import webbrowser
from datetime import datetime
from pathlib import Path
from tkinter import messagebox, simpledialog

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "skills/naver-news-writing/scripts"))
sys.dont_write_bytecode = True


def prepare(url, folder):
    from build import build
    import blog_settings as cfg
    if url.strip():
        from collect import collect
        data = collect(url.strip())
        data.update(label="새 기사 · " + data["media"], origin="report", body="", title="")
    else:
        data = dict(label="직접 작성", origin="original", body="", title="")
    folder.mkdir(exist_ok=True)
    filename = folder / (datetime.now().strftime("%Y%m%d-%H%M%S-%f") + ".html")
    with filename.open("x", encoding="utf-8") as fp:
        fp.write(build([data],rules=cfg.visual(cfg.load())))
    return filename


def main():
    root = tk.Tk()
    root.withdraw()
    url = simpledialog.askstring("승훈's 놀이터 · 새 기사", "직접 작성하려면 주소를 비우고 확인을 누르세요.\n외신 기사는 주소를 입력하면 사진과 출처 후보를 찾습니다.", parent=root)
    if url is None:
        root.destroy()
        return
    try:
        file = prepare(url, ROOT / "원고")
        if not webbrowser.open(file.as_uri(), new=2):
            messagebox.showinfo("기사 작성기", f"파일을 열어 주세요.\n{file}")
    except ImportError:
        messagebox.showerror("도구 확인", "프로젝트의 skills 폴더와 Python 패키지 requests, beautifulsoup4를 확인하세요.")
    except Exception as error:
        messagebox.showerror("원문 확인 필요", f"원문을 불러오지 못했습니다. 기사작성기.html의 사진·출처 탭에서 직접 입력할 수 있습니다.\n\n{error}")
    finally:
        root.destroy()


if __name__ == "__main__":
    main()
