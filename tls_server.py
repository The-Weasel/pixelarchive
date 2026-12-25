"""Local HTTPS for PixelArchive. Creates a persistent, per-installation self-signed certificate."""
import ipaddress, os, re, ssl, subprocess, threading
from pathlib import Path
from urllib.parse import urlsplit
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def cert_paths(data):
    host=os.environ.get('TLS_HOST','localhost').strip()
    try: ip=ipaddress.ip_address(host); san='IP:'+str(ip)
    except ValueError:
        if not re.fullmatch(r'[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?',host): raise ValueError('Invalid TLS_HOST')
        san='DNS:'+host
    cert_opt=os.environ.get('TLS_CERT_FILE','');key_opt=os.environ.get('TLS_KEY_FILE','')
    if bool(cert_opt)!=bool(key_opt):raise ValueError('Set both TLS_CERT_FILE and TLS_KEY_FILE.')
    if cert_opt:
        return Path(cert_opt),Path(key_opt),host
    tls_dir=Path(data)/'tls'; tls_dir.mkdir(mode=0o700,parents=True,exist_ok=True)
    cert=tls_dir/'server.crt';key=tls_dir/'server.key'
    if not cert.exists() or not key.exists():
        # Unique private key generated on the user's own server, never bundled in the zip.
        tmpcert=tls_dir/'server.crt.tmp';tmpkey=tls_dir/'server.key.tmp'
        try:
            subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-sha256','-nodes','-days','825',
              '-subj','/CN='+host,'-addext','subjectAltName='+san,'-addext','basicConstraints=critical,CA:FALSE',
              '-addext','keyUsage=critical,digitalSignature,keyEncipherment','-addext','extendedKeyUsage=serverAuth',
              '-keyout',str(tmpkey),'-out',str(tmpcert)],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=60)
            os.chmod(tmpkey,0o600);os.chmod(tmpcert,0o644);os.replace(tmpkey,key);os.replace(tmpcert,cert)
            print('Local TLS certificate created:',cert,flush=True)
        finally:
            tmpkey.unlink(missing_ok=True);tmpcert.unlink(missing_ok=True)
    return cert,key,host


def serve_https(handler,data):
    port=int(os.environ.get('TLS_PORT','443'));redirect_port=int(os.environ.get('HTTP_REDIRECT_PORT','8080'))
    cert,key,host=cert_paths(data)
    context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);context.minimum_version=ssl.TLSVersion.TLSv1_2;context.load_cert_chain(cert,key)
    server=ThreadingHTTPServer(('0.0.0.0',port),handler);server.socket=context.wrap_socket(server.socket,server_side=True)
    if redirect_port:
        authority='['+host+']' if ':' in host else host
        base='https://'+authority+(f':{port}' if port!=443 else '')
        class Redirect(BaseHTTPRequestHandler):
            def do_GET(self): self.redirect()
            def do_HEAD(self): self.redirect()
            def redirect(self):
                parsed=urlsplit(self.path);path=parsed.path if parsed.path.startswith('/') else '/'; query='?'+parsed.query if parsed.query else ''
                self.send_response(308);self.send_header('Location',base+path+query);self.send_header('Content-Length','0');self.end_headers()
            def do_POST(self): self.send_error(426,'Use HTTPS')
            do_PUT=do_POST;do_DELETE=do_POST
        redirect=ThreadingHTTPServer(('0.0.0.0',redirect_port),Redirect)
        threading.Thread(target=redirect.serve_forever,daemon=True).start()
    print(f'PixelArchive HTTPS: https://{host}:{port}',flush=True)
    server.serve_forever()
