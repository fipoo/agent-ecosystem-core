"""Tiny, dependency-free pantry inventory demo used only for AEC acceptance."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from contextlib import contextmanager
import argparse, json, sqlite3
from urllib.parse import urlsplit

HTML = Path(__file__).with_name('index.html').read_text(encoding='utf-8')

@contextmanager
def connect(db):
    con = sqlite3.connect(db, timeout=2)
    con.row_factory = sqlite3.Row
    try:
        con.execute('CREATE TABLE IF NOT EXISTS items (id INTEGER PRIMARY KEY, name TEXT NOT NULL, quantity INTEGER NOT NULL CHECK(quantity BETWEEN 1 AND 999))')
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()

class InvalidItem(ValueError): pass

def validate_payload(data):
    if not isinstance(data,dict): raise InvalidItem('invalid item payload')
    name=data.get('name'); quantity=data.get('quantity')
    if not isinstance(name,str): raise InvalidItem('invalid item payload')
    name=name.strip()
    if not name or len(name)>80: raise InvalidItem('name must contain 1 to 80 characters')
    if type(quantity) is not int or not 1<=quantity<=999: raise InvalidItem('quantity must be an integer from 1 to 999')
    return {'name':name,'quantity':quantity}

def list_items(db):
    with connect(db) as c: return [dict(r) for r in c.execute('SELECT id,name,quantity FROM items ORDER BY id')]

def create_item(db,data):
    item=validate_payload(data)
    with connect(db) as c:
        cur=c.execute('INSERT INTO items(name,quantity) VALUES(?,?)',(item['name'],item['quantity']))
        item['id']=cur.lastrowid
    return item

def delete_item(db,item_id):
    with connect(db) as c: cur=c.execute('DELETE FROM items WHERE id=?',(item_id,))
    return cur.rowcount>0

def make_handler(db):
    class Handler(BaseHTTPRequestHandler):
        server_version = 'AEC-PantryDemo/1.0'
        def respond(self, code, payload, content_type='application/json; charset=utf-8'):
            body = payload.encode() if isinstance(payload, str) else json.dumps(payload).encode()
            self.send_response(code); self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(body))); self.send_header('X-Content-Type-Options','nosniff')
            self.end_headers(); self.wfile.write(body)
        def respond_storage_error(self):
            return self.respond(500, {'error':'storage operation failed'})
        def do_GET(self):
            path = urlsplit(self.path).path
            if path == '/': return self.respond(200, HTML, 'text/html; charset=utf-8')
            if path == '/api/items':
                try: rows=list_items(db)
                except sqlite3.Error: return self.respond_storage_error()
                return self.respond(200, {'items':rows})
            return self.respond(404, {'error':'not found'})
        def do_POST(self):
            if self.path != '/api/items': return self.respond(404, {'error':'not found'})
            try:
                size=int(self.headers.get('Content-Length','0'))
                if size < 1 or size > 4096: return self.respond(413, {'error':'request body must be 1 to 4096 bytes'})
                data=json.loads(self.rfile.read(size))
                item=validate_payload(data)
            except InvalidItem as e: return self.respond(400, {'error':str(e)})
            except (ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError): return self.respond(400, {'error':'invalid item payload'})
            try: item=create_item(db,item)
            except InvalidItem as e: return self.respond(400, {'error':str(e)})
            except sqlite3.Error: return self.respond_storage_error()
            return self.respond(201, item)
        def do_DELETE(self):
            path = urlsplit(self.path).path
            try: item_id=int(path.removeprefix('/api/items/'))
            except ValueError: return self.respond(400, {'error':'invalid item id'})
            if not path.startswith('/api/items/'): return self.respond(404, {'error':'not found'})
            try: deleted=delete_item(db,item_id)
            except sqlite3.Error: return self.respond_storage_error()
            if not deleted: return self.respond(404, {'error':'item not found'})
            return self.respond(200, {'deleted':item_id})
        def log_message(self, fmt, *args): pass
    return Handler

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--host',default='127.0.0.1'); ap.add_argument('--port',type=int,default=8765); ap.add_argument('--db',default='/tmp/aec-pantry-demo.sqlite3'); a=ap.parse_args()
    httpd=ThreadingHTTPServer((a.host,a.port),make_handler(a.db)); print(f'listening {a.host}:{a.port}',flush=True); httpd.serve_forever()
if __name__=='__main__': main()
