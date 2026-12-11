"""Isolated HTTP-handler and data-layer tests; requires no socket bind."""
import io, json, tempfile
from pathlib import Path
import unittest
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app import make_handler, validate_payload, list_items, create_item, delete_item, InvalidItem

class NonClosingBytesIO(io.BytesIO):
    def close(self): pass
class FakeSocket:
    def __init__(self, request): self.inp=io.BytesIO(request); self.out=NonClosingBytesIO()
    def makefile(self, mode, *args, **kwargs): return self.inp if 'r' in mode else self.out
    def sendall(self, data): self.out.write(data)
class FakeServer: pass

class PantryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='pantry-db-')
        self.db=str(Path(self.tmp.name)/'items.sqlite3')
        self.handler=make_handler(self.db)
        self.handler.wbufsize=1
    def tearDown(self): self.tmp.cleanup()
    def http(self, method, path, payload=None, raw=None):
        body=raw if raw is not None else (json.dumps(payload).encode() if payload is not None else b'')
        request=(f'{method} {path} HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\nContent-Length: {len(body)}\r\nContent-Type: application/json\r\n\r\n'.encode()+body)
        sock=FakeSocket(request); self.handler(sock,('127.0.0.1',12345),FakeServer())
        wire=sock.out.getvalue().decode(errors='replace'); header,body=wire.split('\r\n\r\n',1)
        status=int(header.splitlines()[0].split()[1])
        try: data=json.loads(body)
        except json.JSONDecodeError: data=body
        return status,data,header
    def test_empty_list_and_create_trim(self):
        self.assertEqual(self.http('GET','/api/items')[1],{'items':[]})
        status,item,_=self.http('POST','/api/items',{'name':'  Rice  ','quantity':2})
        self.assertEqual(status,201); self.assertEqual(item['name'],'Rice')
        self.assertEqual(self.http('GET','/api/items')[1]['items'],[item])
    def test_invalid_payload_matrix_has_no_side_effects(self):
        invalid=[{'name':'','quantity':1},{'name':'x'*81,'quantity':1},{'name':'x','quantity':0},{'name':'x','quantity':1000},{'name':'x','quantity':1.5},{'name':4,'quantity':1},{}]
        for value in invalid:self.assertEqual(self.http('POST','/api/items',value)[0],400,value)
        self.assertEqual(self.http('POST','/api/items',raw=b'{broken')[0],400)
        self.assertEqual(self.http('POST','/api/items',raw=b'\xff')[0],400)
        self.assertEqual(list_items(self.db),[])
    def test_delete_existing_missing_and_malformed(self):
        item=create_item(self.db,{'name':'Beans','quantity':3})
        self.assertEqual(self.http('DELETE',f"/api/items/{item['id']}")[0],200)
        self.assertEqual(self.http('DELETE',f"/api/items/{item['id']}")[0],404)
        self.assertEqual(self.http('DELETE','/api/items/nope')[0],400)
    def test_oversized_body_rejected(self):
        self.assertEqual(self.http('POST','/api/items',raw=b' '*4097)[0],413)
    def test_unknown_route_and_headers(self):
        status,body,headers=self.http('GET','/missing')
        self.assertEqual(status,404); self.assertIn('X-Content-Type-Options: nosniff',headers)
    def test_root_query_serves_browser_acceptance_page(self):
        status,body,_=self.http('GET','/?aec-browser-test')
        self.assertEqual(status,200)
        self.assertIn('if(location.search.includes(\'aec-browser-test\'))',body)
    def test_storage_errors_return_generic_server_error(self):
        self.handler=make_handler(str(Path(self.tmp.name)/'missing-parent'/'items.sqlite3'))
        for method,path,payload in [('GET','/api/items',None),('POST','/api/items',{'name':'Salt','quantity':1}),('DELETE','/api/items/1',None)]:
            with self.subTest(method=method):
                status,body,_=self.http(method,path,payload)
                self.assertEqual(status,500)
                self.assertEqual(body,{'error':'storage operation failed'})
    def test_inert_rendering_and_dom_accessibility_contract(self):
        html=Path(__file__).resolve().parents[1].joinpath('index.html').read_text()
        self.assertIn('label for="item-name"',html); self.assertIn('role="alert"',html)
        self.assertIn('aria-live="polite"',html); self.assertIn('textContent=',html)
        self.assertIn('<link rel="icon" href="data:,">',html)
        self.assertIn('grid-template-columns:minmax(0,1fr) 6rem',html)
        self.assertIn('#aec-test-results{white-space:pre-wrap;overflow-wrap:anywhere}',html)
        self.assertNotIn('innerHTML',html); self.assertIn('@media(max-width:32rem)',html)
    def test_domain_validation_and_database_constraints(self):
        self.assertEqual(validate_payload({'name':' salt ','quantity':1}),{'name':'salt','quantity':1})
        with self.assertRaises(InvalidItem):validate_payload({'name':'salt','quantity':True})
        item=create_item(self.db,{'name':'Salt','quantity':1})
        self.assertTrue(delete_item(self.db,item['id']))
        self.assertFalse(delete_item(self.db,item['id']))

if __name__=='__main__': unittest.main(verbosity=2)
