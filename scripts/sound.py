"""영상에 넣을 효과음과 배경 비트를 직접 합성한다. 음원 파일을 쓰지 않으므로 저작권 문제가 없다."""
import wave

import numpy as np

SR = 48000
rng = np.random.default_rng(7)


def axis(sec):
    return np.arange(int(SR * sec)) / SR


def sweep(f0, f1, sec, curve=1.0):
    """f0에서 f1까지 미끄러지는 사인파"""
    t = axis(sec)
    freq = f0 * (f1 / f0) ** ((t / sec) ** curve)
    return np.sin(2 * np.pi * np.cumsum(freq) / SR)


def band(sec, lo, hi):
    """lo~hi 대역만 남긴 잡음"""
    n = int(SR * sec)
    spec, f = np.fft.rfft(rng.standard_normal(n)), np.fft.rfftfreq(n, 1 / SR)
    spec *= 1 / (1 + (lo / np.maximum(f, 1)) ** 4) / (1 + (f / hi) ** 4)
    x = np.fft.irfft(spec, n)
    return x / np.abs(x).max()


def moving_noise(sec, f0, f1, peak):
    """낮은 소리에서 높은 소리로 옮겨 가는 바람 소리. peak는 가장 큰 지점(0~1)"""
    t = axis(sec) / sec
    centers = np.geomspace(f0, f1, 7)
    out = np.zeros(len(t))
    for i, c in enumerate(centers):
        out += band(sec, c * 0.7, c * 1.4) * np.exp(-((t * 6 - i) ** 2) / 1.2)
    env = np.where(t < peak, (t / peak) ** 2, np.maximum(0, (1 - t) / (1 - peak)) ** 1.6)
    return out * env


def fade(x, sec=0.004):
    n = int(SR * sec)
    x = x.copy()
    x[:n] *= np.linspace(0, 1, n)
    x[-n:] *= np.linspace(1, 0, n)
    return x


def whoosh():
    return fade(moving_noise(0.55, 350, 5200, 0.45)) * 0.8


def swish():
    return fade(moving_noise(0.32, 900, 7500, 0.4)) * 0.6


def riser():
    t = axis(1.0)
    return fade(moving_noise(1.0, 300, 8000, 0.95) * 0.6 + sweep(180, 900, 1.0, 1.6) * (t ** 2.5) * 0.16)


def impact():
    t = axis(0.9)
    body = sweep(150, 38, 0.9, 0.35) * np.exp(-t * 5.5)
    snap = band(0.9, 900, 6000) * np.exp(-t * 60)
    return fade(np.tanh(1.8 * body) * 0.9 + snap * 0.45, 0.001)


def pop():
    t = axis(0.13)
    return fade(sweep(380, 980, 0.13, 0.6) * np.exp(-t * 32), 0.002) * 0.7


def tick():
    t = axis(0.06)
    return fade((np.sin(2 * np.pi * 2100 * t) * 0.6 + band(0.06, 3000, 9000) * 0.4) * np.exp(-t * 90), 0.001) * 0.5


def shutter():
    """카메라 셔터: 짧은 소리 두 번"""
    out = np.zeros(int(SR * 0.2))
    for at, lo, gain in ((0, 1800, 0.8), (0.065, 1100, 1.0)):
        t = axis(0.07)
        x = band(0.07, lo, 8500) * np.exp(-t * 75) * gain
        out[int(at * SR):int(at * SR) + len(x)] += x
    return fade(out, 0.001) * 0.75


def ding():
    t = axis(1.1)
    x = sum(a * np.sin(2 * np.pi * f * t) * np.exp(-t * d) for f, a, d in
            ((1318.5, 1, 5), (1975.5, 0.6, 6), (2637, 0.35, 8), (3951, 0.15, 12)))
    return fade(x, 0.002) * 0.33


def chime():
    out = np.zeros(int(SR * 1.8))
    for i, f in enumerate((784, 987.8, 1174.7, 1568)):
        t = axis(1.3)
        x = (np.sin(2 * np.pi * f * t) + 0.3 * np.sin(4 * np.pi * f * t)) * np.exp(-t * 4)
        s = int(i * 0.09 * SR)
        out[s:s + len(x)] += fade(x, 0.002) * 0.3
    return out


SOUNDS = {f.__name__: f for f in (whoosh, swish, riser, impact, pop, tick, shutter, ding, chime)}
ROOTS = {"삼성전자 소식": 50, "SK하이닉스 소식": 52, "삼성·SK하이닉스 소식": 50, "장비 리뷰": 53}  # 종류마다 배경음의 높이를 다르게


def note(n):
    return 440 * 2 ** ((n - 69) / 12)


def bed(sec, category):
    """120BPM 배경 비트. 장면 전환이 0.5초 단위라 박자와 맞는다."""
    out = np.zeros(int(SR * (sec + 2)))

    def put(x, at, gain):
        s = int(at * SR)
        x = x[:max(0, len(out) - s)]
        out[s:s + len(x)] += x * gain
    t = axis(0.28)
    kick = fade(sweep(130, 45, 0.28, 0.4) * np.exp(-t * 14), 0.001)
    hat = fade(band(0.05, 6500, 15000) * np.exp(-axis(0.05) * 90), 0.001)
    clap = fade(band(0.16, 1000, 5500) * np.exp(-axis(0.16) * 28), 0.001)
    root = ROOTS.get(category, 48)
    steps = [(0, 3, 7, 10), (-4, 0, 3, 7), (-2, 2, 5, 10), (3, 7, 10, 14)]  # 마디마다 바뀌는 화음
    for beat in range(int(sec * 2)):
        at, bar = beat * 0.5, steps[beat // 4 % 4]
        put(kick, at, 0.75 if beat % 2 == 0 else 0.4)
        put(hat, at + 0.25, 0.22)
        if beat % 2:
            put(clap, at, 0.22)
        tb = axis(0.42)
        put(fade(np.tanh(2 * np.sin(2 * np.pi * note(root - 12 + bar[0]) * tb)) * np.exp(-tb * 5)), at, 0.26)
        for k in range(2):
            tp = axis(0.4)
            f = note(root + 24 + bar[(beat * 2 + k) % 4])
            put(fade((np.sin(2 * np.pi * f * tp) + 0.35 * np.sin(4 * np.pi * f * tp)) * np.exp(-tp * 9)), at + k * 0.25, 0.13)
    return out


def mix(path, sec, events, category):
    """events: (시각, 소리 이름, 크기, 좌우 -1~1)"""
    n = int(SR * sec)
    fx = np.zeros((n + SR * 3, 2))
    made = {name: make() for name, make in SOUNDS.items()}
    duck = np.ones(n + SR * 3)
    for at, name, gain, pan in events:
        x, s = made[name], max(0, int(at * SR))
        fx[s:s + len(x), 0] += x * gain * np.sqrt((1 - pan) / 2) * 1.414
        fx[s:s + len(x), 1] += x * gain * np.sqrt((1 + pan) / 2) * 1.414
        if name in ("impact", "ding", "chime"):  # 큰 효과음이 날 때 배경 비트를 잠깐 줄인다
            e = min(len(duck), s + SR // 2)
            duck[s:e] = np.minimum(duck[s:e], np.linspace(0.45, 1, e - s))
    # 짧은 울림
    ir = rng.standard_normal((int(SR * 0.7), 2)) * np.exp(-axis(0.7) * 9)[:, None]
    ir /= np.sqrt((ir ** 2).sum(0))
    size = len(fx) + len(ir)
    wet = np.fft.irfft(np.fft.rfft(fx, size, axis=0) * np.fft.rfft(ir, size, axis=0), size, axis=0)[:len(fx)]
    music = np.zeros(len(fx))
    b = bed(sec, category)[:len(fx)]
    music[:len(b)] = b
    out = (fx + wet * 0.16 + (music * duck)[:, None] * 0.42)[:n]
    tail = int(SR * 0.5)
    out[-tail:] *= np.linspace(1, 0, tail)[:, None]
    out = np.tanh(out / max(1.0, np.abs(out).max() / 1.4)) * 0.85
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((out * 32767).astype("<i2").tobytes())
