"""Microphone capture runs in the worker. No input stream while idle."""
from time import monotonic
import wave
import math

from engine import check


def inputs():
    import sounddevice as sd
    devices = sd.query_devices()
    hosts = sd.query_hostapis()
    default = sd.default.device[0]
    options = [('系统默认输入设备', None)]
    for i, dev in enumerate(devices):
        if dev['max_input_channels'] and i != default:
            host = hosts[dev['hostapi']]['name']
            if host in ('Windows WDM-KS', 'Windows DirectSound'):
                continue
            options.append((f"{dev['name']}  ·  {host}", i))
    return options


def record(path, device, finish, cancel, meter, driver=None):
    if driver is None:
        import sounddevice as driver
    info = driver.query_devices(device, 'input')
    rate = int(info['default_samplerate'])
    block = rate // 12
    frames = 0
    overflow = False
    with wave.open(str(path), 'wb') as out:
        out.setparams((1, 2, rate, 0, 'NONE', 'NONE'))
        check(cancel)
        with driver.RawInputStream(device=device, samplerate=rate, channels=1,
                                   dtype='int16', blocksize=block) as mic:
            started = monotonic()
            meter(0, 0)
            while not finish.is_set():
                check(cancel)
                buf, lost = mic.read(block)
                overflow |= lost
                out.writeframesraw(buf)
                frames += len(buf)//2
                peak = max(map(abs, memoryview(buf).cast('h')), default=0) / 32768
                meter(monotonic()-started, max(0, 1 + math.log10(max(peak, 1e-4))/3))
                if frames >= rate*60*60*3:
                    break
    check(cancel)
    if frames < rate // 2:
        raise ValueError('录音太短，请在英语开始播放前点击录音。')
    if overflow:
        meter(-1, 0)
