"""All-in-One Altare / Docker / Python launcher + Web/WS/CORS/Asset proxy for Naruto Is Me."""
import asyncio
import hashlib
import os
import re
import socket
import subprocess
import sys
import time
from urllib.parse import quote

from aiohttp import ClientSession, WSMsgType, web

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
WEB_DIR = os.path.join(BASE_DIR, "web")
RUNTIME_DIR = os.path.abspath(os.environ.get("RUNTIME_DIR", os.path.join(BASE_DIR, "runtime")))

PORT = int(os.environ.get("PORT") or os.environ.get("SERVER_PORT") or "8080")
GAME_TCP_HOST = os.environ.get("GAME_TCP_HOST", "127.0.0.1")
GAME_TCP_PORT = int(os.environ.get("GAME_TCP_PORT", "9118"))
REPORT_PORT = int(os.environ.get("REPORT_PORT", "9130"))
COMMAND_PORT = int(os.environ.get("COMMAND_PORT", "9132"))
LOGIN_KEY = os.environ.get("LOGIN_KEY", "")
START_GAME_DAEMONS = os.environ.get("START_GAME_DAEMONS", "1") == "1"


def download_and_extract(url: str, target_dir: str, marker_path: str, label: str):
    if not url or os.path.exists(marker_path):
        return
    os.makedirs(target_dir, exist_ok=True)
    tmp_tgz = os.path.join(RUNTIME_DIR, f"{label}.tar.gz")
    print(f"[init] Downloading {label} from {url} ...", flush=True)
    subprocess.run(["curl", "-fL", "--retry", "3", "-o", tmp_tgz, url], check=True)
    print(f"[init] Extracting {label} -> {target_dir} ...", flush=True)
    subprocess.run(["tar", "-xzf", tmp_tgz, "-C", target_dir], check=True)
    try:
        os.remove(tmp_tgz)
    except OSError:
        pass


def start_legacy_daemons():
    """Bootstrap optional stunnel/redis/postgres + foxlog/memcache/foxstorage/naruto inside container."""
    if not START_GAME_DAEMONS:
        return
    if os.name == "nt":
        print("[init] Windows detected — skipping Linux ELF daemon startup.", flush=True)
        return

    server_bundle_url = os.environ.get("SERVER_BUNDLE_URL", "").strip()
    assets_bundle_url = os.environ.get("ASSETS_BUNDLE_URL", "").strip()
    naruto_bin = os.path.join(RUNTIME_DIR, "811", "naruto", "naruto")
    assets_marker = os.path.join(RUNTIME_DIR, "web", "config", "zh_cn", "resourcetable.cfg")

    download_and_extract(server_bundle_url, RUNTIME_DIR, naruto_bin, "server_bundle")
    download_and_extract(assets_bundle_url, os.path.join(RUNTIME_DIR, "web"), assets_marker, "assets_bundle")

    if not os.path.exists(naruto_bin):
        print(
            "[warn] Game server binary not found at runtime/811/naruto/naruto. "
            "Set SERVER_BUNDLE_URL or copy the bundle into runtime/ to enable backend.",
            flush=True,
        )
        return

    legacy_libs = os.path.join(RUNTIME_DIR, "legacy_libs")
    env = os.environ.copy()
    if os.path.isdir(legacy_libs):
        env["LD_LIBRARY_PATH"] = f"{legacy_libs}:{env.get('LD_LIBRARY_PATH', '')}".rstrip(":")

    # 1. Remote PG SSL tunnel (Neon / Supabase) OR local PostgreSQL
    pg_host = os.environ.get("PG_REMOTE_HOST", "").strip()
    pg_port = os.environ.get("PG_REMOTE_PORT", "5432").strip()
    if pg_host:
        conf = (
            "foreground = no\n"
            "pid = /tmp/stunnel.pid\n"
            "[postgres]\n"
            "client = yes\n"
            "accept = 127.0.0.1:5432\n"
            f"connect = {pg_host}:{pg_port}\n"
        )
        with open("/tmp/stunnel_pg.conf", "w", encoding="utf-8") as f:
            f.write(conf)
        subprocess.run(["stunnel4", "/tmp/stunnel_pg.conf"], check=False)
    elif os.environ.get("USE_LOCAL_PG", "1") == "1":
        subprocess.run(["service", "postgresql", "start"], check=False)

    # 2. Local Redis
    subprocess.run(["redis-server", "--daemonize", "yes"], check=False)

    # 3. Start foxlog, memcache, foxstorage, naruto detached
    log_dir = os.path.join(RUNTIME_DIR, "logs")
    os.makedirs(log_dir, exist_ok=True)
    for name, rel in [
        ("memcache", os.path.join("811", "memcache", "memcache")),
        ("foxlog", os.path.join("811", "foxlog", "foxlog")),
        ("foxstorage", os.path.join("811", "foxstorage", "foxstorage")),
    ]:
        bin_path = os.path.join(RUNTIME_DIR, rel)
        if os.path.exists(bin_path):
            os.chmod(bin_path, 0o755)
            subprocess.Popen(
                [bin_path],
                cwd=os.path.dirname(bin_path),
                env=env,
                stdout=open(os.path.join(log_dir, f"{name}.log"), "ab"),
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )

    time.sleep(2)
    os.chmod(naruto_bin, 0o755)
    subprocess.Popen(
        [naruto_bin],
        cwd=os.path.dirname(naruto_bin),
        env=env,
        stdout=open(os.path.join(log_dir, "naruto.log"), "ab"),
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    print("[init] Launched naruto backend daemons.", flush=True)


def cors_headers():
    return {
        "Access-Control-Allow-Origin": "*",
        "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
        "Access-Control-Allow-Headers": "*",
        "Cache-Control": "no-cache, no-store, must-revalidate",
    }


def make_login_cookies(loginname: str, serverid: str):
    fcm = "1"
    platform = "lequ"
    source = ""
    tstamp = str(int(time.time()))
    sid = hashlib.md5(f"{loginname}{serverid}{tstamp}{fcm}{LOGIN_KEY}".encode("utf-8")).hexdigest()
    refresh = hashlib.md5(f"{loginname}{serverid}{tstamp}".encode("utf-8")).hexdigest()
    return {
        "UQEE_COOKIE_SOURCE": source,
        "UQEE_COOKIE_PLATFORM": platform,
        "UQEE_COOKIE_LOGINNAME": loginname,
        "UQEE_COOKIE_SERVERID": serverid,
        "UQEE_COOKIE_FCM": fcm,
        "UQEE_COOKIE_TIMESTAMP2": tstamp,
        "UQEE_COOKIE_TIMESTAMP": tstamp,
        "UQEE_COOKIE_SID": sid,
        "LogService": "",
        "RefreshKey": refresh,
    }


def safe_resolve(base: str, rel_path: str):
    cleaned = rel_path.lstrip("/").replace("\\", "/")
    full = os.path.abspath(os.path.join(base, cleaned))
    if full.startswith(os.path.abspath(base)) and os.path.isfile(full):
        return full
    return None


async def handle_options(_request: web.Request):
    return web.Response(status=204, headers=cors_headers())


async def handle_health(_request: web.Request):
    s = socket.socket()
    s.settimeout(0.5)
    tcp_ok = s.connect_ex((GAME_TCP_HOST, GAME_TCP_PORT)) == 0
    s.close()
    return web.json_response({"ok": True, "game_tcp_up": tcp_ok}, headers=cors_headers())


async def handle_index(_request: web.Request):
    return web.FileResponse(os.path.join(WEB_DIR, "index.html"), headers=cors_headers())


async def handle_login(request: web.Request):
    loginname = (request.query.get("loginname") or "khoila1").strip() or "khoila1"
    serverid = (request.query.get("serverid") or "1").strip() or "1"
    cookies = make_login_cookies(loginname, serverid)
    resp = web.HTTPFound("/play.html")
    for k, v in cookies.items():
        resp.set_cookie(k, quote(v, safe=""), path="/", max_age=86400 * 30, samesite="Lax")
    raise resp


async def handle_play(request: web.Request):
    html = open(os.path.join(WEB_DIR, "play.html"), "r", encoding="utf-8").read()
    proto = request.headers.get("X-Forwarded-Proto", request.scheme)
    if proto == "https":
        html = html.replace(
            '<meta charset="utf-8" />',
            '<meta charset="utf-8" />\n  <meta http-equiv="Content-Security-Policy" content="upgrade-insecure-requests" />',
            1,
        )
    return web.Response(text=html, content_type="text/html", headers=cors_headers())


async def handle_server_xml(request: web.Request):
    host_hdr = request.headers.get("Host", f"127.0.0.1:{PORT}")
    if ":" in host_hdr:
        h_name, h_port = host_hdr.rsplit(":", 1)
        rep_attr = f":{h_port}/rest/battlereport/"
        cmd_attr = f":{h_port}/admin/command"
    else:
        h_name = host_hdr
        rep_attr = "/rest/battlereport/"
        cmd_attr = "/admin/command"

    # Prefer runtime Server.xml if present, else fallback minimal template
    xml_path = safe_resolve(os.path.join(RUNTIME_DIR, "web"), "config/Server.xml")
    if xml_path:
        text = open(xml_path, "r", encoding="utf-8", errors="replace").read()
        text = re.sub(r'resHosts="[^"]*"', f'resHosts="{host_hdr}"', text)
        text = re.sub(r'host="[^"]*"', f'host="{h_name}"', text)
        text = re.sub(r'port="\d+"', f'port="{GAME_TCP_PORT}"', text)
        text = re.sub(r'report="[^"]*"', f'report="{rep_attr}"', text)
        text = re.sub(r'command="[^"]*"', f'command="{cmd_attr}"', text)
    else:
        text = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<config set="3">\n'
            f'  <server set="3" host="{h_name}" port="{GAME_TCP_PORT}" report="{rep_attr}" command="{cmd_attr}" '
            'resTable="resourcetable.cfg" battleplayer="?reportid=" '
            f'resHosts="{host_hdr}" resPath="config" lang="zh_cn" '
            'defaultFontFace="SimSun,宋体" defaultFontSize="12" marqueeFontFace="SimHei,黑体" '
            'marqueeFontSize="18" embedFontFileName="hy_ui_font_zh_cn" embedFontSize="14" title="Naruto Is Me">\n'
            "    <welcome><![CDATA[Naruto Is Me]]></welcome>\n"
            "  </server>\n"
            "</config>\n"
        )
    return web.Response(text=text, content_type="application/xml", headers=cors_headers())


async def handle_ws_proxy(request: web.Request):
    ws = web.WebSocketResponse()
    await ws.prepare(request)
    try:
        reader, writer = await asyncio.open_connection(GAME_TCP_HOST, GAME_TCP_PORT)
    except Exception as exc:
        await ws.close(code=1011, message=f"TCP connect failed: {exc}".encode())
        return ws

    async def ws_to_tcp():
        try:
            async for msg in ws:
                if msg.type == WSMsgType.BINARY:
                    writer.write(msg.data)
                    await writer.drain()
                elif msg.type == WSMsgType.TEXT:
                    writer.write(msg.data.encode("utf-8"))
                    await writer.drain()
                elif msg.type in (WSMsgType.CLOSE, WSMsgType.ERROR):
                    break
        except Exception:
            pass
        finally:
            try:
                writer.close()
            except Exception:
                pass

    async def tcp_to_ws():
        try:
            while True:
                chunk = await reader.read(65536)
                if not chunk:
                    break
                await ws.send_bytes(chunk)
        except Exception:
            pass
        finally:
            await ws.close()

    await asyncio.gather(ws_to_tcp(), tcp_to_ws(), return_exceptions=True)
    return ws


async def handle_upstream_http(request: web.Request, port: int):
    url = f"http://127.0.0.1:{port}{request.path_qs}"
    async with ClientSession() as sess:
        async with sess.request(request.method, url, data=await request.read()) as r:
            body = await r.read()
            hdrs = cors_headers()
            if r.content_type:
                hdrs["Content-Type"] = r.content_type
            return web.Response(status=r.status, body=body, headers=hdrs)


async def handle_static(request: web.Request):
    path = request.path
    if path == "/favicon.ico":
        return web.Response(status=204, headers=cors_headers())
    if path == "/crossdomain.xml":
        xml = '<?xml version="1.0"?><cross-domain-policy><allow-access-from domain="*" to-ports="*"/></cross-domain-policy>'
        return web.Response(text=xml, content_type="application/xml", headers=cors_headers())
    if path == "/initializer.swf":
        patched = os.path.join(WEB_DIR, "initializer_patched.swf")
        if os.path.isfile(patched):
            return web.FileResponse(patched, headers={"Content-Type": "application/x-shockwave-flash", **cors_headers()})

    for root in (WEB_DIR, os.path.join(RUNTIME_DIR, "web")):
        found = safe_resolve(root, path)
        if found:
            return web.FileResponse(found, headers=cors_headers())

    return web.Response(status=404, text=f"Not Found: {path}", headers=cors_headers())


def create_app() -> web.Application:
    app = web.Application()
    app.router.add_route("OPTIONS", "/{tail:.*}", handle_options)
    app.router.add_get("/health", handle_health)
    app.router.add_get("/", handle_index)
    app.router.add_get("/login.php", handle_login)
    app.router.add_get("/api/login", handle_login)
    app.router.add_get("/play.html", handle_play)
    app.router.add_get("/ingame.php", handle_play)
    app.router.add_get("/ws", handle_ws_proxy)
    app.router.add_get("/config/Server.xml", handle_server_xml)
    app.router.add_get("/config/server.xml", handle_server_xml)
    app.router.add_route("*", "/rest/battlereport/{tail:.*}", lambda r: handle_upstream_http(r, REPORT_PORT))
    app.router.add_route("*", "/admin/command{tail:.*}", lambda r: handle_upstream_http(r, COMMAND_PORT))
    app.router.add_get("/{tail:.*}", handle_static)
    return app


if __name__ == "__main__":
    start_legacy_daemons()
    print(f"[server] All-in-One HTTP + WS + Assets serving on 0.0.0.0:{PORT}", flush=True)
    web.run_app(create_app(), host="0.0.0.0", port=PORT, access_log=None)
