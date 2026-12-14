# -*- coding: utf-8 -*-
"""
An Coffee · Bán hàng - máy tính tiền offline cho quán.
Chỉ dùng thư viện chuẩn Python 3.8+. Dữ liệu: du-lieu/pos.db, sao lưu: du-lieu/sao-luu/
Tiền luôn là số nguyên (đồng).
"""
import base64
import datetime
import hashlib
import ipaddress
import json
import os
import re
import shutil
import socket
import sqlite3
import ssl
import subprocess
import sys
import threading
import traceback
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get('POS_DATA') or os.path.join(BASE, 'du-lieu')
DB = os.path.join(DATA, 'pos.db')
BACKUP = os.path.join(DATA, 'sao-luu')
HOST = '127.0.0.1'  # chỉ chính máy này mở được
PORT = int(os.environ.get('POS_PORT') or 8090)
LOCK = threading.Lock()
VERSION = '1.1'
KHO = 'HongDuck2502/An-coffee-pos'  # kho GitHub chứa bản cập nhật, dạng 'tài-khoản/tên-kho'. Trống thì ẩn phần cập nhật
NGUON = os.environ.get('POS_NGUON') or (KHO and 'https://raw.githubusercontent.com/%s/main/' % KHO)
TEP = ('server.py', 'index.html', 'HUONG_DAN.md', 'chung-chi.pem')  # chỉ những tệp này được thay khi cập nhật
MO_LAI = threading.Event()
CAP_NHAT = threading.Lock()


class E(Exception):
    """Lỗi nghiệp vụ, hiện thẳng cho người dùng."""


SCHEMA = """
create table if not exists settings(key text primary key, value text);
create table if not exists tables(
  id integer primary key autoincrement, name text not null, area text default '', active integer default 1);
create table if not exists items(
  id integer primary key autoincrement, name text not null, grp text default '', khu text default 'pc',
  sizes text not null, topping integer default 0, out integer default 0, active integer default 1);
create table if not exists orders(
  id integer primary key autoincrement, seq integer, code text, table_id integer, label text,
  no integer default 0, status text default 'open', opened text, closed text, day text, shift_id integer,
  disc_type text default 'd', disc_value integer default 0, gross integer default 0, discount integer default 0,
  total integer default 0, cash integer default 0, bank integer default 0, card integer default 0,
  given integer default 0, void_reason text default '');
create index if not exists ix_orders on orders(status, day);
create table if not exists lines(
  id integer primary key autoincrement, order_id integer not null, item_id integer, name text, grp text,
  khu text, size text default '', tops text default '[]', note text default '', price integer not null,
  qty integer not null, sent integer default 0, done integer default 0, sent_at text);
create index if not exists ix_lines on lines(order_id);
create table if not exists cancels(
  id integer primary key autoincrement, order_id integer, label text, name text, qty integer, amount integer,
  reason text, ts text, day text);
create table if not exists shifts(
  id integer primary key autoincrement, who text, opened text, day text, start integer default 0,
  closed text, counted integer, note text default '', summary text);
create table if not exists cash_moves(
  id integer primary key autoincrement, shift_id integer, kind text, amount integer, note text, ts text);
"""

DEFAULTS = {'shop': 'An Coffee & Food', 'address': '', 'phone': '', 'footer': 'An xin cảm ơn quý khách!',
            'paper': '80', 'bank_info': '', 'kitchen_print': '1',
            'paper_bep': '80', 'allow_tam': '1', 'send_on_pay': '1',
            'ten_pc': 'Pha chế', 'ten_bep': 'Bếp', 'ten_k3': '', 'ten_k4': '',
            # Máy in: tên máy in Windows hoặc IP máy in LAN, trống là hiện hộp thoại in
            'prn_bill': '', 'prn_pc': '', 'prn_bep': '', 'prn_k3': '', 'prn_k4': ''}
KHU = ('pc', 'bep', 'k3', 'k4')


def now():
    return datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')


def today():
    return datetime.date.today().isoformat()


def money(v, label='Số tiền'):
    try:
        n = int(round(float(v or 0)))
    except (TypeError, ValueError, OverflowError):
        raise E(label + ' không hợp lệ')
    if n < 0:
        raise E(label + ' không được âm')
    return n


def text(d, k):
    return str(d.get(k) or '').strip()


def connect():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c


def rows(c, sql, p=()):
    return [dict(r) for r in c.execute(sql, p)]


def one(c, sql, p=()):
    r = c.execute(sql, p).fetchone()
    return dict(r) if r else None


def setting(c, k):
    return one(c, 'select value from settings where key=?', (k,))['value']


def init_db():
    os.makedirs(DATA, exist_ok=True)
    c = connect()
    with c:
        c.executescript(SCHEMA)
        for k, v in DEFAULTS.items():
            c.execute('insert or ignore into settings values(?,?)', (k, v))
        # Máy mới: nạp sẵn thực đơn và bàn đi kèm gói cài
        f = os.path.join(BASE, 'thuc-don-san.json')
        if os.path.exists(f) and not one(c, 'select 1 x from items') and not one(c, 'select 1 x from tables'):
            with open(f, encoding='utf-8') as h:
                d = json.load(h)
            seed(c, d)
    c.close()


def seed(c, d):
    for t in d['tables']:
        c.execute('insert into tables(name,area) values(?,?)', (t['name'], t['area']))
    for i in d['items']:
        c.execute('insert into items(name,grp,khu,sizes,topping) values(?,?,?,?,?)',
                  (i['name'], i['grp'], i['khu'], json.dumps(i['sizes'], ensure_ascii=False), i['topping']))


def do_backup(tag):
    os.makedirs(BACKUP, exist_ok=True)
    path = os.path.join(BACKUP, 'pos_%s_%s.db' % (datetime.datetime.now().strftime('%Y%m%d_%H%M%S'), tag))
    src, dst = connect(), sqlite3.connect(path)
    with dst:
        src.backup(dst)
    dst.close()
    src.close()
    return path


def auto_backup():
    os.makedirs(BACKUP, exist_ok=True)
    stamp = 'pos_' + today().replace('-', '')
    if not any(f.startswith(stamp) and f.endswith('_tudong.db') for f in os.listdir(BACKUP)):
        do_backup('tudong')
    for f in sorted(f for f in os.listdir(BACKUP) if f.endswith('_tudong.db'))[:-30]:
        os.remove(os.path.join(BACKUP, f))


# ------------------------------------------------------------ đọc trạng thái
def load_lines(c, oid):
    out = rows(c, 'select * from lines where order_id=? order by id', (oid,))
    for x in out:
        x['tops'] = json.loads(x['tops'])
    return out


def full(c, o):
    o['lines'] = load_lines(c, o['id'])
    if o['status'] == 'open':
        o['gross'] = sum(x['price'] * x['qty'] for x in o['lines'])
        v = o['gross'] * o['disc_value'] // 100 if o['disc_type'] == '%' else o['disc_value']
        o['discount'] = min(v, o['gross'])
        o['total'] = o['gross'] - o['discount']
    return o


def open_shift(c):
    return one(c, 'select * from shifts where closed is null order by id desc limit 1')


def shift_sum(c, s):
    r = one(c, "select count(*) n, coalesce(sum(total),0) total, coalesce(sum(discount),0) discount, "
               "coalesce(sum(cash),0) cash, coalesce(sum(bank),0) bank, coalesce(sum(card),0) card "
               "from orders where shift_id=? and status='paid'", (s['id'],))
    r['moves'] = rows(c, 'select * from cash_moves where shift_id=? order by id', (s['id'],))
    for k in ('thu', 'chi'):
        r[k] = sum(m['amount'] for m in r['moves'] if m['kind'] == k)
    r['start'] = s['start']
    r['expected'] = s['start'] + r['cash'] + r['thu'] - r['chi']
    return r


def state(c):
    items = rows(c, 'select * from items where active=1 order by grp, name')
    for i in items:
        i['sizes'] = json.loads(i['sizes'])
    s = open_shift(c)
    if s:
        s['sum'] = shift_sum(c, s)
    kitchen = rows(c, "select l.*, o.label from lines l join orders o on o.id=l.order_id where l.sent>l.done "
                      "and l.khu<>'' and o.status in ('open','paid') and l.sent_at>=? order by l.sent_at, l.id",
                   ((datetime.datetime.now() - datetime.timedelta(hours=12)).strftime('%Y-%m-%d %H:%M:%S'),))
    for x in kitchen:
        x['tops'] = json.loads(x['tops'])
    return {'settings': {r['key']: r['value'] for r in rows(c, 'select * from settings')},
            'tables': rows(c, 'select * from tables where active=1 order by area, id'),
            'items': items, 'shift': s, 'kitchen': kitchen, 'now': now(),
            'version': VERSION, 'update': bool(NGUON), 'autostart': tu_mo(),
            'orders': [full(c, o) for o in rows(c, "select * from orders where status='open' order by id")]}


def get_order(c, oid, status='open'):
    o = one(c, 'select * from orders where id=?', (oid,))
    if not o:
        raise E('Không tìm thấy đơn. Hãy tải lại trang.')
    if status and o['status'] != status:
        raise E('Đơn này đã thanh toán.' if status == 'open' else 'Hóa đơn này đã hủy hoặc chưa thanh toán.')
    return o


def table_label(c, tid):
    t = one(c, 'select * from tables where id=? and active=1', (tid,))
    if not t:
        raise E('Không tìm thấy bàn')
    return t['name']


def new_order(c, tid):
    no = 0
    if tid:
        label = table_label(c, tid)
    else:
        no = one(c, 'select coalesce(max(no),0)+1 n from orders where table_id is null and substr(opened,1,10)=?',
                 (today(),))['n']
        label = 'Mang về %d' % no
    return c.execute('insert into orders(table_id,label,no,opened) values(?,?,?,?)', (tid, label, no, now())).lastrowid


# ------------------------------------------------------------ gọi món
def a_state(c, d):
    return None


def a_line_add(c, d):
    it = one(c, 'select * from items where id=? and active=1', (d.get('item_id'),))
    if not it:
        raise E('Món không còn trong thực đơn')
    if it['out']:
        raise E('"%s" đang báo hết' % it['name'])
    sizes, n = json.loads(it['sizes']), money(d.get('size'), 'Cỡ')
    if n >= len(sizes):
        raise E('Cỡ không hợp lệ')
    qty = money(d.get('qty') or 1, 'Số lượng')
    if not 1 <= qty <= 999:
        raise E('Số lượng phải từ 1 đến 999')
    tops, price = [], sizes[n]['p']
    for tid in sorted(d.get('tops') or []):
        t = one(c, 'select * from items where id=? and topping=1 and active=1', (tid,))
        if not t:
            raise E('Topping không còn trong thực đơn')
        p = json.loads(t['sizes'])[0]['p']
        tops.append({'n': t['name'], 'p': p})
        price += p
    tops, note = json.dumps(tops, ensure_ascii=False), text(d, 'note')[:200]
    oid = d.get('order_id')
    if oid:
        get_order(c, oid)
    else:
        oid = new_order(c, d.get('table_id') or None)
    ex = one(c, 'select * from lines where order_id=? and item_id=? and size=? and tops=? and note=? and price=?',
             (oid, it['id'], sizes[n]['n'], tops, note, price))
    if ex:
        if ex['qty'] + qty > 999:
            raise E('Số lượng tối đa 999')
        c.execute('update lines set qty=qty+? where id=?', (qty, ex['id']))
    else:
        c.execute('insert into lines(order_id,item_id,name,grp,khu,size,tops,note,price,qty) values(?,?,?,?,?,?,?,?,?,?)',
                  (oid, it['id'], it['name'], it['grp'], it['khu'], sizes[n]['n'], tops, note, price, qty))
    return {'order_id': oid}


def a_line_set(c, d):
    x = one(c, 'select * from lines where id=?', (d.get('id'),))
    if not x:
        raise E('Món này không còn trong đơn')
    o = get_order(c, x['order_id'])
    qty, ticket = money(d.get('qty'), 'Số lượng'), None
    if qty > 999:
        raise E('Số lượng tối đa 999')
    if qty < x['sent']:
        reason = text(d, 'reason')
        if not reason:
            raise E('Món đã báo chế biến, cần ghi lý do hủy')
        n = x['sent'] - qty
        c.execute('insert into cancels(order_id,label,name,qty,amount,reason,ts,day) values(?,?,?,?,?,?,?,?)',
                  (o['id'], o['label'], (x['name'] + ' ' + x['size']).strip(), n, n * x['price'], reason, now(), today()))
        if x['khu']:
            ticket = {'label': o['label'], 'cancel': reason, 'ts': now(),
                      'lines': [dict(x, qty=n, tops=json.loads(x['tops']))]}
    if qty:
        c.execute('update lines set qty=?, sent=min(sent,?), done=min(done,?) where id=?', (qty, qty, qty, x['id']))
    else:
        c.execute('delete from lines where id=?', (x['id'],))
    oid = o['id']
    if not one(c, 'select 1 x from lines where order_id=?', (oid,)):  # hết món thì trả bàn trống
        c.execute('delete from orders where id=?', (oid,))
        oid = None
    return {'order_id': oid, 'ticket': ticket}


def a_line_note(c, d):
    x = one(c, 'select * from lines where id=?', (d.get('id'),))
    if not x:
        raise E('Món này không còn trong đơn')
    get_order(c, x['order_id'])
    if x['sent']:
        raise E('Món đã báo chế biến nên không sửa được ghi chú. Hãy báo trực tiếp cho pha chế/bếp.')
    c.execute('update lines set note=? where id=?', (text(d, 'note')[:200], x['id']))


def send(c, o):
    out = []
    for x in load_lines(c, o['id']):
        if x['qty'] > x['sent']:
            if x['khu']:
                out.append(dict(x, qty=x['qty'] - x['sent']))
            c.execute('update lines set sent=qty, sent_at=? where id=?', (now(), x['id']))
    return {'label': o['label'], 'lines': out, 'ts': now()} if out else None


def a_send(c, d):
    o = get_order(c, d.get('order_id'))
    if d.get('again'):
        ls = [dict(x, qty=x['sent']) for x in load_lines(c, o['id']) if x['khu'] and x['sent']]
        if not ls:
            raise E('Đơn chưa có món nào đã báo')
        return {'ticket': {'label': o['label'] + ' (IN LẠI)', 'lines': ls, 'ts': now()}}
    if not one(c, 'select 1 x from lines where order_id=? and qty>sent', (o['id'],)):
        raise E('Không có món mới để báo')
    return {'ticket': send(c, o)}


def a_done(c, d):
    c.execute('update lines set done=sent where id=?', (d.get('id'),))


def a_discount(c, d):
    o = get_order(c, d.get('order_id'))
    t, v = '%' if d.get('type') == '%' else 'd', money(d.get('value'), 'Giảm giá')
    if t == '%' and v > 100:
        raise E('Giảm giá tối đa 100%')
    c.execute('update orders set disc_type=?, disc_value=? where id=?', (t, v, o['id']))


def a_move(c, d):
    """Chuyển sang bàn trống (table_id) hoặc gộp vào đơn khác (to_order)."""
    o = get_order(c, d.get('order_id'))
    if d.get('to_order'):
        to = get_order(c, d['to_order'])
        if to['id'] == o['id']:
            raise E('Hãy chọn đơn khác')
        c.execute('update lines set order_id=? where order_id=?', (to['id'], o['id']))
        c.execute('update cancels set order_id=? where order_id=?', (to['id'], o['id']))
        c.execute('delete from orders where id=?', (o['id'],))
        return {'order_id': to['id']}
    label = table_label(c, d.get('table_id'))
    if one(c, "select 1 x from orders where table_id=? and status='open'", (d['table_id'],)):
        raise E('Bàn này vừa có khách, hãy chọn lại')
    c.execute('update orders set table_id=?, label=?, no=0 where id=?', (d['table_id'], label, o['id']))
    return {'order_id': o['id']}


def a_split(c, d):
    o = get_order(c, d.get('order_id'))
    pick = {int(k): money(v, 'Số lượng') for k, v in (d.get('qty') or {}).items()}
    lines = load_lines(c, o['id'])
    n = sum(min(pick.get(x['id'], 0), x['qty']) for x in lines)
    if not n:
        raise E('Chưa chọn món để tách')
    if n == sum(x['qty'] for x in lines):
        raise E('Phải để lại ít nhất một món ở đơn cũ')
    label = o['label'] if o['label'].endswith('(tách)') else o['label'] + ' (tách)'
    nid = c.execute('insert into orders(table_id,label,no,opened) values(?,?,?,?)',
                    (o['table_id'], label, o['no'], o['opened'])).lastrowid
    for x in lines:
        q = min(pick.get(x['id'], 0), x['qty'])
        if q == x['qty']:
            c.execute('update lines set order_id=? where id=?', (nid, x['id']))
        elif q:
            s = min(q, x['sent'])
            f = min(s, x['done'])
            c.execute('insert into lines(order_id,item_id,name,grp,khu,size,tops,note,price,qty,sent,done,sent_at) '
                      'select ?,item_id,name,grp,khu,size,tops,note,price,?,?,?,sent_at from lines where id=?',
                      (nid, q, s, f, x['id']))
            c.execute('update lines set qty=qty-?, sent=sent-?, done=done-? where id=?', (q, s, f, x['id']))
    return {'order_id': nid}


def a_pay(c, d):
    o, s = full(c, get_order(c, d.get('order_id'))), open_shift(c)
    if not s:
        raise E('Chưa mở ca. Vào mục Ca & két để mở ca trước khi thu tiền.')
    if not o['lines']:
        raise E('Đơn chưa có món')
    if money(d.get('total')) != o['total']:
        raise E('Đơn vừa thay đổi, hãy kiểm tra lại số tiền')
    bank, card = money(d.get('bank')), money(d.get('card'))
    cash = o['total'] - bank - card
    if cash < 0:
        raise E('Chuyển khoản và thẻ lớn hơn số phải thu')
    given = money(d.get('given')) or cash
    if given < cash:
        raise E('Tiền khách đưa chưa đủ')
    ticket = send(c, o) if setting(c, 'send_on_pay') == '1' else None
    seq = one(c, 'select coalesce(max(seq),0)+1 n from orders')['n']
    c.execute("update orders set seq=?, code=?, status='paid', closed=?, day=?, shift_id=?, gross=?, discount=?, total=?, "
              'cash=?, bank=?, card=?, given=? where id=?',
              (seq, 'HD%06d' % seq, now(), s['day'], s['id'], o['gross'], o['discount'], o['total'],
               cash, bank, card, given, o['id']))
    return {'bill': full(c, get_order(c, o['id'], None)), 'ticket': ticket}


# ------------------------------------------------------------ hóa đơn, ca & két
def span(d):
    return d.get('from') or today(), d.get('to') or today()


def a_bills(c, d):
    return rows(c, "select * from orders where status in ('paid','void') and day between ? and ? order by closed desc, id desc", span(d))


def a_bill(c, d):
    return full(c, get_order(c, d.get('id'), None))


def a_void(c, d):
    o, s = get_order(c, d.get('id'), 'paid'), open_shift(c)
    if not text(d, 'reason'):
        raise E('Cần ghi lý do hủy hóa đơn')
    if not s or s['id'] != o['shift_id']:
        raise E('Ca của hóa đơn này đã chốt nên không hủy được')
    c.execute("update orders set status='void', void_reason=? where id=?", (text(d, 'reason'), o['id']))


def a_shift_open(c, d):
    if open_shift(c):
        raise E('Đang có ca mở')
    if not text(d, 'who'):
        raise E('Hãy ghi tên người thu ngân')
    c.execute('insert into shifts(who,opened,day,start) values(?,?,?,?)',
              (text(d, 'who'), now(), today(), money(d.get('start'), 'Tiền đầu ca')))


def a_cash_move(c, d):
    s, amount = open_shift(c), money(d.get('amount'))
    if not s:
        raise E('Chưa mở ca')
    if d.get('kind') not in ('thu', 'chi') or not amount:
        raise E('Hãy nhập số tiền')
    if not text(d, 'note'):
        raise E('Hãy ghi lý do thu/chi')
    c.execute('insert into cash_moves(shift_id,kind,amount,note,ts) values(?,?,?,?,?)',
              (s['id'], d['kind'], amount, text(d, 'note'), now()))


def a_shift_close(c, d):
    s = open_shift(c)
    if not s:
        raise E('Chưa mở ca')
    if d.get('counted') in (None, ''):
        raise E('Hãy đếm và nhập tiền mặt trong két')
    c.execute('update shifts set closed=?, counted=?, note=?, summary=? where id=?',
              (now(), money(d['counted'], 'Tiền đếm được'), text(d, 'note'),
               json.dumps(shift_sum(c, s), ensure_ascii=False), s['id']))
    return {'id': s['id']}


def a_shifts(c, d):
    out = rows(c, 'select * from shifts where closed is not null order by id desc limit 100')
    for s in out:
        s['sum'] = json.loads(s.pop('summary'))
    return out


# ------------------------------------------------------------ báo cáo
def a_report(c, d):
    p, w = span(d), "from orders where status='paid' and day between ? and ?"
    r = one(c, 'select count(*) n, coalesce(sum(gross),0) gross, coalesce(sum(discount),0) discount, coalesce(sum(total),0) '
               'total, coalesce(sum(cash),0) cash, coalesce(sum(bank),0) bank, coalesce(sum(card),0) card ' + w, p)
    for key, col in (('days', 'day'), ('hours', 'substr(closed,12,2)'), ('tables', 'label')):
        r[key] = rows(c, 'select %s k, count(*) n, sum(total) v %s group by 1 order by %s' %
                      (col, w, 'v desc' if key == 'tables' else 'k'), p)
    w = "from lines l join orders o on o.id=l.order_id where o.status='paid' and o.day between ? and ?"
    r['items'] = rows(c, "select trim(l.name||' '||l.size) k, sum(l.qty) n, sum(l.qty*l.price) v " + w +
                      ' group by 1 order by v desc', p)
    r['grps'] = rows(c, 'select l.grp k, sum(l.qty) n, sum(l.qty*l.price) v ' + w + ' group by 1 order by v desc', p)
    r['cancels'] = rows(c, 'select * from cancels where day between ? and ? order by id desc', p)
    r['voids'] = rows(c, "select * from orders where status='void' and day between ? and ? order by id desc", p)
    return r


# ------------------------------------------------------------ thực đơn, bàn, cài đặt
def clean_item(d):
    name = text(d, 'name')
    if not name:
        raise E('Hãy nhập tên món')
    sizes = [{'n': text(s, 'n'), 'p': money(s.get('p'), 'Giá "%s"' % name)} for s in d.get('sizes') or []]
    names = [s['n'].lower() for s in sizes]
    if not sizes:
        raise E('Hãy nhập giá cho "%s"' % name)
    if len(sizes) > 1 and ('' in names or len(set(names)) < len(names)):
        raise E('Món có nhiều cỡ thì mỗi cỡ cần một tên riêng')
    if d.get('khu', 'pc') not in KHU + ('',):
        raise E('Nơi làm không hợp lệ')
    return (name, text(d, 'grp') or 'Khác', d.get('khu', 'pc'), json.dumps(sizes, ensure_ascii=False),
            1 if d.get('topping') else 0)


def a_item_save(c, d):
    v = clean_item(d)
    if d.get('id'):
        c.execute('update items set name=?,grp=?,khu=?,sizes=?,topping=? where id=?', v + (d['id'],))
    else:
        c.execute('insert into items(name,grp,khu,sizes,topping) values(?,?,?,?,?)', v)


def a_item_out(c, d):
    c.execute('update items set out=? where id=?', (1 if d.get('out') else 0, d.get('id')))


def a_item_delete(c, d):
    c.execute('update items set active=0 where id=?', (d.get('id'),))


def a_items_import(c, d):
    """Trùng tên thì cập nhật nhóm, giá, nơi làm; chưa có thì thêm."""
    added = updated = 0
    have = {i['name'].casefold(): i['id'] for i in rows(c, 'select id, name from items where active=1')}
    for r in d.get('rows') or []:
        v = clean_item(r)
        key = v[0].casefold()
        if key in have:
            c.execute('update items set name=?,grp=?,khu=?,sizes=?,topping=? where id=?', v + (have[key],))
            updated += 1
        else:
            have[key] = c.execute('insert into items(name,grp,khu,sizes,topping) values(?,?,?,?,?)', v).lastrowid
            added += 1
    return {'added': added, 'updated': updated}


def a_table_save(c, d):
    name, area = text(d, 'name'), text(d, 'area') or 'Nhà'
    if not name:
        raise E('Hãy nhập tên bàn')
    if one(c, 'select 1 x from tables where active=1 and name=? and id<>?', (name, d.get('id') or 0)):
        raise E('Đã có "%s"' % name)
    if d.get('id'):
        c.execute('update tables set name=?, area=? where id=?', (name, area, d['id']))
        c.execute("update orders set label=? where table_id=? and status='open'", (name, d['id']))
    else:
        c.execute('insert into tables(name,area) values(?,?)', (name, area))


def a_tables_add(c, d):
    a, b = money(d.get('start'), 'Từ số'), money(d.get('end'), 'Đến số')
    if not 1 <= a <= b or b - a >= 100:
        raise E('Số bàn không hợp lệ (mỗi lần tối đa 100 bàn)')
    for i in range(a, b + 1):
        a_table_save(c, {'name': 'Bàn %d' % i, 'area': d.get('area')})


def a_table_delete(c, d):
    if one(c, "select 1 x from orders where table_id=? and status='open'", (d.get('id'),)):
        raise E('Bàn đang có khách, chưa xóa được')
    c.execute('update tables set active=0 where id=?', (d.get('id'),))


def clean_printer(v):
    """Trả về tên máy in Windows hoặc IP LAN hợp lệ."""
    v = str(v or '').strip()[:200]
    if not v or not all(x.isdigit() or x == '.' for x in v):
        return v
    try:
        ok = ipaddress.IPv4Address(v).is_private
    except ValueError:
        ok = False
    if not ok:
        raise E('IP máy in không đúng: %s. IP trong mạng quán có dạng 192.168.1.100' % v)
    return v


def win_printers():
    """Danh sách máy in đã cài trong Windows."""
    if os.name != 'nt':
        return []
    import ctypes
    from ctypes import wintypes as w

    class Info4(ctypes.Structure):
        _fields_ = [('name', w.LPWSTR), ('server', w.LPWSTR), ('attr', w.DWORD)]
    enum = ctypes.WinDLL('winspool.drv').EnumPrintersW
    enum.argtypes = [w.DWORD, w.LPWSTR, w.DWORD, ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD), ctypes.POINTER(w.DWORD)]
    need, n = w.DWORD(), w.DWORD()
    enum(6, None, 4, None, 0, ctypes.byref(need), ctypes.byref(n))  # 6 = máy in cài trên máy + máy in chia sẻ
    if not need.value:
        return []
    buf = ctypes.create_string_buffer(need.value)
    if not enum(6, None, 4, buf, need, ctypes.byref(need), ctypes.byref(n)):
        return []
    return sorted(x.name for x in ctypes.cast(buf, ctypes.POINTER(Info4 * n.value)).contents) if n.value else []


def win_print(name, raw):
    import ctypes
    from ctypes import wintypes as w

    class Doc(ctypes.Structure):
        _fields_ = [('name', w.LPWSTR), ('out', w.LPWSTR), ('type', w.LPWSTR)]
    sp = ctypes.WinDLL('winspool.drv')
    sp.OpenPrinterW.argtypes = [w.LPWSTR, ctypes.POINTER(w.HANDLE), ctypes.c_void_p]
    sp.StartDocPrinterW.argtypes = [w.HANDLE, w.DWORD, ctypes.POINTER(Doc)]
    sp.WritePrinter.argtypes = [w.HANDLE, ctypes.c_char_p, w.DWORD, ctypes.POINTER(w.DWORD)]
    for f in (sp.StartPagePrinter, sp.EndPagePrinter, sp.EndDocPrinter, sp.ClosePrinter):
        f.argtypes = [w.HANDLE]
    h = w.HANDLE()
    if not sp.OpenPrinterW(name, ctypes.byref(h), None):
        raise E('Không mở được máy in "%s". Kiểm tra máy in trong Windows.' % name)
    try:
        if not sp.StartDocPrinterW(h, 1, ctypes.byref(Doc('An Coffee', None, 'RAW'))):
            raise E('Máy in "%s" không nhận lệnh in.' % name)
        done = w.DWORD()
        ok = sp.StartPagePrinter(h) and sp.WritePrinter(h, raw, len(raw), ctypes.byref(done)) and done.value == len(raw)
        sp.EndPagePrinter(h)
        sp.EndDocPrinter(h)
        if not ok:
            raise E('Gửi lệnh in tới "%s" bị lỗi.' % name)
    finally:
        sp.ClosePrinter(h)


def raw_print(d):
    """Gửi lệnh ESC/POS tới máy in. Chạy ngoài LOCK để máy in chậm không làm đứng bán hàng."""
    to = clean_printer(d.get('to'))
    try:
        raw = base64.b64decode(d.get('data') or '', validate=True)
    except ValueError:
        raise E('Dữ liệu in không hợp lệ')
    if not to or not raw:
        raise E('Chưa chọn máy in')
    if not to.replace('.', '').isdigit():
        if to not in win_printers():
            raise E('Máy này chưa cài máy in "%s" trong Windows.' % to)
        return win_print(to, raw)
    try:
        with socket.create_connection((to, 9100), timeout=4) as k:
            k.settimeout(15)
            k.sendall(raw)
            k.shutdown(socket.SHUT_WR)
    except OSError:
        raise E('Không in được ở máy in %s. Kiểm tra nguồn, giấy và dây mạng.' % to)


def a_printers(c, d):
    return win_printers()


def a_settings(c, d):
    d = dict(d)
    for k in d:
        if k.startswith('prn_'):
            d[k] = clean_printer(d[k])
    for k in DEFAULTS:
        if k in d:
            c.execute('update settings set value=? where key=?', (text(d, k), k))


RUN = r'Software\Microsoft\Windows\CurrentVersion\Run'


def lenh_mo():
    return 'cmd /c start "An Coffee" /min cmd /c ""%s""' % os.path.join(BASE, 'Chay.bat')


def tu_mo():
    """Phần mềm có đang được đặt tự mở khi đăng nhập Windows không (đúng thư mục này)."""
    if os.name != 'nt':
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN) as k:
            return winreg.QueryValueEx(k, 'AnCoffeePOS')[0] == lenh_mo()
    except OSError:
        return False


def a_autostart(c, d):
    if os.name != 'nt' or not os.path.exists(os.path.join(BASE, 'Chay.bat')):
        raise E('Không tìm thấy file Chay.bat cạnh phần mềm')
    import winreg
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN) as k:
            if d.get('on'):
                winreg.SetValueEx(k, 'AnCoffeePOS', 0, winreg.REG_SZ, lenh_mo())
            else:
                try:
                    winreg.DeleteValue(k, 'AnCoffeePOS')
                except FileNotFoundError:
                    pass
    except OSError:
        raise E('Windows không cho đặt tự mở. Phần mềm diệt virus có thể đang chặn.')


def a_backup(c, d):
    return {'path': do_backup('thucong')}


# ------------------------------------------------------------ cập nhật phần mềm
def tai(ten):
    """Tải một tệp từ kho. Luôn kiểm tra chứng chỉ; kèm sẵn chứng chỉ gốc vì Windows 7 cũ hay bị thiếu."""
    ctx = ssl.create_default_context()
    try:
        ctx.load_verify_locations(os.path.join(BASE, 'chung-chi.pem'))
    except (OSError, ssl.SSLError):
        pass
    try:
        with urllib.request.urlopen(urllib.request.Request(NGUON + ten, headers={'User-Agent': 'pos'}), timeout=20, context=ctx) as r:
            b = r.read(5000001)
    except (OSError, ValueError) as e:
        if 'CERTIFICATE' in str(e):
            raise E('Không xác thực được máy chủ cập nhật. Hãy xem lại ngày giờ của máy tính.')
        raise E('Không tải được bản cập nhật. Kiểm tra Internet rồi thử lại. Phần mềm vẫn dùng bình thường.')
    if len(b) > 5000000:
        raise E('Bản cập nhật không hợp lệ')
    return b


def so_ban(v):
    return tuple(int(x) for x in v.split('.'))


def ban_moi():
    if not NGUON:
        raise E('Chưa cài đặt nơi lấy bản cập nhật')
    try:
        d = json.loads(tai('phien-ban.json').decode('utf-8'))
        v, tep = d['version'], d['files']
        if not re.match(r'^\d+(\.\d+)+$', v) or not {'server.py', 'index.html'} <= set(tep) <= set(TEP):
            raise ValueError
        return {'version': v, 'note': str(d.get('note') or ''), 'files': tep, 'moi': so_ban(v) > so_ban(VERSION)}
    except (ValueError, KeyError, TypeError):
        raise E('Thông tin bản cập nhật không hợp lệ')


def cap_nhat():
    """Tải về chỗ tạm, chạy thử trên bản sao dữ liệu, đạt mới thay tệp. Lỗi ở bước nào thì bản đang dùng vẫn nguyên."""
    d = ban_moi()
    if not d['moi']:
        raise E('Máy đang dùng bản mới nhất')
    tam, cu = os.path.join(DATA, 'cap-nhat'), os.path.join(DATA, 'ban-cu')
    shutil.rmtree(tam, ignore_errors=True)
    os.makedirs(os.path.join(tam, 'du-lieu'))
    for ten, ma in d['files'].items():
        b = tai(ten)
        if hashlib.sha256(b).hexdigest() != ma:
            raise E('Tệp tải về chưa khớp. Bản mới có thể vừa được đưa lên, hãy thử lại sau 10 phút.')
        with open(os.path.join(tam, ten), 'wb') as f:
            f.write(b)
    with LOCK:
        shutil.copy(do_backup('truoc-cap-nhat'), os.path.join(tam, 'du-lieu', 'pos.db'))
        try:
            p = subprocess.run([sys.executable, os.path.join(tam, 'server.py'), '--kiem-tra'], timeout=60,
                               env=dict(os.environ, POS_DATA=os.path.join(tam, 'du-lieu')), stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=0x08000000 if os.name == 'nt' else 0)
            dat = p.returncode == 0 and ('KIEM TRA DAT ' + d['version']).encode() in p.stdout
        except (OSError, subprocess.SubprocessError):
            dat = False
        if not dat:
            raise E('Bản mới chạy thử không đạt nên chưa cài. Máy vẫn dùng bản cũ.')
        os.makedirs(cu, exist_ok=True)
        co = [t for t in d['files'] if os.path.exists(os.path.join(BASE, t))]
        for t in co:
            shutil.copy(os.path.join(BASE, t), os.path.join(cu, t))
        try:
            for t in d['files']:
                os.replace(os.path.join(tam, t), os.path.join(BASE, t))
        except OSError:
            for t in co:
                shutil.copy(os.path.join(cu, t), os.path.join(BASE, t))
            raise E('Không ghi được bản mới. Máy vẫn dùng bản cũ.')
    shutil.rmtree(tam, ignore_errors=True)
    return {'version': d['version']}


def kiem_tra():
    init_db()
    c = connect()
    state(c)
    a_report(c, {})
    c.close()
    with open(os.path.join(BASE, 'index.html'), encoding='utf-8') as f:
        assert f.read().rstrip().endswith('</html>')
    print('KIEM TRA DAT ' + VERSION)


ACTIONS = {k[2:]: v for k, v in list(globals().items()) if k.startswith('a_')}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, code, body, ctype='text/plain; charset=utf-8'):
        b = body if isinstance(body, bytes) else body.encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(b)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(b)

    def host_ok(self):
        return (self.headers.get('Host') or '').split(':')[0] in ('localhost', '127.0.0.1')

    def do_GET(self):
        if not self.host_ok() or self.path.split('?')[0] not in ('/', '/index.html'):
            return self.reply(404, 'Not found')
        with open(os.path.join(BASE, 'index.html'), 'rb') as f:
            self.reply(200, f.read(), 'text/html; charset=utf-8')

    def do_POST(self):
        # Bắt buộc JSON và đúng Host để trang web lạ không gọi lén được vào máy tính tiền
        if not self.host_ok() or self.path != '/api' or \
                not (self.headers.get('Content-Type') or '').startswith('application/json'):
            return self.reply(404, 'Not found')
        try:
            req = json.loads(self.rfile.read(int(self.headers.get('Content-Length') or 0)).decode('utf-8'))
            if req.get('action') == 'print':
                raw_print(req.get('data') or {})
                return self.reply(200, '{"ok": true}', 'application/json; charset=utf-8')
            if req.get('action') == 'update_check':
                return self.reply(200, json.dumps({'ok': True, 'res': ban_moi()}), 'application/json; charset=utf-8')
            if req.get('action') == 'update':
                if not CAP_NHAT.acquire(blocking=False):
                    raise E('Đang cập nhật, hãy chờ một chút')
                try:
                    r = cap_nhat()
                finally:
                    CAP_NHAT.release()
                self.reply(200, json.dumps({'ok': True, 'res': r}), 'application/json; charset=utf-8')
                MO_LAI.set()
                return threading.Thread(target=self.server.shutdown).start()
            fn = ACTIONS.get(req.get('action'))
            if not fn:
                raise E('Thao tác không hợp lệ')
            with LOCK:
                c = connect()
                try:
                    with c:
                        res = fn(c, req.get('data') or {})
                    out = {'ok': True, 'res': res, 'state': state(c)}
                finally:
                    c.close()
        except E as e:
            out = {'ok': False, 'error': str(e)}
        except Exception as e:  # noqa
            traceback.print_exc()
            out = {'ok': False, 'error': 'Lỗi hệ thống: %s' % e}
        self.reply(200, json.dumps(out, ensure_ascii=False), 'application/json; charset=utf-8')


class Server(ThreadingHTTPServer):
    allow_reuse_address = os.name != 'nt'  # Windows: không cho hai bản chạy chung cổng


def open_browser(url):
    """Ưu tiên Chrome vì trình duyệt mặc định của Windows 7 thường là Internet Explorer, không chạy được."""
    for k in ('PROGRAMFILES', 'PROGRAMFILES(X86)', 'PROGRAMW6432', 'LOCALAPPDATA'):
        exe = os.path.join(os.environ.get(k) or '', 'Google', 'Chrome', 'Application', 'chrome.exe')
        if os.path.isfile(exe):
            try:
                subprocess.Popen([exe, url])
                return
            except OSError:
                break
    webbrowser.open(url)


def main():
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:  # noqa
        pass
    if '--kiem-tra' in sys.argv:
        return kiem_tra()
    url, show = 'http://localhost:%d' % PORT, '--no-browser' not in sys.argv
    try:
        srv = Server((HOST, PORT), Handler)
    except OSError:
        print('Phần mềm đang chạy sẵn:', url)
        if show:
            open_browser(url)
        return
    init_db()
    try:
        auto_backup()
    except Exception as e:  # noqa
        print('Không sao lưu tự động được:', e)
    print('An Coffee · Bán hàng đang chạy tại', url)
    print('Dữ liệu:', DB)
    print('GIỮ CỬA SỔ NÀY MỞ khi bán hàng. Đóng cửa sổ là tắt phần mềm.', flush=True)
    if show:
        threading.Timer(1, lambda: open_browser(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    if MO_LAI.is_set():  # Chay.bat thấy mã 3 thì mở lại bằng bản mới
        with LOCK:
            srv.server_close()
        print('Đã cập nhật, đang mở lại...', flush=True)
        os._exit(3)


if __name__ == '__main__':
    main()
