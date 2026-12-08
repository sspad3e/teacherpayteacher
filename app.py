"""Evade - a black-and-white web browser page with a built-in proxy.

Pages: Home, Browser, Games, Apps, Settings.
The Browser page opens sites through /go, which fetches them on the server and
rewrites links so they keep working. No cookies or history are stored on the server.
"""
import html as htmllib
import ipaddress
import json
import re
import socket
from urllib.parse import parse_qs, quote, quote_plus, urlencode, urljoin, urlparse, urldefrag

import requests
from bs4 import BeautifulSoup
from flask import Flask, Response, redirect, render_template, request

app = Flask(__name__)

SITE_NAME = "Evade"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
SKIP_SCHEMES = ("#", "javascript:", "data:", "mailto:", "tel:", "blob:", "about:")

# Edit these lists to change the shortcuts on the Home, Games and Apps pages.
HOME_LINKS = [
    ("Wikipedia", "https://www.wikipedia.org/"),
    ("DuckDuckGo", "https://duckduckgo.com/"),
    ("Reddit", "https://old.reddit.com/"),
    ("Bing", "https://www.bing.com/"),
]
GAMES = [
    ("Poki", "https://poki.com/"),
    ("CrazyGames", "https://www.crazygames.com/"),
    ("Chess.com", "https://www.chess.com/"),
    ("Lichess", "https://lichess.org/"),
]
APPS = [
    ("Wikipedia", "https://www.wikipedia.org/"),
    ("Internet Archive", "https://archive.org/"),
    ("Old Reddit", "https://old.reddit.com/"),
    ("Hacker News", "https://news.ycombinator.com/"),
    ("DuckDuckGo", "https://duckduckgo.com/"),
    ("Bing", "https://www.bing.com/"),
]


# ---------- helpers ----------

def prox(u):
    return "/go?url=" + quote(u, safe="")


def to_url(q):
    q = q.strip()
    if re.match(r"^https?://", q, re.I):
        return q
    if " " not in q and "." in q and not q.endswith("."):
        return "https://" + q
    return "https://html.duckduckgo.com/html/?q=" + quote_plus(q)


def host_is_blocked(host):
    """Stops the proxy from being pointed at private/internal addresses."""
    try:
        infos = socket.getaddrinfo(host, None)
    except Exception:
        return True
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split("%")[0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
            return True
    return False


def valid_target(url):
    try:
        p = urlparse(url)
        if p.scheme not in ("http", "https") or not p.hostname:
            return False
        if p.port not in (None, 80, 443):
            return False
    except ValueError:
        return False
    return not host_is_blocked(p.hostname)


def rewrite_url(u, base):
    u = (u or "").strip()
    if not u or u.lower().startswith(SKIP_SCHEMES):
        return u
    absolute, frag = urldefrag(urljoin(base, u))
    return prox(absolute) + ("#" + frag if frag else "")


def rewrite_css(css, base):
    def url_sub(m):
        return "url(" + m.group(1) + rewrite_url(m.group(2), base) + m.group(1) + ")"

    def import_sub(m):
        return "@import " + m.group(1) + rewrite_url(m.group(2), base) + m.group(1)

    css = re.sub(r"url\(\s*(['\"]?)(.*?)\1\s*\)", url_sub, css)
    return re.sub(r"@import\s+(['\"])(.*?)\1", import_sub, css)


def rewrite_srcset(value, base):
    out = []
    for part in value.split(","):
        bits = part.strip().split(None, 1)
        if bits:
            bits[0] = rewrite_url(bits[0], base)
            out.append(" ".join(bits))
    return ", ".join(out)


URL_ATTRS = {
    "a": ["href"], "area": ["href"], "link": ["href"], "script": ["src"], "img": ["src", "data-src"],
    "source": ["src"], "video": ["src", "poster"], "audio": ["src"], "iframe": ["src"], "frame": ["src"],
    "embed": ["src"], "track": ["src"], "object": ["data"], "input": ["src"],
}

CLIENT_JS = """(function(){var B=__BASE__;
function P(u){try{if(typeof u!=="string")return u;if(u.indexOf("/go?")===0)return u;
var a=new URL(u,B);if(a.protocol!=="http:"&&a.protocol!=="https:")return u;
return "/go?url="+encodeURIComponent(a.href)}catch(e){return u}}
var f=window.fetch;if(f){window.fetch=function(i,o){try{if(typeof i==="string")i=P(i);
else if(i&&i.url){i=new Request(P(i.url),i)}}catch(e){}return f.call(this,i,o)}}
var x=XMLHttpRequest.prototype.open;XMLHttpRequest.prototype.open=function(m,u){arguments[1]=P(u);return x.apply(this,arguments)};
var wo=window.open;window.open=function(u){return wo.call(window,u?P(u):u)};
document.addEventListener("click",function(e){var a=e.target.closest&&e.target.closest("a[href]");
if(!a)return;var h=a.getAttribute("href");
if(h&&h.indexOf("/go?")!==0&&!/^(#|javascript:|mailto:|tel:)/i.test(h)){a.setAttribute("href",P(h))}},true);
})();"""

def rewrite_html(raw, page_url):
    soup = BeautifulSoup(raw, "html.parser")

    base = page_url
    base_tag = soup.find("base", href=True)
    if base_tag:
        base = urljoin(page_url, base_tag["href"])
        base_tag.decompose()

    for meta in soup.find_all("meta"):
        equiv = (meta.get("http-equiv") or "").lower()
        if equiv == "content-security-policy":
            meta.decompose()
        elif equiv == "refresh" and meta.get("content"):
            m = re.match(r"^\s*(\d+)\s*;\s*url=(.+)$", meta["content"], re.I)
            if m:
                meta["content"] = m.group(1) + "; url=" + rewrite_url(m.group(2).strip("'\" "), base)

    for tag in soup.find_all(True):
        for attr in URL_ATTRS.get(tag.name, []):
            if tag.has_attr(attr):
                tag[attr] = rewrite_url(tag[attr], base)
        if tag.has_attr("srcset"):
            tag["srcset"] = rewrite_srcset(tag["srcset"], base)
        if tag.has_attr("style"):
            tag["style"] = rewrite_css(tag["style"], base)
        for attr in ("integrity", "crossorigin", "nonce"):
            if tag.has_attr(attr):
                del tag[attr]

    for st in soup.find_all("style"):
        if st.string:
            st.string = rewrite_css(st.string, base)

    for form in soup.find_all("form"):
        method = (form.get("method") or "get").lower()
        target = urljoin(base, form.get("action") or page_url)
        if method == "post":
            form["action"] = prox(target)
        else:
            p = urlparse(target)
            clean = p._replace(query="", fragment="").geturl()
            form["action"] = "/go"
            hidden = soup.new_tag("input", attrs={"type": "hidden", "name": "__action", "value": clean})
            form.insert(0, hidden)

    js = CLIENT_JS.replace("__BASE__", json.dumps(page_url).replace("</", "<\\/"))
    frag = BeautifulSoup("<script>" + js + "</script>", "html.parser")
    head = soup.find("head")
    if head is not None:
        head.insert(0, frag.script)
    else:
        soup.insert(0, frag.script)

    return str(soup)


# ---------- pages ----------

def page(name, template, **ctx):
    return render_template(template, page=name, site=SITE_NAME, **ctx)


def cards(items):
    return [{"name": n, "url": "/browser?url=" + quote(u, safe="")} for n, u in items]


@app.route("/")
def home():
    return page("home", "home.html", links=cards(HOME_LINKS))


@app.route("/browser")
def browser():
    return page("browser", "browser.html")


@app.route("/games")
def games():
    return page("games", "games.html", links=cards(GAMES))


@app.route("/apps")
def apps():
    return page("apps", "apps.html", links=cards(APPS))


@app.route("/settings")
def settings():
    return page("settings", "settings.html")


@app.route("/go", methods=["GET", "POST"])
def go():
    url = request.args.get("url")
    action = request.args.get("__action")
    if action:  # a GET form on a proxied page
        extra = [(k, v) for k, v in request.args.items(multi=True) if k != "__action"]
        url = action + (("&" if "?" in action else "?") + urlencode(extra) if extra else "")
    if not url or not valid_target(url):
        return Response("That address is invalid or not allowed.", status=400)

    headers = {
        "User-Agent": UA,
        "Accept": request.headers.get("Accept", "*/*"),
        "Accept-Language": request.headers.get("Accept-Language", "en-US,en;q=0.9"),
        "Accept-Encoding": "identity",
    }
    if request.headers.get("Range"):
        headers["Range"] = request.headers["Range"]
    data = None
    if request.method == "POST":
        data = request.get_data()
        if request.headers.get("Content-Type"):
            headers["Content-Type"] = request.headers["Content-Type"]
        origin = urlparse(url)
        headers["Origin"] = f"{origin.scheme}://{origin.netloc}"
        headers["Referer"] = url

    try:
        r = requests.request(request.method, url, headers=headers, data=data,
                             allow_redirects=False, timeout=20, stream=True)
    except Exception as e:
        return Response(f"Could not load that page: {e}", status=502)

    if 300 <= r.status_code < 400 and r.headers.get("Location"):
        return redirect(prox(urljoin(url, r.headers["Location"])), 302)

    low = r.headers.get("Content-Type", "").lower()

    if "text/html" in low or "application/xhtml" in low:
        body = rewrite_html(r.content, url)
        return Response(body, status=r.status_code, content_type="text/html; charset=utf-8",
                        headers={"Cache-Control": "no-store"})

    if "text/css" in low:
        text = r.content.decode(r.encoding or "utf-8", "replace")
        return Response(rewrite_css(text, url), status=r.status_code, content_type="text/css; charset=utf-8")

    out = {}
    for k in ("Content-Type", "Content-Length", "Content-Range", "Accept-Ranges", "Content-Disposition"):
        if r.headers.get(k):
            out[k] = r.headers[k]
    return Response(r.iter_content(65536), status=r.status_code, headers=out)


@app.errorhandler(404)
def not_found(e):
    # A page's script asked for a root-relative file; send it to the site it came from.
    ref = request.headers.get("Referer", "")
    src = parse_qs(urlparse(ref).query).get("url")
    if src:
        o = urlparse(src[0])
        if o.scheme in ("http", "https") and o.netloc:
            return redirect(prox(f"{o.scheme}://{o.netloc}{request.full_path.rstrip('?')}"))
    return Response("Not found", status=404)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)
