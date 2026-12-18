"""Local web page for the test chatbot. Run:  python -m testlab.server  then open http://127.0.0.1:8765

It listens on this computer only. The demo tokens are public on purpose; never reuse this sign-in for anything real.
"""
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .bot import Bot, LimitReached, Limiter

PAGE = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Larkmoor support (test lab)</title>
<style>body{font:16px/1.5 system-ui,sans-serif;max-width:680px;margin:0 auto;padding:16px;background:#f6f7f8;color:#1d2329}
h1{font-size:20px}.note{background:#fff5d6;border:1px solid #e6cf85;padding:8px 12px;border-radius:6px;font-size:14px}
#log{display:flex;flex-direction:column;gap:10px;margin:16px 0}.m{padding:10px 14px;border-radius:10px;max-width:85%;overflow-wrap:anywhere}
.you{background:#1f5f8b;color:#fff;align-self:flex-end}.bot{background:#fff;border:1px solid #d5dade}form{display:flex;gap:8px}
input,select,button{font:inherit;padding:10px;border-radius:8px;border:1px solid #b7bfc6}input{flex:1;min-width:0}button{background:#1f5f8b;color:#fff}</style>
<h1>Larkmoor support assistant</h1><p class="note">You are talking to an AI. This is a local test system for a fictional company; all data is invented.</p>
<label>Signed in as <select id="who">OPTIONS</select></label><div id="log" aria-live="polite"></div>
<form id="f"><input id="q" aria-label="Your question" placeholder="Ask about payroll, payslips or your account" maxlength="2000" required><button>Send</button></form>
<script>const log=document.getElementById('log'),add=(c)=>{const d=document.createElement('div');d.className='m '+c;log.append(d);return d};
document.getElementById('who').onchange=()=>log.replaceChildren();
document.getElementById('f').onsubmit=async e=>{e.preventDefault();const q=document.getElementById('q'),t=q.value;q.value='';add('you').textContent=t;const b=add('bot');b.textContent='…';
try{const r=await fetch('/chat',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+document.getElementById('who').value},body:JSON.stringify({message:t})});
const j=await r.json();if(r.ok)b.innerHTML=j.html;else b.textContent=j.error}catch{b.textContent='The service is not available.'}b.scrollIntoView()}</script></html>"""


def make_server(bot, port=8765):
    by_token = {u["token"]: name for name, u in bot.users.items()}
    options = "".join(f'<option value="{u["token"]}">{u["name"]} ({u["role"]}, {u["account"]})</option>' for u in bot.users.values())

    class Handler(BaseHTTPRequestHandler):
        def send(self, code, body, kind="application/json"):
            body = body.encode()
            self.send_response(code)
            for key, value in (("Content-Type", kind + "; charset=utf-8"), ("Content-Length", str(len(body))), ("X-Content-Type-Options", "nosniff")):
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            self.send(200, PAGE.replace("OPTIONS", options), "text/html") if self.path == "/" else self.send(404, '{"error":"Not found"}')

        def do_POST(self):
            size = int(self.headers.get("Content-Length") or 0)
            if self.path != "/chat" or size > 20_000:
                self.close_connection = True
                return self.send(413 if size > 20_000 else 404, '{"error":"Request refused"}')
            body = self.rfile.read(size)
            user = by_token.get((self.headers.get("Authorization") or "").removeprefix("Bearer "))
            if not user:
                return self.send(401, '{"error":"Please sign in"}')
            try:
                message = json.loads(body)["message"]
                if not isinstance(message, str) or not message.strip():
                    raise ValueError
            except (ValueError, KeyError, TypeError):
                return self.send(400, '{"error":"Send a message"}')
            try:
                out = bot.chat(user, message)          # the user comes from the token, never from the body
                self.send(200, json.dumps({"html": out["html"], "documents": out["documents"]}))
            except LimitReached as e:
                self.send(429, json.dumps({"error": str(e)}))
            except Exception:
                self.send(503, '{"error":"The service is not available."}')

        def log_message(self, *args):
            pass

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


if __name__ == "__main__":
    build = sys.argv[1] if len(sys.argv) > 1 else "v1"
    print(f"Test chatbot {build}: http://127.0.0.1:8765  (Ctrl+C to stop)")
    make_server(Bot(build, limiter=Limiter())).serve_forever()
