import sqlite3
import tempfile
import unittest
from pathlib import Path

from import_report import import_document, ensure_schema, split_children
from rag import active_document_ids, collect_contexts, reference_labels
from splitmarkdown import split_by_heading


class CoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.source = self.root/'demo.md'
        self.db = self.root/'knowledge.db'
        self.source.write_text('## 能源管理\n\n甲。\n\n乙。\n\n丙。\n\n## 用水\n\n节水。', encoding='utf-8')

    def tearDown(self):
        self.tmp.cleanup()

    def test_h2_boundaries_and_line_numbers(self):
        text = '## 标题\n\n### 子标题\n正文\n```\n## 代码不是标题\n```\n## 另一标题\n末尾'
        blocks = split_by_heading(text)
        self.assertEqual(len(blocks),2)
        self.assertEqual((blocks[0]['start_line'],blocks[0]['end_line']),(1,7))
        self.assertEqual(blocks[1]['start_line'],8)

    def test_sentence_fallback_and_table_preservation(self):
        self.assertEqual(split_children('甲乙丙丁戊',2),['甲乙','丙丁','戊'])
        table = '<table><tr><td>'+('甲'*50)+'</td></tr></table>'
        self.assertEqual(split_children(table,10),[table])

    def test_fresh_import_idempotent(self):
        result = import_document(self.source,self.db,3)
        again = import_document(self.source,self.db,3)
        self.assertEqual(result['parents'],2)
        self.assertEqual(again['status'],'already_imported')
        with sqlite3.connect(self.db) as conn:
            self.assertEqual(conn.execute('SELECT count(*) FROM documents').fetchone()[0],1)
            self.assertFalse(conn.execute('PRAGMA foreign_key_check').fetchall())
            self.assertTrue(conn.execute('SELECT document_id FROM parent_chunks').fetchall())

    def test_changed_source_new_version(self):
        old = import_document(self.source,self.db)
        self.source.write_text('## 新版\n\n更新内容。',encoding='utf-8')
        new = import_document(self.source,self.db)
        self.assertNotEqual(old['document_id'],new['document_id'])
        with sqlite3.connect(self.db) as conn:
            self.assertEqual(active_document_ids(conn),[new['document_id']])
            self.assertEqual(conn.execute('SELECT count(*) FROM documents').fetchone()[0],2)

    def test_neighbors_merge_only_inside_parent(self):
        import_document(self.source,self.db,3)
        with sqlite3.connect(self.db) as conn:
            keys = [r[0] for r in conn.execute('SELECT id FROM child_chunks WHERE parent_id=1 ORDER BY position')]
            contexts = collect_contexts(conn,keys[:2])
        self.assertEqual(len(contexts),1)
        self.assertEqual(contexts[0]['child_ids'],keys)
        self.assertNotIn('节水',contexts[0]['content'])

    def test_legacy_attach_preserves_ids_and_excludes_example(self):
        conn = sqlite3.connect(self.db)
        conn.execute('CREATE TABLE parent_chunks(id INTEGER PRIMARY KEY,title TEXT NOT NULL,content TEXT NOT NULL)')
        conn.execute('CREATE TABLE child_chunks(id INTEGER PRIMARY KEY,parent_id INTEGER NOT NULL,position INTEGER NOT NULL,content TEXT NOT NULL)')
        conn.execute('CREATE TABLE report_imports(source_path TEXT PRIMARY KEY)')
        conn.execute("INSERT INTO parent_chunks VALUES(1,'示例','手写示例')")
        blocks=split_by_heading(self.source.read_text())
        for i,b in enumerate(blocks,2):
            conn.execute('INSERT INTO parent_chunks VALUES(?,?,?)',(i,'旧标题',b['text'].strip()))
        conn.execute('INSERT INTO report_imports VALUES(?)',(str(self.source.resolve()),))
        conn.commit();conn.close()
        result=import_document(self.source,self.db)
        self.assertEqual(result['status'],'legacy_linked')
        with sqlite3.connect(self.db) as conn:
            self.assertEqual(conn.execute('SELECT id FROM parent_chunks ORDER BY id').fetchall(),[(1,),(2,),(3,)])
            self.assertIsNone(conn.execute('SELECT document_id FROM parent_chunks WHERE id=1').fetchone()[0])

    def test_failed_legacy_link_rolls_back(self):
        conn=sqlite3.connect(self.db);ensure_schema(conn)
        conn.execute('CREATE TABLE report_imports(source_path TEXT PRIMARY KEY)')
        conn.execute('INSERT INTO report_imports VALUES(?)',(str(self.source.resolve()),))
        conn.commit();conn.close()
        with self.assertRaises(ValueError):
            import_document(self.source,self.db)
        with sqlite3.connect(self.db) as conn:
            self.assertEqual(conn.execute('SELECT count(*) FROM documents').fetchone()[0],0)

    def test_citation_whitespace(self):
        self.assertEqual(reference_labels('甲[资料 1]乙[ 资料2 ]丙[资料1]'),['资料1','资料2'])


if __name__=='__main__':
    unittest.main()
