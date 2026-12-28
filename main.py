# -*- coding: utf-8 -*-
"""बांधकाम व्यवस्थापन - पूर्णपणे ऑफलाइन Kivy + SQLite अॅप."""
import os, sys, json, sqlite3, shutil
from datetime import datetime
from pathlib import Path

from kivy.app import App
from kivy.metrics import dp
from kivy.core.window import Window
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.textinput import TextInput
from kivy.uix.popup import Popup
from kivy.uix.spinner import Spinner
from kivy.uix.filechooser import FileChooserListView
from kivy.uix.widget import Widget
from kivy.utils import platform

APP_NAME = "बांधकाम व्यवस्थापन"
DEFAULT_RENTED = ["प्लेट", "शिखंजे", "जॅक", "स्पॅन", "छोटे मशीन"]
DEFAULT_PURCHASED = ["Plywood", "फळी आणि पट्टी", "बांबू"]
DEFAULT_SITES = ["स्टोअर रूम", "कोल्हापूर साईट", "पुणे साईट"]

COLORS = {
    "navy": (0.10, 0.18, 0.30, 1), "blue": (0.12, 0.36, 0.68, 1),
    "green": (0.12, 0.48, 0.30, 1), "orange": (0.78, 0.40, 0.10, 1),
    "bg": (0.95, 0.96, 0.98, 1), "white": (1, 1, 1, 1),
    "muted": (0.35, 0.39, 0.45, 1), "red": (0.70, 0.18, 0.16, 1),
}


def today():
    return datetime.now().strftime("%Y-%m-%d")


def money(value):
    try:
        return f"₹ {float(value):,.2f}"
    except Exception:
        return "₹ 0.00"


class Store:
    TABLES = ["rentals", "purchases", "sites", "workers", "usage", "sales"]

    def __init__(self, path):
        self.path = str(path)
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        self.db = sqlite3.connect(self.path)
        self.db.row_factory = sqlite3.Row
        self.create()

    def create(self):
        c = self.db.cursor()
        c.executescript('''
        PRAGMA foreign_keys=ON;
        CREATE TABLE IF NOT EXISTS rentals(id INTEGER PRIMARY KEY, item TEXT NOT NULL, rate REAL NOT NULL DEFAULT 0, qty REAL NOT NULL DEFAULT 1, amount REAL NOT NULL DEFAULT 0, taken TEXT, due TEXT, returned TEXT, site_id INTEGER, status TEXT NOT NULL DEFAULT 'चालू', notes TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS purchases(id INTEGER PRIMARY KEY, item TEXT NOT NULL, qty REAL NOT NULL DEFAULT 0, unit_price REAL NOT NULL DEFAULT 0, total REAL NOT NULL DEFAULT 0, date TEXT, sold_qty REAL NOT NULL DEFAULT 0, sold_amount REAL NOT NULL DEFAULT 0, site_id INTEGER, notes TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS sites(id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, address TEXT DEFAULT '', notes TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS workers(id INTEGER PRIMARY KEY, name TEXT NOT NULL, phone TEXT DEFAULT '', role TEXT DEFAULT '', daily_wage REAL NOT NULL DEFAULT 0, site_id INTEGER, active INTEGER NOT NULL DEFAULT 1);
        CREATE TABLE IF NOT EXISTS usage(id INTEGER PRIMARY KEY, item_type TEXT NOT NULL, item_id INTEGER NOT NULL, qty REAL NOT NULL DEFAULT 1, date TEXT, site_id INTEGER, notes TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS sales(id INTEGER PRIMARY KEY, purchase_id INTEGER NOT NULL, qty REAL NOT NULL, unit_price REAL NOT NULL, amount REAL NOT NULL, date TEXT, notes TEXT DEFAULT '');
        ''')
        self.db.commit()
        if not self.rows("sites"):
            for name in DEFAULT_SITES:
                c.execute("INSERT OR IGNORE INTO sites(name) VALUES(?)", (name,))
        self.db.commit()

    def rows(self, table, where="", args=()):
        if table not in self.TABLES: raise ValueError("Invalid table")
        sql = f"SELECT * FROM {table} {where} ORDER BY id DESC"
        return self.db.execute(sql, args).fetchall()

    def add(self, table, data):
        if table not in self.TABLES: raise ValueError("Invalid table")
        keys = list(data.keys())
        sql = f"INSERT INTO {table} ({','.join(keys)}) VALUES ({','.join('?' for _ in keys)})"
        cur = self.db.execute(sql, [data[k] for k in keys]); self.db.commit(); return cur.lastrowid

    def update(self, table, row_id, data):
        if table not in self.TABLES: raise ValueError("Invalid table")
        keys = list(data.keys())
        self.db.execute(f"UPDATE {table} SET {','.join(k+'=?' for k in keys)} WHERE id=?", [data[k] for k in keys]+[row_id]); self.db.commit()

    def delete(self, table, row_id):
        if table not in self.TABLES: raise ValueError("Invalid table")
        self.db.execute(f"DELETE FROM {table} WHERE id=?", (row_id,)); self.db.commit()

    def site_name(self, site_id):
        if not site_id: return "साइट निवडलेली नाही"
        r = self.db.execute("SELECT name FROM sites WHERE id=?", (site_id,)).fetchone()
        return r[0] if r else "-"

    def backup(self, path):
        data = {t: [dict(r) for r in self.db.execute(f"SELECT * FROM {t} ORDER BY id ASC").fetchall()] for t in self.TABLES}
        payload = {"app": "ConstructionSiteMarathi", "version": 1, "exported_at": datetime.now().isoformat(), "data": data}
        with open(path, "w", encoding="utf-8") as f: json.dump(payload, f, ensure_ascii=False, indent=2)

    def restore(self, path):
        with open(path, "r", encoding="utf-8") as f: payload = json.load(f)
        if payload.get("app") != "ConstructionSiteMarathi" or not isinstance(payload.get("data"), dict):
            raise ValueError("ही योग्य बॅकअप फाईल नाही.")
        data = payload["data"]
        cur = self.db.cursor()
        cur.execute("PRAGMA foreign_keys=OFF")
        try:
            for t in self.TABLES:
                if t in data and isinstance(data[t], list):
                    cur.execute(f"DELETE FROM {t}")
                    for row in data[t]:
                        if not isinstance(row, dict): continue
                        cols = [k for k in row if k in {x[1] for x in cur.execute(f'PRAGMA table_info({t})').fetchall()}]
                        if cols:
                            cur.execute(f"INSERT INTO {t} ({','.join(cols)}) VALUES ({','.join('?' for _ in cols)})", [row[k] for k in cols])
            self.db.commit()
        except Exception:
            self.db.rollback(); raise
        finally: cur.execute("PRAGMA foreign_keys=ON")

    def close(self): self.db.close()


class MarathiApp(App):
    title = APP_NAME

    def build(self):
        Window.clearcolor = COLORS["bg"]
        if platform == "android":
            base = Path(self.user_data_dir)
        else:
            base = Path.home() / ".construction_site_marathi"
        base.mkdir(parents=True, exist_ok=True)
        self.base = base
        self.store = Store(base / "construction.db")
        self.current = "dashboard"
        self.root_box = BoxLayout(orientation="vertical", spacing=dp(6), padding=dp(8))
        self.header = Label(text=f"[b]{APP_NAME}[/b]", markup=True, color=COLORS["navy"], font_size="22sp", size_hint_y=None, height=dp(48))
        self.root_box.add_widget(self.header)
        self.nav = GridLayout(cols=4, spacing=dp(4), size_hint_y=None, height=dp(48))
        for key, label in [("dashboard","मुख्य"),("rentals","भाडे"),("purchases","खरेदी"),("site","साइट")]:
            b = Button(text=label, background_normal="", background_color=COLORS["blue"], color=COLORS["white"], font_size="14sp")
            b.bind(on_release=lambda _b, k=key: self.show(k)); self.nav.add_widget(b)
        self.root_box.add_widget(self.nav)
        self.body = BoxLayout(orientation="vertical")
        self.root_box.add_widget(self.body)
        self.show("dashboard")
        return self.root_box

    def label(self, text, size=15, color=None, height=None, markup=False):
        return Label(text=str(text), markup=markup, font_size=f"{size}sp", color=color or COLORS["navy"], size_hint_y=None, height=dp(height or 34), halign="left", valign="middle")

    def button(self, text, callback, color=None, height=44):
        b = Button(text=text, size_hint_y=None, height=dp(height), background_normal="", background_color=color or COLORS["blue"], color=COLORS["white"], font_size="15sp")
        b.bind(on_release=callback); return b

    def page(self, title):
        self.body.clear_widgets()
        box = BoxLayout(orientation="vertical", spacing=dp(7))
        box.add_widget(self.label(title, 19, COLORS["navy"], 38))
        self.body.add_widget(box)
        return box

    def scroll_list(self, parent):
        scroll = ScrollView()
        grid = GridLayout(cols=1, spacing=dp(6), size_hint_y=None, padding=(0, dp(4)))
        grid.bind(minimum_height=grid.setter("height")); scroll.add_widget(grid); parent.add_widget(scroll)
        return grid

    def card(self, grid, title, detail, actions=None):
        card = BoxLayout(orientation="vertical", padding=dp(9), spacing=dp(3), size_hint_y=None)
        card.bind(minimum_height=card.setter("height"))
        card.add_widget(self.label(f"[b]{title}[/b]", 16, COLORS["navy"], 28, True))
        card.add_widget(self.label(detail, 13, COLORS["muted"], 50))
        if actions:
            row = BoxLayout(size_hint_y=None, height=dp(38), spacing=dp(5))
            for txt, fn in actions: row.add_widget(self.button(txt, fn, COLORS["orange"], 36))
            card.add_widget(row)
        from kivy.graphics import Color, RoundedRectangle
        with card.canvas.before:
            Color(1,1,1,1); card.bg = RoundedRectangle(pos=card.pos, size=card.size, radius=[dp(8)])
        card.bind(pos=lambda w,v: setattr(w.bg,"pos",v), size=lambda w,v: setattr(w.bg,"size",v))
        grid.add_widget(card)

    def show(self, section):
        self.current = section
        if section == "dashboard": return self.dashboard()
        if section == "rentals": return self.rentals()
        if section == "purchases": return self.purchases()
        if section == "site": return self.sites_page()
        if section == "workers": return self.workers_page()
        if section == "usage": return self.usage_page()

    def dashboard(self):
        box = self.page("आढावा")
        rentals = self.store.rows("rentals", "WHERE status='चालू'")
        purchases = self.store.rows("purchases")
        sites = self.store.rows("sites")
        workers = self.store.rows("workers", "WHERE active=1")
        rent_total = sum(float(x['amount'] or 0) for x in rentals)
        buy_total = sum(float(x['total'] or 0) for x in purchases)
        sold_total = sum(float(x['sold_amount'] or 0) for x in purchases)
        grid = GridLayout(cols=2, spacing=dp(7), size_hint_y=None, height=dp(160))
        for title, value in [("चालू भाडे",money(rent_total)),("खरेदी गुंतवणूक",money(buy_total)),("विक्री रक्कम",money(sold_total)),("कामगार",str(len(workers)))]:
            tile = BoxLayout(orientation="vertical", padding=dp(8))
            tile.add_widget(self.label(title,13,COLORS["muted"],30)); tile.add_widget(self.label(value,18,COLORS["blue"],45))
            grid.add_widget(tile)
        box.add_widget(grid)
        box.add_widget(self.label(f"एकूण साइट: {len(sites)}    |    एकूण खरेदी: {money(buy_total)}",13,COLORS["muted"],34))
        box.add_widget(self.button("कामगार व्यवस्थापन", lambda *_: self.show("workers"), COLORS["green"]))
        box.add_widget(self.button("साइटवर वापरलेले सामान", lambda *_: self.show("usage"), COLORS["green"]))
        box.add_widget(self.button("बॅकअप Export / Import", lambda *_: self.backup_menu(), COLORS["orange"]))
        box.add_widget(Widget())
        box.add_widget(self.label("टीप: प्रत्येक डिव्हाइसचा डेटा स्वतंत्र आहे. नियमित बॅकअप घ्या.",12,COLORS["muted"],42))

    def form(self, title, fields, on_save, initial=None):
        initial = initial or {}; content = BoxLayout(orientation="vertical", spacing=dp(7), padding=dp(10))
        scroll = ScrollView(); inner = BoxLayout(orientation="vertical", spacing=dp(6), size_hint_y=None); inner.bind(minimum_height=inner.setter("height")); scroll.add_widget(inner)
        inputs = {}
        for key, caption, kind in fields:
            inner.add_widget(self.label(caption,13,COLORS["muted"],25))
            if kind == "site":
                options = [str(r['id'])+"|"+r['name'] for r in self.store.rows('sites')]
                vals = ["0|साइट निवडलेली नाही"] + options
                current = str(initial.get(key,0) or 0)
                default = next((v for v in vals if v.startswith(current+"|")), vals[0])
                w = Spinner(text=default, values=vals, size_hint_y=None, height=dp(42))
            elif kind == "status":
                vals = ["चालू", "परत केलेले"]
                w = Spinner(text=initial.get(key,"चालू"), values=vals, size_hint_y=None, height=dp(42))
            else:
                w = TextInput(text=str(initial.get(key,"")), multiline=False, hint_text=caption, size_hint_y=None, height=dp(42), input_filter="float" if kind == "number" else None)
            inputs[key] = w; inner.add_widget(w)
        content.add_widget(scroll)
        row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        pop = Popup(title=title, content=content, size_hint=(.94,.9), auto_dismiss=False)
        def save(*_):
            try:
                data = {}
                for key, _, kind in fields:
                    value = inputs[key].text.strip()
                    if kind == "number": data[key] = float(value or 0)
                    elif kind == "site": data[key] = int(value.split("|",1)[0]) or None
                    else: data[key] = value
                on_save(data); pop.dismiss(); self.show(self.current)
            except Exception as e: self.message("माहिती तपासा", str(e))
        row.add_widget(self.button("जतन करा", save, COLORS["green"]))
        row.add_widget(self.button("रद्द", lambda *_: pop.dismiss(), COLORS["red"]))
        content.add_widget(row); pop.open()

    def message(self, title, msg):
        p = Popup(title=title, content=Label(text=str(msg)), size_hint=(.85,.35)); p.open()

    def rentals(self):
        box = self.page("भाड्याचे सामान")
        box.add_widget(self.button("+ नवीन भाडे नोंद", lambda *_: self.form("भाड्याचे सामान जोडा", [("item","सामानाचे नाव","text"),("rate","प्रति नग भाडे (₹)","number"),("qty","संख्या","number"),("amount","एकूण भाडे रक्कम (₹)","number"),("taken","घेतल्याची तारीख (YYYY-MM-DD)","text"),("due","परत करण्याची तारीख (YYYY-MM-DD)","text"),("site_id","साइट","site"),("notes","शेरा","text")], lambda d:self.store.add("rentals",d)|0), COLORS["green"]))
        grid = self.scroll_list(box)
        for r in self.store.rows("rentals"):
            detail = f"संख्या: {r['qty']} | दर: {money(r['rate'])} | रक्कम: {money(r['amount'])}\nघेतले: {r['taken'] or '-'} | परत तारीख: {r['due'] or '-'}\nसाइट: {self.store.site_name(r['site_id'])} | स्थिती: {r['status']}"
            def returned(_b, rid=r['id']): self.store.update('rentals',rid,{'status':'परत केलेले','returned':today()}); self.rentals()
            acts = [] if r['status']=="परत केलेले" else [("परत केले",returned)]
            self.card(grid, r['item'], detail, acts)

    def purchases(self):
        box = self.page("विकत घेतलेले सामान")
        box.add_widget(self.button("+ नवीन खरेदी नोंद", lambda *_: self.form("खरेदी नोंद", [("item","सामानाचे नाव","text"),("qty","एकूण संख्या","number"),("unit_price","एका नगाची किंमत (₹)","number"),("total","एकूण किंमत (₹)","number"),("date","खरेदी तारीख (YYYY-MM-DD)","text"),("site_id","साइट","site"),("notes","शेरा","text")], lambda d:self.store.add("purchases",d)), COLORS["green"]))
        rows = self.store.rows("purchases")
        invested = sum(float(r['total'] or 0) for r in rows); sold = sum(float(r['sold_amount'] or 0) for r in rows)
        box.add_widget(self.label(f"एकूण खरेदी: {money(invested)}    |    विक्री: {money(sold)}    |    निव्वळ: {money(invested-sold)}",13,COLORS["green"],38))
        grid = self.scroll_list(box)
        for r in rows:
            remaining = float(r['qty'] or 0)-float(r['sold_qty'] or 0)
            detail = f"Quantity: {r['qty']} | दर: {money(r['unit_price'])} | एकूण: {money(r['total'])}\nविकले: {r['sold_qty']} | शिल्लक: {remaining} | विक्री: {money(r['sold_amount'])}\nतारीख: {r['date'] or '-'} | साइट: {self.store.site_name(r['site_id'])}"
            self.card(grid,r['item'],detail,[("विक्री नोंद",lambda _b,rid=r['id']:self.sale_form(rid))])

    def sale_form(self, purchase_id):
        r = next(x for x in self.store.rows('purchases') if x['id']==purchase_id)
        remaining = float(r['qty'])-float(r['sold_qty'])
        self.form("विक्री नोंद",[("qty",f"विकलेली संख्या (शिल्लक {remaining})","number"),("unit_price","विक्री दर (₹)","number"),("date","विक्री तारीख (YYYY-MM-DD)","text"),("notes","शेरा","text")],lambda d:self.record_sale(r,d),{"unit_price":r['unit_price'],"date":today()})

    def record_sale(self, r, d):
        qty=float(d['qty']); remaining=float(r['qty'])-float(r['sold_qty'])
        if qty<=0 or qty>remaining: raise ValueError("विक्री संख्या शिल्लक संख्येपेक्षा जास्त असू शकत नाही.")
        amount=qty*float(d['unit_price'])
        self.store.add('sales',{'purchase_id':r['id'],'qty':qty,'unit_price':d['unit_price'],'amount':amount,'date':d['date'],'notes':d['notes']})
        self.store.update('purchases',r['id'],{'sold_qty':float(r['sold_qty'])+qty,'sold_amount':float(r['sold_amount'])+amount})

    def sites_page(self):
        box=self.page("साइट व्यवस्थापन")
        box.add_widget(self.button("+ नवीन साइट",lambda *_:self.form("साइट जोडा",[("name","साइटचे नाव","text"),("address","पत्ता","text"),("notes","शेरा","text")],lambda d:self.store.add('sites',d)),COLORS['green']))
        box.add_widget(self.button("कामगार व्यवस्थापन",lambda *_:self.show('workers')))
        box.add_widget(self.button("साइटवरील सामान वापर",lambda *_:self.show('usage')))
        grid=self.scroll_list(box)
        for s in self.store.rows('sites'):
            w=len(self.store.rows('workers','WHERE site_id=? AND active=1',(s['id'],)))
            self.card(grid,s['name'],f"पत्ता: {s['address'] or '-'}\nकामगार: {w}")

    def workers_page(self):
        box=self.page("कामगार व्यवस्थापन")
        box.add_widget(self.button("+ कामगार जोडा",lambda *_:self.form("कामगार माहिती",[("name","कामगाराचे नाव","text"),("phone","मोबाईल क्रमांक","text"),("role","कामाचे स्वरूप","text"),("daily_wage","रोजंदारी (₹)","number"),("site_id","साइट","site")],lambda d:self.store.add('workers',d)),COLORS['green']))
        grid=self.scroll_list(box)
        for w in self.store.rows('workers'):
            self.card(grid,w['name'],f"काम: {w['role'] or '-'} | रोजंदारी: {money(w['daily_wage'])}\nमोबाईल: {w['phone'] or '-'} | साइट: {self.store.site_name(w['site_id'])}")

    def usage_page(self):
        box=self.page("साइटवर वापरलेले सामान")
        box.add_widget(self.button("+ वापर नोंद",lambda *_:self.usage_form(),COLORS['green']))
        grid=self.scroll_list(box)
        for u in self.store.rows('usage'):
            if u['item_type']=='rental':
                x=next((z for z in self.store.rows('rentals') if z['id']==u['item_id']),None); name=x['item'] if x else 'काढलेली नोंद'
                kind='भाड्याचे'
            else:
                x=next((z for z in self.store.rows('purchases') if z['id']==u['item_id']),None); name=x['item'] if x else 'काढलेली नोंद'
                kind='विकत घेतलेले'
            self.card(grid,name,f"प्रकार: {kind} | संख्या: {u['qty']}\nतारीख: {u['date']} | साइट: {self.store.site_name(u['site_id'])}")

    def usage_form(self):
        rentals=self.store.rows('rentals'); purchases=self.store.rows('purchases')
        choices=[f"भाडे|{x['id']}|{x['item']}" for x in rentals]+[f"खरेदी|{x['id']}|{x['item']}" for x in purchases]
        if not choices: return self.message("नोंद उपलब्ध नाही","आधी भाड्याचे किंवा विकत घेतलेले सामान जोडा.")
        content=BoxLayout(orientation='vertical',padding=dp(10),spacing=dp(8)); sp=Spinner(text=choices[0],values=choices,size_hint_y=None,height=dp(44)); content.add_widget(self.label('सामान निवडा'));content.add_widget(sp)
        qty=TextInput(hint_text='वापरलेली संख्या',text='1',input_filter='float',multiline=False,size_hint_y=None,height=dp(44));content.add_widget(qty)
        sitevals=[f"{s['id']}|{s['name']}" for s in self.store.rows('sites')]; site=Spinner(text=sitevals[0] if sitevals else '0|-',values=sitevals,size_hint_y=None,height=dp(44));content.add_widget(self.label('साइट'));content.add_widget(site)
        date=TextInput(text=today(),hint_text='तारीख YYYY-MM-DD',multiline=False,size_hint_y=None,height=dp(44));content.add_widget(date)
        pop=Popup(title='सामान वापर नोंद',content=content,size_hint=(.92,.7),auto_dismiss=False)
        def save(*_):
            try:
                kind,rid,_name=sp.text.split('|',2); q=float(qty.text); sid=int(site.text.split('|',1)[0]);
                if q<=0: raise ValueError('संख्या शून्यापेक्षा जास्त असावी.')
                self.store.add('usage',{'item_type':'rental' if kind=='भाडे' else 'purchase','item_id':int(rid),'qty':q,'date':date.text,'site_id':sid})
                pop.dismiss();self.usage_page()
            except Exception as e:self.message('माहिती तपासा',e)
        row=BoxLayout(size_hint_y=None,height=dp(44),spacing=dp(6));row.add_widget(self.button('जतन करा',save,COLORS['green']));row.add_widget(self.button('रद्द',lambda *_:pop.dismiss(),COLORS['red']));content.add_widget(row);pop.open()

    def backup_menu(self):
        content=BoxLayout(orientation='vertical',padding=dp(10),spacing=dp(8))
        content.add_widget(self.label('बॅकअप फाईल निवडा किंवा नवीन बॅकअप तयार करा.',13,COLORS['muted'],48))
        pop=Popup(title='बॅकअप Export / Import',content=content,size_hint=(.94,.85))
        content.add_widget(self.button('बॅकअप Export करा',lambda *_:(self.export_backup(),pop.dismiss()),COLORS['green']))
        chooser=FileChooserListView(path=str(Path.home()),filters=['*.json'],size_hint_y=1)
        content.add_widget(chooser)
        content.add_widget(self.button('निवडलेली फाईल Import करा',lambda *_:self.import_backup(chooser.selection,pop),COLORS['blue']))
        content.add_widget(self.button('बंद करा',lambda *_:pop.dismiss(),COLORS['red']))
        pop.open()

    def export_backup(self):
        stamp=datetime.now().strftime('%Y%m%d_%H%M%S'); path=self.base/f"Construction_Backup_{stamp}.json"
        self.store.backup(path)
        self.message('बॅकअप तयार झाला',f"फाईल येथे जतन केली आहे:\n{path}\nही फाईल दुसऱ्या डिव्हाइसवर कॉपी करा.")

    def import_backup(self, selection, pop):
        if not selection:return self.message('फाईल निवडा','कृपया JSON बॅकअप फाईल निवडा.')
        try:
            self.store.restore(selection[0]);pop.dismiss();self.message('यशस्वी','बॅकअप Import झाला.');self.show(self.current)
        except Exception as e:self.message('Import अयशस्वी',e)

    def on_stop(self):
        try:self.store.close()
        except Exception:pass


if __name__ == '__main__':
    MarathiApp().run()
