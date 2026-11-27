"""Import Markdown into SQLite document, parent and child records."""
import argparse
import hashlib
import re
import sqlite3
from pathlib import Path

from settings import DB_PATH
from splitmarkdown import split_by_heading


def split_children(body, limit=300):
    if limit <= 0:
        raise ValueError('limit must be positive')
    units = []
    for paragraph in re.split(r'\n\s*\n', body):
        paragraph = paragraph.strip()
        if not paragraph:
            continue
        if paragraph.lower().startswith('<table'):
            units.append(paragraph)
            continue
        for sentence in re.split(r'(?<=[。！？])', paragraph):
            units.extend(sentence[i:i+limit] for i in range(0, len(sentence), limit))
    chunks, current = [], ''
    for unit in units:
        if current and len(current)+2+len(unit) > limit:
            chunks.append(current)
            current = ''
        current = current+'\n\n'+unit if current else unit
    if current:
        chunks.append(current)
    return chunks


def ensure_schema(conn):
    conn.execute('PRAGMA foreign_keys = ON')
    conn.execute('''CREATE TABLE IF NOT EXISTS documents (
        id INTEGER PRIMARY KEY, filename TEXT NOT NULL, source_path TEXT NOT NULL,
        content_hash TEXT NOT NULL UNIQUE)''')
    conn.execute('''CREATE TABLE IF NOT EXISTS parent_chunks (
        id INTEGER PRIMARY KEY, document_id INTEGER REFERENCES documents(id),
        title TEXT NOT NULL, content TEXT NOT NULL, line_start INTEGER, line_end INTEGER)''')
    columns = {r[1] for r in conn.execute('PRAGMA table_info(parent_chunks)')}
    for name, definition in [('document_id', 'INTEGER REFERENCES documents(id)'),
                             ('line_start', 'INTEGER'), ('line_end', 'INTEGER')]:
        if name not in columns:
            conn.execute(f'ALTER TABLE parent_chunks ADD COLUMN {name} {definition}')
    conn.execute('''CREATE TABLE IF NOT EXISTS child_chunks (
        id INTEGER PRIMARY KEY, parent_id INTEGER NOT NULL REFERENCES parent_chunks(id),
        position INTEGER NOT NULL, content TEXT NOT NULL)''')
    conn.execute('CREATE INDEX IF NOT EXISTS idx_child_parent_position ON child_chunks(parent_id, position)')
    conn.commit()


def import_document(source, db_path=DB_PATH, limit=300):
    source, db_path = Path(source).resolve(), Path(db_path).resolve()
    raw = source.read_bytes()
    blocks = [b for b in split_by_heading(raw.decode('utf-8')) if b['text'].strip()]
    if not blocks:
        raise ValueError('文件没有可导入的内容')
    digest = hashlib.sha256(raw).hexdigest()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    try:
        ensure_schema(conn)
        with conn:
            conn.execute('''INSERT INTO documents(filename,source_path,content_hash)
                VALUES(?,?,?) ON CONFLICT(content_hash) DO NOTHING''',
                (source.name, str(source), digest))
            document_id = conn.execute('SELECT id FROM documents WHERE content_hash=?', (digest,)).fetchone()[0]
            conn.execute('UPDATE documents SET filename=?,source_path=? WHERE id=?',
                         (source.name, str(source), document_id))
            count = conn.execute('SELECT count(*) FROM parent_chunks WHERE document_id=?', (document_id,)).fetchone()[0]
            if count:
                return dict(document_id=document_id, parents=count, children=0, status='already_imported')
            # Attach pre-existing tutorial imports without deleting or duplicating their rows.
            legacy = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='report_imports'").fetchone()
            legacy = legacy and conn.execute('SELECT 1 FROM report_imports WHERE source_path=?', (str(source),)).fetchone()
            if legacy:
                assigned = set()
                for block in blocks:
                    candidates = conn.execute('SELECT id FROM parent_chunks WHERE document_id IS NULL AND content=? ORDER BY id',
                                              (block['text'].strip(),)).fetchall()
                    candidate = next((r[0] for r in candidates if r[0] not in assigned), None)
                    if candidate is None:
                        raise ValueError('旧导入记录与当前文件不一致，请用 --db 指定新数据库导入，保留旧数据')
                    assigned.add(candidate)
                    conn.execute('UPDATE parent_chunks SET document_id=?,line_start=?,line_end=? WHERE id=?',
                                 (document_id, block['start_line'], block['end_line'], candidate))
                return dict(document_id=document_id, parents=len(assigned), children=0, status='legacy_linked')
            children_count = oversized = 0
            for block in blocks:
                parent_text = block['text'].strip()
                lines = parent_text.splitlines()
                title, body = lines[0].lstrip('#').strip(), '\n'.join(lines[1:]).strip()
                parent_id = conn.execute('''INSERT INTO parent_chunks(document_id,title,content,line_start,line_end)
                    VALUES(?,?,?,?,?)''', (document_id, title, parent_text, block['start_line'], block['end_line'])).lastrowid
                for position, content in enumerate(split_children(body or title, limit), 1):
                    conn.execute('INSERT INTO child_chunks(parent_id,position,content) VALUES(?,?,?)', (parent_id, position, content))
                    children_count += 1
                    oversized += len(content) > limit
            return dict(document_id=document_id, parents=len(blocks), children=children_count,
                        oversized=oversized, status='imported')
    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='Markdown source file')
    parser.add_argument('--db', type=Path, default=DB_PATH)
    parser.add_argument('--chunk-chars', type=int, default=300)
    args = parser.parse_args()
    print(import_document(args.source, args.db, args.chunk_chars))


if __name__ == '__main__':
    main()
