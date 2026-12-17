"""EchoPair desktop application."""
from pathlib import Path
from queue import Queue, Empty
import sys
import tempfile
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from engine import Engine, render, stamp, Cancelled, check
import recorder

NAVY = '#14283b'
TEAL = '#007c72'
PALE = '#e3f5f2'
MUTED = '#546e7d'
RED = '#bb3749'
PAPER = '#ffffff'
BG = '#f2f6f8'
FONT = 'Microsoft YaHei UI'


def label(parent, text, size=10, color=NAVY, bold=False, **kw):
    return tk.Label(parent, text=text, font=(FONT, size, 'bold' if bold else 'normal'),
                    fg=color, bg=parent['bg'], anchor='w', **kw)


def button(parent, text, command, bg=TEAL, fg=PAPER):
    return tk.Button(parent, text=text, command=command, bg=bg, fg=fg, relief='flat',
                     activebackground='#c7e7e3', activeforeground=NAVY, cursor='hand2',
                     disabledforeground='#9cb1bc', font=(FONT, 10, 'bold'),
                     bd=0, padx=14, pady=8, takefocus=True)


class App:
    def __init__(self, root):
        self.root = root
        root.title('EchoPair   ·   英中听译')
        scale = root.winfo_fpixels('1i') / 96
        root.geometry(f'{min(int(1030*scale),root.winfo_screenwidth()-60)}x'
                      f'{min(int(710*scale),root.winfo_screenheight()-110)}')
        root.minsize(min(int(810*scale),root.winfo_screenwidth()-80), min(int(525*scale),root.winfo_screenheight()-120))
        root.configure(bg=BG)
        root.option_add('*TCombobox*Listbox.font', (FONT, 10))
        root.protocol('WM_DELETE_WINDOW', self.close)
        self.events = Queue()
        self.cancel, self.finish = threading.Event(), threading.Event()
        self.engine = None
        self.lines = []
        self.path = None
        self.busy = self.closing = self.dirty = False
        self.mic = False
        self.devices = []
        self.name = 'EchoPair'
        top = tk.Frame(root, bg=NAVY)
        top.pack(fill='x')
        label(top, 'EchoPair', 17, '#65e1cf', True).pack(side='left', padx=20, pady=13)
        label(top, '英中听译', 11, PAPER).pack(side='left')
        label(top, '●  本地离线   /   English  →  简体中文', 10, '#c0d9e2').pack(side='right', padx=24)

        left = tk.Frame(root, bg=PAPER, width=int(300*scale))
        left.pack(side='left', fill='y', padx=(18, 8), pady=18)
        left.pack_propagate(False)
        pane = tk.Frame(left, bg=PAPER)
        pane.pack(fill='both', expand=True, padx=18, pady=17)
        label(pane, '输入来源', 13, bold=True).pack(fill='x')
        tabs = tk.Frame(pane, bg=BG)
        tabs.pack(fill='x', pady=(12, 15))
        self.tabs = [button(tabs, '本地文件', lambda: self.switch(False)),
                     button(tabs, '麦克风', lambda: self.switch(True))]
        for tab in self.tabs:
            tab.pack(side='left', expand=True, fill='x')
        self.file = tk.Frame(pane, bg=BG)
        self.filename = label(self.file, '请选择英文视频或音频', 10, bold=True, justify='center',
                              wraplength=int(220*scale))
        self.filename.pack(padx=8, pady=(17, 4))
        label(self.file, 'MP4 · MOV · MP3 · WAV · M4A 等', 9, MUTED).pack()
        self.choose = button(self.file, '浏览文件…', self.pick, PAPER, TEAL)
        self.choose.pack(pady=13)
        self.audio = tk.Frame(pane, bg=PAPER)
        label(self.audio, '录音设备', 10, MUTED).pack(fill='x')
        self.combo = ttk.Combobox(self.audio, state='readonly', font=(FONT, 10))
        self.combo.pack(fill='x', pady=(4, 9))
        label(self.audio, '请将外放音源靠近麦克风。\n停止后自动翻译并清理临时录音。', 9,
              MUTED, justify='left').pack(fill='x')
        self.clock = label(self.audio, '○  未录音', 12, bold=True)
        self.clock.pack(fill='x', pady=(8, 4))
        self.level = ttk.Progressbar(self.audio, maximum=100)
        self.level.pack(fill='x')
        self.action = button(pane, '开始翻译', self.start)
        self.action.pack(fill='x', pady=(14, 6))
        self.abort = button(pane, '取消任务', self.stop, BG, MUTED)
        self.status = label(pane, '', 10, MUTED, justify='left', wraplength=int(250*scale))
        self.status.pack(fill='x', pady=(8, 6))
        self.bar = ttk.Progressbar(pane, maximum=100)
        self.bar.pack(fill='x')
        self.note = label(pane, '识别和翻译都在本机完成。\n只有点击导出才会保存对照稿。', 9, MUTED, justify='left')
        self.note.pack(side='bottom', fill='x')

        right = tk.Frame(root, bg=PAPER)
        right.pack(fill='both', expand=True, pady=18, padx=(8, 18))
        controls = tk.Frame(right, bg=PAPER)
        controls.pack(fill='x', padx=18, pady=14)
        label(controls, '中英对照稿', 13, bold=True).pack(side='left')
        self.count = label(controls, '0 段', 10, MUTED)
        self.count.pack(side='left', padx=9)
        self.save = button(controls, '导出…', self.export)
        self.save.pack(side='right')
        self.copy = button(controls, '复制全文', self.copy_all, PALE, TEAL)
        self.copy.pack(side='right', padx=8)
        tk.Frame(right, height=1, bg=BG).pack(fill='x')
        scrollbar = ttk.Scrollbar(right)
        scrollbar.pack(side='right', fill='y')
        self.text = tk.Text(right, relief='flat', wrap='word', bg=PAPER, padx=22, pady=18,
                            font=('Segoe UI', 12), fg=NAVY, cursor='xterm', selectbackground=TEAL,
                            yscrollcommand=scrollbar.set, state='disabled', width=1)
        self.text.pack(fill='both', expand=True)
        scrollbar.config(command=self.text.yview)
        self.text.tag_config('time', foreground=TEAL, font=('Consolas', 10, 'bold'), spacing3=4)
        self.text.tag_config('cn', foreground='#364f60', font=(FONT, 11), spacing1=5, spacing3=18)
        self.text.tag_config('hint', foreground=MUTED, font=(FONT, 11), justify='center', spacing1=12)
        self.switch(False)
        self.hint('导入文件或录制一段英语\n译文会按播放顺序逐段显示在这里')
        root.after(80, self.poll)

    def hint(self, text):
        self.text.configure(state='normal')
        self.text.delete('1.0', 'end')
        if text:
            self.text.insert('end', '\n\n\n'+text, 'hint')
        self.text.configure(state='disabled')

    def switch(self, mic):
        if self.busy:
            return
        self.mic = mic
        self.audio.pack_forget()
        self.file.pack_forget()
        for i, tab in enumerate(self.tabs):
            tab.config(bg=PALE if i == mic else BG, fg=TEAL if i == mic else MUTED)
        (self.audio if mic else self.file).pack(fill='x', before=self.action)
        self.action.config(text='开始录音' if mic else '开始翻译', bg=TEAL, command=self.start)
        if mic and not self.devices:
            try:
                self.devices = recorder.inputs()
                self.combo.config(values=[d[0] for d in self.devices])
                self.combo.current(0)
            except Exception as exc:
                messagebox.showerror('无法读取麦克风', str(exc))
        self.status.config(text='就绪' if mic or self.path else '等待选择文件')
        self.enable()

    def enable(self):
        state = 'disabled' if self.busy else 'normal'
        for w in [*self.tabs, self.choose]:
            w.config(state=state)
        self.combo.config(state='disabled' if self.busy else 'readonly')
        ready = self.devices if self.mic else self.path
        self.action.config(state=state if ready else 'disabled')
        for w in (self.save, self.copy):
            w.config(state=state if self.lines else 'disabled')

    def pick(self):
        path = filedialog.askopenfilename(title='导入英文音视频', filetypes=[
            ('音视频文件', '*.mp4 *.mkv *.mov *.webm *.avi *.mp3 *.aac *.flac *.ogg *.wav *.m4a *.opus *.wma *.m4v'),
            ('所有文件', '*.*')])
        if path:
            self.path = Path(path)
            self.filename.config(text=self.path.name)
            self.status.config(text='已选择文件')
            self.enable()

    def start(self):
        if self.busy or (self.dirty and not messagebox.askyesno('替换对照稿', '上一份对照稿还未导出。继续并替换它吗？')):
            return
        self.busy, self.dirty, self.lost = True, False, False
        self.cancel.clear()
        self.finish.clear()
        self.lines.clear()
        self.count.config(text='0 段')
        self.hint('等待录音结束…' if self.mic else '正在准备本地识别模型…')
        self.bar['value'] = 0
        self.enable()
        self.abort.pack(fill='x', before=self.status)
        self.abort.config(state='normal')
        self.status.config(text='正在连接麦克风…' if self.mic else '正在加载模型…')
        self.name = '麦克风录音' if self.mic else self.path.stem
        device = self.devices[self.combo.current()][1] if self.mic else None
        threading.Thread(target=self.worker, args=(self.mic, self.path, device), daemon=False).start()

    def end_recording(self):
        self.finish.set()
        self.action.config(state='disabled', text='正在停止…')
        self.status.config(text='正在结束录音…')

    def stop(self):
        self.cancel.set()
        self.abort.config(state='disabled')
        self.action.config(state='disabled')
        self.status.config(text='正在取消，请稍候…')

    def worker(self, mic, path, device):
        def send(kind, value=None):
            self.events.put((kind, value))

        def transcribe(source):
            check(self.cancel)
            send('loading')
            if self.engine is None:
                self.engine = Engine()
            for row in self.engine.run(source, self.cancel, lambda a,b: send('progress', (a,b))):
                send('line', row)
            check(self.cancel)
        try:
            if mic:
                with tempfile.TemporaryDirectory(prefix='echopair-') as tmp:
                    source = Path(tmp)/'recording.wav'
                    try:
                        recorder.record(source, device, self.finish, self.cancel,
                                        lambda t,v: send('meter', (t,v)))
                    except (Cancelled, ValueError):
                        raise
                    except Exception as exc:
                        raise RuntimeError('请检查麦克风连接、Windows 麦克风权限和磁盘空间。\n' + str(exc)) from exc
                    transcribe(source)
            else:
                transcribe(path)
        except Cancelled:
            send('done', '已取消')
        except Exception as exc:
            send('error', f'{exc or type(exc).__name__}')
        else:
            send('done', '翻译完成')

    def poll(self):
        try:
            for _ in range(100):
                kind, value = self.events.get_nowait()
                if kind in ('done', 'error'):
                    self.busy = False
                    if self.closing:
                        self.root.destroy()
                        return
                    self.abort.pack_forget()
                    self.action.config(bg=TEAL, text='开始录音' if self.mic else '开始翻译', command=self.start)
                    self.clock.config(text='○  未录音', fg=NAVY)
                    self.level['value'] = 0
                    self.enable()
                    ok = kind == 'done' and value == '翻译完成'
                    if ok:
                        self.bar['value'] = 100
                        self.text.yview_moveto(0)
                    if not self.lines:
                        self.hint('暂无对照内容')
                    msg = value if kind == 'done' else '处理失败'
                    if self.lines and not ok:
                        msg += ' · 仅保留已处理部分'
                    if self.lost:
                        msg += '\n录音曾发生丢帧，请核对结果。'
                    self.status.config(text=msg)
                    if kind == 'error':
                        messagebox.showerror('无法完成听译', value)
                elif kind == 'meter' and not self.cancel.is_set():
                    t, v = value
                    if t < 0:
                        self.lost = True
                    elif not self.finish.is_set():
                        self.action.config(text='停止录音并翻译', state='normal', bg=RED, command=self.end_recording)
                        self.status.config(text='麦克风已开启 · 最长 3 小时')
                        self.clock.config(text='●  录音中   '+stamp(t), fg=RED)
                        self.level['value'] = 100*v
                elif kind == 'loading' and not self.cancel.is_set():
                    self.clock.config(text='○  未录音', fg=NAVY)
                    self.level['value'] = 0
                    self.action.config(state='disabled', text='正在翻译…', bg=TEAL)
                    self.status.config(text='正在加载模型并解码音频…')
                    self.hint('正在识别英语…')
                elif kind == 'progress' and not self.cancel.is_set():
                    a, b = value
                    self.status.config(text='听译中  '+stamp(a)+(f' / {stamp(b)}' if b else ''))
                    self.bar['value'] = min(99, 100*a/b) if b else 0
                elif kind == 'line':
                    if not self.lines:
                        self.hint('')
                    self.lines.append(value)
                    self.dirty = True
                    self.count.config(text=f'{len(self.lines)} 段')
                    follow = self.text.yview()[1] >= .98
                    self.text.configure(state='normal')
                    self.text.insert('end', stamp(value.start)+'\n', 'time')
                    self.text.insert('end', value.en+'\n', 'en')
                    self.text.insert('end', value.zh+'\n', 'cn')
                    self.text.configure(state='disabled')
                    if follow:
                        self.text.see('end')
        except Empty:
            pass
        self.root.after(80, self.poll)

    def copy_all(self):
        self.root.clipboard_clear()
        self.root.clipboard_append(render(self.lines, '.txt'))
        self.status.config(text='全文已复制')

    def export(self):
        file = filedialog.asksaveasfilename(title='导出中英对照稿', initialfile=self.name+'-中英对照',
            defaultextension='.txt', filetypes=[('文本', '*.txt'), ('网页（可打印）', '*.html'), ('双语字幕', '*.srt')])
        if file:
            target = Path(file)
            fmt = target.suffix.lower()
            if fmt not in ('.txt', '.html', '.srt') or (self.path and target.resolve() == self.path.resolve()):
                messagebox.showwarning('请更改文件名', '请选择新的 TXT、HTML 或 SRT 文件。')
                return
            try:
                target.write_text(render(self.lines, fmt), encoding='utf-8-sig')
            except OSError as exc:
                messagebox.showerror('导出失败', str(exc))
                return
            self.dirty = False
            self.status.config(text='已导出 · '+target.name)

    def close(self):
        if self.busy:
            if messagebox.askyesno('退出', '停止当前任务并退出？临时录音和未导出内容将丢失。'):
                self.closing = True
                self.stop()
        elif not self.dirty or messagebox.askyesno('退出', '对照稿尚未导出，确认退出吗？'):
            self.root.destroy()


if __name__ == '__main__':
    if len(sys.argv) == 4 and sys.argv[1] == '--transcribe':
        target = Path(sys.argv[3])
        if target.suffix.lower() not in ('.txt', '.html', '.srt') or target.exists():
            sys.exit(2)
        try:
            rows = list(Engine().run(Path(sys.argv[2]).resolve(strict=True), threading.Event(), lambda *_: None))
            with target.open('x', encoding='utf-8-sig') as out:
                out.write(render(rows, target.suffix.lower()))
        except Exception as exc:
            if sys.stderr:
                print(exc, file=sys.stderr)
            sys.exit(1)
        sys.exit(0)
    if sys.platform == 'win32':
        import ctypes
        ctypes.windll.user32.SetProcessDPIAware()
    AppRoot = tk.Tk()
    App(AppRoot)
    AppRoot.mainloop()
