"""生成给 AI 音乐工具的提示词与分段施工图。

为什么用代码生成而不是手写：提示词里的时长、段落边界、BPM、调性、乐器进出
**全部来自 `score.py`**。改了谱子，提示词跟着变，不会出现"谱子改了 20 秒
但提示词还写着旧数字"这种对不上的情况。

生成的三个文件（都在 `out/`）：

    提示词-一次性.md      给 Suno / Udio 这类"一次生成整曲"的工具
    提示词-分段续接.md    给支持"分段生成 / continuation"的工具（ACE-Step、SA3）
    提示词-乐谱条件.md    给支持乐谱输入的工具（YuE2 的 ABC、ACE-Step 的 MIDI）

三种工具的能力差得很远，所以提示词不能只有一份。混着用是最常见的失败原因：
把"分段施工图"整段贴进 Suno，它只会把段落说明当成歌词/风格标签的一部分，
生成一首 3 分钟、结构四不像的东西。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, 'out')
sys.path.insert(0, HERE)

import score as S  # noqa: E402


def mmss(t):
    return f'{int(t) // 60}:{int(round(t)) % 60:02d}'


def table():
    rows = []
    for code, b0, b1, desc in S.SECTIONS:
        t0, t1 = (b0 - 1) * S.BAR, b1 * S.BAR
        rows.append((code, t0, t1, b0, b1, desc))
    return rows


# ------------------------------------------------------------------ 一次性
ONESHOT_ZH = """史诗管弦配乐，原创旋律，不要抄袭任何已有作品。风格气质：Two Steps From Hell 式的预告片管弦 —— 大编制弦乐、圆号与小号齐鸣、无词女声合唱、厚重定音鼓与大鼓，声场宽阔，电影感，高动态。

调性 d 小调，速度 72 BPM，4/4 拍，总长必须 5 分 00 秒。

结构（严格按时间）：
0:00–1:10  极安静的弦乐持续音铺底，低音提琴与大提琴长音，零星定音鼓轻敲，第 1:00 起镲滚渐强；
1:10–2:20  圆号单独奏出主题旋律（8 小节，重复两遍），第二遍加小提琴齐奏与八分音符推进，音量逐步抬起；
2:20–3:30  全奏高潮：无词女声合唱（Aah）与铜管齐鸣奏新的高位旋律，小号高八度呐喊，大鼓与定音鼓落在一、三拍，吊镲每四小节一次；
3:30–4:10  骤然收住，只留独奏小提琴变奏与竖琴分解和弦，合唱退为 Ooh 长音，打击乐几乎撤空；
4:10–5:00  主题全奏回归，声部加厚到最满，最后落在低音 D 长音上缓缓收束，不要突然结束。

配器：低音提琴、大提琴、中提琴、小提琴 I/II、独奏小提琴、圆号、小号、长号、大号、无词女声合唱、定音鼓、大鼓、吊镲、竖琴、极少量空灵合成器氛围垫。

硬性要求：不要流行节拍，不要电子舞曲鼓组，不要摇滚鼓，不要人声歌词（只要无词吟唱），不要吉他，不要钢琴主奏。混音干净，低频结实但不浑浊，留出动态，不要全程压得很满。
"""

ONESHOT_EN = """Epic orchestral trailer score, original melody, no quotation of any existing work. Sound and feel: Two Steps From Hell style cinematic orchestral — large string section, French horns and trumpets in unison, wordless female choir, heavy timpani and bass drum, wide stereo image, high dynamic range.

Key D minor, tempo 72 BPM, 4/4, total length exactly 5:00.

Structure (follow the timings):
0:00-1:10  Very quiet sustained strings, contrabass and cello long tones, sparse soft timpani hits, cymbal swell rising from 1:00.
1:10-2:20  French horn alone states the main theme (8 bars, played twice); second pass adds unison violins and eighth-note drive, dynamics rising.
2:20-3:30  Full tutti climax: wordless female choir (aah) with brass in unison on a new higher melody, trumpets shouting an octave above, bass drum and timpani on beats 1 and 3, crash cymbal every four bars.
3:30-4:10  Abrupt drop. Solo violin variation and harp arpeggios only, choir recedes to an ooh pad, percussion almost entirely out.
4:10-5:00  Theme returns in full tutti, thickest orchestration, ending on a long low D that fades out gently — do not cut off abruptly.

Instrumentation: contrabass, cello, viola, violin I/II, solo violin, French horn, trumpet, trombone, tuba, wordless female choir, timpani, bass drum, crash cymbals, harp, a trace of airy synth pad.

Hard requirements: no pop beat, no EDM drums, no rock kit, no sung lyrics (wordless voices only), no guitar, no piano as lead. Clean mix, solid but not muddy low end, keep the dynamics open — do not squash the whole track.
"""

# ------------------------------------------------------------------ 分段续接
def segment_doc():
    rows = table()
    L = []
    L.append('# 分段续接施工图（给支持分段生成 / continuation 的工具）\n')
    L.append('适用：ACE-Step 1.5（BPM / 调性 / 拍号控制 + continuation + repaint）、')
    L.append('Stable Audio 3 Medium（inpainting + continuation）。')
    L.append('**不适用 Suno / Udio** —— 它们不吃这种按段切分的指令。\n')
    L.append('每一段都是**独立的一次生成**。生成完按顺序拼接，接缝处各留 0.3 秒交叉淡化。\n')
    L.append(f'全局参数：`BPM {S.BPM:.0f}` · `Key Dm` · `4/4` · `时长 {S.TOTAL:.3f}s`'
             f'（{S.N_BARS} 小节，每小节 {S.BAR:.4f}s）\n')
    L.append('## 十二段 → 你说的五段\n')
    L.append('下面的十二段是**施工粒度**，不是改了你的结构。它们严格嵌在你给的五个大段里：\n')
    L.append('| 你的段落 | 施工段 | 说明 |')
    L.append('|---|---|---|')
    L.append('| 00:00–1:10 铺垫 | A | 一整段，不切 |')
    L.append('| 1:10–2:20 旋律浮现、抬升 | B → B2 → T | 主题两遍 + 过渡，正好接到 2:20 |')
    L.append('| 2:20–3:30 第一次高潮 | C → C2 → C3 | 高潮两句半 + 收住 |')
    L.append('| 3:30–4:10 回落、留白、变奏 | D → D2 | 变奏 + 再蓄力 |')
    L.append('| 4:10–5:00 推向顶峰、收束 | E → E2 → E3 | 全奏 + 顶峰 + 终止 |')
    L.append('')
    L.append('切细的理由：**续接工具是按一次生成的长度取舍质量的**。'
             '一次要 70 秒它稳，一次要 26 秒它更容易对齐力度。\n')
    L.append('| 段 | 时间 | 小节 | 时长 | 生成提示词 |')
    L.append('|---|---|---|---|---|')
    seg = {
        'A': '极安静弦乐持续音，低音提琴与大提琴长音，无旋律，零星定音鼓轻敲，第 17 小节起镲滚渐强。不要旋律，不要鼓组。',
        'B': '圆号单独奏主题旋律，弦乐长音衬底，极轻定音鼓。只有圆号一个声部在前景。',
        'B2': '同一主题第二遍，加小提琴齐奏、大提琴八分音符推进、合唱 Ooh 轻铺，定音鼓滚奏接尾。',
        'T': '铜管上行模进把张力抬起，弦乐八分音型，定音鼓长滚奏，镲滚，末小节全奏重击。',
        'C': '全奏高潮：无词女声 Aah 与铜管齐鸣，小号高八度呐喊，大鼓与定音鼓一三拍，吊镲每四小节。',
        'C2': '高潮加强：加小提琴 II 高八度叠置与钟琴闪光，声部最厚，力度到顶。',
        'C3': '高潮收束：保持强度到第 62 小节，第 63 小节一击后骤然收住。',
        'D': '骤然转静：独奏小提琴变奏、竖琴分解和弦，合唱 Ooh 长音，打击乐几乎撤空。',
        'D2': '再蓄力：大提琴八分音型、圆号短动机上行、定音鼓长滚奏渐强。',
        'E': '主题全奏回归：小号、圆号、小提琴、合唱同奏主题，铜管和声，鼓组推进。',
        'E2': '终段顶峰：最厚编制，合唱与铜管齐鸣，吊镲与大鼓，第 86 小节镲击。',
        'E3': '终止：第 88 小节顶点重击，第 89 小节终止重击，第 90 小节只剩低音 D 长音，缓缓收束。',
    }
    for code, t0, t1, b0, b1, desc in rows:
        L.append(f'| **{code}** | {mmss(t0)}–{mmss(t1)} | {b0}–{b1} | '
                 f'{t1 - t0:.2f}s | {seg[code]} |')
    L.append('')
    L.append('## 拼接顺序与交叉淡化\n')
    L.append('```')
    L.append(' '.join(f'{c}' for c, *_ in rows))
    L.append('```\n')
    L.append('生成时的**采样边界**要按小节取，不要按整秒取：')
    L.append(f'一段 {S.BAR:.4f}s 的小节，四舍五入到 3.33s 会在 90 小节后累积'
             f'约 {abs(90 * round(S.BAR, 2) - S.TOTAL):.1f}s 的偏差。')
    L.append('')
    return '\n'.join(L) + '\n'


# ------------------------------------------------------------------ 乐谱条件
def score_doc():
    L = []
    L.append('# 乐谱条件生成（给能吃乐谱的工具）\n')
    L.append('**YuE2** 是 `AI音乐模型对比-2026-12.md` 里唯一写明"渲染前可编辑 ABC 谱"的，')
    L.append('ACE-Step 1.5 可以用 MIDI 或参考音频做条件。这两类工具都不要长提示词，')
    L.append('它们要的是**谱**，风格由模型自己给。\n')
    L.append('## 文件\n')
    L.append('| 文件 | 用途 |')
    L.append('|---|---|')
    L.append('| `破晓征途-旋律.abc` | YuE2：主题 + 高潮两段旋律 + 逐小节和弦 |')
    L.append('| `破晓征途-全曲.mid` | ACE-Step / DAW：18 个声部，GM 程序与声像已写入 |')
    L.append('')
    L.append('两份文件都已用工具验过是合法格式：ABC 过 `abc2midi`，MIDI 过 `mido` 回读。\n')
    L.append('## 旋律（简谱原文与 MIDI 的逐字对照）\n')
    L.append('用户给的简谱是 1=F 的 d 小调记法（`6` = D）。下表是**逐字**转成 MIDI 的结果，')
    L.append('没有改动任何一个音的时值或音高 —— `check_melody.py` 就是拿这张表去成品里找音的。\n')
    L.append('### 主题（第 22–29 小节，圆号）\n')
    L.append('```')
    L.append('简谱   6·7 1 2 | 3 — 2 1 | 6·7 1 3 | 2 — — —')
    L.append('MIDI   D4 E4 F4 G4 | A4 G4 F4 | D4 E4 F4 A4 | G4')
    L.append('')
    L.append('简谱   6·7 1 2 | 3 5 3 2 | 1 7 6 3 | 6 — — —')
    L.append('MIDI   D4 E4 F4 G4 | A4 C5 A4 G4 | F4 E4 D4 A3 | D4')
    L.append('```\n')
    L.append('### 高潮（第 43–50 小节，合唱 + 铜管）\n')
    L.append('```')
    L.append('简谱   3 5 6 5 | 3 — 2 3 | 5 6 1\' 6 | 5 — — —')
    L.append('MIDI   A4 C5 D5 C5 | A4 G4 A4 | C5 D5 F5 D5 | C5')
    L.append('')
    L.append('简谱   3 5 6 5 | 3 5 2 3 | 1 7 6 3 | 6 — — —')
    L.append('MIDI   A4 C5 D5 C5 | A4 C5 G4 A4 | F4 E4 D4 A3 | D4')
    L.append('```\n')
    L.append('## 和声进行（每小节一个和弦，90 小节）\n')
    L.append('```')
    line = []
    for bar in range(1, S.N_BARS + 1):
        line.append(f'{bar:02d}:{S.CHORDS[bar]}')
    for i in range(0, len(line), 9):
        L.append(' '.join(line[i:i + 9]))
    L.append('```\n')
    L.append('## 给 YuE2 的命令行方向（以你用的版本为准）\n')
    L.append('YuE2 的仓库与参数在 2026 年内改过多次，这里**不写具体命令行**，')
    L.append('只说明输入是什么：把 `破晓征途-旋律.abc` 作为谱面输入，')
    L.append('genre 标签用 `epic orchestral, cinematic trailer`，时长设 300 秒。\n')
    return '\n'.join(L) + '\n'


def main():
    os.makedirs(OUT, exist_ok=True)
    p1 = os.path.join(OUT, '提示词-一次性.md')
    with open(p1, 'w', encoding='utf-8') as f:
        f.write('# 一次性生成（Suno / Udio / 任何"一句提示出整曲"的工具）\n\n')
        f.write('## 中文版\n\n```text\n')
        f.write(ONESHOT_ZH)
        f.write('```\n\n## English（多数模型对英文更稳，建议优先用这版）\n\n```text\n')
        f.write(ONESHOT_EN)
        f.write('```\n\n## 为什么分成中英两份\n\n')
        f.write('不是翻译关系。中文版把"结构按时间"写成段落要点，适合中文界面的工具；\n')
        f.write('英文版写成 5 条时间戳指令，因为 Suno / Udio 的提示词解析对时间戳更敏感 ——\n')
        f.write('它们在英文下能识别 `0:00-1:10` 这种区间，在中文下经常只当成描述。\n')
    print(f'{p1}  {os.path.getsize(p1) / 1024:.1f} KB')

    p2 = os.path.join(OUT, '提示词-分段续接.md')
    with open(p2, 'w', encoding='utf-8') as f:
        f.write(segment_doc())
    print(f'{p2}  {os.path.getsize(p2) / 1024:.1f} KB')

    p3 = os.path.join(OUT, '提示词-乐谱条件.md')
    with open(p3, 'w', encoding='utf-8') as f:
        f.write(score_doc())
    print(f'{p3}  {os.path.getsize(p3) / 1024:.1f} KB')


if __name__ == '__main__':
    main()
