import asyncio
import hashlib
import http.client
import http.server
import os
import socket
import sys
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import edge_proxy

ROOT=Path(__file__).resolve().parents[1]

class Echo(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body=("host="+self.headers.get("Host","")).encode()
        self.send_response(200);self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body)
    def do_POST(self):
        data=self.rfile.read(int(self.headers["Content-Length"]))
        body=hashlib.sha256(data).hexdigest().encode()
        self.send_response(200);self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body)
    def log_message(self,*args):pass

class Proxy:
    """Runs the forwarder on its own event loop thread."""
    def __init__(self,host,port):
        self.loop=asyncio.new_event_loop()
        self.thread=threading.Thread(target=self.loop.run_forever,daemon=True);self.thread.start()
        self.server=asyncio.run_coroutine_threadsafe(edge_proxy.serve("127.0.0.1",0,host,port),self.loop).result(5)
        self.port=self.server.sockets[0].getsockname()[1]
    def close(self):
        async def stop():
            self.server.close();await self.server.wait_closed()
        asyncio.run_coroutine_threadsafe(stop(),self.loop).result(5)
        self.loop.call_soon_threadsafe(self.loop.stop);self.thread.join(timeout=5)

class EdgeProxyTests(unittest.TestCase):
    def setUp(self):
        self.upstream=http.server.ThreadingHTTPServer(("127.0.0.1",0),Echo)
        threading.Thread(target=self.upstream.serve_forever,daemon=True).start()
        self.proxy=Proxy("127.0.0.1",self.upstream.server_port)
    def tearDown(self):
        self.proxy.close();self.upstream.shutdown();self.upstream.server_close()

    def test_target_validation(self):
        self.assertEqual(edge_proxy.target("c4pcut:8765"),("c4pcut",8765))
        self.assertEqual(edge_proxy.target("127.0.0.1:80"),("127.0.0.1",80))
        from unittest.mock import patch
        with patch.dict(os.environ,{"C4PCUT_EDGE_TARGET":"editor.internal:9000"}):self.assertEqual(edge_proxy.target(),("editor.internal",9000))
        with patch.dict(os.environ,{"C4PCUT_EDGE_TARGET":"bad target"}):
            with self.assertRaises(ValueError):edge_proxy.target()
        for bad in ("","c4pcut","c4pcut:0","c4pcut:70000","http://c4pcut:8765","c4pcut:8765/x","a b:1","-x:1","c4pcut:8765\n",5):
            with self.assertRaises(ValueError,msg=repr(bad)):edge_proxy.target(bad)

    def test_forwards_requests_unchanged_including_host_and_large_bodies(self):
        conn=http.client.HTTPConnection("127.0.0.1",self.proxy.port,timeout=10)
        conn.request("GET","/healthz",headers={"Host":"127.0.0.1:8765"})
        self.assertEqual(conn.getresponse().read(),b"host=127.0.0.1:8765");conn.close()
        payload=os.urandom(6*1024*1024)
        conn=http.client.HTTPConnection("127.0.0.1",self.proxy.port,timeout=30)
        conn.request("POST","/api/import",payload,{"Host":"127.0.0.1:8765"})
        self.assertEqual(conn.getresponse().read().decode(),hashlib.sha256(payload).hexdigest());conn.close()

    def test_half_closed_client_still_receives_the_response(self):
        with socket.create_connection(("127.0.0.1",self.proxy.port),timeout=10) as sock:
            sock.sendall(b"GET / HTTP/1.0\r\nHost: x\r\n\r\n");sock.shutdown(socket.SHUT_WR)
            data=b""
            while True:
                part=sock.recv(65536)
                if not part:break
                data+=part
        self.assertIn(b"host=x",data)

    def test_unreachable_upstream_closes_the_client_cleanly(self):
        dead=socket.socket();dead.bind(("127.0.0.1",0));port=dead.getsockname()[1];dead.close()
        proxy=Proxy("127.0.0.1",port)
        try:
            with socket.create_connection(("127.0.0.1",proxy.port),timeout=10) as sock:
                sock.sendall(b"GET / HTTP/1.0\r\n\r\n")
                self.assertEqual(sock.recv(100),b"")
        finally:proxy.close()

class EgressComposeTests(unittest.TestCase):
    def test_overlay_keeps_the_editor_off_every_routable_network(self):
        text=(ROOT/"compose.egress.yaml").read_text()
        editor,edge=text.split("  c4pcut-edge:")
        edge,networks=edge.split("\nnetworks:")
        self.assertIn("ports: !reset []",editor)
        self.assertIn("- c4pcut-internal",editor);self.assertNotIn("default",editor)
        self.assertIn('"127.0.0.1:8765:8765"',edge);self.assertNotIn("0.0.0.0",text)
        self.assertIn('command: ["python","edge_proxy.py"]',edge)
        for line in ("read_only: true","cap_drop: [ALL]","no-new-privileges:true","pids_limit:","mem_limit:"):self.assertIn(line,edge)
        self.assertNotIn("volumes",edge)   # the forwarder never sees media or data
        self.assertIn("c4pcut-internal:\n    internal: true",networks)
        self.assertIn("COPY --chown=10001:10001 *.py ./",(ROOT/"Dockerfile").read_text())

if __name__=="__main__":unittest.main()
