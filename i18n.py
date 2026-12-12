"""UI-only translations. The V2.3.1 project schema and numerical engine stay unchanged."""
import json, os, locale, sys
from pathlib import Path
import tkinter as tk
from tkinter import ttk
ROOT=Path(__file__).resolve().parent
EN=json.loads((ROOT/'locales_en.json').read_text(encoding='utf8'))
_lang='zh'

def language():return _lang

def tr(text):
    return EN.get(text,text) if _lang=='en' and isinstance(text,str) else text

def localize_message(text):
    if _lang!='en':return text
    if text in EN:return EN[text]
    # Only for model-generated diagnostic messages, never for user-entered text fields.
    for key in sorted(EN,key=len,reverse=True):
        if len(key)>5 and key in text:text=text.replace(key,EN[key])
    return text

def preference_path():
    base=Path(os.environ.get('LOCALAPPDATA') or os.environ.get('XDG_CONFIG_HOME') or Path.home()/'.config')
    return base/'DKI-MDM-Studio'/'settings.json'

def set_language(value,persist=False):
    global _lang
    _lang=value if value in ('zh','en') else 'zh'
    if persist:
        try:
            p=preference_path();p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps({'language':_lang}),encoding='utf8');tmp.replace(p)
        except OSError:pass

def load_preference():
    value=os.environ.get('DKI_LANG')
    if value not in ('zh','en'):
        try:value=json.loads(preference_path().read_text(encoding='utf8')).get('language')
        except (OSError,ValueError,AttributeError):pass
    if value not in ('zh','en'):
        try:
            lang=(locale.getlocale()[0] or '').lower()
            if sys.platform=='win32':
                import ctypes
                langid=ctypes.windll.kernel32.GetUserDefaultUILanguage();lang='zh' if langid & 0x3ff==4 else 'en'
            value='zh' if lang.startswith(('zh','chinese')) else 'en'
        except Exception:value='en'
    set_language(value)

def example_path(root,file):
    p=root/file
    alt=p.with_name(p.stem+'_en'+p.suffix)
    return alt if _lang=='en' and alt.exists() else p

def localized_blank(p):
    # Only brand-new default labels. Do not translate loaded projects or edited values.
    p['name']=tr(p['name'])
    for d in p['domains']:
        d['name']=tr(d['name'])
        for e in d['elements']:e['name']=tr(e['name'])
    for s in p['stages']:s['name']=tr(s['name'])
    return p

def canonical_combo(parent,var,values,**kwargs):
    """Translated display; canonical StringVar remains stable across languages."""
    vals=list(values);display=tk.StringVar(master=parent)
    box=ttk.Combobox(parent,textvariable=display,values=[tr(x) for x in vals],state='readonly',**kwargs)
    box._display_variable=display
    def sync(*_):
        if var.get() in vals:box.current(vals.index(var.get()))
    def chosen(event):
        i=box.current()
        if i>=0:var.set(vals[i])
    token=var.trace_add('write',sync)
    box.bind('<<ComboboxSelected>>',chosen,add='+')
    box.bind('<Destroy>',lambda e:var.trace_remove('write',token) if e.widget==box else None,add='+')
    sync();return box
