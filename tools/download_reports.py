"""Download and validate public Chinese reports from CNINFO."""
import concurrent.futures as cf
import csv
import hashlib
import json
import pathlib
import re
import subprocess
import time
import urllib.parse

ROOT = pathlib.Path(__file__).resolve().parents[1] / 'output' / 'reports_100'
ROOT.mkdir(parents=True, exist_ok=True)

def curl(url, target, data=None):
    cmd = ['curl', '-fLsS', '--retry', '1', '--connect-timeout', '20', '--max-time', '600',
           '-H', 'User-Agent: Mozilla/5.0', '-H', 'Referer: https://www.cninfo.com.cn/', url, '-o', str(target)]
    if data:
        cmd += ['--data', urllib.parse.urlencode(data)]
    subprocess.run(cmd, check=True, capture_output=True, timeout=1250)

def discover(kind, wanted):
    found, companies = [], set()
    for page in range(1, 16):
        params = dict(pageNum=page, pageSize=30, column='szse', tabName='fulltext',
                      seDate='2025-01-01~2025-06-30', isHLtitle='true')
        if kind == 'annual':
            params['category'] = 'category_ndbg_szsh'
        else:
            params['searchkey'] = '可持续发展报告'
        cache = ROOT / f'.query_{kind}_{page}.json'
        curl('https://www.cninfo.com.cn/new/hisAnnouncement/query', cache, params)
        items = json.loads(cache.read_text()).get('announcements') or []
        for item in items:
            title = re.sub('<[^>]*>', '', item['announcementTitle'])
            if '2024' not in title or any(x in title for x in ['摘要', '英文', '取消', '鉴证', '核查', '编制', '审议', '说明', '制度']):
                continue
            if kind == 'annual' and '年度报告' not in title:
                continue
            if kind != 'annual' and '可持续发展报告' not in title:
                continue
            if item['secCode'] in companies:
                continue
            companies.add(item['secCode'])
            item.update(kind=kind, title=title)
            found.append(item)
        cache.unlink()
        print(f'discovery {kind}: page {page}, candidates {len(found)}', flush=True)
        if len(found) >= wanted or not items:
            break
        time.sleep(.25)
    return found

def download(item):
    folder = ROOT / ('年报' if item['kind'] == 'annual' else '可持续发展报告')
    folder.mkdir(exist_ok=True)
    name = re.sub(r'[/\\:*?"<>|]', '_', f"{item['secCode']}_{item['secName']}_{item['title']}.pdf")
    path = folder / name
    url = 'https://static.cninfo.com.cn/' + item['adjunctUrl']
    try:
        if not path.exists():
            curl(url, path.with_suffix('.part'))
            path.with_suffix('.part').rename(path)
        content = path.read_bytes()
        if not content.startswith(b'%PDF-'):
            raise ValueError('not PDF')
        info = subprocess.run(['pdfinfo', str(path)], capture_output=True, text=True, timeout=60, check=True).stdout
        pages = int(re.search(r'^Pages:\s+(\d+)', info, re.M).group(1))
        if pages < 15:
            raise ValueError(f'too short: {pages}')
        image_count = len(re.findall(rb'/Subtype\s*/Image\b', content))
        return dict(company=item['secName'], code=item['secCode'], year=2024,
                    type='年报' if item['kind']=='annual' else '可持续发展报告', title=item['title'],
                    pages=pages, embedded_images=image_count, bytes=len(content),
                    sha256=hashlib.sha256(content).hexdigest(), source_url=url, file=str(path.relative_to(ROOT)))
    except Exception as exc:
        path.unlink(missing_ok=True)
        path.with_suffix('.part').unlink(missing_ok=True)
        print(f"failed {item['secName']}: {str(exc)[:160]}", flush=True)

def main():
    annual = discover('annual', 85)
    esg = discover('esg', 65)
    rows, hashes = [], set()
    for candidates, quota in [(esg, 20), (annual, 100)]:
        for start in range(0, len(candidates), 12):
            remaining = quota - len(rows)
            if remaining <= 0:
                break
            batch = candidates[start:start+min(12, remaining)]
            with cf.ThreadPoolExecutor(max_workers=12) as pool:
                for row in pool.map(download, batch):
                    if row and row['sha256'] not in hashes:
                        hashes.add(row['sha256'])
                        rows.append(row)
                        print(f"OK {len(rows)}/100 {row['company']} {row['type']} {row['pages']}p {row['embedded_images']} images", flush=True)
            (ROOT/'manifest.json').write_text(json.dumps(rows, ensure_ascii=False, indent=2))
    if rows:
        with (ROOT/'来源清单.csv').open('w', encoding='utf-8-sig', newline='') as f:
            writer=csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader(); writer.writerows(rows)
    total=sum(r['bytes'] for r in rows)
    summary={'count':len(rows), 'bytes':total, 'pages':sum(r['pages'] for r in rows),
             'types':{t:sum(r['type']==t for r in rows) for t in ['年报','可持续发展报告']},
             'with_embedded_images':sum(r['embedded_images']>0 for r in rows)}
    (ROOT/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
    print(json.dumps(summary,ensure_ascii=False),flush=True)
    if len(rows)!=100:
        raise SystemExit('Need more valid reports')

if __name__ == '__main__':
    main()
