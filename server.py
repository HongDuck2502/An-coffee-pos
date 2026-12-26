# -*- coding: utf-8 -*-
"""
An Coffee · Bán hàng - máy tính tiền offline cho quán.
Chỉ dùng thư viện chuẩn Python 3.8+. Dữ liệu: du-lieu/pos.db, sao lưu: du-lieu/sao-luu/
Tiền luôn là số nguyên (đồng).
"""
import base64
import datetime
import gzip
import hashlib
import http.client
import ipaddress
import json
import os
import re
import secrets
import shutil
import socket
import sqlite3
import ssl
import subprocess
import sys
import threading
import time
import traceback
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get('POS_DATA') or os.path.join(BASE, 'du-lieu')
DB = os.path.join(DATA, 'pos.db')
BACKUP = os.path.join(DATA, 'sao-luu')
ANH = os.path.join(DATA, 'anh')  # ảnh món, tên tệp lưu ở items.photo
HOST = '127.0.0.1'  # chỉ chính máy này mở được
XA_PORT = int(os.environ.get('POS_XA_PORT') or 8099)  # cổng cho điện thoại, máy khác trong mạng quán (bật trong Cài đặt, phải đăng nhập)
PORT = int(os.environ.get('POS_PORT') or 8090)
LOCK = threading.Lock()
VERSION = '1.7.6'
KHO = 'HongDuck2502/An-coffee-pos'  # kho GitHub chứa bản cập nhật, dạng 'tài-khoản/tên-kho'. Trống thì ẩn phần cập nhật
NGUON = os.environ.get('POS_NGUON') or (KHO and 'https://raw.githubusercontent.com/%s/main/' % KHO)
TEP = ('server.py', 'index.html', 'HUONG_DAN.md', 'chung-chi.pem')  # chỉ những tệp này được thay khi cập nhật
NTFY = os.environ.get('POS_NTFY') or 'https://ntfy.sh'  # báo hủy món về điện thoại chủ quán, cùng app với phần mềm quản lý quán
MAY_TEM = 'MAYTEM'  # chưa chọn máy in tem thì tự dùng máy có tên này
MO_LAI = threading.Event()
MAY_CHINH = [None]  # máy chủ chính; cập nhật bấm từ điện thoại cũng phải dừng máy này để mở lại
CO_BAO = threading.Event()  # có món hủy cần báo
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
create table if not exists xoa(
  id integer primary key autoincrement, order_id integer, label text, name text, qty integer, amount integer,
  ts text, day text, nguoi text default '');
create table if not exists tb(
  id integer primary key autoincrement, ts text, tieu_de text, noi_dung text, muc integer default 3, gui text default '');
create table if not exists in_cho(
  id integer primary key autoincrement, ts text, viec text, xong text default '');
create table if not exists shifts(
  id integer primary key autoincrement, who text, opened text, day text, start integer default 0,
  closed text, counted integer, note text default '', summary text);
create table if not exists cash_moves(
  id integer primary key autoincrement, shift_id integer, kind text, amount integer, note text, ts text);
create table if not exists opts(
  id integer primary key autoincrement, name text not null, picks text default '[]', items text default '[]',
  grps text default '[]', min integer default 0, max integer default 0);
"""

DEFAULTS = {'shop': 'An Coffee & Food', 'address': '', 'phone': '', 'footer': 'An xin cảm ơn quý khách!',
            'paper': '80', 'bank_info': '', 'kitchen_print': '1',
            'paper_bep': '80', 'le_bep': '14', 'allow_tam': '1',  # le_bep: mm để trống đầu phiếu chế biến cho thanh giữ bill kẹp
            'send_on_pay': '1', 'anh_ban': '1',
            'ten_pc': 'Pha chế', 'ten_bep': 'Bếp', 'ten_k3': '', 'ten_k4': '',
            # Máy in: tên máy in Windows hoặc IP máy in LAN, trống là hiện hộp thoại in
            'prn_bill': '', 'prn_pc': '', 'prn_bep': '', 'prn_k3': '', 'prn_k4': '',
            'prn_tem': '', 'tem_w': '50', 'tem_h': '30',  # tem dán cốc, mm. prn_tem trống: tự tìm MAYTEM, '-': không in
            'so_mv': '8',  # số ô mang về hiện sẵn
            'bao_huy': '0', 'bao_kenh': '', 'bao_vao': '0', 'bao_tt': '0', 'bao_ca': '0', 'xa_bat': '0',  # báo về điện thoại qua app ntfy: hủy món, khách vào, thanh toán
            # Mã QR chuyển khoản theo chuẩn VietQR
            'qr_bat': '0', 'qr_bin': '', 'qr_stk': '', 'qr_ten': '', 'qr_nd': 'An Coffee', 'qr_tt': '1', 'qr_tam': '1',
            # Tự tặng món: gọi món thuộc nhóm tang_grp vào các thứ tang_thu (1 là thứ 2, 7 là chủ nhật) thì thêm món tang_mon giá 0
            'tang_bat': '0', 'tang_thu': '3', 'tang_grp': '', 'tang_mon': '',
            'ql_url': ''}  # địa chỉ app quản lý quán, ví dụ http://192.168.1.20:8080
KHU = ('pc', 'bep', 'k3', 'k4')
LOAI = {'duong': 'Đường', 'da': 'Đá'}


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


def gia_0(it):
    return all(not x['p'] for x in json.loads(it['sizes']))


def init_db():
    os.makedirs(DATA, exist_ok=True)
    c = connect()
    with c:
        c.executescript(SCHEMA)
        if 'photo' not in [r['name'] for r in rows(c, 'pragma table_info(items)')]:
            c.execute("alter table items add column photo text default ''")
        if 'ql' not in [r['name'] for r in rows(c, 'pragma table_info(shifts)')]:  # đã gửi két sang app quản lý quán lúc nào
            c.execute("alter table shifts add column ql text default ''")
        cot = lambda b: [r['name'] for r in rows(c, 'pragma table_info(%s)' % b)]
        if 'bao' not in cot('cancels'):  # trống: chờ báo, '-': không báo, còn lại là giờ đã báo
            c.execute("alter table cancels add column bao text default '-'")
        if 'them' not in cot('lines'):  # topping khách gọi thêm sau khi món đã báo chế biến
            c.execute("alter table lines add column them text default ''")
        if 'dang' not in cot('shifts'):  # người đang đứng quầy, đổi được giữa ca
            c.execute("alter table shifts add column dang text default ''")
        if 'lay' not in cot('shifts'):  # tiền lấy ra khỏi két khi chốt ca; null: ca chốt trước khi có phần này
            c.execute('alter table shifts add column lay integer')
        if 'dau_sua' not in cot('shifts'):  # chủ quán sửa tiền đầu ca: từ bao nhiêu, lúc nào
            c.execute("alter table shifts add column dau_sua text default ''")
        if 'truoc' not in cot('shifts'):  # tiền ca trước để lại, để so với tiền đầu ca; null: không biết
            c.execute('alter table shifts add column truoc integer')
        if 'thu_ngan' not in cot('orders'):
            c.execute("alter table orders add column thu_ngan text default ''")
        if 'nguoi' not in cot('cancels'):
            c.execute("alter table cancels add column nguoi text default ''")
        # Nhân viên lấy từ app quản lý quán. Nhớ PIN (đã băm) của lần đăng nhập được gần nhất để laptop tắt vẫn mở ca được
        c.execute('create table if not exists nv(id integer primary key, name text, muoi text, bam text)')
        if 'ship' not in cot('orders'):
            c.execute('alter table orders add column ship integer default 0')
            c.execute('alter table orders add column ship_nv_id integer default 0')
            c.execute("alter table orders add column ship_nv text default ''")
            c.execute("alter table orders add column ql_ban text default ''")
            c.execute("update orders set ql_ban='-' where status<>'open'")  # hóa đơn cũ không gửi sang kho
        if 'loai' not in cot('opts'):  # loai: duong, da (chỉnh trong Cài đặt); md: mục tự chọn sẵn
            c.execute("alter table opts add column loai text default ''")
            c.execute('alter table opts add column md integer default 0')
            for k, t in LOAI.items():
                o = next((o for o in rows(c, 'select id, name from opts') if o['name'].strip().casefold() == t.casefold()), None)
                if o:
                    c.execute('update opts set loai=? where id=?', (k, o['id']))
        # Khách hàng ghi nợ: hóa đơn ghi nợ (orders.ghi_no) cộng vào nợ, mỗi lần khách trả (kh_tra) trừ đi
        c.execute("create table if not exists khach(id integer primary key autoincrement, name text not null, phone text default '', "
                  "note text default '', active integer default 1, created text)")
        c.execute("create table if not exists kh_tra(id integer primary key autoincrement, kh_id integer, amount integer, cash integer default 0, "
                  "bank integer default 0, note text default '', ts text, day text, shift_id integer, nguoi text default '', huy text default '')")
        # Chủ quán điều chỉnh nợ (nhập nợ cũ, bớt hoặc xóa nợ): amount dương là tăng nợ, âm là giảm; không đụng tới két
        c.execute("create table if not exists kh_dc(id integer primary key autoincrement, kh_id integer, amount integer, "
                  "note text default '', ts text, nguoi text default '', huy text default '')")
        if 'ghi_no' not in cot('orders'):
            c.execute('alter table orders add column kh_id integer default 0')
            c.execute('alter table orders add column ghi_no integer default 0')
        if 'tra_sua' not in cot('orders'):  # đổi cách trả sau khi đã thu: từ gì sang gì, lúc nào, ai
            c.execute("alter table orders add column tra_sua text default ''")
        bao_ca_moi = not one(c, "select 1 x from settings where key='bao_ca'")
        for k, v in DEFAULTS.items():
            c.execute('insert or ignore into settings values(?,?)', (k, v))
        if bao_ca_moi and setting(c, 'bao_kenh'):  # máy đang nhận thông báo thì nhận luôn tin chốt ca
            c.execute("update settings set value='1' where key='bao_ca'")
        if not one(c, "select 1 x from settings where key='le_bep_14'"):  # đổi một lần: lề đầu phiếu 20 mm -> 14 mm, ai tự chỉnh số khác thì giữ
            c.execute("update settings set value='14' where key='le_bep' and value='20'")
            c.execute("insert into settings values('le_bep_14','1')")
        # Một lần: quán đã có món tặng trà chanh giá 0 thì bật sẵn chương trình thứ 4 mua mì cay
        if not one(c, "select 1 x from settings where key='tang_dat'"):
            q = next((i for i in rows(c, 'select * from items where active=1 and topping=0 order by id')
                      if 'trà chanh' in i['name'].lower() and 'tặng' in i['name'].lower() and gia_0(i)), None)
            g = next((i['grp'] for i in rows(c, 'select grp from items where active=1') if i['grp'].strip().lower() == 'mì cay'), None)
            if q and g:
                for k, v in (('tang_bat', '1'), ('tang_thu', '3'), ('tang_grp', g), ('tang_mon', str(q['id']))):
                    c.execute('update settings set value=? where key=?', (v, k))
                c.execute("insert into settings values('tang_dat','1')")
        # Máy mới: nạp sẵn thực đơn và bàn đi kèm gói cài
        f = os.path.join(BASE, 'thuc-don-san.json')
        if os.path.exists(f) and not one(c, 'select 1 x from items') and not one(c, 'select 1 x from tables'):
            with open(f, encoding='utf-8') as h:
                d = json.load(h)
            seed(c, d)
        if not one(c, "select 1 x from settings where key='muc_moc'"):  # đổi một lần sang các mốc 0, 30, 50, 70%
            cu = {o['loai']: o for o in rows(c, "select * from opts where loai<>''")}
            grps = {k: json.loads(cu[k]['grps']) if k in cu else nhom(c)['tem'] for k in LOAI}
            if all(grps.values()):
                for k in LOAI:
                    a_muc_save(c, {'loai': k, 'muc': ['0%', '30%', '50%', '70%'], 'grps': grps[k], 'bat_buoc': k in cu and cu[k]['min']})
                c.execute("insert into settings values('muc_moc','1')")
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


SL, CO_SL = {'loi': ''}, threading.Event()  # sao lưu ra ổ khác: lỗi lần gần nhất; có việc cần chép ngay
TEN_SL = 'An Coffee sao luu'


def sl_doc(c, k):
    r = one(c, 'select value from settings where key=?', (k,))
    return r['value'] if r else ''


def sao_ngoai():
    """Chép dữ liệu và ảnh món sang thư mục ở ổ khác (USB...). Chép ngoài LOCK vì USB có thể chậm. Trả về True nếu xong hoặc không bật."""
    with LOCK:
        c = connect()
        noi = sl_doc(c, 'sl_dir')
        c.close()
        if not noi:
            SL['loi'] = ''
            return True
        tam = None
        try:
            tam = do_backup('ngoai')
        except (OSError, sqlite3.Error) as e:
            loi = str(e)
    try:
        if not tam:
            raise OSError(loi)
        if not os.path.isdir(noi):
            raise OSError('không thấy thư mục %s, USB có thể đã bị rút' % noi)
        dich = os.path.join(noi, 'pos_%s.db' % today().replace('-', ''))
        shutil.copyfile(tam, dich + '.tam')
        k = sqlite3.connect(dich + '.tam')
        try:
            if k.execute('pragma quick_check').fetchone()[0] != 'ok':
                raise OSError('bản chép bị hỏng')
        finally:
            k.close()
        os.replace(dich + '.tam', dich)
        for f in sorted(f for f in os.listdir(noi) if re.match(r'^pos_\d{8}\.db$', f))[:-30]:
            os.remove(os.path.join(noi, f))
        if os.path.isdir(ANH):
            os.makedirs(os.path.join(noi, 'anh'), exist_ok=True)
            co = set(os.listdir(os.path.join(noi, 'anh')))
            for f in os.listdir(ANH):
                if f not in co:
                    shutil.copyfile(os.path.join(ANH, f), os.path.join(noi, 'anh', f + '.tam'))
                    os.replace(os.path.join(noi, 'anh', f + '.tam'), os.path.join(noi, 'anh', f))
        loi = ''
    except (OSError, sqlite3.Error) as e:
        loi = str(e)
    finally:
        if tam:
            try:
                os.remove(tam)
            except OSError:
                pass
    with LOCK:
        c = connect()
        with c:
            if not loi:
                c.execute("insert or replace into settings values('sl_luc',?)", (now(),))
            elif sl_doc(c, 'sl_bao') != today():  # nhắc điện thoại mỗi ngày một lần
                c.execute("insert or replace into settings values('sl_bao',?)", (today(),))
                them_bao(c, 'ca', 'Chưa sao lưu được dữ liệu POS', 'Máy quầy không chép được sang USB: %s' % loi, 4)
        c.close()
        SL['loi'] = loi
        DOI[0] += 1
    return not loi


def sao_laptop():
    """Gửi bản sao dữ liệu và ảnh món còn thiếu sang app quản lý quán trên laptop. Trả về True nếu xong."""
    with LOCK:
        c = connect()
        with c:
            bat, may = setting(c, 'ql_url'), sl_doc(c, 'lap_khoa')
            if bat and not may:  # khóa riêng của máy này: laptop cất vào thư mục riêng, máy lạ không ghi đè được
                may = secrets.token_hex(16)
                c.execute("insert into settings values('lap_khoa',?)", (may,))
        c.close()
    if not bat:
        return False
    tam, loi = None, ''
    try:
        ds = [f for f in os.listdir(ANH) if not f.endswith('.tam')] if os.path.isdir(ANH) else []
        thieu = ql_goi('/api/pos/sao-luu', {'may': may, 'ds_anh': ds}).get('thieu') or []  # hỏi trước, laptop tắt thì khỏi chép
        with LOCK:
            tam = do_backup('ngoai')
        with open(tam, 'rb') as f:
            ql_goi('/api/pos/sao-luu', {'may': may, 'db': base64.b64encode(gzip.compress(f.read())).decode()}, cho=90)
        for i in range(0, len(thieu), 10):
            L = []
            for t in thieu[i:i + 10]:
                if t in ds:
                    with open(os.path.join(ANH, t), 'rb') as f:
                        L.append({'ten': t, 'b64': base64.b64encode(f.read()).decode()})
            ql_goi('/api/pos/sao-luu', {'may': may, 'anh': L}, cho=60)
    except (OSError, sqlite3.Error, E) as e:
        loi = str(e)
    finally:
        if tam:
            try:
                os.remove(tam)
            except OSError:
                pass
    with LOCK:
        c = connect()
        with c:
            if loi:
                c.execute("insert or ignore into settings values('lap_tu',?)", (now(),))  # hỏng liên tục từ lúc nào
            else:
                c.execute("delete from settings where key='lap_tu'")
                c.execute("insert or replace into settings values('lap_luc',?)", (now(),))
        c.close()
        DOI[0] += 1
    return not loi


def lap_tt(c):
    """Tình trạng sao lưu sang laptop: lần xong gần nhất; tre = hơn 3 ngày liền chưa gửi được."""
    tu = sl_doc(c, 'lap_tu')
    return {'bat': bool(setting(c, 'ql_url')), 'luc': sl_doc(c, 'lap_luc'),
            'tre': bool(tu) and tu < (datetime.datetime.now() - datetime.timedelta(days=3)).strftime('%Y-%m-%d %H:%M:%S')}


def sl_nen():
    """Chép ra USB và sang laptop khi mở phần mềm, sang ngày mới và sau mỗi lần chốt ca. Không được thì 10 phút thử lại."""
    xong, lap = '', ''
    while True:
        if CO_SL.wait(600):
            CO_SL.clear()
            xong = lap = ''
        if xong != today():
            try:
                if sao_ngoai():
                    xong = today()
            except Exception as e:  # noqa
                SL['loi'] = str(e)
                print('Không sao lưu ra ổ khác được:', e, flush=True)
        if lap != today():
            try:
                if sao_laptop():
                    lap = today()
            except Exception as e:  # noqa
                print('Không sao lưu sang laptop được:', e, flush=True)


def a_sl_o(c, d):
    """Các ổ khác với ổ đang chứa dữ liệu, để chọn nơi sao lưu."""
    if os.name != 'nt':
        return []
    import ctypes
    k = ctypes.windll.kernel32
    k.SetErrorMode(1)  # đầu đọc thẻ trống thì đừng hiện hộp thoại của Windows
    out = []
    for i in range(2, 26):
        o = chr(65 + i) + ':\\'
        loai = k.GetDriveTypeW(o)
        if loai not in (2, 3, 4) or os.path.splitdrive(os.path.abspath(DATA))[0].upper() == o[:2]:
            continue
        try:
            trong = shutil.disk_usage(o).free
        except OSError:
            continue
        ten = ctypes.create_unicode_buffer(261)
        k.GetVolumeInformationW(o, ten, 261, None, None, None, None, 0)
        out.append({'dir': o + TEN_SL, 'o': o[:2], 'ten': ten.value, 'loai': {2: 'USB', 3: 'Ổ cứng', 4: 'Ổ mạng'}[loai], 'gb': round(trong / 1e9, 1)})
    return out


def a_sl_dat(c, d):
    noi = text(d, 'dir')
    if noi:
        if not os.path.isabs(noi):
            raise E('Hãy ghi đường dẫn đầy đủ, ví dụ E:\\' + TEN_SL)
        goc = os.path.normcase(os.path.realpath(DATA))
        if (os.path.normcase(os.path.realpath(noi)) + os.sep).startswith(goc + os.sep):
            raise E('Hãy chọn nơi nằm ngoài thư mục dữ liệu của phần mềm')
        try:
            os.makedirs(noi, exist_ok=True)
            thu = os.path.join(noi, 'thu.tam')
            with open(thu, 'w') as f:
                f.write('ok')
            os.remove(thu)
        except OSError as e:
            raise E('Không ghi được vào nơi này: %s' % e)
    c.execute("insert or replace into settings values('sl_dir',?)", (noi,))
    c.execute("delete from settings where key in ('sl_luc','sl_bao')")
    SL['loi'] = ''


# ------------------------------------------------------------ đọc trạng thái
def load_lines(c, oid):
    out = rows(c, 'select * from lines where order_id=? order by id', (oid,))
    for x in out:
        x['tops'] = json.loads(x['tops'])
    return out


def full(c, o):
    o['lines'] = load_lines(c, o['id'])
    if o.get('kh_id'):
        k = one(c, 'select name from khach where id=?', (o['kh_id'],))
        o['kh_ten'] = k['name'] if k else ''
    if o['status'] == 'open':
        o['gross'] = sum(x['price'] * x['qty'] for x in o['lines'])
        v = o['gross'] * o['disc_value'] // 100 if o['disc_type'] == '%' else o['disc_value']
        o['discount'] = min(v, o['gross'])
        o['total'] = o['gross'] - o['discount'] + o['ship']  # tiền ship khách trả, không bị giảm giá
    return o


def open_shift(c):
    return one(c, 'select * from shifts where closed is null order by id desc limit 1')


def shift_sum(c, s):
    r = one(c, "select count(*) n, coalesce(sum(total),0) total, coalesce(sum(discount),0) discount, "
               "coalesce(sum(cash),0) cash, coalesce(sum(bank),0) bank, coalesce(sum(card),0) card, coalesce(sum(ship),0) ship, "
               "coalesce(sum(ghi_no),0) no from orders where shift_id=? and status='paid'", (s['id'],))
    r.update(one(c, "select coalesce(sum(cash),0) tra_cash, coalesce(sum(bank),0) tra_bank from kh_tra where shift_id=? and huy=''", (s['id'],)))
    r['moves'] = rows(c, 'select * from cash_moves where shift_id=? order by id', (s['id'],))
    for k in ('thu', 'chi'):
        r[k] = sum(m['amount'] for m in r['moves'] if m['kind'] == k)
    r['start'] = s['start']
    r['expected'] = s['start'] + r['cash'] + r['tra_cash'] + r['thu'] - r['chi']  # khách trả nợ bằng tiền mặt cũng vào két
    return r


def giau_ket(s):
    """Chưa nhập PIN chủ quán thì không gửi số tiền phải có, để nhân viên đếm thật chứ không gõ cho khớp."""
    if s and s.get('sum'):
        s['sum'] = {k: v for k, v in s['sum'].items() if k not in ('expected', 'cash', 'bank', 'card', 'no', 'tra_cash', 'tra_bank')}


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
    return {'settings': {r['key']: r['value'] for r in rows(c, 'select * from settings') if r['key'] in DEFAULTS},
            'opts': cac_opt(c), 'nhom': nhom(c), 'may_tem': may_tem(c),
            'tables': rows(c, 'select * from tables where active=1 order by id'), 'khach': ds_khach(c),
            'items': items, 'shift': s, 'kitchen': kitchen, 'now': now(),
            'de_lai': None if s else de_lai(c), 'tang': tang_nay(c), 'sl': dict(SL, dir=sl_doc(c, 'sl_dir'), luc=sl_doc(c, 'sl_luc'), lap=lap_tt(c)),
            'version': VERSION, 'update': bool(NGUON), 'autostart': tu_mo(),
            'orders': [full(c, o) for o in rows(c, "select * from orders where status='open' order by id")]}


def cac_opt(c):
    """Bộ tùy chọn theo món, ví dụ cấp độ cay cho mì cay. Topping đã xóa khỏi thực đơn thì không tính."""
    con = {r['id']: r['out'] for r in rows(c, 'select id, out from items where active=1 and topping=1')}
    out = rows(c, 'select * from opts order by id')
    for o in out:
        for k in ('picks', 'items', 'grps'):
            o[k] = json.loads(o[k])
        o['picks'] = [i for i in o['picks'] if i in con]
        o['min'] = min(o['min'], len(o['picks']))
        o['md'] = o['md'] if o['md'] in o['picks'] and not con[o['md']] else 0
    return [o for o in out if o['picks']]


def nhom(c):
    """tt: thứ tự nhóm khi bán hàng; tem: nhóm có in tem dán cốc."""
    r = one(c, "select value from settings where key='nhom'")
    d = json.loads(r['value']) if r else {}
    return {'tt': d.get('tt') or [], 'tem': d.get('tem') or []}


def luu_nhom(c, d):
    c.execute("insert or replace into settings values('nhom',?)", (json.dumps(
        {k: list(dict.fromkeys(str(x) for x in d.get(k) or [])) for k in ('tt', 'tem')}, ensure_ascii=False),))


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


def so_mang_ve(c):
    """Ô mang về kế tiếp còn trống, xoay vòng để số vừa trả tiền không bị cấp lại ngay khi khách còn chờ nước."""
    ban = {r['no'] for r in rows(c, "select no from orders where table_id is null and status='open'")}
    r, n = one(c, 'select no from orders where table_id is null and no>0 order by id desc limit 1'), int(setting(c, 'so_mv'))
    cuoi = r['no'] if r and r['no'] <= n else 0
    for i in range(n):
        so = (cuoi + i) % n + 1
        if so not in ban:
            return so
    return max(ban | {n}) + 1  # đầy hết thì thêm số mới


def new_order(c, tid, mv=0):
    no = 0 if tid else mv or so_mang_ve(c)
    label = table_label(c, tid) if tid else 'Mang về %d' % no
    return c.execute('insert into orders(table_id,label,no,opened) values(?,?,?,?)', (tid, label, no, now())).lastrowid


# ------------------------------------------------------------ gọi món
def a_state(c, d):
    return None


def lay_top(c, ids):
    """Đọc topping từ thực đơn. Ghi kèm số thứ tự (i) để sau này còn sửa được món đã gọi."""
    out = []
    for tid in sorted(set(ids)):
        t = one(c, 'select * from items where id=? and topping=1 and active=1', (tid,))
        if not t:
            raise E('Topping không còn trong thực đơn')
        if t['out']:
            raise E('"%s" đang báo hết' % t['name'])
        out.append({'n': t['name'], 'p': json.loads(t['sizes'])[0]['p'], 'i': t['id']})
    return out


def kiem_opt(c, iid, grp, chon):
    for o in cac_opt(c):
        if iid in o['items'] or grp in o['grps']:
            n = len(set(chon) & set(o['picks']))
            if n < o['min'] or (o['max'] and n > o['max']):
                raise E('%s: hãy chọn %s' % (o['name'], o['min'] if o['min'] == o['max'] else
                                             'tối đa %d' % o['max'] if n > o['min'] else 'ít nhất %d' % o['min']))


TANG = {}  # việc món tặng vừa tự làm trong thao tác này, để màn hình báo cho nhân viên


def tang_nay(c):
    """Chương trình tặng món của hôm nay, hoặc None."""
    if setting(c, 'tang_bat') != '1' or str(datetime.date.today().isoweekday()) not in setting(c, 'tang_thu').split(','):
        return None
    q = one(c, 'select * from items where id=? and active=1', (setting(c, 'tang_mon'),))
    return {'nhom': setting(c, 'tang_grp'), 'id': q['id'] if q else 0, 'ten': q['name'] if q else '', 'het': not q or bool(q['out'])}


def dem_tang(c, oid, t):
    r = one(c, 'select coalesce(sum(case when grp=? and item_id<>? then qty end),0) mua, coalesce(sum(case when item_id=? then qty end),0) qua '
               'from lines where order_id=?', (t['nhom'], t['id'], t['id'], oid))
    return r['mua'], r['qua']


def kiem_tang(c, oid, iid, n):
    """Ngày tặng: món tặng đã tự thêm, bấm tay thêm nữa thì không cho quá số món mua."""
    t = tang_nay(c)
    if t and iid == t['id'] and n > 0:
        mua, qua = dem_tang(c, oid, t) if oid else (0, 0)
        if qua + n > mua:
            raise E('Món tặng tự thêm khi gọi %s. Đơn này có %d %s, đã tặng %d.' % (t['nhom'], mua, t['nhom'], qua))


def theo_tang(c, oid, grp, iid, doi):
    """Đơn vừa thêm (doi > 0) hoặc bớt (doi < 0) món thuộc nhóm được tặng thì thêm hoặc bớt món tặng theo."""
    t = tang_nay(c)
    if not t or not doi or grp != t['nhom'] or iid == t['id']:
        return
    mua, qua = dem_tang(c, oid, t)
    ghi = lambda k, n: TANG.update({k: TANG.get(k, 0) + n, 'ten': t['ten'] or 'món tặng'})
    if doi > 0:
        n = min(doi, max(0, mua - qua))
        if not n:
            return
        if t['het']:
            return ghi('het', n)
        x = one(c, "select id from lines where order_id=? and item_id=? and price=0 and tops='[]' and note='' and them='' and qty+?<=999", (oid, t['id'], n))
        if x:
            c.execute('update lines set qty=qty+? where id=?', (n, x['id']))
        else:
            q = one(c, 'select * from items where id=?', (t['id'],))
            c.execute('insert into lines(order_id,item_id,name,grp,khu,size,price,qty) values(?,?,?,?,?,?,0,?)',
                      (oid, q['id'], q['name'], q['grp'], q['khu'], json.loads(q['sizes'])[0]['n'], n))
        return ghi('them', n)
    con = min(-doi, max(0, qua - mua))
    for x in rows(c, 'select * from lines where order_id=? and item_id=? and qty>sent order by id desc', (oid, t['id'])):
        n = min(con, x['qty'] - x['sent'])
        if n:
            c.execute('delete from lines where id=?' if n == x['qty'] else 'update lines set qty=qty-%d where id=?' % n, (x['id'],))
            con -= n
            ghi('bot', n)
    if con:  # món tặng đã báo chế biến thì để người đứng quầy tự quyết
        ghi('du', con)


def a_line_add(c, d):
    if d.get('phan'):  # nhiều phần cùng món, mỗi phần chọn khác nhau: ghi hết hoặc không ghi gì
        oid = d.get('order_id')
        for p in d['phan'][:100]:
            oid = a_line_add(c, {'item_id': d.get('item_id'), 'table_id': d.get('table_id'), 'mv': d.get('mv'), 'order_id': oid,
                                 'size': p.get('size'), 'tops': p.get('tops'), 'note': p.get('note'), 'qty': p.get('qty')})['order_id']
        return {'order_id': oid}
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
    tops = lay_top(c, d.get('tops') or [])
    price = sizes[n]['p'] + sum(t['p'] for t in tops)
    kiem_opt(c, it['id'], it['grp'], d.get('tops') or [])
    tops, note = json.dumps(tops, ensure_ascii=False), text(d, 'note')[:200]
    oid = d.get('order_id')
    if not oid and d.get('table_id'):  # bàn vừa có đơn từ cửa sổ khác thì thêm vào đơn đó, không mở đơn thứ hai
        co = one(c, "select id from orders where table_id=? and status='open' order by id limit 1", (d['table_id'],))
        oid = co and co['id']
    mv = 0 if oid or d.get('table_id') else money(d.get('mv'), 'Số mang về')
    if mv:
        if mv > 99:
            raise E('Số mang về không hợp lệ')
        co = one(c, "select id from orders where table_id is null and no=? and status='open' order by id limit 1", (mv,))
        oid = co and co['id']
    kiem_tang(c, oid, it['id'], qty)
    if oid:
        get_order(c, oid)
    else:
        oid = new_order(c, d.get('table_id') or None, mv)
        them_bao(c, 'vao', 'Khách vào · ' + one(c, 'select label from orders where id=?', (oid,))['label'],
                 'Lúc %s, món đầu: %s x%d' % (now()[11:16], (it['name'] + ' ' + sizes[n]['n']).strip(), qty))
    ex = one(c, 'select * from lines where order_id=? and item_id=? and size=? and tops=? and note=? and price=? and them=?',
             (oid, it['id'], sizes[n]['n'], tops, note, price, ''))
    if ex:
        if ex['qty'] + qty > 999:
            raise E('Số lượng tối đa 999')
        c.execute('update lines set qty=qty+? where id=?', (qty, ex['id']))
    else:
        c.execute('insert into lines(order_id,item_id,name,grp,khu,size,tops,note,price,qty) values(?,?,?,?,?,?,?,?,?,?)',
                  (oid, it['id'], it['name'], it['grp'], it['khu'], sizes[n]['n'], tops, note, price, qty))
    theo_tang(c, oid, it['grp'], it['id'], qty)
    return {'order_id': oid}


def a_line_edit(c, d):
    """Sửa món đã gọi, áp dụng cho n phần trong dòng. Chưa báo chế biến thì đổi được cỡ, topping, ghi chú.
    Đã báo rồi thì chỉ thêm topping hoặc đổi mức đường, đá, và báo riêng phần thêm cho nơi làm."""
    if d.get('qty'):  # đổi số lượng ngay trong hộp sửa, ghi cùng một lần với phần sửa
        x, q = one(c, 'select * from lines where id=?', (d.get('id'),)), money(d['qty'], 'Số lượng')
        if not x:
            raise E('Món này không còn trong đơn')
        if q < max(1, x['sent']):
            raise E('Món đã báo chế biến, muốn giảm thì bấm dấu X cuối dòng để hủy')
        if q != x['qty']:
            a_line_set(c, {'id': x['id'], 'qty': q})
        if not d.get('phan'):
            return {'order_id': x['order_id'], 'ticket': None}
    if d.get('phan'):  # mỗi phần trong dòng sửa một kiểu: ghi hết hoặc không ghi gì, chung một phiếu
        r = [a_line_edit(c, dict(p, id=d.get('id'), phan=None)) for p in d['phan'][:100]]
        t = [y['ticket'] for y in r if y['ticket']]
        return {'order_id': r[0]['order_id'], 'ticket': dict(t[0], lines=[x for y in t for x in y['lines']]) if t else None}
    x = one(c, 'select * from lines where id=?', (d.get('id'),))
    if not x:
        raise E('Món này không còn trong đơn')
    o, cu, giu = get_order(c, x['order_id']), json.loads(x['tops']), {int(i) for i in d.get('giu') or []}
    n, moi = money(d.get('n') or x['qty'], 'Số phần'), lay_top(c, d.get('them') or [])
    if not 1 <= n <= x['qty']:
        raise E('Số phần phải từ 1 đến %d' % x['qty'])
    ma = lambda t: t.get('i') or (one(c, 'select id from items where name=? and topping=1 order by active desc', (t['n'],)) or {'id': 0})['id']
    con = [dict(t, i=ma(t)) for i, t in enumerate(cu) if i in giu]  # topping giữ lại thì giữ giá lúc gọi
    moi = [t for t in moi if t['i'] not in [y['i'] for y in con]]
    tops = sorted(con + moi, key=lambda t: t['i'])
    goc, size, note = x['price'] - sum(t['p'] for t in cu), x['size'], x['note']
    if x['sent']:
        doi = [o['picks'] for o in cac_opt(c) if o['loai'] and any(t['i'] in o['picks'] for t in moi)]
        bo = [ma(t) for i, t in enumerate(cu) if i not in giu]
        if not moi or any(not any(b in p for p in doi) for b in bo):
            raise E('Món đã báo chế biến chỉ thêm được topping hoặc đổi mức đường, đá. Muốn đổi món thì hủy rồi gọi lại.')
    else:
        note = text(d, 'note')[:200]
        if d.get('size') is not None:
            it = one(c, 'select * from items where id=?', (x['item_id'],))
            sizes, k = json.loads(it['sizes']) if it else [], money(d['size'], 'Cỡ')
            if k >= len(sizes):
                raise E('Cỡ không hợp lệ')
            if sizes[k]['n'] != size:
                goc, size = sizes[k]['p'], sizes[k]['n']
    kiem_opt(c, x['item_id'], x['grp'], [t['i'] for t in tops])
    s = max(0, n - (x['qty'] - x['sent']))  # số phần đã báo bị đổi; phần chưa báo thì đổi trước
    f = max(0, s - (x['sent'] - x['done']))  # trong đó số phần đã làm xong
    v = dict(x, size=size, note=note, tops=json.dumps(tops, ensure_ascii=False), price=goc + sum(t['p'] for t in tops))
    them = ', '.join(t['n'] for t in moi)
    if s:
        v['them'] = ', '.join(t for t in (x['them'], them) if t) + (' (món đã làm xong)' if f == s else '')
    if s and s < n:  # vừa có phần đã báo vừa có phần chưa báo thì tách riêng, để phiếu chế biến không lẫn
        phan = [(n - s, 0, 0, ''), (s, s, 0, v['them'])]
    else:
        phan = [(n, s, 0, v['them'])]
    if n == x['qty']:
        c.execute('delete from lines where id=?', (x['id'],))
    else:
        c.execute('update lines set qty=qty-?, sent=sent-?, done=done-? where id=?', (n, s, f, x['id']))
    for q, se, dn, th in phan:
        y = None if se else one(c, 'select id from lines where order_id=? and item_id=? and name=? and khu=? and size=? and tops=? and '
                                   "note=? and price=? and them='' and qty+?<=999",
                                (o['id'], v['item_id'], v['name'], v['khu'], v['size'], v['tops'], v['note'], v['price'], q))
        if y:
            c.execute('update lines set qty=qty+? where id=?', (q, y['id']))
            continue
        co = n == x['qty'] and one(c, 'select 1 x from lines where id=?', (x['id'],)) is None
        c.execute('insert into lines(id,order_id,item_id,name,grp,khu,size,tops,note,price,qty,sent,done,sent_at,them) '
                  'values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                  (x['id'] if co else None, o['id'], v['item_id'], v['name'], v['grp'], v['khu'], v['size'], v['tops'], v['note'],
                   v['price'], q, se, dn, now() if se else None, th))
    ticket = None
    if s and x['khu']:
        ticket = {'label': o['label'], 'ts': now(), 'mv': not o['table_id'], 'them': 1, 'lines': [dict(v, qty=s, tops=moi)]}
    return {'order_id': o['id'], 'ticket': ticket}


def a_line_set(c, d):
    if d.get('ids'):  # xóa hoặc hủy mọi kiểu của một món: ghi hết hoặc không ghi gì, chung một phiếu
        r = [a_line_set(c, dict(d, id=i, ids=None)) for i in d['ids'][:100]]
        t = [y['ticket'] for y in r if y['ticket']]
        return {'order_id': r[-1]['order_id'], 'ticket': dict(t[0], lines=[x for y in t for x in y['lines']]) if t else None}
    x = one(c, 'select * from lines where id=?', (d.get('id'),))
    if not x:
        raise E('Món này không còn trong đơn')
    o = get_order(c, x['order_id'])
    qty, ticket = money(d.get('qty'), 'Số lượng'), None
    if qty > 999:
        raise E('Số lượng tối đa 999')
    kiem_tang(c, o['id'], x['item_id'], qty - x['qty'])
    s = open_shift(c)
    ng = d.get('_nguoi') or ((s['dang'] or s['who']) if s else '')
    bo = x['qty'] - max(qty, x['sent'])  # phần chưa báo chế biến bị bớt: không cần lý do nhưng ghi lại cho chủ quán xem
    if bo > 0:
        c.execute('insert into xoa(order_id,label,name,qty,amount,ts,day,nguoi) values(?,?,?,?,?,?,?,?)',
                  (o['id'], o['label'], (x['name'] + ' ' + x['size']).strip(), bo, bo * x['price'], now(), today(), ng))
    if qty < x['sent']:
        reason = text(d, 'reason')
        if not reason:
            raise E('Món đã báo chế biến, cần ghi lý do hủy')
        n = x['sent'] - qty
        # Nhân viên hủy (không nhập mã PIN chủ quán) thì gửi sang app quản lý quán cho chủ quán duyệt
        bao = bool(setting(c, 'ql_url')) and (bool(d.get('_khoa')) or not co_pin(c))
        c.execute('insert into cancels(order_id,label,name,qty,amount,reason,ts,day,bao,nguoi) values(?,?,?,?,?,?,?,?,?,?)',
                  (o['id'], o['label'], (x['name'] + ' ' + x['size']).strip(), n, n * x['price'], reason, now(), today(), '' if bao else '-', ng))
        if bao:
            CO_BAO.set()
        them_bao(c, 'huy', 'Hủy món · ' + o['label'],
                 '%s x%d (%s đ)\nLý do: %s\n%slúc %s%s' % ((x['name'] + ' ' + x['size']).strip(), n, '{:,}'.format(n * x['price']), reason,
                                               ('Người hủy: %s, ' % ng) if ng else '', now()[11:16],
                                               ' · chờ bạn duyệt trên app quản lý' if bao else ''), 4)
        if x['khu']:
            ticket = {'label': o['label'], 'cancel': reason, 'ts': now(),
                      'lines': [dict(x, qty=n, tops=json.loads(x['tops']))]}
    if qty:
        c.execute('update lines set qty=?, sent=min(sent,?), done=min(done,?) where id=?', (qty, qty, qty, x['id']))
    else:
        c.execute('delete from lines where id=?', (x['id'],))
    theo_tang(c, o['id'], x['grp'], x['item_id'], qty - x['qty'])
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
    return {'label': o['label'], 'lines': out, 'ts': now(), 'mv': not o['table_id']} if out else None


def a_send(c, d):
    o = get_order(c, d.get('order_id'))
    if d.get('again'):
        ls = [dict(x, qty=x['sent']) for x in load_lines(c, o['id']) if x['khu'] and x['sent']]
        if not ls:
            raise E('Đơn chưa có món nào đã báo')
        return {'ticket': {'label': o['label'] + ' (IN LẠI)', 'lines': ls, 'ts': now(),
                           'ten': o['label'], 'mv': not o['table_id']}}
    if not one(c, 'select 1 x from lines where order_id=? and qty>sent', (o['id'],)):
        raise E('Không có món mới để báo')
    t = send(c, o)
    if t and d.get('_xa'):
        bao_ting(o['label'], d.get('_nguoi'))
    return {'ticket': t}


def a_done(c, d):
    c.execute("update lines set done=sent, them='' where id=?", (d.get('id'),))


def a_discount(c, d):
    o = get_order(c, d.get('order_id'))
    t, v = '%' if d.get('type') == '%' else 'd', money(d.get('value'), 'Giảm giá')
    if t == '%' and v > 100:
        raise E('Giảm giá tối đa 100%')
    c.execute('update orders set disc_type=?, disc_value=? where id=?', (t, v, o['id']))


def a_ship(c, d):
    """Tiền ship khách trả (cộng vào hóa đơn) và người đi giao; app quản lý cộng tiền ship vào lương người đó."""
    o = get_order(c, d.get('order_id'))
    if o['table_id']:
        raise E('Chỉ đơn mang về mới có tiền ship')
    v = money(d.get('ship'), 'Tiền ship')
    if v > 1000000:
        raise E('Tiền ship tối đa 1,000,000')
    nv = text(d, 'nv')[:60] if v else ''
    c.execute('update orders set ship=?, ship_nv_id=?, ship_nv=? where id=?', (v, money(d.get('nv_id')) if nv else 0, nv, o['id']))


def gop_dong(c, tu, den):
    """Dời món sang đơn khác, món giống hệt thì cộng số lượng vào dòng đã có."""
    for x in rows(c, 'select * from lines where order_id=? order by id', (tu,)):
        y = one(c, 'select * from lines where order_id=? and item_id=? and name=? and khu=? and size=? and tops=? and note=? '
                   "and price=? and them='' and ?='' and qty+?<=999", (den, x['item_id'], x['name'], x['khu'], x['size'], x['tops'], x['note'],
                                                 x['price'], x['them'], x['qty']))
        if y:
            luc = min([t for t in (x['sent_at'], y['sent_at']) if t], default=None)
            c.execute('update lines set qty=qty+?, sent=sent+?, done=done+?, sent_at=? where id=?',
                      (x['qty'], x['sent'], x['done'], luc, y['id']))
            c.execute('delete from lines where id=?', (x['id'],))
        else:
            c.execute('update lines set order_id=? where id=?', (den, x['id']))


def a_move(c, d):
    """Chuyển sang bàn trống (table_id), thành mang về (mang_ve) hoặc gộp vào đơn khác (to_order)."""
    o = get_order(c, d.get('order_id'))
    if d.get('to_order'):
        to = get_order(c, d['to_order'])
        if to['id'] == o['id']:
            raise E('Hãy chọn đơn khác')
        gop_dong(c, o['id'], to['id'])
        if o['ship']:
            c.execute("update orders set ship=ship+?, ship_nv_id=case when ship_nv='' then ? else ship_nv_id end, "
                      "ship_nv=case when ship_nv='' then ? else ship_nv end where id=?", (o['ship'], o['ship_nv_id'], o['ship_nv'], to['id']))
        c.execute('update cancels set order_id=? where order_id=?', (to['id'], o['id']))
        c.execute('delete from orders where id=?', (o['id'],))
        return {'order_id': to['id']}
    if d.get('mang_ve'):
        if not o['table_id']:
            raise E('Đơn này đang là mang về')
        no = so_mang_ve(c)
        c.execute('update orders set table_id=null, label=?, no=? where id=?', ('Mang về %d' % no, no, o['id']))
        return {'order_id': o['id']}
    label = table_label(c, d.get('table_id'))
    if one(c, "select 1 x from orders where table_id=? and status='open'", (d['table_id'],)):
        raise E('Bàn này vừa có khách, hãy chọn lại')
    c.execute('update orders set table_id=?, label=?, no=0 where id=?', (d['table_id'], label, o['id']))
    return {'order_id': o['id']}


def tach_dong(c, o, qty, label):
    """Dời số phần đã chọn {mã dòng: số lượng} sang một đơn mới cùng bàn. Trả về None nếu chọn hết cả đơn."""
    pick = {int(k): money(v, 'Số lượng') for k, v in qty.items()}
    lines = load_lines(c, o['id'])
    n = sum(min(pick.get(x['id'], 0), x['qty']) for x in lines)
    if not n:
        raise E('Chưa chọn món nào')
    if n == sum(x['qty'] for x in lines):
        return None
    nid = c.execute('insert into orders(table_id,label,no,opened) values(?,?,?,?)',
                    (o['table_id'], label, o['no'], o['opened'])).lastrowid
    for x in lines:
        q = min(pick.get(x['id'], 0), x['qty'])
        if q == x['qty']:
            c.execute('update lines set order_id=? where id=?', (nid, x['id']))
        elif q:
            s = min(q, x['sent'])
            f = min(s, x['done'])
            c.execute('insert into lines(order_id,item_id,name,grp,khu,size,tops,note,price,qty,sent,done,sent_at,them) '
                      'select ?,item_id,name,grp,khu,size,tops,note,price,?,?,?,sent_at,them from lines where id=?',
                      (nid, q, s, f, x['id']))
            c.execute('update lines set qty=qty-?, sent=sent-?, done=done-? where id=?', (q, s, f, x['id']))
    return nid


def a_split(c, d):
    o = get_order(c, d.get('order_id'))
    nid = tach_dong(c, o, d.get('qty') or {}, o['label'] if o['label'].endswith('(tách)') else o['label'] + ' (tách)')
    if not nid:
        raise E('Phải để lại ít nhất một món ở đơn cũ')
    return {'order_id': nid}


def tach_tra(c, o, qty):
    """Khách cùng bàn trả riêng: tách phần đã chọn thành một đơn để thu tiền, giảm giá chia theo tỉ lệ tiền hàng."""
    nid = tach_dong(c, o, qty, o['label'])
    if not nid:
        return o, None  # chọn hết thì là thanh toán cả đơn
    if o['disc_type'] == '%':
        c.execute("update orders set disc_type='%', disc_value=? where id=?", (o['disc_value'], nid))
    elif o['discount']:
        g = full(c, get_order(c, nid))['gross']
        phan = o['discount'] * g // o['gross']
        c.execute('update orders set disc_value=? where id=?', (phan, nid))
        c.execute('update orders set disc_value=? where id=?', (o['discount'] - phan, o['id']))
    return full(c, get_order(c, nid)), o['id']


def a_pay(c, d):
    if money(d.get('card')):
        raise E('Quán không nhận thanh toán bằng thẻ')
    o, s = full(c, get_order(c, d.get('order_id'))), open_shift(c)
    if not s:
        raise E('Chưa mở ca. Vào mục Ca & két để mở ca trước khi thu tiền.')
    if not o['lines']:
        raise E('Đơn chưa có món')
    con = None
    if d.get('qty') is not None:
        o, con = tach_tra(c, o, d['qty'])
    if money(d.get('total')) != o['total']:
        raise E('Đơn vừa thay đổi, hãy kiểm tra lại số tiền')
    bank, card, no = money(d.get('bank')), money(d.get('card')), money(d.get('ghi_no'), 'Tiền ghi nợ')
    kh = one(c, 'select * from khach where id=? and active=1', (d.get('kh_id'),)) if no else None
    if no and not kh:
        raise E('Hãy chọn khách ghi nợ')
    cash = o['total'] - bank - card - no
    if cash < 0:
        raise E('Tiền chuyển khoản và ghi nợ lớn hơn số phải thu')
    given = money(d.get('given')) or cash
    if given < cash:
        raise E('Tiền khách đưa chưa đủ')
    ticket = send(c, o) if setting(c, 'send_on_pay') == '1' else None
    if ticket and d.get('_xa'):
        bao_ting(o['label'], d.get('_nguoi'))
    seq = one(c, 'select coalesce(max(seq),0)+1 n from orders')['n']
    c.execute("update orders set seq=?, code=?, status='paid', closed=?, day=?, shift_id=?, gross=?, discount=?, total=?, "
              'cash=?, bank=?, card=?, given=?, thu_ngan=?, kh_id=?, ghi_no=? where id=?',
              (seq, 'HD%06d' % seq, now(), s['day'], s['id'], o['gross'], o['discount'], o['total'],
               cash, bank, card, given, s['dang'] or s['who'], kh['id'] if kh else 0, no, o['id']))
    if setting(c, 'ql_url'):
        CO_BAO.set()
    cach = ', '.join('%s %s' % (t, '{:,}'.format(v)) for t, v in (('Tiền mặt', cash), ('Chuyển khoản', bank), ('Thẻ', card),
                                                                  ('Ghi nợ %s' % (kh['name'] if kh else ''), no)) if v)
    them_bao(c, 'tt', 'Thanh toán · %s · %s đ' % (o['label'], '{:,}'.format(o['total'])),
             '%s lúc %s\n%s%s\nThu ngân: %s' % ('HD%06d' % seq, now()[11:16], cach or '0 đ',
                                                  '\nGồm ship %s đ%s' % ('{:,}'.format(o['ship']), ' (%s)' % o['ship_nv'] if o['ship_nv'] else '') if o['ship'] else '',
                                                  s['dang'] or s['who']))
    return {'bill': full(c, get_order(c, o['id'], None)), 'ticket': ticket, 'con': con}  # con: đơn còn lại ở bàn


# ------------------------------------------------------------ hóa đơn, ca & két
def span(d):
    return d.get('from') or today(), d.get('to') or today()


def a_bills(c, d):
    if d.get('_khoa'):  # chưa nhập PIN thì chỉ xem được hóa đơn của ca đang mở
        s = open_shift(c)
        return rows(c, "select * from orders where status in ('paid','void') and shift_id=? order by closed desc, id desc", (s['id'] if s else 0,))
    return rows(c, "select * from orders where status in ('paid','void') and day between ? and ? order by closed desc, id desc", span(d))


def a_bill(c, d):
    return full(c, get_order(c, d.get('id'), None))


def a_void(c, d):
    o, s = get_order(c, d.get('id'), 'paid'), open_shift(c)
    if not text(d, 'reason'):
        raise E('Cần ghi lý do hủy hóa đơn')
    if not s or s['id'] != o['shift_id']:
        raise E('Ca của hóa đơn này đã chốt nên không hủy được')
    if o['ghi_no']:  # nợ của hóa đơn này đã trả hoặc đã giảm thì hủy sẽ làm khách nợ âm
        k = one(c, 'select k.name, %s no from khach k where k.id=? and k.active=1' % NO_KH, (o['kh_id'],))
        if k and k['no'] < o['ghi_no']:
            raise E('%s đã trả hoặc được giảm nợ của hóa đơn này. Vào Khách hàng, hủy lần trả hoặc lần giảm nợ đó trước rồi mới hủy hóa đơn.' % k['name'])
    c.execute("update orders set status='void', void_reason=?, ql_ban=case when ql_ban='-' then '-' else '' end where id=?", (text(d, 'reason'), o['id']))
    if setting(c, 'ql_url'):
        CO_BAO.set()


def de_lai(c):
    """Tiền ca vừa rồi để lại trong két; None nếu ca đó chốt trước khi có phần lấy tiền ra."""
    s = one(c, 'select who, closed, counted, lay from shifts where closed is not null order by id desc limit 1')
    return {'v': s['counted'] - s['lay'], 'who': s['who'], 'closed': s['closed']} if s and s['lay'] is not None else None


def dau_ca(d):
    """Tiền đầu ca phải đếm: bỏ trống mà ghi 0 thì cuối ca tiền lẻ sẵn trong két hiện thành tiền thừa."""
    if d.get('start') in (None, ''):
        raise E('Hãy đếm và nhập tiền có sẵn trong két. Két trống thì nhập 0 vào ô Tiền lẻ.')
    return money(d['start'], 'Tiền đầu ca')


def mo_ca(c, ten, dau):
    t = de_lai(c)
    c.execute('insert into shifts(who,opened,day,start,dang,truoc) values(?,?,?,?,?,?)', (ten, now(), today(), dau, ten, t and t['v']))
    if t and t['v'] != dau:
        them_bao(c, 'ca', 'Tiền đầu ca lệch %s đ · %s' % ('{:+,}'.format(dau - t['v']), ten),
                 'Ca trước (%s) để lại %s đ\nĐếm lúc mở ca %s: %s đ' % (t['who'], '{:,}'.format(t['v']), now()[11:16], '{:,}'.format(dau)), 4)


def a_shift_open(c, d):
    if open_shift(c):
        raise E('Đang có ca mở')
    if not text(d, 'who'):
        raise E('Hãy ghi tên người thu ngân')
    mo_ca(c, text(d, 'who'), dau_ca(d))


def a_shift_start(c, d):
    """Chủ quán sửa tiền đầu ca khi lúc mở ca đếm hoặc nhập nhầm."""
    s = open_shift(c)
    if not s:
        raise E('Chưa mở ca')
    moi, so = dau_ca(d), '{:,}'.format
    if moi == s['start']:
        return
    ghi = '%s thành %s lúc %s' % (so(s['start']), so(moi), now()[11:16])
    c.execute('update shifts set start=?, dau_sua=? where id=?', (moi, '; '.join(x for x in (s['dau_sua'], ghi) if x), s['id']))
    them_bao(c, 'ca', 'Sửa tiền đầu ca · %s' % (s['dang'] or s['who']), ghi)


def a_doi_tra(c, d):
    """Bấm nhầm cách trả: đổi hóa đơn của ca đang mở giữa tiền mặt và chuyển khoản. Đổi sang chuyển khoản cần PIN (can_pin)."""
    o, s = get_order(c, d.get('id'), 'paid'), open_shift(c)
    if not s or s['id'] != o['shift_id']:
        raise E('Ca của hóa đơn này đã chốt nên không sửa được')
    if o['ghi_no'] or o['card']:
        raise E('Hóa đơn ghi nợ thì hủy rồi thu lại')
    bank = money(d.get('bank'), 'Chuyển khoản')
    if bank > o['total']:
        raise E('Tiền chuyển khoản lớn hơn số phải thu')
    if bank == o['bank']:
        return
    cash, so, ai = o['total'] - bank, '{:,}'.format, d.get('_nguoi') or s['dang'] or s['who']
    cach = lambda m, b: ' + '.join('%s %s' % (k, so(v)) for k, v in (('tiền mặt', m), ('chuyển khoản', b)) if v)
    ghi = '%s thành %s lúc %s, %s' % (cach(o['cash'], o['bank']), cach(cash, bank), now()[11:16], ai)
    c.execute('update orders set cash=?, bank=?, given=?, tra_sua=? where id=?',
              (cash, bank, cash, '; '.join(x for x in (o['tra_sua'], ghi) if x), o['id']))
    them_bao(c, 'tt', 'Đổi cách trả · %s · %s' % (o['code'], o['label']), ghi)


def soi_ket(c, s, lech):
    """Két lệch thì tìm trong ca những chỗ có thể là lý do. chac: trùng đúng số tiền lệch.
    don: hóa đơn bấm nhầm cách trả, sửa được ngay; dau: xem lại tiền đầu ca."""
    so, het = '{:,}'.format, s['closed'] or now()
    ra, can = [], {abs(lech)}
    gio = lambda x: (x or '')[11:16]

    def them(t, chac=False, **k):
        ra.append(dict(k, t=t, chac=chac))
    ho = s['start'] - s['truoc'] if s['truoc'] is not None else 0
    if ho and (ho < 0) == (lech > 0):
        them('Lúc mở ca nhập tiền đầu ca %s, nhưng ca trước để lại %s: %s %s.' % (
            so(s['start']), so(s['truoc']), 'thiếu' if ho < 0 else 'nhiều hơn', so(abs(ho))), abs(ho) == abs(lech), dau=1)
        if abs(lech) > abs(ho):
            can.add(abs(lech) - abs(ho))
    elif lech > 0 and not s['start']:
        them('Tiền đầu ca đang ghi là 0. Nếu lúc mở ca trong két đã có sẵn tiền lẻ thì phần thừa chính là số đó.', dau=1)
    HD = rows(c, "select * from orders where shift_id=? and status in ('paid','void') order by id", (s['id'],))
    don = lambda o: '%s · %s · %s' % (o['code'], o['label'], gio(o['closed']))
    tra = rows(c, "select t.*, k.name from kh_tra t join khach k on k.id=t.kh_id where t.shift_id=? and t.huy=''", (s['id'],))
    moves = rows(c, 'select * from cash_moves where shift_id=? order by id', (s['id'],))
    # Đơn chưa bấm thanh toán lúc chốt: đang mở, hoặc ca sau mới thu
    treo = [full(c, o) for o in rows(c, "select * from orders where opened<=? and (status='open' or (status='paid' and shift_id>?)) order by id", (het, s['id']))]
    treo = [o for o in treo if o['total']]
    if lech > 0:
        for o in HD:
            if o['status'] == 'void':
                if o['cash'] in can:
                    them('%s: hóa đơn %s tiền mặt đã hủy. Có thể chưa trả tiền lại cho khách.' % (don(o), so(o['cash'])), True)
                continue
            if o['bank'] in can:
                them('%s: ghi chuyển khoản %s. Có thể khách đưa tiền mặt.' % (don(o), so(o['bank'])), True, don=o['id'], bank=0)
            if o['cash'] and o['given'] - o['cash'] in can:
                them('%s: khách đưa %s, phải thối %s. Có thể quên thối tiền.' % (don(o), so(o['given']), so(o['given'] - o['cash'])), True)
            if o['ghi_no'] in can:
                them('%s: ghi nợ %s. Có thể khách đã trả tiền mặt.' % (don(o), so(o['ghi_no'])), True)
        for o in treo:
            if o['total'] in can:
                them('%s: đơn %s chưa bấm thanh toán. Có thể đã nhận tiền của khách.' % (o['label'], so(o['total'])), True)
        for x in tra:
            if x['bank'] in can:
                them('%s trả nợ %s, ghi chuyển khoản. Có thể khách đưa tiền mặt.' % (x['name'], so(x['bank'])), True)
        for m in moves:
            if m['kind'] == 'chi' and m['amount'] in can:
                them('%s: đã ghi chi %s (%s). Có thể chưa lấy tiền ra khỏi két.' % (gio(m['ts']), so(m['amount']), m['note']), True)
        for x in rows(c, 'select * from cancels where ts between ? and ?', (s['opened'], het)):
            if x['amount'] in can:
                them('%s · %s: đã hủy món %s, %s. Có thể khách vẫn trả tiền món này.' % (x['label'], gio(x['ts']), x['name'], so(x['amount'])), True)
        ck = [o for o in HD if o['status'] == 'paid' and o['bank']]
        if ck:
            them('Ca này có %d hóa đơn chuyển khoản, tổng %s. So với tiền về trong app ngân hàng: hóa đơn nào không có tiền về thì khách đã đưa tiền mặt.' % (len(ck), so(sum(o['bank'] for o in ck))))
        if treo:
            them('%d đơn chưa bấm thanh toán, tổng %s: %s. Đơn nào đã nhận tiền thì phải bấm thanh toán.' % (
                len(treo), so(sum(o['total'] for o in treo)), ', '.join(o['label'] for o in treo[:6])))
        them('Có bỏ thêm tiền lẻ vào két mà chưa ghi ở Thu khác không?')
    else:
        for o in HD:
            if o['status'] == 'paid' and o['cash'] in can:
                them('%s: ghi tiền mặt %s. Có thể khách chuyển khoản.' % (don(o), so(o['cash'])), True,
                     **({} if o['ghi_no'] else {'don': o['id'], 'bank': o['total']}))
        for x in tra:
            if x['cash'] in can:
                them('%s trả nợ %s, ghi tiền mặt. Có thể khách chuyển khoản.' % (x['name'], so(x['cash'])), True)
        for m in moves:
            if m['kind'] == 'thu' and m['amount'] in can:
                them('%s: đã ghi thu %s (%s). Có thể chưa bỏ tiền vào két.' % (gio(m['ts']), so(m['amount']), m['note']), True)
        them('Có lấy tiền trong két đi mua đồ mà chưa ghi ở Chi ra không?')
        them('Có hóa đơn nào khách chuyển khoản mà bấm Tiền mặt không? So với tiền về trong app ngân hàng.')
    chac = [x for x in ra if x['chac']]
    return chac[:6] + [x for x in ra if not x['chac']]


def a_shift_soi(c, d):
    """Tìm lý do két lệch: ca đang mở với số vừa đếm, hoặc ca đã chốt. Cần PIN chủ quán."""
    if d.get('id'):
        s = one(c, 'select * from shifts where id=? and closed is not null', (d['id'],))
        if not s:
            raise E('Không tìm thấy ca này')
        dem, phai = s['counted'], json.loads(s['summary'])['expected']
    else:
        s = open_shift(c)
        if not s:
            raise E('Chưa mở ca')
        dem, phai = money(d.get('counted'), 'Tiền đếm được'), shift_sum(c, s)['expected']
    ds = soi_ket(c, s, dem - phai) if dem != phai else []
    if s['closed']:
        for x in ds:
            for k in ('don', 'dau'):
                x.pop(k, None)
    return {'lech': dem - phai, 'dem': dem, 'phai': phai, 'ds': ds}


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
    if d['kind'] == 'chi':
        them_bao(c, 'ca', 'Chi từ két · %s đ' % '{:,}'.format(amount), 'Lý do: %s\nThu ngân: %s, lúc %s\nTrong két còn phải có %s đ' % (
            text(d, 'note'), s['dang'] or s['who'], now()[11:16], '{:,}'.format(shift_sum(c, s)['expected'])))


def a_shift_close(c, d):
    s = open_shift(c)
    if not s:
        raise E('Chưa mở ca')
    if d.get('counted') in (None, ''):
        raise E('Hãy đếm và nhập tiền mặt trong két')
    dem = money(d['counted'], 'Tiền đếm được')
    lay = None if d.get('lay') is None else money(d['lay'], 'Tiền lấy ra')
    if lay is not None and lay > dem:
        raise E('Trong két chỉ có %s, không lấy ra nhiều hơn được' % '{:,}'.format(dem))
    u = shift_sum(c, s)
    ly_do = next((x['t'] for x in soi_ket(c, s, dem - u['expected']) if x['chac']), '') if dem != u['expected'] else ''
    c.execute('update shifts set closed=?, counted=?, lay=?, note=?, summary=? where id=?',
              (now(), dem, lay, text(d, 'note'), json.dumps(u, ensure_ascii=False), s['id']))
    lech, so = dem - u['expected'], '{:,}'.format
    them_bao(c, 'ca', 'Chốt ca · %s · %s đ' % (s['dang'] or s['who'], so(u['total'])),
             '%s đến %s, %d hóa đơn\nChuyển khoản %s, tiền mặt %s%s\nChi ra %s\nĐếm được %s, %s%s%s' % (
                 s['opened'][11:16], now()[11:16], u['n'], so(u['bank']), so(u['cash']), ', ghi nợ ' + so(u['no']) if u['no'] else '', so(u['chi']), so(dem),
                 'khớp' if not lech else ('thừa ' if lech > 0 else 'THIẾU ') + so(abs(lech)),
                 '' if lay is None else '\nLấy ra %s, còn lại trong két %s' % (so(lay), so(dem - lay)),
                 ('\nCó thể do: ' + ly_do if ly_do else '') + ('\nGhi chú: ' + text(d, 'note') if text(d, 'note') else '')), 4 if lech else 3)
    CO_SL.set()
    CO_BAO.set()
    return a_shift_last(c, d)


def a_shift_last(c, d):
    s = one(c, 'select * from shifts where closed is not null order by id desc limit 1')
    if s:
        s['sum'] = json.loads(s.pop('summary'))
    return s


def a_shifts(c, d):
    out = rows(c, 'select * from shifts where closed is not null order by id desc limit 100')
    for s in out:
        s['sum'] = json.loads(s.pop('summary'))
    return out


# ------------------------------------------------------------ báo cáo
def a_report(c, d):
    p, w = span(d), "from orders where status='paid' and day between ? and ?"
    r = one(c, 'select count(*) n, coalesce(sum(gross),0) gross, coalesce(sum(discount),0) discount, coalesce(sum(total),0) '
               'total, coalesce(sum(cash),0) cash, coalesce(sum(bank),0) bank, coalesce(sum(card),0) card, coalesce(sum(ship),0) ship ' + w, p)
    r['shipper'] = rows(c, "select ship_nv k, count(*) n, sum(ship) v " + w + " and ship>0 group by 1 order by v desc", p)
    r['no'] = one(c, 'select coalesce(sum(ghi_no),0) v ' + w, p)['v']
    r['tra'] = one(c, "select coalesce(sum(amount),0) v from kh_tra where huy='' and day between ? and ?", p)['v']
    for key, col in (('days', 'day'), ('hours', 'substr(closed,12,2)'), ('tables', 'label')):
        r[key] = rows(c, 'select %s k, count(*) n, sum(total) v %s group by 1 order by %s' %
                      (col, w, 'v desc' if key == 'tables' else 'k'), p)
    w = "from lines l join orders o on o.id=l.order_id where o.status='paid' and o.day between ? and ?"
    r['items'] = rows(c, "select trim(l.name||' '||l.size) k, sum(l.qty) n, sum(l.qty*l.price) v " + w +
                      ' group by 1 order by v desc', p)
    r['grps'] = rows(c, 'select l.grp k, sum(l.qty) n, sum(l.qty*l.price) v ' + w + ' group by 1 order by v desc', p)
    r['cancels'] = rows(c, 'select * from cancels where day between ? and ? order by id desc', p)
    r['xoa'] = rows(c, 'select * from xoa where day between ? and ? order by id desc', p)
    r['voids'] = rows(c, "select * from orders where status='void' and day between ? and ? order by id desc", p)
    return r


# ------------------------------------------------------------ khách hàng ghi nợ
NO_KH = ("coalesce((select sum(ghi_no) from orders where kh_id=k.id and status='paid'),0) - "
         "coalesce((select sum(amount) from kh_tra where kh_id=k.id and huy=''),0) + "
         "coalesce((select sum(amount) from kh_dc where kh_id=k.id and huy=''),0)")


def ds_khach(c):
    """Khách đang theo dõi kèm số đang nợ và lần cuối có ghi nợ hoặc trả nợ."""
    return rows(c, 'select k.id, k.name, k.phone, k.note, %s no, max(coalesce((select max(closed) from orders where kh_id=k.id and ghi_no>0 '
                   "and status='paid'),''), coalesce((select max(ts) from kh_tra where kh_id=k.id and huy=''),''), "
                   "coalesce((select max(ts) from kh_dc where kh_id=k.id and huy=''),'')) cuoi "
                   'from khach k where k.active=1 order by k.name' % NO_KH)


def lay_khach(c, kid):
    k = one(c, 'select k.*, %s no from khach k where k.id=? and k.active=1' % NO_KH, (kid,))
    if not k:
        raise E('Không tìm thấy khách. Hãy tải lại trang.')
    return k


def a_kh_save(c, d):
    name, phone = text(d, 'name')[:60], text(d, 'phone')[:20]
    if not name:
        raise E('Hãy nhập tên khách')
    if any(k['name'].casefold() == name.casefold() and k['id'] != d.get('id') for k in rows(c, 'select id, name from khach where active=1')):
        raise E('Đã có khách tên này')
    if d.get('id'):
        lay_khach(c, d['id'])
        c.execute('update khach set name=?, phone=?, note=? where id=?', (name, phone, text(d, 'note')[:200], d['id']))
        return d['id']
    return c.execute('insert into khach(name,phone,note,created) values(?,?,?,?)', (name, phone, text(d, 'note')[:200], now())).lastrowid


def a_kh_xem(c, d):
    k = lay_khach(c, d.get('id'))
    k['ls'] = sorted(
        [dict(x, loai='no') for x in rows(c, "select id, code, label, closed ts, total, ghi_no amount from orders "
                                             "where kh_id=? and ghi_no>0 and status='paid'", (k['id'],))] +
        [dict(x, loai='tra') for x in rows(c, "select * from kh_tra where kh_id=? and huy=''", (k['id'],))] +
        [dict(x, loai='dc') for x in rows(c, "select * from kh_dc where kh_id=? and huy=''", (k['id'],))],
        key=lambda x: (x['ts'], x['loai'] != 'no', x['id']))
    s = open_shift(c)
    k['ca'] = s['id'] if s else 0
    return k


def a_kh_tra(c, d):
    """Khách trả nợ: tiền mặt vào két của ca đang mở, chuyển khoản thì ghi riêng."""
    k, s = lay_khach(c, d.get('kh_id')), open_shift(c)
    if not s:
        raise E('Chưa mở ca. Vào mục Ca & két để mở ca trước khi thu tiền.')
    cash, bank = money(d.get('cash'), 'Tiền mặt'), money(d.get('bank'), 'Chuyển khoản')
    if not cash + bank:
        raise E('Hãy nhập số tiền khách trả')
    if cash + bank > k['no']:
        raise E('Khách chỉ đang nợ %s' % '{:,}'.format(k['no']))
    nguoi = d.get('_nguoi') or s['dang'] or s['who']
    c.execute('insert into kh_tra(kh_id,amount,cash,bank,note,ts,day,shift_id,nguoi) values(?,?,?,?,?,?,?,?,?)',
              (k['id'], cash + bank, cash, bank, text(d, 'note')[:120], now(), s['day'], s['id'], nguoi))
    them_bao(c, 'tt', 'Trả nợ · %s · %s đ' % (k['name'], '{:,}'.format(cash + bank)),
             '%s lúc %s\nCòn nợ %s đ\nThu ngân: %s' % (', '.join('%s %s' % (t, '{:,}'.format(v)) for t, v in (('Tiền mặt', cash), ('Chuyển khoản', bank)) if v),
                                                   now()[11:16], '{:,}'.format(k['no'] - cash - bank), nguoi))
    return k['no'] - cash - bank


def a_kh_tra_huy(c, d):
    x, s = one(c, "select * from kh_tra where id=? and huy=''", (d.get('id'),)), open_shift(c)
    if not x:
        raise E('Không tìm thấy lần trả nợ này')
    if not s or s['id'] != x['shift_id']:
        raise E('Ca của lần trả nợ này đã chốt nên không hủy được')
    c.execute('update kh_tra set huy=? where id=?', (now(), x['id']))


def a_kh_dc(c, d):
    """Chủ quán điều chỉnh nợ: tang = số tiền cộng thêm vào nợ (âm là bớt). Cần mã PIN chủ quán (KHOA)."""
    if not co_pin(c) and not d.get('_xa'):
        raise E('Hãy đặt mã PIN chủ quán trước (Cài đặt → Mã PIN chủ quán), để nhân viên không tự sửa nợ được')
    k, tang, note = lay_khach(c, d.get('kh_id')), int(d.get('tang') or 0), text(d, 'note')[:120]
    if not tang:
        raise E('Hãy nhập số tiền điều chỉnh')
    if abs(tang) > 1000000000:
        raise E('Số tiền quá lớn')
    if tang < 0 and k['no'] <= 0:
        raise E('Khách không còn nợ để giảm')
    if tang < 0 and k['no'] + tang < 0:
        raise E('Khách chỉ đang nợ %s, không giảm quá số đó được' % '{:,}'.format(k['no']))
    if not note:
        raise E('Hãy ghi lý do điều chỉnh')
    c.execute('insert into kh_dc(kh_id,amount,note,ts,nguoi) values(?,?,?,?,?)', (k['id'], tang, note, now(), d.get('_nguoi') or 'Chủ quán'))
    return k['no'] + tang


def a_kh_dc_huy(c, d):
    x = one(c, "select * from kh_dc where id=? and huy=''", (d.get('id'),))
    if not x:
        raise E('Không tìm thấy lần điều chỉnh này')
    if x['amount'] > 0 and lay_khach(c, x['kh_id'])['no'] - x['amount'] < 0:
        raise E('Khách đã trả phần nợ này, không hủy được')
    c.execute('update kh_dc set huy=? where id=?', (now(), x['id']))


def a_kh_xoa(c, d):
    k = lay_khach(c, d.get('id'))
    if k['no']:
        raise E('Khách còn nợ %s, chưa xóa được' % '{:,}'.format(k['no']))
    c.execute('update khach set active=0 where id=?', (k['id'],))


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


def gan_opt(c, iid, grp, chon):
    """Gắn món vào đúng các bộ tùy chọn đã chọn. Bộ áp dụng cho cả nhóm thì giữ nguyên."""
    for o in cac_opt(c):
        if grp not in o['grps'] and (iid in o['items']) != (o['id'] in chon):
            L = [i for i in o['items'] if i != iid] + ([iid] if o['id'] in chon else [])
            c.execute('update opts set items=? where id=?', (json.dumps(L), o['id']))


def opt_cua_nhom(c, iid, grp):
    """Bộ tùy chọn mà quá nửa các món khác trong nhóm đang dùng: món mới trong nhóm cũng cần hỏi."""
    L = [i['id'] for i in rows(c, 'select id from items where active=1 and topping=0 and grp=? and id<>?', (grp, iid))]
    return [o['id'] for o in cac_opt(c) if L and 2 * sum(i in o['items'] for i in L) > len(L)]


def a_item_save(c, d):
    v, iid = clean_item(d), d.get('id')
    moi = not iid
    if moi:
        iid = c.execute('insert into items(name,grp,khu,sizes,topping) values(?,?,?,?,?)', v).lastrowid
    else:
        c.execute('update items set name=?,grp=?,khu=?,sizes=?,topping=? where id=?', v + (iid,))
    if not v[4] and ('opts' in d or moi):
        gan_opt(c, iid, v[1], [int(i) for i in d['opts'] or []] if 'opts' in d else opt_cua_nhom(c, iid, v[1]))
    return {'id': iid}


def a_item_photo(c, d):
    """Trang web đã thu nhỏ ảnh thành JPEG. data trống là gỡ ảnh. Tệp cũ giữ lại để bản sao lưu cũ vẫn đủ ảnh."""
    x = one(c, 'select id from items where id=? and active=1', (d.get('id'),))
    if not x:
        raise E('Món không còn trong thực đơn')
    c.execute('update items set photo=? where id=?', (ghi_anh(x['id'], d.get('data')), x['id']))


def ghi_anh(iid, data):
    if not data:
        return ''
    try:
        b = base64.b64decode(data, validate=True)
    except (ValueError, TypeError):
        b = b''
    if b[:3] != b'\xff\xd8\xff' or len(b) > 500000:
        raise E('Ảnh không hợp lệ')
    ten = '%d-%s.jpg' % (iid, hashlib.sha256(b).hexdigest()[:12])
    os.makedirs(ANH, exist_ok=True)
    with open(os.path.join(ANH, ten), 'wb') as f:
        f.write(b)
    return ten


def a_menu_export(c, d):
    """Thực đơn kèm ảnh để mang sang máy khác."""
    out = rows(c, 'select name,grp,khu,sizes,topping,photo from items where active=1 order by id')
    for x in out:
        x['sizes'], x['data'] = json.loads(x['sizes']), ''
        p = os.path.join(ANH, x.pop('photo') or '-')
        if os.path.isfile(p):
            with open(p, 'rb') as f:
                x['data'] = base64.b64encode(f.read()).decode()
    ten = {r['id']: r['name'] for r in rows(c, 'select id, name from items where active=1')}
    opts = [dict(o, **{k: [ten[i] for i in o[k] if i in ten] for k in ('picks', 'items')}, md=ten.get(o['md'], '')) for o in cac_opt(c)]
    return {'loai': 'thuc-don-an-coffee', 'items': out, 'opts': opts, 'nhom': nhom(c)}


def a_menu_import(c, d):
    """Thay thực đơn đang dùng bằng tệp: trùng tên thì sửa, chưa có thì thêm, không có trong tệp thì bỏ.
    Có 'thu' thì chỉ đếm, không ghi."""
    m = d.get('menu')
    if not isinstance(m, dict) or m.get('loai') != 'thuc-don-an-coffee' or not m.get('items'):
        raise E('Đây không phải tệp thực đơn của phần mềm này')
    co = {}
    for i in rows(c, 'select id, name from items where active=1 order by id'):
        co.setdefault(i['name'].casefold(), []).append(i['id'])
    them = sua = 0
    for x in m['items']:
        v = clean_item(x)
        ids = co.get(v[0].casefold())
        them, sua = them + (not ids), sua + bool(ids)
        if d.get('thu'):
            if ids:
                ids.pop(0)
            continue
        if ids:
            iid = ids.pop(0)
            c.execute('update items set name=?,grp=?,khu=?,sizes=?,topping=? where id=?', v + (iid,))
        else:
            iid = c.execute('insert into items(name,grp,khu,sizes,topping) values(?,?,?,?,?)', v).lastrowid
        if x.get('data'):  # tệp không có ảnh thì giữ ảnh sẵn có của món
            c.execute('update items set photo=? where id=?', (ghi_anh(iid, x['data']), iid))
    bo = [i for ids in co.values() for i in ids]
    if not d.get('thu'):
        c.executemany('update items set active=0 where id=?', [(i,) for i in bo])
        if 'opts' in m:  # trong tệp ghi theo tên món, vì số thứ tự món ở mỗi máy có thể khác
            ids = {(r['topping'], r['name'].casefold()): r['id'] for r in rows(c, 'select id, name, topping from items where active=1')}
            tim = {k.casefold(): v for (_, k), v in ids.items()}
            c.execute('delete from opts')
            for o in m['opts']:
                a_opt_save(c, {'name': o['name'], 'min': o['min'], 'max': o['max'], 'grps': o['grps'],
                               'picks': [ids[1, n.casefold()] for n in o['picks'] if (1, n.casefold()) in ids],
                               'items': [tim[n.casefold()] for n in o['items'] if n.casefold() in tim]})
                if o.get('loai') in LOAI:
                    c.execute('update opts set loai=?, md=? where id=(select max(id) from opts)',
                              (o['loai'], ids.get((1, str(o.get('md') or '').casefold()), 0)))
            luu_nhom(c, m.get('nhom') or {})
    return {'them': them, 'sua': sua, 'bo': len(bo)}


def a_nhom_save(c, d):
    luu_nhom(c, d)


def a_nhom_doi(c, d):
    """Đổi tên nhóm ở mọi nơi; trùng nhóm đã có thì gộp lại."""
    a, b = text(d, 'tu'), text(d, 'den')
    if not b:
        raise E('Hãy nhập tên nhóm')
    c.execute('update items set grp=? where grp=?', (b, a))
    c.execute("update settings set value=? where key='tang_grp' and value=?", (b, a))
    n = nhom(c)
    luu_nhom(c, {k: [b if x == a else x for x in v] for k, v in n.items()})
    for o in rows(c, 'select id, grps from opts'):
        g = [b if x == a else x for x in json.loads(o['grps'])]
        c.execute('update opts set grps=? where id=?', (json.dumps(list(dict.fromkeys(g)), ensure_ascii=False), o['id']))


def a_opt_save(c, d):
    name, lo, hi = text(d, 'name'), money(d.get('min'), 'Ít nhất'), money(d.get('max'), 'Nhiều nhất')
    picks, items = ([int(i) for i in d.get(k) or []] for k in ('picks', 'items'))
    grps = [str(g) for g in d.get('grps') or []]
    if not name or not picks:
        raise E('Hãy nhập tên và chọn ít nhất một mục')
    if not items and not grps:
        raise E('Hãy chọn nhóm hoặc món được áp dụng')
    if hi and lo > hi or lo > len(picks):
        raise E('Số mục phải chọn không hợp lệ')
    v = (name, json.dumps(picks), json.dumps(items), json.dumps(grps, ensure_ascii=False), lo, hi)
    if d.get('id'):
        c.execute('update opts set name=?,picks=?,items=?,grps=?,min=?,max=? where id=?', v + (d['id'],))
    else:
        c.execute('insert into opts(name,picks,items,grps,min,max) values(?,?,?,?,?,?)', v)


def a_muc_save(c, d):
    """Mức đường, mức đá chỉnh trong Cài đặt. Mỗi mức là một topping 0đ nên tự lên phiếu chế biến và tem."""
    loai = d.get('loai')
    if loai not in LOAI:
        raise E('Thao tác không hợp lệ')
    ten, grps = LOAI[loai], [str(g) for g in d.get('grps') or []]
    o = next((r for r in rows(c, 'select * from opts order by loai desc, id') if r['loai'] == loai or
              (not r['loai'] and r['name'].strip().casefold() == ten.casefold())), None)
    cu = json.loads(o['picks']) if o else []
    L, md = [], 0
    for m in d.get('muc') or []:
        t = re.sub(r'\s+', ' ', str(m)).strip()[:40]
        if re.match(r'^\d{1,3}$', t):
            t += '%'
        if t and not re.search(r'(?<!\w)%s(?!\w)' % ten, t, re.I):
            t += ' ' + ten.lower()  # "50%" thành "50% đường" để trên tem không lẫn với đá
        if t and t.casefold() not in [x.casefold() for x in L]:
            L.append(t)
            if str(m).strip() and str(m).strip() == text(d, 'md'):
                md = len(L)
    if L and not (grps or (o and json.loads(o['items']))):
        raise E('%s: hãy chọn nhóm món được áp dụng' % ten)
    picks = []
    for t in L:
        co = [r for r in rows(c, 'select id, name, active, sizes from items where topping=1 order by active desc, id')
              if r['name'].casefold() == t.casefold() and not json.loads(r['sizes'])[0]['p']]
        co.sort(key=lambda r: r['id'] not in cu)
        if co:
            c.execute('update items set name=?, active=1, out=0 where id=?', (t, co[0]['id']))
        picks.append(co[0]['id'] if co else c.execute(
            "insert into items(name,grp,khu,sizes,topping) values(?,'Topping','pc',?,1)", (t, json.dumps([{'n': '', 'p': 0}]))).lastrowid)
    v = (json.dumps(picks), json.dumps(grps, ensure_ascii=False), 1 if d.get('bat_buoc') and picks else 0, picks[md - 1] if md else 0)
    if not picks:
        c.execute('delete from opts where id=?', (o['id'] if o else 0,))
    elif o:
        c.execute('update opts set picks=?, grps=?, min=?, max=1, md=?, loai=? where id=?', v + (loai, o['id']))
    else:
        c.execute('insert into opts(name,picks,grps,min,max,md,loai) values(?,?,?,?,1,?,?)', (ten,) + v + (loai,))
    dung = {i for r in rows(c, 'select picks from opts') for i in json.loads(r['picks'])}
    for i in set(cu) - dung:  # mức đã bỏ thì cất đi, khôi phục được ở Món đã bỏ
        r = one(c, 'select sizes from items where id=?', (i,))
        if r and not json.loads(r['sizes'])[0]['p']:
            c.execute('update items set active=0 where id=?', (i,))


def a_opt_delete(c, d):
    c.execute('delete from opts where id=?', (d.get('id'),))


def a_items_delete(c, d):
    c.executemany('update items set active=0 where id=?', [(int(i),) for i in d.get('ids') or []])


def a_items_removed(c, d):
    out = rows(c, 'select * from items where active=0 order by name')
    for x in out:
        x['sizes'] = json.loads(x['sizes'])
    return out


def a_item_restore(c, d):
    c.execute('update items set active=1, out=0 where id=?', (d.get('id'),))


def a_items_set(c, d):
    """Đổi nhóm hoặc nơi làm cho nhiều món một lúc."""
    ids = [int(i) for i in d.get('ids') or []]
    if not ids:
        raise E('Chưa chọn món nào')
    if 'grp' in d:
        if not text(d, 'grp'):
            raise E('Hãy nhập tên nhóm')
        col, v = 'grp', text(d, 'grp')
    else:
        col, v = 'khu', d.get('khu')
        if v not in KHU + ('',):
            raise E('Nơi làm không hợp lệ')
    c.executemany('update items set %s=? where id=?' % col, [(v, i) for i in ids])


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
            if not v[4]:
                gan_opt(c, have[key], v[1], opt_cua_nhom(c, have[key], v[1]))
            added += 1
    return {'added': added, 'updated': updated}


def a_table_save(c, d):
    name = text(d, 'name')
    if not name:
        raise E('Hãy nhập tên bàn')
    if one(c, 'select 1 x from tables where active=1 and name=? and id<>?', (name, d.get('id') or 0)):
        raise E('Đã có "%s"' % name)
    if d.get('id'):
        c.execute('update tables set name=? where id=?', (name, d['id']))
        c.execute("update orders set label=? where table_id=? and status='open'", (name, d['id']))
    else:
        c.execute('insert into tables(name) values(?)', (name,))


def a_tables_add(c, d):
    a, b = money(d.get('start'), 'Từ số'), money(d.get('end'), 'Đến số')
    if not 1 <= a <= b or b - a >= 100:
        raise E('Số bàn không hợp lệ (mỗi lần tối đa 100 bàn)')
    for i in range(a, b + 1):
        a_table_save(c, {'name': 'Bàn %d' % i})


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


DS_MAY = [0, []]  # danh sách máy in nhớ tạm 30 giây, vì mỗi thao tác bán hàng đều hỏi


def may_tem(c):
    """Tên máy in tem đang dùng, trống là không in."""
    v = setting(c, 'prn_tem')
    if v:
        return '' if v == '-' else v
    if time.time() - DS_MAY[0] > 30:
        DS_MAY[:] = [time.time(), win_printers()]
    return next((x for x in DS_MAY[1] if x.casefold() == MAY_TEM.casefold()), '')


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


# ------------------------------------------------------------ mã PIN chủ quán
PHIEN, SAI = {}, [0, 0]  # phiên đã mở khóa {mã: hết hạn}; [số lần sai, khóa tới lúc]
KHOA = {'void', 'report', 'shifts', 'item_save', 'item_photo', 'items_set', 'item_delete', 'items_delete', 'item_restore',
        'items_import', 'menu_import', 'opt_save', 'opt_delete', 'muc_save', 'nhom_save', 'nhom_doi', 'table_save', 'tables_add',
        'table_delete', 'settings', 'backup', 'autostart', 'pin_set', 'update', 'kh_tra_huy', 'kh_xoa',
        'kh_dc', 'kh_dc_huy', 'sl_o', 'sl_dat', 'shift_start', 'shift_soi'}


class Khoa(E):
    """Việc này cần mã PIN chủ quán."""


def co_pin(c):
    r = one(c, "select value from settings where key='pin'")
    return r['value'] if r else ''


def bam(pin, muoi):
    return hashlib.pbkdf2_hmac('sha256', pin.encode(), muoi.encode(), 100000).hex()


def da_mo(c, tok):
    if not co_pin(c):
        return True
    if PHIEN.get(tok or '', 0) < time.time():
        return False
    PHIEN[tok] = time.time() + 600  # 10 phút không dùng thì tự khóa
    return True


def can_pin(c, act, d):
    if act == 'line_set':  # giảm hoặc hủy món đã báo chế biến
        if setting(c, 'ql_url'):  # đã nối app quản lý: nhân viên hủy được, món hủy gửi chủ quán duyệt sau
            return False
        L = [one(c, 'select sent from lines where id=?', (i,)) for i in d.get('ids') or [d.get('id')]]
        return any(x and money(d.get('qty')) < x['sent'] for x in L)
    if act == 'bill':
        o, s = one(c, 'select shift_id from orders where id=?', (d.get('id'),)), open_shift(c)
        return bool(o) and (not s or o['shift_id'] != s['id'])
    if act == 'doi_tra':  # đổi sang chuyển khoản làm két bớt phần phải có nên chủ quán phải duyệt
        o = one(c, 'select bank from orders where id=?', (d.get('id'),))
        return bool(o) and money(d.get('bank')) > o['bank']
    if act == 'shift_open':
        return bool(setting(c, 'ql_url'))
    return act in KHOA or (act == 'discount' and money(d.get('value')) > 0)


def phien_moi():
    t = secrets.token_hex(16)
    PHIEN[t] = time.time() + 600
    return t


def a_unlock(c, d):
    if SAI[1] > time.time():
        raise E('Nhập sai nhiều lần. Thử lại sau %d giây.' % (SAI[1] - time.time() + 1))
    v = co_pin(c)
    if v and not secrets.compare_digest(bam(text(d, 'pin'), v.split('$')[0]), v.split('$')[1]):
        SAI[0] += 1
        if SAI[0] >= 5:
            SAI[0], SAI[1] = 0, time.time() + 60
        raise E('Sai mã PIN')
    SAI[0] = 0
    return phien_moi()


def a_lock(c, d):
    PHIEN.pop(text(d, 'phien'), None)


def a_pin_set(c, d):
    p = text(d, 'pin')
    if p and not re.match(r'^\d{4,8}$', p):
        raise E('Mã PIN gồm 4 đến 8 chữ số')
    PHIEN.clear()
    for k in [k for k, v in XA.items() if v['vai'] == 'chu']:
        XA.pop(k, None)
    muoi = secrets.token_hex(8)
    c.execute("insert or replace into settings values('pin',?)", (muoi + '$' + bam(p, muoi) if p else '',))
    return phien_moi()


# ------------------------------------------------------------ tem dán cốc
def in_tem(d):
    """In tem qua driver Windows nên máy in tem hãng nào cũng được. Mỗi tem là ảnh đen trắng 8 điểm/mm, 1 bit/điểm."""
    with LOCK:
        c = connect()
        ten, rong, cao = text(d, 'to') or may_tem(c), int(setting(c, 'tem_w')), int(setting(c, 'tem_h'))
        c.close()
    rong, cao = int(d.get('w') or rong), int(d.get('h') or cao)
    try:
        trang = [base64.b64decode(x, validate=True) for x in d.get('data') or []]
    except (ValueError, TypeError):
        trang = []
    if not trang or len(trang) > 200 or any(len(t) != rong * cao * 8 for t in trang):
        raise E('Dữ liệu tem không hợp lệ')
    if ten and ten.replace('.', '').isdigit():
        return tem_lan(clean_printer(ten), trang, rong, cao)
    if ten not in win_printers():
        raise E('Máy này chưa cài máy in tem "%s" trong Windows.' % ten)
    import ctypes
    from ctypes import wintypes as w

    class Doc(ctypes.Structure):
        _fields_ = [('size', ctypes.c_int), ('name', w.LPCWSTR), ('out', w.LPCWSTR), ('type', w.LPCWSTR), ('flag', w.DWORD)]

    class Bmi(ctypes.Structure):
        _fields_ = [('size', w.DWORD), ('w', w.LONG), ('h', w.LONG), ('planes', w.WORD), ('bits', w.WORD), ('comp', w.DWORD),
                    ('img', w.DWORD), ('xp', w.LONG), ('yp', w.LONG), ('used', w.DWORD), ('imp', w.DWORD), ('pal', w.DWORD * 2)]
    g = ctypes.WinDLL('gdi32')
    g.CreateDCW.argtypes, g.CreateDCW.restype = [w.LPCWSTR, w.LPCWSTR, w.LPCWSTR, ctypes.c_void_p], w.HDC
    g.StartDocW.argtypes = [w.HDC, ctypes.POINTER(Doc)]
    g.GetDeviceCaps.argtypes = [w.HDC, ctypes.c_int]
    g.StretchDIBits.argtypes = [w.HDC] + [ctypes.c_int] * 8 + [ctypes.c_char_p, ctypes.POINTER(Bmi), w.UINT, w.DWORD]
    for f in (g.StartPage, g.EndPage, g.EndDoc, g.AbortDoc, g.DeleteDC):
        f.argtypes = [w.HDC]
    dc = g.CreateDCW('WINSPOOL', ten, None, None)
    if not dc:
        raise E('Không mở được máy in tem "%s".' % ten)
    try:
        px, py = rong * 8, cao * 8
        dw, dh = (round(mm * g.GetDeviceCaps(dc, k) / 25.4) for mm, k in ((rong, 88), (cao, 90)))
        ti = min(1, g.GetDeviceCaps(dc, 8) / dw, g.GetDeviceCaps(dc, 10) / dh)  # vùng in nhỏ hơn tem thì thu lại cho vừa
        b = Bmi(40, px, -py, 1, 1, 0, 0, 0, 0, 2, 0, (w.DWORD * 2)(0xFFFFFF, 0))
        if g.StartDocW(dc, ctypes.byref(Doc(ctypes.sizeof(Doc), 'Tem An Coffee', os.environ.get('POS_TEM_RA'), None, 0))) <= 0:
            raise E('Máy in tem "%s" không nhận lệnh in.' % ten)
        dem = -(-rong // 4) * 4  # mỗi dòng ảnh phải tròn 4 byte
        for t in trang:
            anh = b''.join(t[i:i + rong].ljust(dem, b'\0') for i in range(0, len(t), rong))
            if g.StartPage(dc) <= 0 or not g.StretchDIBits(dc, 0, 0, int(dw * ti), int(dh * ti), 0, 0, px, py, anh, ctypes.byref(b), 0, 0xCC0020) \
                    or g.EndPage(dc) <= 0:
                g.AbortDoc(dc)
                raise E('Gửi tem tới "%s" bị lỗi.' % ten)
        g.EndDoc(dc)
    finally:
        g.DeleteDC(dc)


def tem_lan(ip, trang, rong, cao):
    """Máy in tem nối mạng LAN, cổng 9100, lệnh TSPL. Ảnh tem có bit 1 là chấm đen, còn TSPL thì bit 0 mới in đen nên phải đảo."""
    out = [('SIZE %d mm,%d mm\r\nGAP 2 mm,0 mm\r\nDIRECTION 1\r\nREFERENCE 0,0\r\n' % (rong, cao)).encode()]
    for t in trang:
        out += [('CLS\r\nBITMAP 0,0,%d,%d,0,' % (rong, cao * 8)).encode(), bytes(b ^ 0xFF for b in t), b'\r\nPRINT 1,1\r\n']
    try:
        with socket.create_connection((ip, 9100), timeout=4) as k:
            k.settimeout(20)
            k.sendall(b''.join(out))
            k.shutdown(socket.SHUT_WR)
    except OSError:
        raise E('Không in được tem ở máy in %s. Kiểm tra nguồn, giấy và dây mạng.' % ip)


# ------------------------------------------------------------ báo hủy món về điện thoại chủ quán
def kenh(v):
    v = str(v or '').strip()
    if not re.match(r'^[A-Za-z0-9_-]{8,64}$', v):
        raise E('Tên kênh ntfy gồm 8 đến 64 chữ không dấu, số, gạch ngang. Đừng đặt tên dễ đoán vì ai biết tên kênh cũng đọc được.')
    return v


def ctx_ssl():
    """Luôn kiểm tra chứng chỉ; kèm sẵn chứng chỉ gốc vì Windows 7 cũ hay bị thiếu."""
    ctx = ssl.create_default_context()
    try:
        ctx.load_verify_locations(os.path.join(BASE, 'chung-chi.pem'))
    except (OSError, ssl.SSLError):
        pass
    return ctx


def gui_bao(k, tieu_de, noi_dung, muc=4):
    b = json.dumps({'topic': k, 'title': tieu_de, 'message': noi_dung, 'priority': muc}).encode()
    rq = urllib.request.Request(NTFY, b, {'Content-Type': 'application/json', 'User-Agent': 'pos'})
    with urllib.request.urlopen(rq, timeout=10, context=ctx_ssl() if NTFY.startswith('https') else None) as r:
        r.read()


def bao_thu(d):
    try:
        gui_bao(kenh(d.get('kenh')), 'Báo thử từ máy bán hàng', 'Điện thoại đã nhận được. Máy bán hàng sẽ báo về đây khi khách vào, khách thanh toán, hủy món, chốt ca (tùy mục bạn bật).')
    except (OSError, ValueError):
        raise E('Chưa gửi được. Kiểm tra máy này có Internet không rồi thử lại.')


def them_bao(c, loai, tieu_de, noi_dung, muc=3):
    """Xếp thông báo vào hàng chờ, gửi ở luồng nền nên không làm chậm thao tác. Lỗi thao tác thì cả thông báo cũng bị bỏ."""
    if setting(c, 'bao_' + loai) == '1' and setting(c, 'bao_kenh'):
        c.execute('insert into tb(ts,tieu_de,noi_dung,muc) values(?,?,?,?)', (now(), tieu_de, noi_dung, muc))
        CO_BAO.set()


def gui_tb():
    """Gửi thông báo đang chờ về điện thoại. Mất mạng thì để lại; quá 2 giờ thì bỏ vì không còn ích."""
    with LOCK:
        c = connect()
        with c:
            c.execute("update tb set gui='bo' where gui='' and ts<?", ((datetime.datetime.now() - datetime.timedelta(hours=2)).strftime('%Y-%m-%d %H:%M:%S'),))
            c.execute("delete from tb where gui<>'' and ts<?", ((datetime.datetime.now() - datetime.timedelta(days=7)).strftime('%Y-%m-%d %H:%M:%S'),))
        k, L = setting(c, 'bao_kenh'), rows(c, "select * from tb where gui='' order by id limit 30")
        c.close()
    for x in L if k else []:
        gui_bao(k, x['tieu_de'], x['noi_dung'], x['muc'])  # lỗi mạng thì dừng, lần sau gửi tiếp từ tin này
        with LOCK:
            c = connect()
            with c:
                c.execute('update tb set gui=? where id=?', (now(), x['id']))
            c.close()


def bao_ban():
    """Gửi hóa đơn (món đã bán để trừ kho theo công thức, tiền ship để cộng lương) sang app quản lý quán.
    Laptop tắt hoặc app quản lý chưa có chỗ nhận thì để lại, lần sau gửi tiếp trong vòng 7 ngày."""
    with LOCK:
        c = connect()
        L = rows(c, "select * from orders where ql_ban='' and status in ('paid','void') and closed>=? order by id limit 30",
                 ((datetime.datetime.now() - datetime.timedelta(days=7)).strftime('%Y-%m-%d %H:%M:%S'),)) if setting(c, 'ql_url') else []
        for o in L:
            o['mon'] = [{'item_id': x['item_id'], 'name': x['name'], 'size': x['size'], 'qty': x['qty'], 'tops': [t['n'] for t in x['tops']]}
                        for x in load_lines(c, o['id'])]
        c.close()
    if not L:
        return
    r = ql_goi('/api/pos/ban', {'ds': [dict({k: o[k] for k in ('id', 'code', 'day', 'status', 'total', 'ship', 'ship_nv_id', 'ship_nv', 'mon')}, ts=o['closed'])
                                       for o in L]}, cho=8)
    tt = {o['id']: o['status'] for o in L}
    with LOCK:
        c = connect()
        with c:  # hóa đơn vừa bị hủy trong lúc gửi thì giữ lại để gửi bản đã hủy
            c.executemany("update orders set ql_ban=? where id=? and ql_ban='' and status=?", [(now(), i, tt[i]) for i in r.get('nhan') or [] if i in tt])
        c.close()


def bao_huy():
    """Gửi món nhân viên hủy sang app quản lý quán để chủ quán duyệt. Laptop tắt thì để lại, lần sau gửi tiếp trong vòng 7 ngày."""
    with LOCK:
        c = connect()
        L = rows(c, "select * from cancels where bao='' and ts>=? order by id limit 50",
                 ((datetime.datetime.now() - datetime.timedelta(days=7)).strftime('%Y-%m-%d %H:%M:%S'),)) if setting(c, 'ql_url') else []
        c.close()
    if not L:
        return
    r = ql_goi('/api/pos/huy', {'ds': [{k: x[k] for k in ('id', 'ts', 'label', 'name', 'qty', 'amount', 'reason', 'nguoi')} for x in L]}, cho=5)
    with LOCK:
        c = connect()
        with c:
            c.executemany("update cancels set bao=? where id=? and bao=''", [(now(), i) for i in r.get('nhan') or []])
        c.close()


def bao_ca():
    """Gửi ca đã chốt sang app quản lý quán: thừa thiếu két và tiền chi từ két để tính lãi. Laptop tắt thì gửi bù trong 7 ngày."""
    with LOCK:
        c = connect()
        L = rows(c, "select * from shifts where ql='' and closed>=? order by id limit 30",
                 ((datetime.datetime.now() - datetime.timedelta(days=7)).strftime('%Y-%m-%d %H:%M:%S'),)) if setting(c, 'ql_url') else []
        c.close()
    if not L:
        return
    ds = []
    for s in L:
        u = json.loads(s['summary'])
        no, tra_c, tra_b = u.get('no', 0), u.get('tra_cash', 0), u.get('tra_bank', 0)  # ca chốt bằng bản cũ thì không có các số này
        ghi = lambda k: '; '.join('%s %s' % (m['note'], '{:,}'.format(m['amount'])) for m in u['moves'] if m['kind'] == k)
        ds.append({'id': s['id'], 'day': s['day'], 'closed': s['closed'], 'who': s['dang'] or s['who'], 'dau': u['start'] + u['thu'],
                   'doanh_thu': u['total'] - no + tra_c + tra_b, 'ck': u['bank'] + u['card'] + tra_b, 'chi': u['chi'], 'chi_note': ghi('chi'),
                   'dem': s['counted'], 'de_lai': 0 if s['lay'] is None else s['counted'] - s['lay'],
                   'note': '. '.join(x for x in ('Thu khác: ' + ghi('thu') if u['thu'] else '',
                                                 'Tiền thu đã trừ khách ghi nợ %s, cộng khách trả nợ %s' % ('{:,}'.format(no), '{:,}'.format(tra_c + tra_b))
                                                 if no or tra_c or tra_b else '', s['note']) if x)})
    nhan = ql_goi('/api/pos/ca', {'ds': ds}, cho=8).get('nhan') or []
    with LOCK:
        c = connect()
        with c:
            c.executemany("update shifts set ql=? where id=? and ql=''", [(now() + ' tự động', i) for i in nhan])
        c.close()


def bao_menu():
    """Gửi thực đơn sang app quản lý quán (để soạn công thức trừ kho), nhận lại món mới chủ quán tạo ở đó và thêm vào thực đơn.
    Món trùng tên với món đang bán thì bỏ qua. Ảnh món thêm ở máy bán hàng."""
    for _ in range(2):  # vừa thêm món mới thì gửi lại ngay để app quản lý thôi chờ
        with LOCK:
            c = connect()
            L = [{'name': i['name'], 'grp': i['grp'], 'khu': i['khu'], 'topping': i['topping'], 'sizes': json.loads(i['sizes'])}
                 for i in rows(c, 'select * from items where active=1 order by id')] if setting(c, 'ql_url') else None
            c.close()
        if L is None:
            return
        moi = ql_goi('/api/pos/menu', {'items': L}, cho=5).get('moi') or []
        them = []
        with LOCK:
            c = connect()
            with c:
                have = {i['name'].casefold() for i in rows(c, 'select name from items where active=1')}
                for m in moi:
                    try:
                        v = clean_item({'name': m.get('name'), 'grp': m.get('grp'), 'khu': 'bep' if m.get('khu') == 'bep' else 'pc',
                                        'sizes': m.get('sizes'), 'topping': m.get('topping')})
                    except (E, AttributeError, TypeError):
                        continue
                    if v[0].casefold() not in have:
                        i = c.execute('insert into items(name,grp,khu,sizes,topping) values(?,?,?,?,?)', v).lastrowid
                        if not v[4]:  # hỏi cấp độ cay, sốt... như các món cùng nhóm
                            gan_opt(c, i, v[1], opt_cua_nhom(c, i, v[1]))
                        have.add(v[0].casefold())
                        them.append(v[0])
            c.close()
        if not them:
            return
        print('Thêm món mới từ app quản lý quán:', ', '.join(them), flush=True)


def bao_nen():
    ngay, lan_menu = today(), [0]
    while True:
        CO_BAO.wait(60)
        CO_BAO.clear()
        if today() != ngay:  # máy bật liên tục nhiều ngày thì vẫn có bản sao lưu mỗi ngày
            ngay = today()
            try:
                with LOCK:
                    auto_backup()
            except Exception as e:  # noqa
                print('Không sao lưu tự động được:', e, flush=True)
        try:
            gui_tb()
        except Exception as e:  # noqa
            if not isinstance(e, OSError):
                print('Chưa gửi được thông báo về điện thoại, sẽ gửi lại:', e, flush=True)
        try:
            bao_ban()
        except MatNoi:  # laptop tắt hoặc app quản lý chưa có chỗ nhận: chờ lần sau
            pass
        except Exception as e:  # noqa
            print('Chưa gửi được hóa đơn sang app quản lý, sẽ gửi lại:', e, flush=True)
        try:
            bao_huy()
        except MatNoi:  # laptop tắt: chờ lần sau, không in lỗi mỗi phút
            pass
        except Exception as e:  # noqa
            print('Chưa gửi được món hủy sang app quản lý, sẽ gửi lại:', e, flush=True)
        try:
            bao_ca()
        except MatNoi:
            pass
        except Exception as e:  # noqa
            print('Chưa gửi được ca đã chốt sang app quản lý, sẽ gửi lại:', e, flush=True)
        if time.time() - lan_menu[0] >= 180:  # thực đơn ít đổi: 3 phút gửi một lần
            lan_menu[0] = time.time()
            try:
                bao_menu()
            except MatNoi:
                pass
            except Exception as e:  # noqa
                print('Chưa đồng bộ được thực đơn với app quản lý, sẽ thử lại:', e, flush=True)


# ------------------------------------------------------------ gửi két sang app quản lý quán
def clean_url(v):
    m = re.match(r'^(?:https?://)?([\w.-]+)(?::(\d{2,5}))?/?$', str(v).strip())
    if not m:
        raise E('Địa chỉ app quản lý quán chưa đúng, ví dụ: 192.168.1.20:8080')
    if m.group(1) != 'localhost':
        clean_printer(m.group(1))
        try:
            ipaddress.IPv4Address(m.group(1))
        except ValueError:
            raise E('Hãy ghi địa chỉ IP của laptop, ví dụ: 192.168.1.20:8080')
    return 'http://%s:%s' % (m.group(1), m.group(2) or 8080)


class MatNoi(E):
    """Không nối được app quản lý quán."""


def ql_goi(duong, d=None, url='', cho=8):
    if not url:
        with LOCK:
            c = connect()
            url = setting(c, 'ql_url')
            c.close()
    if not url:
        raise E('Chưa nhập địa chỉ app quản lý quán trong Cài đặt')
    rq = urllib.request.Request(url + duong, json.dumps(d).encode() if d is not None else None, {'Content-Type': 'application/json'})
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(rq, timeout=cho) as f:
            r = json.loads(f.read().decode('utf-8'))
    except (OSError, ValueError, http.client.HTTPException):
        raise MatNoi('Không nối được app quản lý quán. Kiểm tra laptop đã bật và cùng mạng Wi-Fi quán.')
    if r.get('error') or r.get('ok') is False:
        raise E('App quản lý quán báo: %s' % (r.get('error') or 'không nhận'))
    return r


def ql_ten(d):
    return [{'id': x['id'], 'name': x['name'], 'pin': x['hasPin']} for x in
            ql_goi('/api/staff/public', url=clean_url(d['url']) if d.get('url') else '')['staff']]


NV_SAI = {}  # mã nhân viên: [số lần sai, khóa tới lúc], khi kiểm PIN đã nhớ lúc không nối được laptop


def nv_ds(d):
    """Danh sách nhân viên để mở ca. Nối được app quản lý thì cập nhật danh sách nhớ trong máy, không thì dùng danh sách nhớ."""
    try:
        L = [{'id': x['id'], 'name': x['name'], 'pin': x['hasPin']} for x in ql_goi('/api/staff/public', cho=3)['staff']]
    except MatNoi:
        with LOCK:
            c = connect()
            L = rows(c, 'select id, name from nv order by name')
            c.close()
        return {'ds': [dict(x, pin=True) for x in L], 'mat_noi': True}
    co = [x['id'] for x in L if x['pin']]
    with LOCK:  # người đã nghỉ hoặc bị xóa PIN bên app quản lý thì quên luôn PIN đã nhớ
        c = connect()
        with c:
            c.execute('delete from nv where id not in (%s)' % ','.join('?' * len(co)), co)
            for x in L:
                c.execute('update nv set name=? where id=?', (x['name'], x['id']))
        c.close()
    return {'ds': L, 'mat_noi': False}


def nv_kiem(i, pin):
    """Kiểm tên + PIN chấm công, trả về tên. Hỏi app quản lý trước, không nối được thì so với PIN đã nhớ."""
    try:
        r = ql_goi('/api/staff/login', {'id': i, 'pin': pin}, cho=3)
    except MatNoi:
        with LOCK:
            c = connect()
            x = one(c, 'select * from nv where id=?', (i,))
            c.close()
        if not x:
            raise E('Không nối được app quản lý quán, và người này chưa đăng nhập lần nào trên máy này. Hãy bật laptop, hoặc nhờ chủ quán mở ca.')
        sai = NV_SAI.setdefault(i, [0, 0])
        if sai[1] > time.time():
            raise E('Nhập sai nhiều lần. Thử lại sau %d giây.' % (sai[1] - time.time() + 1))
        if not secrets.compare_digest(bam(pin, x['muoi']), x['bam']):
            sai[0] += 1
            if sai[0] >= 5:
                sai[:] = [0, time.time() + 60]
            raise E('Sai mã PIN')
        sai[0] = 0
        return x['name']
    except E as e:
        if 'Không tìm thấy' in str(e):
            with LOCK:
                c = connect()
                with c:
                    c.execute('delete from nv where id=?', (i,))
                c.close()
        raise
    try:  # POS chỉ cần biết PIN đúng, không giữ phiên bên app quản lý
        ql_goi('/api/staff/logout', {'tok': r.get('tok')}, cho=3)
    except E:
        pass
    muoi = secrets.token_hex(8)
    with LOCK:
        c = connect()
        with c:
            c.execute('insert or replace into nv(id, name, muoi, bam) values(?,?,?,?)', (i, r['name'], muoi, bam(pin, muoi)))
        c.close()
    return r['name']


def nv_vao(d):
    """Nhân viên chọn tên, nhập PIN chấm công để mở ca, hoặc nhận quầy giữa ca (đổi người)."""
    i, pin, dau = money(d.get('id'), 'Nhân viên'), text(d, 'pin'), 0
    if not i or not pin:
        raise E('Hãy chọn tên và nhập mã PIN')
    if d.get('mo_ca'):
        dau = dau_ca(d)
    with LOCK:
        c = connect()
        s = open_shift(c)
        c.close()
    if d.get('mo_ca') and s:
        raise E('Đang có ca mở')
    if not d.get('mo_ca') and not s:
        raise E('Chưa mở ca')
    ten = nv_kiem(i, pin)
    with LOCK:
        c = connect()
        try:
            with c:
                s = open_shift(c)
                if d.get('mo_ca'):
                    if s:
                        raise E('Đang có ca mở')
                    mo_ca(c, ten, dau)
                elif s:
                    c.execute('update shifts set dang=? where id=?', (ten, s['id']))
                else:
                    raise E('Chưa mở ca')
        finally:
            c.close()
    return ten


def a_settings(c, d):
    d = dict(d)
    for k in d:
        if k.startswith('prn_'):
            d[k] = clean_printer(d[k])
    if d.get('ql_url'):
        d['ql_url'] = clean_url(d['ql_url'])
    if 'so_mv' in d and not 1 <= money(d['so_mv'], 'Số ô mang về') <= 30:
        raise E('Số ô mang về phải từ 1 đến 30')
    if 'qr_stk' in d:
        d['qr_stk'] = re.sub(r'[\s.-]', '', text(d, 'qr_stk'))
    if d.get('qr_bat') == '1' and not (re.match(r'^\d{6}$', text(d, 'qr_bin')) and re.match(r'^[A-Za-z0-9]{4,19}$', d.get('qr_stk') or '')):
        raise E('Mã QR chuyển khoản: hãy chọn ngân hàng và nhập đúng số tài khoản')
    if any(d.get(k) == '1' for k in ('bao_huy', 'bao_vao', 'bao_tt', 'bao_ca')) or d.get('bao_kenh'):
        d['bao_kenh'] = kenh(d.get('bao_kenh'))
    if 'le_bep' in d and not 0 <= money(d['le_bep'], 'Khoảng trống đầu phiếu') <= 50:
        raise E('Khoảng trống đầu phiếu chế biến từ 0 đến 50 mm')
    for k in ('tem_w', 'tem_h'):
        if k in d and not 15 <= money(d[k], 'Cỡ tem') <= 110:
            raise E('Cỡ tem phải từ 15 đến 110 mm')
    if d.get('tang_bat') == '1':
        q = one(c, 'select * from items where id=? and active=1', (text(d, 'tang_mon'),))
        if not re.match(r'^[1-7](,[1-7])*$', text(d, 'tang_thu')) or not text(d, 'tang_grp') or not q:
            raise E('Tự tặng món: hãy chọn ngày, nhóm món mua và món tặng')
        if not gia_0(q):
            raise E('Món tặng phải là món giá 0 trong thực đơn')
    for k in DEFAULTS:
        if k in d:
            c.execute('update settings set value=? where key=?', (text(d, k), k))
    if 'xa_bat' in d:
        threading.Thread(target=xa_mo, daemon=True).start()  # chờ lưu xong rồi mới mở hoặc đóng cổng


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


def tu_mo_mac_dinh(c):
    """Máy quầy tự đặt mở POS khi bật máy, trừ khi chủ quán đã bỏ tick. Bỏ qua máy làm phần mềm (có phat-hanh.py)."""
    if os.name != 'nt' or not os.path.exists(os.path.join(BASE, 'Chay.bat')) or os.path.exists(os.path.join(BASE, 'phat-hanh.py')):
        return
    if one(c, "select 1 x from settings where key='tu_mo_tat'") or tu_mo():
        return
    try:
        a_autostart(c, {'on': True})
        print('Đã đặt: bật máy là phần mềm tự mở (tắt ở Cài đặt nếu không muốn).')
    except E as e:
        print(e)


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
    c.execute("delete from settings where key='tu_mo_tat'")
    if not d.get('on'):
        c.execute("insert into settings values('tu_mo_tat','1')")


def a_backup(c, d):
    return {'path': do_backup('thucong')}


# ------------------------------------------------------------ cập nhật phần mềm
def tai(ten):
    """Tải một tệp từ kho."""
    try:
        with urllib.request.urlopen(urllib.request.Request(NGUON + ten, headers={'User-Agent': 'pos'}), timeout=20, context=ctx_ssl()) as r:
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


# ------------------------------------------------------------ điện thoại, máy khác trong mạng quán
XA, XA_SRV, XA_LOI, DOI = {}, [None], [''], [0]  # phiên điện thoại {mã: {vai, ten, nv_id, het}}; DOI: tăng mỗi lần dữ liệu đổi
BOOT = secrets.token_hex(4)  # mỗi lần mở phần mềm một mã, để trang biết số DOI đếm lại từ đầu
XA_HAN = 12 * 3600  # 12 giờ không dùng thì phải đăng nhập lại
NV_DUOC = {'state', 'line_add', 'line_edit', 'line_set', 'line_note', 'send', 'move', 'split', 'ship', 'in_gui', 'xa_ra', 'nv_ds', 'doi'}  # nhân viên: chỉ order
XA_CAM = {'autostart', 'sl_o', 'sl_dat', 'print', 'tem', 'in_lay', 'unlock', 'lock'}  # máy quầy mới làm được
CHI_DOC = {'state', 'kh_xem', 'bills', 'bill', 'report', 'shifts', 'shift_last', 'shift_soi', 'printers', 'menu_export', 'items_removed', 'doi', 'sl_o', 'goi'}


IP_NHO = [0, []]


def lan_ips():
    if IP_NHO[0] > time.time():  # nhớ 1 phút để mỗi lần bấm ở quầy không phải dò lại card mạng
        return IP_NHO[1]
    ips = set()
    try:
        ips.update(socket.gethostbyname_ex(socket.gethostname())[2])
    except OSError:
        pass
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(('192.168.1.1', 9))  # không gửi gì, chỉ để biết card mạng nào ra mạng quán
        ips.add(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    IP_NHO[:] = [time.time() + 60, sorted(i for i in ips if not i.startswith(('127.', '169.254.')))]
    return IP_NHO[1]


def xa_mo():
    """Mở hoặc đóng cổng cho điện thoại theo Cài đặt. Cổng riêng, máy quầy vẫn dùng localhost như cũ."""
    with LOCK:
        c = connect()
        bat = setting(c, 'xa_bat') == '1'
        c.close()
    if bat and not XA_SRV[0]:
        try:
            XA_SRV[0] = Server(('0.0.0.0', XA_PORT), XaHandler)
            XA_LOI[0] = ''
            threading.Thread(target=XA_SRV[0].serve_forever, daemon=True).start()
            print('Điện thoại trong mạng quán vào POS tại:', ', '.join('http://%s:%d' % (i, XA_PORT) for i in lan_ips()), flush=True)
        except OSError as e:
            XA_LOI[0] = 'Không mở được cổng %d cho điện thoại (%s)' % (XA_PORT, e)
    elif not bat and XA_SRV[0]:
        s, XA_SRV[0] = XA_SRV[0], None
        s.shutdown()
        s.server_close()
        XA.clear()


def xa_vao(d):
    """Điện thoại đăng nhập: chủ quán bằng mã PIN chủ quán, nhân viên bằng tên + PIN chấm công (app quản lý quán)."""
    pin = text(d, 'pin')
    if not pin:
        raise E('Hãy nhập mã PIN')
    if d.get('chu'):
        with LOCK:
            c = connect()
            try:
                if not co_pin(c):
                    raise E('Chưa đặt mã PIN chủ quán. Hãy đặt ở máy quầy: Cài đặt → Mã PIN chủ quán.')
                PHIEN.pop(a_unlock(c, {'pin': pin}), None)  # chỉ dùng để kiểm PIN, có đếm số lần sai
            finally:
                c.close()
        p = {'vai': 'chu', 'ten': 'Chủ quán', 'nv_id': 0}
    else:
        i = money(d.get('id'), 'Nhân viên')
        p = {'vai': 'nv', 'ten': nv_kiem(i, pin), 'nv_id': i}
    t = secrets.token_hex(16)
    XA[t] = dict(p, het=time.time() + XA_HAN)
    return {'xa': t, 'vai': p['vai'], 'ten': p['ten']}


def xa_kiem(t):
    p = XA.get(t or '')
    if not p or p['het'] < time.time():
        XA.pop(t or '', None)
        return None
    p['het'] = time.time() + XA_HAN
    return p


def a_xa_ra(c, d):
    XA.pop(text(d, '_xa'), None)


def a_doi(c, d):
    return DOI[0]


def a_in_gui(c, d):
    """Điện thoại không tự in: gửi phiếu về hàng chờ, máy quầy lấy ra in bằng máy in của quầy."""
    pages = [{'h': str(p.get('h') or '')[:300000], 'k': str(p.get('k') or '')[:20]} for p in (d.get('pages') or [])[:20] if p and p.get('h')]
    if pages or d.get('tem'):
        c.execute('insert into in_cho(ts,viec) values(?,?)', (now(), json.dumps({'pages': pages, 'tem': d.get('tem')}, ensure_ascii=False)))


# Chuông báo chế biến: laptop có loa mở trang #/chuong ở cổng điện thoại, kêu khi điện thoại báo chế biến
TING, TING_CV = [0, []], threading.Condition()  # Condition dùng khóa lồng được: a_goi gọi bao_ting bên trong


def bao_ting(label, nguoi):
    with TING_CV:
        TING[0] += 1
        TING[1] = (TING[1] + [{'n': TING[0], 'label': label, 'nguoi': nguoi or '', 'ts': now()}])[-20:]
        TING_CV.notify_all()


# Chủ quán gọi quán: laptop reo và máy quầy hiện lời gọi tới khi có người bấm Đã nghe ở một trong hai máy.
# nghe: số cửa sổ chuông đang chờ; luc, quay: lần cuối cửa sổ chuông, máy quầy hỏi; x: lời gọi; tu: gọi lúc nào
GOI = {'n': 0, 'nhan': '', 'o': '', 'nghe': 0, 'luc': 0, 'quay': 0, 'x': None, 'tu': 0}


def a_goi(c, d):
    loi = text(d, 'loi')[:80] or 'Gọi nhân viên'
    with TING_CV:
        lap, quay = GOI['nghe'] > 0 or time.time() - GOI['luc'] < 8, time.time() - GOI['quay'] < 10
        if lap or quay:
            bao_ting(loi, d.get('_nguoi') or 'Chủ quán')
            TING[1][-1]['goi'] = 1
            GOI.update(n=TING[0], nhan='', o='', x=TING[1][-1], tu=time.time())
    if not (lap or quay):
        raise E('Ở quán chưa mở cửa sổ chuông trên laptop, màn hình POS ở máy quầy cũng đang tắt, nên không gọi được.')
    return {'n': GOI['n'], 'lap': lap}


def a_goi_khoa(c, d):
    """Mã của phím tắt Gọi quán trên màn hình điện thoại: chỉ gọi được, không xem hay sửa được gì."""
    if not sl_doc(c, 'goi_khoa'):
        c.execute("insert or replace into settings values('goi_khoa',?)", (secrets.token_urlsafe(18),))
    return sl_doc(c, 'goi_khoa')


def goi_phim(d):
    """Gọi bằng phím tắt, không cần đăng nhập."""
    with LOCK:
        c = connect()
        try:
            ma = sl_doc(c, 'goi_khoa')
            if not ma or not secrets.compare_digest(text(d, 'k').encode(), ma.encode()):
                raise E('Phím tắt này không còn dùng được. Hãy vào POS, bấm Gọi quán rồi tạo lại.')
            return a_goi(c, {'loi': d.get('loi')})
        finally:
            c.close()


def goi_xem(d):
    with TING_CV:
        return {'ts': GOI['nhan'], 'o': GOI['o']} if d.get('n') == GOI['n'] and GOI['nhan'] else None


# Logo quán, hiện khi đưa trang bán hàng ra màn hình điện thoại
LOGO_ANH = base64.b64decode(
    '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')

# Biểu tượng của phím tắt Gọi quán trên màn hình điện thoại
GOI_ANH = base64.b64decode(
    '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')


def goi_nhan(d, o):
    """Bấm Đã nghe ở laptop hoặc máy quầy; máy kia tắt theo."""
    with TING_CV:
        if d.get('n') == GOI['n'] and d.get('boot') == BOOT and not GOI['nhan']:
            GOI.update(nhan=now(), o=o)
            TING_CV.notify_all()


def goi_cho():
    """Lời gọi chưa ai nghe để máy quầy hiện, trong 10 phút."""
    with TING_CV:
        GOI['quay'] = time.time()
        return dict(GOI['x'], boot=BOOT) if GOI['x'] and not GOI['nhan'] and time.time() - GOI['tu'] < 600 else None


def ting_cho(d):
    """Trang chuông hỏi, chờ tới 25 giây đến khi có lần báo mới. Không cần đăng nhập: chỉ có tên bàn, lời gọi và giờ."""
    n, cu, reo = d.get('n'), d.get('boot') == BOOT, d.get('reo')  # reo: lời gọi laptop đang reo; máy quầy bấm Đã nghe thì trả lời ngay để tắt
    nghe = lambda: bool(reo) and reo == GOI['n'] and bool(GOI['nhan'])
    with TING_CV:
        if cu and n == TING[0] and not nghe():
            GOI['nghe'] += 1
            try:
                TING_CV.wait_for(lambda: TING[0] != n or nghe(), timeout=25)
            finally:
                GOI['nghe'] -= 1
        GOI['luc'] = time.time()
        return {'nghe': nghe(), 'n': TING[0], 'boot': BOOT, 'ban': VERSION, 'ds': [x for x in TING[1] if cu and isinstance(n, int) and x['n'] > n]}


def in_lay():
    """Máy quầy lấy phiếu điện thoại gửi về để in. Phiếu chờ quá 30 phút (máy quầy tắt) thì bỏ, tránh in món cũ."""
    with LOCK:
        c = connect()
        with c:
            c.execute("update in_cho set xong='bo' where xong='' and ts<?", ((datetime.datetime.now() - datetime.timedelta(minutes=30)).strftime('%Y-%m-%d %H:%M:%S'),))
            c.execute("delete from in_cho where xong<>'' and ts<?", ((datetime.datetime.now() - datetime.timedelta(days=2)).strftime('%Y-%m-%d %H:%M:%S'),))
            L = rows(c, "select * from in_cho where xong='' order by id")
            c.executemany('update in_cho set xong=? where id=?', [(now(), x['id']) for x in L])
        c.close()
    return {'viec': [json.loads(x['viec']) for x in L], 'doi': DOI[0], 'ban': VERSION}


ACTIONS = {k[2:]: v for k, v in list(globals().items()) if k.startswith('a_')}


class Handler(BaseHTTPRequestHandler):
    xa = False  # True: cổng cho điện thoại

    def log_message(self, *args):
        pass

    def reply(self, code, body, ctype='text/plain; charset=utf-8', cache='no-store'):
        b = body if isinstance(body, bytes) else body.encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(b)))
        self.send_header('Cache-Control', cache)
        self.end_headers()
        self.wfile.write(b)

    def host_ok(self):
        # cổng điện thoại vào bằng IP nào cũng được vì đã bắt đăng nhập; cổng máy quầy chỉ nhận localhost
        return self.xa or (self.headers.get('Host') or '').split(':')[0] in ('localhost', '127.0.0.1')

    def do_GET(self):
        m = re.match(r'^/anh/(\d+-[0-9a-f]{12}\.jpg)$', self.path)
        if m and self.host_ok() and os.path.isfile(os.path.join(ANH, m.group(1))):
            with open(os.path.join(ANH, m.group(1)), 'rb') as f:
                return self.reply(200, f.read(), 'image/jpeg', 'max-age=31536000, immutable')
        if self.xa and self.path == '/goi.png':
            return self.reply(200, GOI_ANH, 'image/png', 'max-age=86400')
        if self.xa and self.path == '/logo.png':
            return self.reply(200, LOGO_ANH, 'image/png', 'max-age=86400')
        if not self.host_ok() or self.path.split('?')[0] not in ('/', '/index.html'):
            return self.reply(404, 'Not found')
        with open(os.path.join(BASE, 'index.html'), 'rb') as f:
            b = f.read()
        if self.xa and self.path.split('?')[-1].startswith('goi='):  # trang phím tắt: tên và biểu tượng khi thêm vào màn hình chính
            b = b.replace('<title>An Coffee · Bán hàng</title>'.encode(), ('<title>Gọi quán</title><link rel="apple-touch-icon" href="/goi.png"><meta name="apple-mobile-web-app-title" content="Gọi quán">'
                                                                          '<meta name="apple-mobile-web-app-capable" content="yes"><meta name="mobile-web-app-capable" content="yes">').encode(), 1)
        elif self.xa:
            b = b.replace('</title>'.encode(), '</title><link rel="apple-touch-icon" href="/logo.png"><meta name="apple-mobile-web-app-title" content="Bán hàng">'.encode(), 1)
        self.reply(200, b, 'text/html; charset=utf-8')

    def do_POST(self):
        # Bắt buộc JSON và đúng Host để trang web lạ không gọi lén được vào máy tính tiền
        if not self.host_ok() or self.path != '/api' or \
                not (self.headers.get('Content-Type') or '').startswith('application/json'):
            return self.reply(404, 'Not found')
        try:
            req = json.loads(self.rfile.read(int(self.headers.get('Content-Length') or 0)).decode('utf-8'))
            p, act = None, req.get('action')
            if self.xa:
                if act == 'ting':
                    return self.reply(200, json.dumps({'ok': True, 'res': ting_cho(req.get('data') or {})}, ensure_ascii=False), 'application/json; charset=utf-8')
                if act in ('goi_phim', 'goi_xem'):  # phím tắt có mã riêng; goi_xem chỉ cho biết giờ đã nghe
                    return self.reply(200, json.dumps({'ok': True, 'res': (goi_phim if act == 'goi_phim' else goi_xem)(req.get('data') or {})}, ensure_ascii=False), 'application/json; charset=utf-8')
                if act == 'ting_nhan':
                    goi_nhan(req.get('data') or {}, 'laptop')
                    return self.reply(200, json.dumps({'ok': True, 'res': 1}), 'application/json; charset=utf-8')
                if act in ('xa_vao', 'nv_ds') and not xa_kiem(req.get('xa')):  # màn đăng nhập: danh sách tên nhân viên, kiểm PIN
                    return self.reply(200, json.dumps({'ok': True, 'res': (xa_vao if act == 'xa_vao' else nv_ds)(req.get('data') or {})}, ensure_ascii=False), 'application/json; charset=utf-8')
                p = xa_kiem(req.get('xa'))
                if not p:
                    return self.reply(200, json.dumps({'ok': False, 'error': 'Hãy đăng nhập lại', 'xa_ra': True, 'ban': VERSION}, ensure_ascii=False), 'application/json; charset=utf-8')
                if act in XA_CAM or (p['vai'] == 'nv' and act not in NV_DUOC):
                    raise E('Việc này làm ở máy quầy' if act in XA_CAM else 'Việc này cần chủ quán')
                if act == 'doi':  # điện thoại hỏi mỗi vài giây xem có gì mới, không cần gửi cả dữ liệu
                    return self.reply(200, json.dumps({'ok': True, 'res': DOI[0]}), 'application/json; charset=utf-8')
            elif act == 'ting_nhan':
                goi_nhan(req.get('data') or {}, 'máy quầy')
                return self.reply(200, json.dumps({'ok': True, 'res': 1}), 'application/json; charset=utf-8')
            elif act == 'in_lay':
                return self.reply(200, json.dumps({'ok': True, 'res': dict(in_lay(), goi=goi_cho())}, ensure_ascii=False), 'application/json; charset=utf-8')
            if req.get('action') == 'print':
                raw_print(req.get('data') or {})
                return self.reply(200, '{"ok": true}', 'application/json; charset=utf-8')
            if req.get('action') == 'update_check':
                return self.reply(200, json.dumps({'ok': True, 'res': ban_moi()}), 'application/json; charset=utf-8')
            NGOAI = {'tem': in_tem, 'ql_ten': ql_ten, 'bao_thu': bao_thu, 'nv_ds': nv_ds, 'nv_vao': nv_vao}  # chạy ngoài LOCK vì có thể chậm
            if req.get('action') in NGOAI:
                return self.reply(200, json.dumps({'ok': True, 'res': NGOAI[req['action']](req.get('data') or {})}), 'application/json; charset=utf-8')
            if req.get('action') == 'update':
                with LOCK:
                    c = connect()
                    mo = da_mo(c, req.get('tok'))
                    c.close()
                if not mo and not (p and p['vai'] == 'chu'):  # chủ quán ở nhà cập nhật qua điện thoại được
                    raise Khoa('Cần mã PIN chủ quán')
                if not CAP_NHAT.acquire(blocking=False):
                    raise E('Đang cập nhật, hãy chờ một chút')
                try:
                    r = cap_nhat()
                finally:
                    CAP_NHAT.release()
                self.reply(200, json.dumps({'ok': True, 'res': r}), 'application/json; charset=utf-8')
                MO_LAI.set()
                return threading.Thread(target=(MAY_CHINH[0] or self.server).shutdown).start()
            fn = ACTIONS.get(req.get('action'))
            if not fn:
                raise E('Thao tác không hợp lệ')
            with LOCK:
                c = connect()
                try:
                    d, mo = dict(req.get('data') or {}), da_mo(c, req.get('tok'))
                    d.pop('_khoa', None)
                    d.pop('_nguoi', None)
                    d.pop('_xa', None)
                    if p:  # điện thoại: chủ quán làm được mọi việc, nhân viên luôn như chưa nhập PIN
                        mo, d['_nguoi'], d['_xa'] = p['vai'] == 'chu', p['ten'], req.get('xa')
                    if not mo:
                        if can_pin(c, req['action'], d):
                            raise Khoa('Cần mã PIN chủ quán')
                        d['_khoa'] = True
                    TANG.clear()
                    with c:
                        res = fn(c, d)
                    if req['action'] == 'sl_dat':  # đã lưu xong mới chép
                        CO_SL.set()
                    if req['action'] not in CHI_DOC:
                        DOI[0] += 1
                    if req['action'] in ('unlock', 'pin_set'):
                        mo = True
                    out = {'ok': True, 'res': res, 'tang': dict(TANG), 'state': dict(state(c), pin=bool(co_pin(c)), mo=mo and req['action'] != 'lock', doi=DOI[0], boot=BOOT,
                                                                xa={'vai': p['vai'], 'ten': p['ten']} if p else None,
                                                                xa_dc=['http://%s:%d' % (i, XA_PORT) for i in lan_ips()] if XA_SRV[0] and not p else [], xa_loi=XA_LOI[0])}
                    if not out['state']['mo']:
                        giau_ket(out['state']['shift'])
                        if req['action'] in ('shift_close', 'shift_last'):
                            giau_ket(res)
                finally:
                    c.close()
        except E as e:
            out = {'ok': False, 'error': str(e), 'khoa': isinstance(e, Khoa)}
        except Exception as e:  # noqa
            traceback.print_exc()
            out = {'ok': False, 'error': 'Lỗi hệ thống: %s' % e}
        self.reply(200, json.dumps(out, ensure_ascii=False), 'application/json; charset=utf-8')


class Server(ThreadingHTTPServer):
    allow_reuse_address = os.name != 'nt'  # Windows: không cho hai bản chạy chung cổng


class XaHandler(Handler):
    xa = True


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
    if '--xoa-pin' in sys.argv:
        init_db()
        c = connect()
        with c:
            c.execute("delete from settings where key='pin'")
        return print('Đã xóa mã PIN chủ quán.')
    url, show = 'http://localhost:%d' % PORT, '--no-browser' not in sys.argv
    try:
        srv = MAY_CHINH[0] = Server((HOST, PORT), Handler)
    except OSError:
        print('Phần mềm đang chạy sẵn:', url)
        if show:
            open_browser(url)
        return
    init_db()
    c = connect()
    try:
        with c:
            tu_mo_mac_dinh(c)
    except Exception as e:  # noqa
        print('Không đặt tự mở được:', e)
    finally:
        c.close()
    try:
        auto_backup()
    except Exception as e:  # noqa
        print('Không sao lưu tự động được:', e)
    threading.Thread(target=bao_nen, daemon=True).start()
    CO_SL.set()
    threading.Thread(target=sl_nen, daemon=True).start()
    xa_mo()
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
