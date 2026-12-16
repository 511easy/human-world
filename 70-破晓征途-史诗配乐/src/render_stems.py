"""分轨渲染：每个 stem 一个 MIDI，喂给 FluidSynth 出音频。

为什么用 FluidSynth 而不是 `06-隋/video/music.py` 那套 numpy 合成器：
那套是"用正弦叠出乐器"，做过三版都被听成"没有乐器声"。管弦乐 20 多个声部、
连续长音、渐强滚奏，靠加法合成撑不住 —— 那套只在"要逐秒挖掉 5 秒静音"
这类精度场景里才有优势，而这里的时间精度已经由乐谱网格保证了。

音源：`/usr/share/sounds/sf2/FluidR3_GM.sf2`（Ubuntu `fluid-soundfont-gm`，
GM 音源，Free/开源发行包）。它**不是 TSFH 的商用音源**，鼓与铜管会明显偏薄，
所以混音阶段要补低频与空气感 —— 这一点写在 README 的"已知限制"里，不假装。
"""
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BUILD = os.path.join(ROOT, '.build')
sys.path.insert(0, HERE)

import score as S  # noqa: E402

SF2 = '/usr/share/sounds/sf2/FluidR3_GM.sf2'
SR = 44100

# 打击乐不走音源，由 `render_perc.py` 自己合成（原因见 `perc.py` 开头）：
# 这套 FluidSynth 的打击乐通道实测输出全零。
NO_MIDI = {'drums', 'perc'}

# 每条分轨的合成增益。FluidR3 各音色自带响度差得远，先按听感归到同一档，
# 真正的平衡在 mix.py 里按 RMS 做。
STEM_GAIN = {
    'strings': 0.62,
    'horn':    0.60,
    'brass':   0.52,
    'choir':   0.58,
    'color':   0.44,
}


def render(stem, force=False):
    mid = os.path.join(BUILD, f'stem-{stem}.mid')
    wav = os.path.join(BUILD, f'stem-{stem}.wav')
    if os.path.exists(wav) and not force and \
            os.path.getmtime(wav) > os.path.getmtime(mid):
        print(f'  跳过 {stem}（已是最新）')
        return wav
    cmd = ['fluidsynth', '-ni', '-g', f'{STEM_GAIN[stem]:.3f}',
           '-F', wav, '-T', 'wav', '-O', 'float', '-L', '2', '-r', str(SR),
           '-o', 'synth.reverb.active=0', '-o', 'synth.chorus.active=0',
           '-o', 'synth.polyphony=4096',
           SF2, mid]
    t0 = time.time()
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stdout[-2000:], r.stderr[-2000:])
        raise SystemExit(f'fluidsynth 失败：{stem}')
    print(f'  {stem:8s} {time.time() - t0:5.2f}s  '
          f'{os.path.getsize(wav) / 1e6:6.1f} MB')
    return wav


def main():
    force = '--force' in sys.argv
    S.EV.clear()
    S.build()
    stems = sorted({p['stem'] for p in S.PARTS.values()})
    for s in stems:
        S.write_stem(s, os.path.join(BUILD, f'stem-{s}.mid'))
    for s in stems:
        if s in NO_MIDI:
            print(f'  {s:8s} 跳过（打击乐由 render_perc.py 合成）')
            continue
        render(s, force=force)


if __name__ == '__main__':
    main()
