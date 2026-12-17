from array import array
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
import unittest
import wave

from engine import Line, Cancelled, stamp, render, sentences, Engine
from recorder import record


class FakeMic:
    """Supply synthetic PCM, never opening hardware."""
    def __init__(self, finish):
        self.finish = finish
        self.blocks = 0
        self.closed = False

    def query_devices(self, *args):
        return {'default_samplerate': 48000}

    def RawInputStream(self, **kwargs):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.closed = True

    def read(self, frames):
        self.blocks += 1
        if self.blocks == 12:
            self.finish.set()
        return array('h', [4096]*frames).tobytes(), False


class CoreTests(unittest.TestCase):
    def test_record(self):
        finish, cancel = Event(), Event()
        device = FakeMic(finish)
        with TemporaryDirectory() as temp:
            path = Path(temp) / '录音.wav'
            meters = []
            record(path, None, finish, cancel, lambda t,v: meters.append(v), device)
            with wave.open(str(path)) as wav:
                self.assertEqual(wav.getnframes(), 48000)
                self.assertEqual(wav.getnchannels(), 1)
            self.assertTrue(device.closed)
            self.assertGreater(meters[-1], 0)

    def test_cancel(self):
        finish, cancel = Event(), Event()
        with TemporaryDirectory() as temp:
            device = FakeMic(finish)
            with self.assertRaises(Cancelled):
                record(Path(temp)/'test.wav', None, finish, cancel, lambda *_: cancel.set(), device)
            self.assertTrue(device.closed)

    def test_export(self):
        pair = [Line(59.9999, 67.25, '<Hello>', '你好。')]
        self.assertIn('00:01:00,000 --> 00:01:07,250', render(pair, '.srt'))
        self.assertIn('&lt;Hello&gt;', render(pair, '.html'))
        self.assertIn('<Hello>\n你好。', render(pair, '.txt'))
        self.assertEqual(stamp(3661), '01:01:01')

    def test_sentences(self):
        words = [SimpleNamespace(start=i,end=i+1,word=s)
                 for i,s in [(0,' Why'),(1,' now?'),(3,' Yes'),(9,' OK.')]]
        items = [SimpleNamespace(words=words[:1]), SimpleNamespace(words=words[1:])]
        self.assertEqual(list(sentences(items, Event())), [(0,2,'Why now?'),(3,4,'Yes'),(9,10,'OK.')])

    def test_preserve_numbers(self):
        self.assertEqual(Engine.translate(None, '2.'), '2.')


if __name__ == '__main__':
    unittest.main()
