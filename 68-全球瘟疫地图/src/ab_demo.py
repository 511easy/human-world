"""A/B 试听：用同一段旋律分别用「正弦合成」和「真实采样」渲染，拼成一条对比音轨。

目的只有一个：让"声音层换掉了"这件事可以被耳朵验证，而不是靠我贴指标。

用法：python src/ab_demo.py
输出：out/AB对比.mp3
"""
import os
import subprocess
import sys
import wave

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dlsbank as DB  # noqa: E402
import voices as V  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SR = 44100
BEAT = 0.9

# 一段下行四音上的小旋律（A 小调），两段各 12 秒
NOTE = [('A4', 69), ('C5', 72), ('B4', 71), ('A4', 69),
        ('G4', 67), ('E4', 64), ('A4', 69)]


def place(buf, sig, t, gain=1.0):
    i0 = int(t * SR)
    m = min(len(sig), len(buf) - i0)
    if m > 0:
        buf[i0:i0 + m] += sig[:m] * gain


def synth_version():
    """旧的：正弦波合成。"""
    total = int(len(NOTE) * BEAT + 3.0)
    buf = np.zeros(total * SR, np.float32)
    for i, (_, midi) in enumerate(NOTE):
        f = 440.0 * 2 ** ((midi - 69) / 12)
        place(buf, V.piano(f, 2.6, amp=0.30, velocity=0.6), i * BEAT, 1.0)
        place(buf, V.dizi(f, 1.4, amp=0.16, membrane=0.13, breath=0.05), i * BEAT + 0.02, 1.0)
    # 低音
    for i in range(3):
        place(buf, V.piano(110.0, 3.5, amp=0.22, velocity=0.5), i * 4 * BEAT, 1.0)
    return buf


def sampled_version(sb):
    """新的：真实采样 + 循环延音。"""
    total = int(len(NOTE) * BEAT + 3.0)
    buf = np.zeros(total * SR, np.float32)

    def voice(prog, midi, dur, gain):
        got = sb.sample(prog, midi)
        if not got:
            return None
        pcm, rate, semi, r = got
        y = DB.resample(pcm, rate, semi, SR, target_len=int(dur * SR),
                        loop=True, loop_start=r['loop_start'], loop_len=r['loop_len'])
        if y is None:
            return None
        # 起音后做一点自然衰减（采样本身的长音是平的）
        n = len(y)
        t = np.arange(n, dtype=np.float32) / SR
        env = np.exp(-t / 1.9).astype(np.float32)
        head = min(n, int(0.012 * SR))
        env[:head] = np.linspace(0, 1, head) ** 0.5
        return y * env * gain

    for i, (_, midi) in enumerate(NOTE):
        y = voice(0, midi, 2.8, 0.40)           # 钢琴
        if y is not None:
            place(buf, y, i * BEAT, 1.0)
        y = voice(73, midi, 1.5, 0.26)          # 长笛（代替竹笛）
        if y is not None:
            place(buf, y, i * BEAT + 0.02, 1.0)
    for i in range(3):
        y = voice(0, 45, 3.6, 0.30)             # 低音 A2
        if y is not None:
            place(buf, y, i * 4 * BEAT, 1.0)
    return buf


def norm(x, peak=0.85):
    m = float(np.abs(x).max()) or 1.0
    return (x / m * peak).astype(np.float32)


def write_wav(path, st):
    pcm = (np.clip(st, -1, 1) * 32767).astype('<i2')
    with wave.open(path, 'wb') as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


def main():
    sb = DB.SoundBank()
    a = norm(synth_version())
    b = norm(sampled_version(sb))
    gap = np.zeros(int(0.8 * SR), np.float32)
    # 单声道 -> 立体声
    def st(x):
        return np.stack([x, x], axis=1)
    out = np.concatenate([st(a), st(gap), st(b)], axis=0)
    tmp = os.path.join(HERE, 'out/_ab.wav')
    write_wav(tmp, out)
    mp3 = os.path.join(HERE, 'out/AB对比.mp3')
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', tmp, '-c:a', 'libmp3lame',
                    '-q:a', '2', mp3], check=True)
    os.remove(tmp)
    print(f'前 {len(a) / SR:.1f}s = 正弦合成    后 {len(b) / SR:.1f}s = 真实采样')
    print('wrote', mp3)


if __name__ == '__main__':
    main()
