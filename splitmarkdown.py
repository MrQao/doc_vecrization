"""Small, inspectable Markdown splitters. No model or network calls."""
import argparse
from pathlib import Path


def split_raw_blocks(text):
    lines = text.splitlines()
    blocks, current, start = [], [], None
    for number, line in enumerate(lines, start=1):
        if line.strip():
            if start is None:
                start = number
            current.append(line)
        elif current:
            blocks.append(dict(id=len(blocks)+1, start_line=start,
                               end_line=number-1, text='\n'.join(current)))
            current, start = [], None
    if current:
        blocks.append(dict(id=len(blocks)+1, start_line=start,
                           end_line=len(lines), text='\n'.join(current)))
    return blocks


def split_by_heading(text):
    """Split on exact H2 headings, outside fenced code. Preserve source lines."""
    lines = text.splitlines()
    blocks, current, start, fence = [], [], 1, None
    for number, line in enumerate(lines, start=1):
        stripped = line.lstrip()
        if stripped.startswith(('```', '~~~')):
            marker = stripped[0]
            if fence is None:
                fence = marker
            elif fence == marker:
                fence = None
        if fence is None and line.startswith('## ') and current:
            blocks.append(dict(id=len(blocks)+1, start_line=start,
                               end_line=number-1, text='\n'.join(current)))
            current, start = [], number
        current.append(line)
    if current:
        blocks.append(dict(id=len(blocks)+1, start_line=start,
                           end_line=len(lines), text='\n'.join(current)))
    return blocks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('--mode', choices=['heading', 'paragraph'], default='heading')
    parser.add_argument('--limit', type=int, default=5, help='Number of blocks to print; 0 prints all')
    args = parser.parse_args()
    splitter = split_by_heading if args.mode == 'heading' else split_raw_blocks
    blocks = splitter(args.source.read_text(encoding='utf-8'))
    print(f'原始块数：{len(blocks)}')
    for block in blocks[:args.limit or None]:
        print(f"\n块 {block['id']} | 第 {block['start_line']}—{block['end_line']} 行")
        print(block['text'])


if __name__ == '__main__':
    main()
