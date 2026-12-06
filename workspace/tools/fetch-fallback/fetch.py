#!/usr/bin/env python3
"""Fetch a public URL's text through a primary route, with a fallback.

Why two routes: some sites refuse or fail requests from one network
egress (datacenter ranges, regional restrictions, TLS filtering) while
answering the same request from another. Trying a second route only
after the first has actually failed keeps normal fetches fast and
keeps the fallback route's traffic -- and its failure modes -- out of
the common path.

The fallback route is configuration, not code: set the environment
variable FETCH_FALLBACK_TRANSPORT to a command prefix that runs a
command on the other egress and forwards stdin/stdout, for example:

  FETCH_FALLBACK_TRANSPORT="ssh user@other-host"
  FETCH_FALLBACK_TRANSPORT="docker exec fetcher"

The remote side only needs python3 and curl. The fetch snippet is sent
over stdin rather than as a command-line argument, because embedding a
script in argv breaks on quoting as soon as the script grows.

Usage: fetch.py <url> [--max-chars N]
Output: a META header line (route, http status, ssl mode, bytes)
followed by extracted plain text (HTML stripped; PDF text via
pdftotext when available).
Read-only: GET only, no cookies, no form posts.
"""
import hashlib
import html.parser
import os
import re
import shlex
import subprocess
import sys
import tempfile

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/130.0 Safari/537.36")


class Stripper(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript"):
            self.skip += 1
        if tag in ("p", "br", "div", "tr", "li", "h1", "h2", "h3", "h4"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript") and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def strip_html(text):
    s = Stripper()
    try:
        s.feed(text)
    except Exception:
        pass
    body = "".join(s.parts)
    body = re.sub(r"[ \t]+", " ", body)
    body = re.sub(r"\n\s*\n+", "\n", body)
    return body.strip()


def extract(path, is_pdf):
    if is_pdf:
        try:
            out = subprocess.run(["pdftotext", "-layout", path, "-"],
                                 capture_output=True, text=True, timeout=60)
            if out.returncode == 0 and out.stdout.strip():
                return out.stdout
        except Exception:
            pass
        return ""
    raw = open(path, "rb").read()
    text = None
    for enc in ("utf-8", "shift_jis", "euc_jp"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        text = raw.decode("utf-8", errors="replace")
    return strip_html(text)


def try_primary(url):
    fd, path = tempfile.mkstemp(suffix=".bin")
    os.close(fd)
    try:
        r = subprocess.run(
            ["curl", "-sS", "-L", "--max-time", "25", "-A", UA,
             "-o", path, "-w", "%{http_code} %{content_type}", url],
            capture_output=True, text=True, timeout=35)
        meta = (r.stdout or "").split()
        code = int(meta[0]) if meta and meta[0].isdigit() else 0
        ctype = meta[1] if len(meta) > 1 else ""
        size = os.path.getsize(path)
        if code == 200 and size > 0:
            is_pdf = "pdf" in ctype or url.lower().endswith(".pdf")
            text = extract(path, is_pdf)
            if text:
                return ("primary", code, "verified", size, text)
        return None
    except Exception:
        return None
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


REMOTE_SNIPPET = r'''
import subprocess, sys, os
url = sys.argv[1]
path = "/tmp/ff_" + sys.argv[2] + ".bin"
for args, mode in (([], "verified"), (["-k"], "insecure")):
    r = subprocess.run(["curl", "-sS", "-L", "--max-time", "25",
                        "-A", "Mozilla/5.0",
                        "-o", path, "-w", "%{http_code} %{content_type}"]
                       + args + [url],
                       capture_output=True, text=True)
    parts = (r.stdout or "").split()
    code = parts[0] if parts else "000"
    ctype = parts[1] if len(parts) > 1 else ""
    if code == "200" and os.path.getsize(path) > 0:
        print("META code=%s ssl=%s ctype=%s bytes=%d"
              % (code, mode, ctype, os.path.getsize(path)))
        if "pdf" in ctype or url.lower().endswith(".pdf"):
            t = subprocess.run(["pdftotext", "-layout", path, "-"],
                               capture_output=True, text=True)
            sys.stdout.write(t.stdout if t.returncode == 0 else "")
        else:
            sys.stdout.write(
                open(path, "rb").read().decode("utf-8", errors="replace"))
        sys.exit(0)
print("META code=000 ssl=failed ctype= bytes=0")
'''


def try_fallback(url):
    transport = os.environ.get("FETCH_FALLBACK_TRANSPORT", "").strip()
    if not transport:
        return None
    key = hashlib.md5(url.encode()).hexdigest()[:10]
    cmd = shlex.split(transport) + ["python3", "-", url, key]
    try:
        r = subprocess.run(cmd, input=REMOTE_SNIPPET,
                           capture_output=True, text=True, timeout=90)
    except Exception:
        return None
    out = r.stdout or ""
    first, _, rest = out.partition("\n")
    if not first.startswith("META code=200"):
        return None
    ssl_mode = "insecure" if "ssl=insecure" in first else "verified"
    is_pdf = "pdf" in first or url.lower().endswith(".pdf")
    text = rest if is_pdf else strip_html(rest)
    size_m = re.search(r"bytes=(\d+)", first)
    size = int(size_m.group(1)) if size_m else 0
    if text:
        return ("fallback", 200, ssl_mode, size, text)
    return None


def main():
    args = sys.argv[1:]
    if not args:
        print("usage: fetch.py <url> [--max-chars N]", file=sys.stderr)
        sys.exit(2)
    url = args[0]
    max_chars = 20000
    if "--max-chars" in args:
        max_chars = int(args[args.index("--max-chars") + 1])
    got = try_primary(url)
    if got is None:
        got = try_fallback(url)
    if got is None:
        print(f"META route=failed url={url}")
        print("FETCH_FAILED on all configured routes")
        sys.exit(1)
    route, code, ssl_mode, size, text = got
    print(f"META route={route} http={code} ssl={ssl_mode} "
          f"bytes={size} url={url}")
    print(text[:max_chars])


if __name__ == "__main__":
    main()
