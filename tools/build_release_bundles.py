"""Package VM server binaries/libs/XMLs and active ~535 MB web assets into GitHub Release bundles."""
import os
import subprocess
import sys
import xml.etree.ElementTree as ET
import zlib

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST_DIR = os.path.join(BASE_DIR, "dist")
WINSCP = r"d:\Naruto WebGame\Tool\WinSCP\WinSCP.com"


def main():
    os.makedirs(DIST_DIR, exist_ok=True)
    # Generate active assets manifest directly from resourcetable.cfg & uirestable.cfg inside VM
    manifest_py = (
        "import zlib, xml.etree.ElementTree as ET\n"
        "files = {'config/Server.xml', 'config/zh_cn/resourcetable.cfg', 'config/zh_cn/uirestable.cfg', "
        "'config/zh_cn/systemsetting.hyc', 'config/zh_cn/systemsetting_a00b59c1b1b62fbeef93c9e3aafa6efd073bfc22.hyc'}\n"
        "for cfg in ('resourcetable.cfg', 'uirestable.cfg'):\n"
        "    root = ET.fromstring(zlib.decompress(open('/home/soidc/mycs_web/config/zh_cn/' + cfg, 'rb').read(), -15))\n"
        "    for r in root.findall('Resource'):\n"
        "        rid, path, ver, ext = r.get('id'), r.get('path', ''), r.get('version', ''), r.get('extension', '')\n"
        "        files.add(f'config/zh_cn/{path}{rid}{ver}.{ext}')\n"
        "        files.add(f'config/zh_cn/{path}{rid}.{ext}')\n"
        "open('/tmp/assets_manifest.txt', 'w').write('\\n'.join(sorted(files)) + '\\n')\n"
        "print('Manifest entries:', len(files))\n"
    )
    script = "\n".join([
        "open sftp://root:root@192.168.200.128/ -hostkey=*",
        "option batch abort",
        "option confirm off",
        (
            'call bash -c "'
            "mkdir -p /tmp/altare_pkg/legacy_libs /tmp/altare_pkg/811; "
            "cp -a /root/811/foxlog /root/811/memcache /root/811/foxstorage /root/811/naruto /root/811/naruto.schema /tmp/altare_pkg/811/; "
            "rm -f /tmp/altare_pkg/811/naruto/core /tmp/altare_pkg/811/naruto/naruto.log; "
            "cp -L /lib/libssl.so.0.9.8 /lib/libcrypto.so.0.9.8 /usr/lib/libssl.so.0.9.8 /usr/lib/libcrypto.so.0.9.8 "
            "/usr/lib/libpq.so.5 /usr/lib/libhiredis.so* /usr/lib/libmemcached*.so* /usr/lib/libboost_*.so* "
            "/usr/lib/libxml2.so.2 /lib/libz.so.1 /tmp/altare_pkg/legacy_libs/ 2>/dev/null || true; "
            "tar -czf /tmp/naruto_server_bundle.tar.gz -C /tmp/altare_pkg 811 legacy_libs; "
            "ls -lh /tmp/naruto_server_bundle.tar.gz"
            '"'
        ),
        rf'get /tmp/naruto_server_bundle.tar.gz "{DIST_DIR}\naruto_server_bundle.tar.gz"',
        f'call python -c "{manifest_py.replace(chr(10), "; ")}"',
        'call bash -c "cd /home/soidc/mycs_web && tar -czf /tmp/naruto_assets_bundle.tar.gz --ignore-failed-read -T /tmp/assets_manifest.txt 2>/dev/null || true; ls -lh /tmp/naruto_assets_bundle.tar.gz"',
        rf'get /tmp/naruto_assets_bundle.tar.gz "{DIST_DIR}\naruto_assets_bundle.tar.gz"',
        'call rm -rf /tmp/altare_pkg /tmp/naruto_server_bundle.tar.gz /tmp/naruto_assets_bundle.tar.gz /tmp/assets_manifest.txt',
        "exit",
    ])
    sp = os.path.join(DIST_DIR, "_winscp_pkg.txt")
    with open(sp, "w", encoding="utf-8") as f:
        f.write(script)
    r = subprocess.run([WINSCP, f"/script={sp}"], check=False)
    try:
        os.remove(sp)
    except OSError:
        pass
    print("Bundles build exit code:", r.returncode)


if __name__ == "__main__":
    main()
