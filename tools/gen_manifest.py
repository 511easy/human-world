"""扫描本机所有音视频文件，生成 assets-offline.md 清单。

只读，不删不改任何文件。产出一份 Markdown：
  · 按目录分组
  · 每个文件：大小、时长、分辨率、生成时间、sha256 前 12 位
  · 成片（out/ 等）与中间产物（.build/ 等）分开列，中间产物只汇总

跑：
    python tools/gen_manifest.py
"""
import hashlib
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_MD = os.path.join(ROOT, 'assets-offline.md')

EXTS = {
    '.mp4': 'video', '.m4v': 'video', '.mov': 'video', '.mkv': 'video',
    '.avi': 'video', '.wmv': 'video', '.flv': 'video', '.webm': 'video',
    '.mpg': 'video', '.mpeg': 'video', '.ogv': 'video', '.ts': 'video',
    '.m2ts': 'video', '.mts': 'video', '.3gp': 'video', '.rmvb': 'video',
    '.mp3': 'audio', '.m4a': 'audio', '.aac': 'audio', '.flac': 'audio',
    '.ogg': 'audio', '.opus': 'audio', '.wav': 'audio',
}

SKIP_DIRS = {'.git', '.venv', 'venv', 'node_modules', '__pycache__'}


def probe(path):
    """用 ffprobe 读时长/分辨率/编码。读不到返回空 dict，不抛异常。"""
    cmd = ['ffprobe', '-v', 'error', '-print_format', 'json',
           '-show_format', '-show_streams', path]
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=30)
        if r.returncode != 0:
            return {}
        d = json.loads(r.stdout)
    except Exception:
        return {}
    fmt = d.get('format', {})
    out = {'duration': None, 'w': None, 'h': None, 'vcodec': None,
           'fps': None, 'frames': None, 'acodec': None}
    try:
        out['duration'] = float(fmt['duration'])
    except (KeyError, TypeError, ValueError):
        pass
    for s in d.get('streams', []):
        if s.get('codec_type') == 'video' and out['w'] is None:
            out['w'] = s.get('width')
            out['h'] = s.get('height')
            out['vcodec'] = s.get('codec_name')
            fr = s.get('avg_frame_rate') or s.get('r_frame_rate') or ''
            if '/' in fr:
                a, b = fr.split('/')
                if float(b):
                    out['fps'] = float(a) / float(b)
            try:
                out['frames'] = int(s.get('nb_frames'))
            except (TypeError, ValueError):
                pass
        elif s.get('codec_type') == 'audio' and out['acodec'] is None:
            out['acodec'] = s.get('codec_name')
    return out


def sha12(path):
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()[:12]


def fsize(n):
    for u in ('B', 'KB', 'MB', 'GB'):
        if n < 1024 or u == 'GB':
            return f'{n:.0f} {u}' if u == 'B' else f'{n:.1f} {u}'
        n /= 1024.0


def fdur(s):
    if s is None:
        return '—'
    if s >= 60:
        return f'{int(s // 60)}:{s % 60:04.1f}'
    return f'{s:.1f}s'


def ftime(p):
    st = os.stat(p)
    try:
        # Linux 上 st_birthtime 不存在，用 mtime 代表"这份文件落盘的时间"
        t = st.st_birthtime
    except AttributeError:
        t = st.st_mtime
    import datetime
    return datetime.datetime.fromtimestamp(t).strftime('%Y-%m-%d %H:%M')


def collect():
    rows = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fn in filenames:
            ext = os.path.splitext(fn)[1].lower()
            if ext not in EXTS:
                continue
            full = os.path.join(dirpath, fn)
            rel = os.path.relpath(full, ROOT)
            size = os.path.getsize(full)
            rows.append(dict(rel=rel, full=full, size=size,
                             kind=EXTS[ext], ext=ext))
    return rows


def is_intermediate(rel):
    parts = rel.split(os.sep)
    return any(p.startswith('.build') for p in parts) or parts[0] == '.build'


VIDEO_EXTS_GIT = (
    '.mp4', '.m4v', '.mov', '.mkv', '.avi', '.wmv', '.flv', '.webm',
    '.mpg', '.mpeg', '.ogv', '.ts', '.m2ts', '.mts', '.3gp', '.rmvb',
    '.mp3', '.m4a', '.aac', '.flac', '.ogg', '.opus', '.wav',
)

# 由 main() 填：Git 历史中出现过的音视频路径
GIT_HIST = set()


def git_history_paths():
    """Git 历史里出现过的所有音视频路径（加入过、后来又删掉的也算）。

    为什么不用 `git ls-files`：那只反映**当前**索引，一旦 `git rm --cached`
    移出，清单第四节就空了 —— 那恰恰是最需要记下来的一段。
    """
    try:
        r = subprocess.run(
            ['git', 'log', '--all', '--pretty=format:', '--name-only',
             '--diff-filter=A'],
            cwd=ROOT, capture_output=True, text=True, timeout=120)
        cand = set(r.stdout.splitlines())
        r2 = subprocess.run(['git', 'ls-files'], cwd=ROOT,
                            capture_output=True, text=True, timeout=60)
        cand |= set(r2.stdout.splitlines())
    except Exception:
        return []
    out = []
    for p in cand:
        p = p.strip()
        if not p:
            continue
        if os.path.splitext(p)[1].lower() in VIDEO_EXTS_GIT:
            out.append(p)
    return sorted(out)


def main():
    global GIT_HIST
    rows = collect()
    rows.sort(key=lambda r: r['rel'])
    GIT_HIST = set(git_history_paths())
    print(f'找到 {len(rows)} 个音视频文件（Git 历史中出现过 '
          f'{len(GIT_HIST)} 个），开始探测…', flush=True)

    tracked = set()
    try:
        r = subprocess.run(['git', 'ls-files'], cwd=ROOT,
                           capture_output=True, text=True)
        tracked = set(r.stdout.splitlines())
    except Exception:
        pass

    for i, r in enumerate(rows):
        info = probe(r['full'])
        r.update(info)
        r['sha'] = sha12(r['full'])
        r['tracked'] = r['rel'] in tracked
        if (i + 1) % 40 == 0:
            print(f'  {i + 1}/{len(rows)}', flush=True)

    finals = [r for r in rows if not is_intermediate(r['rel'])]
    mids = [r for r in rows if is_intermediate(r['rel'])]

    lines = []
    A = lines.append
    A('# 未入库的音视频文件清单')
    A('')
    A('本仓库自 2026-12-16 起**不再把任何音视频文件放进 Git**（见 `.gitignore`）。')
    A('视频是可再生的派生产物，且单个成片就有几十 MB —— 仓库 `.git` 因此涨到约 1.8 GB。')
    A('')
    A('这份文件是那些**留在本机、不进仓库**的文件的台账，用于回答：')
    A('哪个目录下有哪些片子、多大、多长、什么时候生成的、是不是还在磁盘上。')
    A('')
    A('> 生成方式：`tools/gen_manifest.py` 扫描本机后自动写成，')
    A('> 大小/时长用 `ffprobe` 读出，哈希用 `sha256sum` 前 12 位。')
    A('> 重新生成请跑 `python tools/gen_manifest.py`，不要手改。')
    A('')
    A('## 一、总览')
    A('')
    tot = sum(r['size'] for r in rows)
    A(f'- 文件总数：**{len(rows)}**（成片与素材 {len(finals)}，中间产物 {len(mids)}）')
    A(f'- 占用空间：**{fsize(tot)}**（成片与素材 {fsize(sum(r["size"] for r in finals))}，'
      f'中间产物 {fsize(sum(r["size"] for r in mids))}）')
    A(f'- 仍在 Git 索引中的：**{sum(1 for r in rows if r["tracked"])}** 个'
      f'（Git 历史中出现过的：{len(GIT_HIST)} 个，见第四节）')
    A('')
    A('按目录：')
    A('')
    A('| 目录 | 文件数 | 占用 | 类型 |')
    A('|---|---:|---:|---|')
    bydir = {}
    for r in rows:
        d = os.path.dirname(r['rel']) or '.'
        e = bydir.setdefault(d, [0, 0])
        e[0] += 1
        e[1] += r['size']
    for d in sorted(bydir):
        n, s = bydir[d]
        tag = '中间产物' if is_intermediate(d + '/x') else '成片/素材'
        A(f'| `{d}/` | {n} | {fsize(s)} | {tag} |')
    A('')
    A('---')
    A('')
    A('## 二、成片与素材（逐个列出）')
    A('')
    A('这些是真正需要人找得到的文件，信息最全。')
    A('')

    def table(items, with_sha=True):
        if not with_sha:
            A('| 文件 | 大小 | 时长 | 分辨率 | 音轨 | 生成时间 |')
            A('|---|---:|---:|---|---|---|')
        else:
            A('| 文件 | 大小 | 时长 | 分辨率 | 帧 | 音轨 | 生成时间 | 曾入库 | sha256 |')
            A('|---|---:|---:|---|---:|---|---|---|---|')
        for r in items:
            res = f'{r["w"]}×{r["h"]}' if r.get('w') else '—'
            aud = r.get('acodec') or '**无**'
            if with_sha:
                fr = f'{r["frames"]}' if r.get('frames') else '—'
                gh = '是' if r['rel'] in GIT_HIST else '否'
                A(f'| `{os.path.basename(r["rel"])}` | {fsize(r["size"])} | '
                  f'{fdur(r.get("duration"))} | {res} | {fr} | {aud} | '
                  f'{ftime(r["full"])} | {gh} | `{r["sha"]}` |')
            else:
                A(f'| `{os.path.basename(r["rel"])}` | {fsize(r["size"])} | '
                  f'{fdur(r.get("duration"))} | {res} | {aud} | {ftime(r["full"])} |')

    cur = None
    for r in finals:
        d = os.path.dirname(r['rel'])
        if d != cur:
            cur = d
            A(f'### `{d}/`')
            A('')
            items = [x for x in finals if os.path.dirname(x['rel']) == d]
            table(items)
            A('')

    A('---')
    A('')
    A('## 三、中间产物（按目录汇总）')
    A('')
    A('`.build/` 下的是逐帧图、分段视频之类，**可以随时用脚本重出**。')
    A('这里只记目录级的账，不逐个列 —— 重出流程在各自源码的 docstring 里。')
    A('')
    A('| 目录 | 文件数 | 占用 | 单个时长 | 说明 |')
    A('|---|---:|---:|---|---|')
    for d in sorted(bydir):
        if not is_intermediate(d + '/x'):
            continue
        items = [r for r in mids if os.path.dirname(r['rel']) == d]
        if not items:
            continue
        durs = {fdur(r.get('duration')) for r in items}
        span = list(durs)[0] if len(durs) == 1 else f'{min(durs)}–{max(durs)}'
        A(f'| `{d}/` | {len(items)} | {fsize(sum(r["size"] for r in items))} | '
          f'{span} | 分段/中间帧 |')
    A('')

    A('---')
    A('')
    A('## 四、曾经入库的音视频文件')
    A('')
    A('下面这些路径**在 Git 历史里出现过**（含已从索引移除的）。')
    A('从索引移除用的是 `git rm --cached`，**磁盘文件一个都没删**。')
    A('`git log` 里仍能看到历史版本 —— 要从历史里彻底抹掉需要重写历史')
    A('（`git filter-repo`），本次没做：历史里已有的体积不会因为')
    A('新增 `.gitignore` 而变小，那属于一次性重写，风险另论。')
    A('')
    hist = git_history_paths()
    on_disk = {r['rel']: r for r in rows}
    for p in hist:
        if p in on_disk:
            r = on_disk[p]
            A(f'- `{p}` — {fsize(r["size"])} / {fdur(r.get("duration"))}'
              f' — **仍在磁盘**（sha256 `{r["sha"]}`）')
        else:
            A(f'- `{p}` — **本机已无此文件**（仅存于 Git 历史）')
    A('')
    A('---')
    A('')
    A('## 五、恢复办法')
    A('')
    A('需要让某个片子重新入库时：')
    A('')
    A('```bash')
    A('# 单个文件强制加入（.gitignore 会被 -f 覆盖）')
    A('git add -f "71-全球疆域演变-16x9/out/全球疆域演变-16x9-满幅长版.mp4"')
    A('')
    A('# 若确认某类文件要长期入库，从 .gitignore 里删掉对应后缀')
    A('```')
    A('')
    A('重新生成这份台账：')
    A('')
    A('```bash')
    A('source .venv/bin/activate && python tools/gen_manifest.py')
    A('```')
    A('')

    with open(OUT_MD, 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(lines) + '\n')

    print(f'\n写入 {OUT_MD}')
    print(f'  {os.path.getsize(OUT_MD)} 字节, {len(lines)} 行')
    print(f'  成片 {len(finals)} 个 / 中间产物 {len(mids)} 个')


if __name__ == '__main__':
    main()
