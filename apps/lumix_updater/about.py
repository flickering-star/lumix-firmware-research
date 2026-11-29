"""Repository links and the credits shipped with the application."""
from __future__ import annotations

from pathlib import Path
import re
import sys
import tkinter as tk
from tkinter import ttk
from urllib.parse import urljoin
import webbrowser

from . import __version__
from .scrolling import bind_scrolling

REPOSITORY = 'https://github.com/flickering-star/lumix-firmware-research'


def credits_text():
    candidates = [Path(__file__).resolve().parents[2] / 'CREDITS.md']
    if getattr(sys, 'frozen', False):
        candidates = [Path(getattr(sys, '_MEIPASS', Path(sys.executable).parent)) / 'CREDITS.md',
                      Path(sys.executable).parent / 'CREDITS.md', *candidates]
    for path in candidates:
        if path.is_file():
            return path.read_text(encoding='utf-8')
    return '[View project credits](' + REPOSITORY + '/blob/main/CREDITS.md)'


def show_help(parent):
    window = tk.Toplevel(parent)
    window.title('Lumix Firmware Updater — Help & credits')
    window.geometry('760x620')
    window.minsize(520,360)
    window.transient(parent)
    outer = ttk.Frame(window,padding=18)
    outer.pack(fill='both',expand=True)
    ttk.Label(outer,text='Lumix Firmware Updater '+__version__,
              font=('TkDefaultFont',14,'bold')).pack(anchor='w')
    ttk.Button(outer,text='Open project repository',
               command=lambda:webbrowser.open(REPOSITORY)).pack(anchor='w',pady=(10,4))
    ttk.Label(outer,text=REPOSITORY,wraplength=700).pack(anchor='w',pady=(0,12))
    body = ttk.Frame(outer)
    body.pack(fill='both',expand=True)
    text = tk.Text(body,wrap='word',width=1,relief='flat',padx=8,pady=8,
                   font=('TkDefaultFont',11))
    scrollbar = ttk.Scrollbar(body,orient='vertical',command=text.yview)
    text.configure(yscrollcommand=scrollbar.set)
    scrollbar.pack(side='right',fill='y')
    text.pack(side='left',fill='both',expand=True)
    text.tag_configure('heading',font=('TkDefaultFont',13,'bold'),spacing3=8)
    for line in credits_text().splitlines():
        heading = line.startswith('#')
        line = re.sub(r'^#+\s*|^> ?', '', line).replace('**','').replace('`','')
        at = 0
        for match in re.finditer(r'\[([^\]]+)\]\(([^)]+)\)',line):
            text.insert('end',line[at:match.start()])
            tag = 'link'+str(len(text.tag_names()))
            target = urljoin(REPOSITORY+'/blob/main/',match.group(2))
            text.insert('end',match.group(1),tag)
            text.tag_configure(tag,underline=True)
            text.tag_bind(tag,'<Button-1>',lambda event,url=target:webbrowser.open(url))
            text.tag_bind(tag,'<Enter>',lambda event:text.configure(cursor='hand2'))
            text.tag_bind(tag,'<Leave>',lambda event:text.configure(cursor='xterm'))
            at = match.end()
        text.insert('end',line[at:]+'\n','heading' if heading else ())
    text.configure(state='disabled')
    bind_scrolling(body,text)
    ttk.Button(outer,text='Close',command=window.destroy).pack(anchor='e',pady=(12,0))
    window.bind('<Escape>',lambda event:window.destroy())
    return window
