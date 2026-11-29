"""Desktop window (Tkinter) - the entry point of the portable EXE."""
import json
import os
import queue
import subprocess
import sys
import threading
import traceback
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from . import __version__

SETTINGS = os.path.join(os.path.expanduser('~'), '.qra_report_tool.json')

FIELDS = [
    ('psux', 'SAFETI study (.psux)', 'file', [('SAFETI study', '*.psux')], True),
    ('input', 'Study input workbook (.xlsx)', 'file', [('Excel', '*.xlsx')], True),
    ('rrp', 'Risk ranking export (.xlsx) - optional', 'file', [('Excel', '*.xlsx')], False),
    ('templates', 'Appendix templates folder - optional', 'dir', None, False),
    ('report', 'Report to check (.docx) - optional', 'file', [('Word', '*.docx')], False),
    ('out', 'Output folder', 'dir', None, True),
]


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f'QRA Report Tool {__version__}')
        self.geometry('900x620')
        self.minsize(760, 520)
        self.vars = {k: tk.StringVar() for k, *_ in FIELDS}
        self.q = queue.Queue()
        self._load()
        frm = ttk.Frame(self, padding=12)
        frm.pack(fill='both', expand=True)
        frm.columnconfigure(1, weight=1)
        for i, (key, label, kind, types, _) in enumerate(FIELDS):
            ttk.Label(frm, text=label).grid(row=i, column=0, sticky='w', pady=3)
            ttk.Entry(frm, textvariable=self.vars[key]).grid(row=i, column=1, sticky='ew', padx=6)
            ttk.Button(frm, text='Browse...', command=lambda k=key, t=kind, ft=types: self._browse(k, t, ft)).grid(row=i, column=2)
        bar = ttk.Frame(frm)
        bar.grid(row=len(FIELDS), column=0, columnspan=3, sticky='w', pady=10)
        ttk.Button(bar, text='1. Create input workbook from model', command=self.create_input).pack(side='left', padx=3)
        ttk.Button(bar, text='2. Generate report files + QA', command=self.run).pack(side='left', padx=3)
        ttk.Button(bar, text='Open output folder', command=self.open_out).pack(side='left', padx=3)
        self.log = tk.Text(frm, height=18, wrap='word', font=('Consolas', 9))
        self.log.grid(row=len(FIELDS) + 1, column=0, columnspan=3, sticky='nsew')
        frm.rowconfigure(len(FIELDS) + 1, weight=1)
        self.after(100, self._poll)
        self.write('1) Select the SAFETI .psux and create the input workbook (or select an existing one).\n'
                   '2) Fill report names, frequency basis / parts count, manning in the workbook.\n'
                   '3) Optionally add the SAFETI risk ranking export, previous appendices (templates) and the '
                   'Word report to check, then press Generate.\n')

    # ------------------------------------------------------------------ helpers
    def _browse(self, key, kind, types):
        if kind == 'dir':
            p = filedialog.askdirectory()
        elif key == 'input':
            p = filedialog.askopenfilename(filetypes=types) or filedialog.asksaveasfilename(
                defaultextension='.xlsx', filetypes=types, initialfile='Study Input.xlsx')
        else:
            p = filedialog.askopenfilename(filetypes=types)
        if p:
            self.vars[key].set(p)
            if key == 'psux' and not self.vars['out'].get():
                self.vars['out'].set(os.path.join(os.path.dirname(p), 'QRA Tool Output'))

    def _load(self):
        try:
            with open(SETTINGS, encoding='utf8') as f:
                for k, v in json.load(f).items():
                    if k in self.vars:
                        self.vars[k].set(v)
        except (OSError, ValueError):
            pass

    def _save(self):
        try:
            with open(SETTINGS, 'w', encoding='utf8') as f:
                json.dump({k: v.get() for k, v in self.vars.items()}, f, indent=1)
        except OSError:
            pass

    def write(self, text):
        self.q.put(text)

    def _poll(self):
        while not self.q.empty():
            self.log.insert('end', self.q.get())
            self.log.see('end')
        self.after(100, self._poll)

    def _get(self, key):
        v = self.vars[key].get().strip()
        return v or None

    def _thread(self, fn):
        self._save()

        def work():
            try:
                fn()
            except Exception as e:      # show any error to the user
                self.write(f'\nERROR: {e}\n{traceback.format_exc()}\n')
        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------------------ actions
    def create_input(self):
        psux, inp = self._get('psux'), self._get('input')
        if not psux:
            return messagebox.showwarning('QRA Report Tool', 'Select the SAFETI study (.psux) first.')
        if not inp:
            inp = os.path.join(os.path.dirname(psux), 'Study Input.xlsx')
            self.vars['input'].set(inp)
        if os.path.exists(inp) and not messagebox.askyesno('QRA Report Tool', f'{inp}\nexists. Overwrite?'):
            return

        def job():
            from .inputs import create_input_workbook
            from .safeti.psux import Psux
            rrp_names = None
            if self._get('rrp'):
                from .safeti.rrp_report import parse_rrp_report
                rrp_names = list(parse_rrp_report(self._get('rrp')))
            self.write('Reading model ...\n')
            create_input_workbook(inp, Psux(psux), rrp_names)
            self.write(f'Created {inp}\nFill it, save it, then press Generate.\n')
        self._thread(job)

    def run(self):
        missing = [label for key, label, _, _, req in FIELDS if req and not self._get(key)]
        if missing:
            return messagebox.showwarning('QRA Report Tool', 'Missing: ' + ', '.join(missing))

        def job():
            from .pipeline import run
            self.write('\n' + '-' * 60 + '\n')
            res = run(self._get('psux'), self._get('input'), self._get('out'), self._get('rrp'),
                      self._get('templates'), self._get('report'), log=lambda m: self.write(m + '\n'))
            for f in res['findings']:
                if f.severity == 'ERROR':
                    self.write(f'  ERROR {f.check} {f.item}: {f.message}\n')
            self.write('Done.\n')
        self._thread(job)

    def open_out(self):
        p = self._get('out')
        if p and os.path.isdir(p):
            if sys.platform.startswith('win'):
                os.startfile(p)
            else:
                subprocess.Popen(['xdg-open' if sys.platform.startswith('linux') else 'open', p])


def main():
    App().mainloop()


if __name__ == '__main__':
    main()
