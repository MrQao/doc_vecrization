#!/usr/bin/env python3
"""Structure-aware Markdown splitter; Python stdlib only. Source is never executed."""
import argparse
import hashlib
import json
import re
from pathlib import Path


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def split(source, target=1600):
    lines = source.splitlines(keepends=True)
    blocks, headings = [], []
    i = 0
    while i < len(lines):
        if not lines[i].strip():
            i += 1
            continue
        start = i
        line = lines[i].rstrip('\r\n')
        heading = re.match(r'^(#{1,6})\s+(.+)$', line)
        fence = re.match(r'^\s*(`{3,}|~{3,})', line)
        if fence:
            kind = 'code'
            marker = fence.group(1)
            i += 1
            while i < len(lines):
                closing = re.match(r'^\s*' + re.escape(marker[0]) + '{' + str(len(marker)) + r',}\s*$', lines[i])
                i += 1
                if closing:
                    break
        elif heading:
            kind = 'heading'
            level = len(heading.group(1))
            headings = [(n, t) for n, t in headings if n < level]
            headings.append((level, heading.group(2)))
            i += 1
        else:
            kind = ('image' if line.startswith('![') else 'table' if line.startswith('|')
                    else 'list' if re.match(r'^\s*(?:[-*+] |\d+[.)] )', line) else 'paragraph')
            i += 1
            while i < len(lines) and lines[i].strip():
                if re.match(r'^#{1,6}\s|^\s*(`{3,}|~{3,})', lines[i]):
                    break
                i += 1
        text = ''.join(lines[start:i])
        blocks.append(dict(block_id=f'b{len(blocks)+1:04}', kind=kind,
                           heading_path=[t for _, t in headings],
                           line_start=start+1, line_end=i, text=text))
    # Bind standalone example filenames to following code, even if code exceeds target.
    units = []
    for b in blocks:
        if b['kind'] == 'heading':
            continue
        filename = units and len(units[-1]) == 1 and re.fullmatch(
            r'[\w./-]+\.(?:py|md|json|yaml|yml|toml|sh)', units[-1][0]['text'].strip())
        if b['kind'] == 'code' and filename and units[-1][0]['heading_path'] == b['heading_path']:
            units[-1].append(b)
        else:
            units.append([b])
    groups = []
    for unit in units:
        prev = groups[-1] if groups else []
        same = prev and prev[0]['heading_path'] == unit[0]['heading_path']
        special = any(b['kind'] in ('code', 'table', 'image') for b in prev + unit)
        size = sum(len(b['text']) for b in prev + unit)
        if same and not special and size <= target:
            prev.extend(unit)
        else:
            groups.append(unit[:])
    chunks = []
    for group in groups:
        # Include original blank lines so source spans reconstruct exactly.
        start, end = group[0]['line_start'], group[-1]['line_end']
        text = ''.join(lines[start-1:end])
        path = group[0]['heading_path']
        chunks.append(dict(chunk_id=f'c{len(chunks)+1:04}', heading_path=path,
                           block_ids=[b['block_id'] for b in group],
                           kinds=sorted(set(b['kind'] for b in group)),
                           line_start=start, line_end=end, text=text,
                           embedding_text=' > '.join(path)+'\n\n'+text,
                           oversized=len(text)>target))
    return blocks, chunks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('--output', type=Path, default=Path('output/demo'))
    parser.add_argument('--target-chars', type=int, default=1600)
    args = parser.parse_args()
    if args.target_chars <= 0:
        parser.error('--target-chars must be positive')
    source = args.source.read_text(encoding='utf-8')
    blocks, chunks = split(source, args.target_chars)
    out = args.output
    out.mkdir(parents=True, exist_ok=True)
    (out/'source.md').write_text(source, encoding='utf-8')
    meta = dict(source_path=str(args.source.resolve()), version_id=digest(source))
    for name, records in [('blocks', blocks), ('chunks', chunks)]:
        (out/f'{name}.json').write_text(json.dumps(dict(**meta, **{name:records}), ensure_ascii=False, indent=2), encoding='utf-8')
    preview = ['# 自动拆分预览', '', f'结构块：{len(blocks)}；检索内容块：{len(chunks)}。',
               '', '按标题与结构切分；示例文件名与代码绑定；代码和表格保持完整。长度使用字符数，不是 token。图片独立保留，尚未做 OCR 或视觉解析。无语义融合、事实核验或向量生成。', '']
    for c in chunks:
        preview += [f"## {c['chunk_id']} · {' / '.join(c['heading_path'])}", '',
                    f"原文第 {c['line_start']}–{c['line_end']} 行；类型：{', '.join(c['kinds'])}；字符数：{len(c['text'])}；结构块：{', '.join(c['block_ids'])}", '', c['text'], '---', '']
    (out/'preview.md').write_text('\n'.join(preview), encoding='utf-8')
    print(json.dumps(dict(blocks=len(blocks), chunks=len(chunks), output=str(out.resolve())), ensure_ascii=False))

if __name__ == '__main__':
    main()
