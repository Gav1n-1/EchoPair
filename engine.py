"""Local, CPU-only English speech recognition and translation."""
from dataclasses import dataclass
from html import escape
import os
from pathlib import Path
import re
import sys


ROOT = Path(sys.executable if getattr(sys, 'frozen', False) else __file__).resolve().parent
MODELS = ROOT / 'models'


@dataclass
class Line:
    start: float
    end: float
    en: str
    zh: str


class Cancelled(Exception):
    pass


def check(stop):
    if stop.is_set():
        raise Cancelled()


def stamp(sec, precise=False):
    whole, ms = divmod(round(sec * 1000), 1000)
    h, rest = divmod(whole, 3600)
    m, s = divmod(rest, 60)
    return f'{h:02}:{m:02}:{s:02}' + (f',{ms:03}' if precise else '')


def render(lines, fmt):
    if fmt == '.srt':
        return '\n'.join(f'{i}\n{stamp(r.start, True)} --> {stamp(r.end, True)}\n{r.en}\n{r.zh}\n'
                         for i, r in enumerate(lines, 1))
    if fmt == '.html':
        rows = ''.join(f'<article><time>{stamp(r.start)}</time><div><div lang="en">{escape(r.en)}</div>'
                       f'<div class="zh">{escape(r.zh)}</div></div></article>' for r in lines)
        return """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>EchoPair · 中英对照稿</title>
<style>body{max-width:850px;margin:5% auto;padding:0 5%;font:18px/1.65 "Segoe UI","Microsoft YaHei",sans-serif;color:#16283b}
h1{font-size:24px}article{border-top:1px solid #dbe4ea;padding:16px 0;display:flex;gap:4%;break-inside:avoid}
time{font:14px/2 monospace;color:#00776c}.zh{color:#425969;margin-top:5px}
@media(max-width:550px){article{display:block}}</style><body><h1>EchoPair · 中英对照稿</h1>""" + rows + '</body></html>'
    return '\n\n'.join(f'[{stamp(r.start)}]\n{r.en}\n{r.zh}' for r in lines) + '\n'


def chunks(path, stop):
    """Decode one audio track, cutting near low energy every five minutes."""
    import av
    import numpy as np
    rate = 16000
    with av.open(str(path), options={'protocol_whitelist': 'file,pipe'}) as src:
        if not src.streams.audio:
            raise ValueError('文件中没有音轨。请换一个带声音的文件。')
        stream = src.streams.audio[0]
        total = float(stream.duration * stream.time_base) if stream.duration else (src.duration or 0) / av.time_base
        resample = av.AudioResampler(format='fltp', layout='mono', rate=rate)

        def frames():
            for frame in src.decode(stream):
                check(stop)
                frame.pts = None
                yield from resample.resample(frame)
            yield from resample.resample(None)

        blocks, count, offset = [], 0, 0
        for f in frames():
            blocks.append(f.to_ndarray().ravel())
            count += f.samples
            if count >= 300 * rate:
                data = np.concatenate(blocks)
                energy = np.abs(data[290*rate:300*rate]).reshape(-1, 3200).mean(axis=1)
                cut = 290*rate + int(energy.argmin()) * 3200 + 1600
                yield data[:cut], offset/rate, total
                blocks = [data[cut:].copy()]
                count = len(blocks[0])
                offset += cut
        if blocks:
            yield np.concatenate(blocks), offset/rate, total


def sentences(segments, stop):
    """Reassemble Whisper fragments, keeping word boundaries and timing."""
    text, start, end = '', 0, 0
    for segment in segments:
        check(stop)
        units = [(w.start, w.end, w.word) for w in segment.words or []]
        for a, b, word in units or [(segment.start, segment.end, ' ' + segment.text)]:
            if text and (a - end > 1.65 or len(text) + len(word) > 360):
                yield start, end, text.strip()
                text = ''
            if not text:
                start = a
            text += word
            end = b
            if re.search(r'[.!?]["’”]?\s*$', word) and word.strip().lower() not in {
                    'mr.', 'ms.', 'mrs.', 'dr.', 'e.g.', 'i.e.', 'prof.'}:
                yield start, end, text.strip()
                text = ''
    if text.strip():
        yield start, end, text.strip()


class Engine:
    def __init__(self, root=MODELS):
        if not all((root / sub / 'model.bin').is_file() for sub in ('asr', 'mt/model')):
            raise RuntimeError('模型缺失。请保留程序旁的 models 文件夹，源码版请运行 setup_models.py。')
        import ctranslate2
        import sentencepiece
        from faster_whisper import WhisperModel, BatchedInferencePipeline
        threads = min(6, max(1, (os.cpu_count() or 4) // 2))
        model = WhisperModel(str(root / 'asr'), device='cpu', compute_type='int8',
                             cpu_threads=threads, local_files_only=True)
        self.asr = BatchedInferencePipeline(model=model)
        self.sp = sentencepiece.SentencePieceProcessor(model_proto=(root/'mt/sentencepiece.model').read_bytes())
        self.mt = ctranslate2.Translator(str(root / 'mt/model'), device='cpu',
                                        compute_type='int8', intra_threads=threads)

    def translate(self, text):
        if re.fullmatch(r'[\d.,:%+\-()\s]+', text):
            return text
        tokens = self.sp.encode(text, out_type=str)
        result = self.mt.translate_batch([tokens], beam_size=4, max_input_length=0,
                                         max_decoding_length=512, replace_unknowns=True)[0]
        zh = ''.join(result.hypotheses[0]).replace('▁', ' ').strip()
        zh = re.sub(r'(?<=[\u3400-\u9fff]) +(?=[\u3400-\u9fff])', '', zh)
        zh = re.sub(r'(?<!\d)\.(?=\s|$)', '。', zh)
        zh = re.sub(r'(?<=[\u3400-\u9fff])([,?!:;])\s*',
                    lambda m: dict(zip(',?!:;', '，？！：；'))[m[1]], zh)
        if not zh:
            raise ValueError('有句子未能生成译文，请重试。')
        return zh

    def run(self, path, stop, progress):
        found = False
        check(stop)
        for audio, offset, duration in chunks(path, stop):
            check(stop)
            progress(offset, duration)
            if audio.size < 400 or max(abs(float(audio.min())), abs(float(audio.max()))) < 1e-5:
                continue
            segments, _ = self.asr.transcribe(
                audio, language='en', beam_size=4, word_timestamps=True, batch_size=2,
                vad_filter=True, vad_parameters=dict(min_silence_duration_ms=650, threshold=0.35),
                condition_on_previous_text=False)
            for start, end, text in sentences(segments, stop):
                if not text:
                    continue
                check(stop)
                zh = self.translate(text)
                check(stop)
                found = True
                yield Line(offset+start, offset+max(start+0.01, end), text, zh)
                progress(offset+end, duration)
        if not found:
            raise ValueError('没有检测到清晰的语音。请检查音量、输入设备或文件内容。')
