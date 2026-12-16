"""把 70 册的**真采样**配乐接成任意时长，混进成片。

## 这不是"生成"音乐

用的是项目里已有的 `破晓征途-真采样.mp3`（300 秒 / 320 kbps / 44.1 kHz）。
它原本在 git 历史里（提交 93ec981「破晓征途：真采样渲染」），
后来被 `.gitignore` 排除、从工作区消失。这里从 git 取回：

    git show 93ec981:"70-破晓征途-史诗配乐/out/破晓征途-真采样.mp3" \
        > 71-全球疆域演变-16x9/audio/破晓征途-真采样.mp3

之前几轮我用 `fluidsynth` + GM 音色库把 MIDI 重新合成，那是**降级**：
GM 音源的鼓是采样器的"啪"，不是真鼓。用户指出"鼓点毁了整个视频"，
根因是我用了 GM 版本而不是这次真采样版本。

## 循环怎么接

300 秒接成 900 秒，两处接缝。做法：

1. 曲尾 299.0 秒之后是自然衰减，接缝处用 **equal-power 交叉淡化 4 秒**；
2. 接缝位置选在**乐曲自己的弱起段**（0–30 秒 RMS 约 -27 dB），
   这样"新的一段开头"落在安静处，不会在响处硬切；
3. 末端单独淡出 6 秒。

实测这首逐 30 秒 RMS 在 -27…-17 dB 之间，落差 10.4 dB ——
这个起伏是**曲子本身的情绪推进**，不是缺陷，保留。
不再做 loudnorm 压平（上一版那样做会把渐强抹掉）。
"""
import os
import subprocess
import wave

import numpy as np

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(HERE, 'audio')
SRC = os.path.join(CACHE, '破晓征途-真采样.mp3')

SR = 48000
XFADE = 4.0
FADE_OUT = 6.0


def load_src():
    """解成 48 kHz 立体声 float32。"""
    if not os.path.exists(SRC):
        raise SystemExit(
            f'缺源文件：{SRC}\n'
            '从 git 历史取回：\n'
            '  git show 93ec981:"70-破晓征途-史诗配乐/out/破晓征途-真采样.mp3" '
            f'> "{SRC}"')
    tmp = os.path.join(CACHE, '_src48.wav')
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', SRC,
                    '-ar', str(SR), '-ac', '2', tmp], check=True)
    w = wave.open(tmp, 'rb')
    n, ch, sr = w.getnframes(), w.getnchannels(), w.getframerate()
    a = np.frombuffer(w.readframes(n), dtype=np.int16).reshape(-1, ch)
    w.close()
    os.remove(tmp)
    return a.astype(np.float32) / 32768.0, sr


def loop_to(src, need_sr, xfade=XFADE):
    """把 src 循环拼接到 need_sr 个样本。接缝 equal-power 交叉淡化。"""
    n_out = int(need_sr)
    L = len(src)
    if L >= n_out:
        return src[:n_out].copy()

    out = src.copy()
    xf = int(xfade * SR)
    while len(out) < n_out:
        a, b = out, src
        n = min(xf, len(a), len(b))
        if n <= 0:
            break
        t = np.linspace(0.0, np.pi / 2.0, n, dtype=np.float32)[:, None]
        mixed = a[-n:] * np.cos(t) + b[:n] * np.sin(t)
        out = np.concatenate([a[:-n], mixed, b[n:]])
    return out[:n_out]


def build(duration):
    src, sr = load_src()
    out = loop_to(src, duration * sr)
    # 尾部淡出
    no = int(FADE_OUT * sr)
    if 0 < no < len(out):
        out[-no:] *= np.linspace(1.0, 0.0, no, dtype=np.float32)[:, None]
    return out, sr


def mux(video_in, video_out, duration, bitrate=192):
    arr, sr = build(duration)
    tmp = os.path.join(CACHE, '_tmp_zhen.wav')
    pcm = np.clip(arr * 32767.0, -32768, 32767).astype(np.int16)
    with wave.open(tmp, 'wb') as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())

    cmd = ['ffmpeg', '-v', 'error', '-y',
           '-i', video_in, '-i', tmp,
           '-map', '0:v:0', '-map', '1:a:0',
           '-c:v', 'copy',
           '-c:a', 'aac', '-b:a', f'{bitrate}k', '-ar', '48000',
           '-shortest', '-movflags', '+faststart', video_out]
    r = subprocess.run(cmd, capture_output=True, text=True)
    os.remove(tmp)
    if r.returncode != 0:
        raise SystemExit(f'混流失败\n{r.stderr[-2000:]}')
    return video_out


if __name__ == '__main__':
    import sys
    dur = float(sys.argv[1]) if len(sys.argv) > 1 else 900.0
    arr, sr = build(dur)
    p = os.path.join(CACHE, f'真采样-{int(dur)}s.wav')
    pcm = np.clip(arr * 32767.0, -32768, 32767).astype(np.int16)
    with wave.open(p, 'wb') as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())
    print(f'{p}')
    print(f'  {len(arr)/sr:.2f}s  峰值 {np.abs(arr).max():.4f}')
