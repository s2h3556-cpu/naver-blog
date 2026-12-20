"""Optional offline handoff of duplicate checks and web links, never credentials."""
from contextlib import closing
from datetime import datetime
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

import newsroom as news


def export(database, archive, page, web_task, *, snapshot=False):
    links = dict(pc_task_id='', web_page=page, web_task_id=web_task)
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        with closing(sqlite3.connect(database.resolve().as_uri()+'?mode=ro', uri=True)) as src, \
                closing(news.connect(work)) as dst, dst:
            src.execute('BEGIN')
            if not snapshot and src.execute("SELECT 1 FROM articles WHERE status IN ('ready','submitting')").fetchone():
                raise ValueError("편집 또는 발행 확인 중인 원고가 있습니다. 처리 후 다시 실행하세요.")
            if not snapshot and src.execute('SELECT 1 FROM pc_worker WHERE owner IS NOT NULL AND expires > ?',
                           (news.clock(),)).fetchone():
                raise ValueError("작업이 진행 중입니다. 끝난 뒤 다시 실행하세요.")
            dst.executemany('INSERT INTO articles VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
                src.execute("""SELECT id,event,angle,fact,url,title,category,claim,status,created,updated,post
                               FROM articles WHERE status='published' AND post IS NOT NULL"""))
            dst.executemany('INSERT INTO editorial(article_id,origin,series,question) VALUES (?,?,?,?)',
                src.execute("""SELECT article_id,origin,series,question FROM editorial
                               JOIN articles ON id=article_id WHERE status='published' AND post IS NOT NULL"""))
            dst.executemany('INSERT INTO web_drafts VALUES (?,?)',
                src.execute("""SELECT article_id,draft_id FROM web_drafts
                               JOIN articles ON id=article_id WHERE status='published' AND post IS NOT NULL"""))
            count = dst.execute('SELECT count(*) FROM articles').fetchone()[0]
        archive.parent.mkdir(parents=True,exist_ok=True)
        with ZipFile(archive,'x',compression=ZIP_DEFLATED) as out:
            out.write(work/'news.sqlite3','원고/news.sqlite3')
            out.writestr('connections.local.json',json.dumps(links,indent=2)+'\n')
        return count


if __name__ == '__main__':
    name = datetime.now().strftime('naver-local-%Y%m%d-%H%M%S.zip')
    archive = news.ROOT / '기기이전' / name
    try:
        n = export(news.OUT/'news.sqlite3',archive,news.WEB_PAGE,news.cfg.WEB_ID)
        print('발행 기록',n,'건 · 비공개로 보관하세요.',archive)
    except (OSError,ValueError,sqlite3.Error) as exc:
        raise SystemExit(str(exc))
