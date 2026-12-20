"""New installation, first-use safety and offline transfer checks."""
import contextlib
import json
from pathlib import Path
from shutil import copytree
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import blog_settings as cfg
import export_local
import newsroom as news
import setup_blog
from test_web_queue import article


class Portable(unittest.TestCase):
    def setUp(self):
        resources = contextlib.ExitStack()
        self.addCleanup(resources.close)
        self.temp = Path(resources.enter_context(tempfile.TemporaryDirectory()))
        self.source = cfg.ROOT
        copytree(self.source/'templates', self.temp/'templates')
        resources.enter_context(patch.object(cfg,'CONFIG',self.temp/cfg.CONFIG.name))
        resources.enter_context(patch.object(cfg,'ROOT',self.temp))
        resources.enter_context(contextlib.redirect_stdout(None))

    def test_setup_preserves_local_state(self):
        setup_blog.initialize()
        options = cfg.load()
        self.assertFalse(options['enabled'])
        self.assertEqual(options,dict(cfg.snapshot(self.temp/'templates'/cfg.CONFIG.name)[0],enabled=False))
        cfg.save(dict(options, publish_gap=49),cfg.revision())
        stats = self.temp/'통계입력.csv'
        stats.write_bytes(b'keep')
        setup_blog.initialize()
        self.assertEqual(cfg.load()['publish_gap'],49)
        self.assertEqual(stats.read_bytes(),b'keep')
        self.assertTrue((self.temp/'writer-options.js').is_file())

    def test_connection_format(self):
        path = self.temp/'connections.local.json'
        self.assertEqual(cfg.read_connections(path),{})
        for value in ({"pc_task_id":"../wrong"}, {"web_page":"https://example.org"}, {"secret":"x"}):
            path.write_text(json.dumps(value))
            with self.assertRaises(ValueError):
                cfg.read_connections(path)
        path.write_text('{"web_page":"page_test","web_task_id":""}')
        self.assertEqual(cfg.read_connections(path)['web_page'],'page_test')

    def test_unconfigured_page_never_matches(self):
        with contextlib.closing(news.connect(self.temp)) as db, patch.object(news,'WEB_PAGE',''):
            with self.assertRaisesRegex(ValueError,'webPage'):
                news.reserve(db,article('sample'),web=True,settings=cfg.DEFAULTS)

    def test_handoff(self):
        source = self.temp/'source'
        target = self.temp/'transfer.zip'
        cfg.save(cfg.DEFAULTS,None)
        with contextlib.closing(news.connect(source)) as db, patch.object(news,'WEB_PAGE','page_test'):
            with db:
                data = dict(article('sample'),query='private')
                news.reserve(db,data,web=True,path=source/'draft.json')
            with self.assertRaises(ValueError):
                export_local.export(source/'news.sqlite3',target,'page_test','')
            self.assertEqual(export_local.export(source/'news.sqlite3',self.temp/'partial.zip',
                                                  'page_test','',snapshot=True),0)
            with db:
                news.change(db,'sample','submitting')
            with db:
                news.change(db,'sample','published','https://blog.naver.com/s2h3556/123')
            self.assertEqual(export_local.export(source/'news.sqlite3',target,'page_test',''),1)
        with ZipFile(target) as pack:
            self.assertEqual(set(pack.namelist()),{'원고/news.sqlite3','connections.local.json'})
            exported = pack.extract('원고/news.sqlite3',self.temp)
        with contextlib.closing(sqlite3.connect(exported)) as db:
            self.assertEqual(db.execute('SELECT query,draft_path FROM editorial').fetchall(),[(None,None)])
            self.assertEqual(db.execute('SELECT * FROM pc_worker').fetchall(),[])
            self.assertEqual(db.execute('SELECT draft_id FROM web_drafts').fetchall(),[('sample',)])

    def test_live_writer(self):
        from playwright.sync_api import sync_playwright
        file = self.temp/'기사작성기.html'
        options = dict(cfg.DEFAULTS,min_images=7)
        file.write_text(news.build([],rules=cfg.visual(cfg.DEFAULTS),live=True),encoding='utf-8')
        (self.temp/'writer-options.js').write_bytes(cfg.writer_data(options))
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel='chrome',headless=True)
            page = browser.new_page(offline=True)
            page.goto(file.as_uri())
            self.assertIn('최소 7장',page.locator('#imageRules').text_content(timeout=3000))
            browser.close()
