"""Serve the Mutant Munch browser client and JSON API."""
import argparse
import json
import mimetypes
import ssl
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from service import Problem, api
from store import initialize

STATIC = Path(__file__).with_name("static")


class Server(ThreadingHTTPServer):
    request_queue_size = 64


class Handler(BaseHTTPRequestHandler):
    def log_request(self, code="-", size="-"):
        # Keep login/session identifiers and checkout tokens out of request logs.
        if isinstance(code, int) and code >= 500:
            self.log_message("HTTP %s",code)

    def reply(self, status, content, media, cookie=None):
        self.send_response(status)
        self.send_header("Content-Type",media)
        self.send_header("Content-Length",str(len(content)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'")
        if cookie is not None:
            secure = "; Secure" if isinstance(self.connection,ssl.SSLSocket) else ""
            age = 43200 if cookie else 0
            self.send_header("Set-Cookie",f"munch={cookie}; HttpOnly; SameSite=Strict; Path=/; Max-Age={age}{secure}")
        self.end_headers()
        self.wfile.write(content)

    def json_reply(self,status,payload,cookie=None):
        self.reply(status,json.dumps(payload).encode(),"application/json; charset=utf-8",cookie)

    def handle_api(self,path):
        try:
            cookies=SimpleCookie(self.headers.get("Cookie",""))
            token=cookies["munch"].value if "munch" in cookies else None
            data={}
            if self.command=="POST":
                if self.headers.get_content_type()!="application/json":
                    raise Problem("Expected JSON.",415)
                origin=self.headers.get("Origin")
                scheme="https" if isinstance(self.connection,ssl.SSLSocket) else "http"
                if origin and origin!=f"{scheme}://{self.headers.get('Host')}":
                    raise Problem("Origin mismatch.",403)
                size=int(self.headers.get("Content-Length","0"))
                if not 0 < size <= 65536:
                    raise Problem("Invalid request size.",413)
                data=json.loads(self.rfile.read(size))
                if not isinstance(data,dict):
                    raise Problem("Expected a JSON object.")
            result=api(self.command,path[4:],data,token)
            cookie=result.pop("_session",None) if isinstance(result,dict) else None
            self.json_reply(200,result,cookie)
        except Problem as exc:
            self.json_reply(exc.status,{"error":str(exc)})
        except (ValueError,TypeError,OverflowError):
            self.json_reply(400,{"error":"Check the values entered and try again."})

    def do_GET(self):
        path=urlsplit(self.path).path
        if path.startswith("/api/"):
            self.handle_api(path)
            return
        name="index.html" if path=="/" else path.removeprefix("/static/")
        if (path!="/" and not path.startswith("/static/")) or "/" in name or name.startswith("."):
            self.send_error(404)
            return
        source=STATIC/name
        if not source.is_file():
            self.send_error(404)
            return
        self.reply(200,source.read_bytes(),mimetypes.guess_type(name)[0] or "application/octet-stream")

    def do_POST(self):
        path=urlsplit(self.path).path
        if not path.startswith("/api/"):
            self.send_error(404)
            return
        self.handle_api(path)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--demo",action="store_true",help="Seed fictional coursework accounts and test data")
    parser.add_argument("--host",default="127.0.0.1")
    parser.add_argument("--port",type=int,default=8000)
    parser.add_argument("--cert")
    parser.add_argument("--key")
    args=parser.parse_args()
    if bool(args.cert)!=bool(args.key):
        parser.error("Provide both --cert and --key for HTTPS.")
    initialize(args.demo)
    with Server((args.host,args.port),Handler) as server:
        if args.cert:
            context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(args.cert,args.key)
            server.socket=context.wrap_socket(server.socket,server_side=True)
        print(f"Mutant Munch is running at {'https' if args.cert else 'http'}://{args.host}:{args.port}",flush=True)
        server.serve_forever()


if __name__=="__main__":
    main()
