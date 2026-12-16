"""导出乐谱：全曲 MIDI + 主题旋律 ABC。

为什么还要单独导出这两样：

  · **MIDI**（`out/破晓征途-全曲.mid`）—— 可以直接拖进任何 DAW 或
    MuseScore / Logic / Cubase，换成真正的管弦音源（Kontakt、BBCSO、
    Orchestral Tools）重出一版。本册用 GM 音源渲染，音色上限就在那里；
    谱子本身的价值高于那版渲染。
  · **ABC**（`out/破晓征途-旋律.abc`）—— `AI音乐模型对比-2026-12.md` 里记着
    YuE2 是**唯一支持"渲染前可编辑 ABC 谱"**的开源模型，可以自己提供乐谱。
    所以这份 ABC 不是给人看的简谱，是能直接喂给模型的输入。

ABC 里只放主题 + 高潮两段旋律与逐小节和弦，不放 20 个声部：
给模型的是"要唱什么"，配器由模型自己决定才有意义。
"""
import os
import subprocess
import sys

from mido import Message, MidiFile, MidiTrack, MetaMessage

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, 'out')
sys.path.insert(0, HERE)

import score as S  # noqa: E402


def write_full_midi(path):
    """全曲 MIDI：一条轨一个声部，GM 程序与声像都写进去。

    18 个旋律声部 + 1 个鼓通道 > MIDI 的 16 通道上限，所以导出时把三对
    **同族声部并到一个通道**（渲染与混音里它们是分开的，不受影响）：

        vln2 → vln1（都是 48 弦乐合奏，声像取中间）
        chO  → chA（52 与 53 都是合唱，合并后按 Aah）
        tba  → tbn（57 与 58 都是铜管低音，合并后按长号）

    这份 MIDI 的用途是"拿到真音源里重出"，合并这三对不影响它能不能用；
    硬要在 16 通道里塞 18 个声部，只会让它变成一份缺声部的谱。
    """
    MERGE = {'vln2': 'vln1', 'chO': 'chA', 'tba': 'tbn'}
    mid = MidiFile(ticks_per_beat=S.TPB, type=1)
    cond = MidiTrack()
    mid.tracks.append(cond)
    cond.append(MetaMessage('set_tempo', tempo=int(round(60_000_000 / S.BPM)), time=0))
    cond.append(MetaMessage('time_signature', numerator=4, denominator=4, time=0))
    cond.append(MetaMessage('track_name', name='PoXiaoZhengTu', time=0))
    cond.append(MetaMessage('text', text='72 BPM, D minor, 90 bars, 300.000s', time=0))
    for s in S.SECTIONS:
        tick = int(round((s[1] - 1) * S.T_BAR))
        cond.append(MetaMessage('marker', text=f'{s[0]} @ {tick / S.TPB * S.BEAT:.3f}s',
                                time=0))
    cond.append(MetaMessage('end_of_track', time=S.N_BARS * S.T_BAR))

    # 先把并轨后的声部算出来
    groups = {}
    for part, p in S.PARTS.items():
        groups.setdefault(MERGE.get(part, part), []).append(part)

    chn = {}
    nxt = 0
    for name, parts in groups.items():
        if S.PARTS[parts[0]].get('drum'):
            chn[name] = 9
            continue
        chn[name] = nxt
        nxt = nxt + 1 if nxt != 8 else 10      # 跳过 9（鼓通道）
    assert nxt <= 16, nxt

    for name, parts in groups.items():
        base = S.PARTS[parts[0]]
        tr = MidiTrack()
        mid.tracks.append(tr)
        ch = chn[name]
        pan = int(round(sum(S.PARTS[p]['pan'] for p in parts) / len(parts)))
        tr.append(MetaMessage('track_name', name=name, time=0))
        tr.append(Message('control_change', channel=ch, control=0, value=0, time=0))
        tr.append(Message('program_change', channel=ch, program=base['gm'], time=0))
        tr.append(Message('control_change', channel=ch, control=10, value=pan, time=0))
        tr.append(Message('control_change', channel=ch, control=7, value=100, time=0))

        ev = []
        for (pp, tick, ctrl, val) in S.dynamics():
            if pp == parts[0]:
                ev.append((tick, 1, Message('control_change', channel=ch,
                                            control=ctrl, value=val)))
        for e in S.EV:
            if MERGE.get(e['part'], e['part']) != name:
                continue
            ev.append((e['tick'], 2, Message('note_on', channel=ch,
                                             note=e['note'], velocity=e['vel'])))
            ev.append((e['tick'] + e['dur'], 3, Message('note_off', channel=ch,
                                                       note=e['note'], velocity=0)))
        ev.sort(key=lambda x: (x[0], x[1]))
        last = 0
        for tick, _p, msg in ev:
            msg.time = max(0, tick - last)
            last = tick
            tr.append(msg)
        end = S.N_BARS * S.T_BAR
        tr.append(MetaMessage('end_of_track', time=max(0, end - last)))

    mid.save(path)
    return path


# ------------------------------------------------------------------ ABC
_ABC_NAME = ['C', '^C', 'D', '^D', 'E', 'F', '^F', 'G', '^G', 'A', '^A', 'B']


def abc_pitch(midi):
    """MIDI -> ABC 音名。ABC 的中央 C 是 C4 = MIDI 60，写作 C。"""
    pc = midi % 12
    name = _ABC_NAME[pc]
    octave = midi // 12 - 1
    if octave >= 5:
        return name.lower() + "'" * (octave - 5)
    if octave == 4:
        return name
    return name + ',' * (4 - octave)


def abc_dur(beats):
    """拍数 -> ABC 时值。ABC 的默认单位是 1/8 音符（L:1/8 时 1 单位 = 半拍）。"""
    # L:1/8 -> 1 单位 = 0.5 拍
    units = beats * 2
    known = {0.5: '/', 1: '', 1.5: '3/', 2: '2', 3: '3', 4: '4',
             5: '5', 6: '6', 8: '8', 12: '12', 16: '16'}
    if units in known:
        return known[units]
    if abs(units - int(units)) < 1e-9:
        return str(int(units))
    return f'{units:g}'


def write_abc(path):
    lines = []
    lines.append('X:1')
    lines.append('T:Po Xiao Zheng Tu (Breaking Dawn March)')
    lines.append('C:original, after the brief in 70-破晓征途-史诗配乐/README.md')
    lines.append('M:4/4')
    lines.append('L:1/8')
    lines.append('Q:1/4=72')
    lines.append('K:Dm')
    lines.append('% 90 bars = 300.000 s.  Bar 1-21 intro, 22-37 theme,')
    lines.append('% 38-42 rise, 43-63 climax, 64-75 fall, 76-90 final.')
    lines.append('%')
    lines.append('% --- harmonic outline, one chord per bar (90 bars) ---')
    # 和弦行：用 "Dm" 这样的标记放在注释里，同时给出一条每小节一个全音符的
    # 内声部（三音），这样模型读到的是"事实上的和声进行"而不只是文字。
    chord_line = []
    for bar in range(1, S.N_BARS + 1):
        ch = S.CH[S.CHORDS[bar]]
        chord_line.append(abc_pitch(ch['mid'][0]) + '8')
    for i in range(0, len(chord_line), 8):
        lines.append(' '.join(chord_line[i:i + 8]))
    lines.append('%')
    lines.append('% chord per bar: ' + ' '.join(
        S.CHORDS[b] for b in range(1, S.N_BARS + 1)))
    lines.append('%')
    lines.append('% --- theme, bars 22-29 (horn) ---')
    _emit_phrase(lines, S.THEME_BARS, 22)
    lines.append('% --- theme, bars 30-37 (violin on top) ---')
    _emit_phrase(lines, S.THEME_BARS, 30)
    lines.append('% --- climax, bars 43-50 (choir + brass) ---')
    _emit_phrase(lines, S.CLIMAX_BARS, 43)
    lines.append('% --- climax, bars 51-58 ---')
    _emit_phrase(lines, S.CLIMAX_BARS, 51)
    lines.append('% --- final, bars 76-83 (full tutti) ---')
    _emit_phrase(lines, S.THEME_BARS, 76)
    text = '\n'.join(lines) + '\n'
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)
    return path


def _emit_phrase(lines, bars, bar0):
    """一小节一行，行首标小节号 —— 便于人对齐，ABC 里 % 是注释。"""
    for i, bnotes in enumerate(bars):
        toks = []
        acc = 0.0
        for beat, dur, name in bnotes:
            # 补齐空拍（旋律里没有休止符，但留个口子更安全）
            if beat > acc + 1e-9:
                toks.append('z' + abc_dur(beat - acc))
            toks.append(abc_pitch(S.m(name)) + abc_dur(dur))
            acc = beat + dur
        if acc < 4.0 - 1e-9:
            toks.append('z' + abc_dur(4.0 - acc))
        lines.append(f'% bar {bar0 + i:2d}  ' + ' '.join(toks))


def main():
    os.makedirs(OUT, exist_ok=True)
    S.EV.clear()
    S.build()
    mid = write_full_midi(os.path.join(OUT, '破晓征途-全曲.mid'))
    print(f'{mid}  {os.path.getsize(mid) / 1024:.1f} KB')
    abc = write_abc(os.path.join(OUT, '破晓征途-旋律.abc'))
    print(f'{abc}  {os.path.getsize(abc) / 1024:.1f} KB')
    # 用 abc2midi 验一遍 ABC 是**合法**的（不是"我写完了就算"）
    chk = os.path.join(ROOT, '.build', 'abc-check.mid')
    r = subprocess.run(['abc2midi', abc, '-o', chk], capture_output=True, text=True)
    bad = [l for l in (r.stdout + r.stderr).splitlines()
           if 'rror' in l or 'Warning' in l]
    print(f'abc2midi 校验：{"通过" if r.returncode == 0 and not bad else "有问题"}')
    for l in bad[:10]:
        print('  ', l)
    if os.path.exists(chk):
        print(f'  {chk}  {os.path.getsize(chk) / 1024:.1f} KB')
    return 0 if r.returncode == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
