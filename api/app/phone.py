"""Photos from a phone on the same Wi-Fi, for the app running on the user's own PC.

The app itself only listens on this PC. Pressing "Use my phone" opens a second, separate listener on the network that
knows nothing but the routes below. A link works for one inspection, for 30 minutes, and can only add photos.
Traffic is plain HTTP, so it is for a trusted network.
"""
import secrets
import socket
import threading
import time
import uuid
from dataclasses import dataclass

import uvicorn
from fastapi import Depends, FastAPI, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db, set_tenant
from .models import User
from .routers import inspections
from .schemas import EXTRAS, SIDES, Angle
from .services import limits

MINUTES = 30


@dataclass
class Pair:
    user_id: uuid.UUID
    inspection_id: uuid.UUID
    expires: float


_pairs: dict[str, Pair] = {}
_lock = threading.Lock()
_server: uvicorn.Server | None = None


def address() -> str:
    """This PC's address on the local network. Connecting a UDP socket sends nothing."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))
        except OSError:
            raise HTTPException(409, "This PC is not connected to a network.")
        return s.getsockname()[0]


def _watch(server: uvicorn.Server) -> None:
    global _server
    while True:
        time.sleep(2)
        with _lock:
            for token in [t for t, p in _pairs.items() if p.expires < time.time()]:
                del _pairs[token]
            if not _pairs:
                server.should_exit = True
                _server = None
                return


def _listen() -> None:
    """Call with the lock held."""
    global _server
    if _server:
        return
    server = uvicorn.Server(uvicorn.Config(app, host="0.0.0.0", port=settings().phone_port, access_log=False,
                                           proxy_headers=False, lifespan="off"))
    threading.Thread(target=server.run, daemon=True).start()
    deadline = time.time() + 5
    while not server.started:
        if time.time() > deadline:
            server.should_exit = True
            raise HTTPException(503, f"Port {settings().phone_port} is busy. Wait a moment and try again.")
        time.sleep(0.05)
    _server = server
    threading.Thread(target=_watch, args=(server,), daemon=True).start()


def pair(user: User, inspection_id: uuid.UUID) -> str:
    url = f"http://{address()}:{settings().phone_port}/"
    token = secrets.token_urlsafe(16)
    with _lock:
        _listen()
        _drop(inspection_id)
        _pairs[token] = Pair(user.id, inspection_id, time.time() + MINUTES * 60)
    return url + token


def _drop(inspection_id: uuid.UUID) -> None:
    for token in [t for t, p in _pairs.items() if p.inspection_id == inspection_id]:
        del _pairs[token]


def unpair(inspection_id: uuid.UUID) -> None:
    with _lock:
        _drop(inspection_id)


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, dependencies=[Depends(limits.general)])


def visitor(token: str, db: Session = Depends(get_db)) -> tuple[Pair, User]:
    found = _pairs.get(token)
    user = found and found.expires > time.time() and db.get(User, found.user_id)
    if not user or not user.active:
        raise HTTPException(404, "This link has ended. Scan a new code on the PC.")
    set_tenant(db, user.org_id)
    return found, user


def state(inspection) -> dict:
    return {"open": inspection.status == "draft", "taken": [p.angle for p in inspection.photos]}


@app.middleware("http")
async def headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.update({"X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
                             "Cache-Control": "no-store", "X-Frame-Options": "DENY"})
    return response


@app.get("/{token}", response_class=HTMLResponse)
def page(_=Depends(visitor)):
    options = "".join(f'<option value="{a}">{a.replace("_", " ").capitalize()}</option>' for a in SIDES + EXTRAS)
    return PAGE.replace("{options}", options)


@app.get("/{token}/state")
def current(who=Depends(visitor), db: Session = Depends(get_db)):
    return state(inspections.get(who[0].inspection_id, who[1], db))


@app.put("/{token}/photos/{angle}")
def upload(angle: Angle, file: UploadFile, force: bool = False, who=Depends(visitor), db: Session = Depends(get_db)):
    return state(inspections.upload(who[0].inspection_id, angle, file, force, who[1], db))


PAGE = """<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Rebuilt photos</title>
<style>
body{font:18px/1.5 system-ui,sans-serif;margin:0 auto;max-width:30rem;padding:20px;background:#fff;color:#1b1b1b}
h1{font-size:1.6rem;margin:0 0 12px}label{display:block}
select,button,.take{box-sizing:border-box;width:100%;min-height:54px;font:inherit;border-radius:10px;border:1px solid #555;background:#fff;color:inherit;padding:0 14px}
.take{display:flex;align-items:center;justify-content:center;margin:16px 0;background:#1b1b1b;color:#fff;font-weight:600}
.take:focus-within{outline:3px solid #06c;outline-offset:2px}.busy{opacity:.5}
input[type=file]{position:absolute;width:1px;height:1px;opacity:0}
#problem{border:1px solid #b00020;border-radius:10px;padding:12px;margin:12px 0}
</style>
<h1>Take photos</h1>
<label>Part of the vehicle<select id="angle">{options}</select></label>
<label class="take" id="take"><span id="text">Take photo</span>
<input type="file" id="file" accept="image/*" capture="environment"></label>
<div id="problem" role="alert" hidden><p id="why"></p><button id="force" hidden>Use this photo anyway</button></div>
<p id="status" role="status"></p>
<script>
const $ = (id) => document.getElementById(id), base = location.pathname, sides = ["front", "back", "left", "right"];
let last, busy = false, taken = [];
function show(s) {
  taken = s.taken;
  for (const o of $("angle").options) o.text = o.text.replace(/ \\u2713$/, "") + (taken.includes(o.value) ? " \\u2713" : "");
  const missing = sides.filter((a) => !taken.includes(a));
  $("status").textContent = !s.open ? "This inspection is completed." : missing.length
    ? `${4 - missing.length} of 4 sides taken.` : "All four sides are taken. Continue on the PC, or add close-ups.";
  $("take").hidden = !s.open;
  return missing;
}
function fail(message, canForce) { $("why").textContent = message; $("force").hidden = !canForce; $("problem").hidden = false; }
function setBusy(b) { busy = b; $("take").classList.toggle("busy", b); $("file").disabled = b; $("text").textContent = b ? "Sending" : "Take photo"; }
async function call(path, options) {
  let r;
  try { r = await fetch(base + path, options); } catch { throw { message: "Cannot reach the PC. Stay on the same Wi-Fi." }; }
  const body = await r.json().catch(() => ({}));
  if (!r.ok) {
    const d = body.detail;
    throw d && d.problems ? { message: d.problems.join(" "), force: true } : { message: typeof d === "string" ? d : "Something went wrong. Try again." };
  }
  return body;
}
async function send(file, angle, force) {
  if (busy) return;
  if (file.size > 15 * 1024 * 1024) return fail("The photo is larger than 15 MB.", false);
  setBusy(true); $("problem").hidden = true; last = [file, angle];
  const form = new FormData(); form.append("file", file);
  try {
    const missing = show(await call(`/photos/${angle}?force=${force}`, { method: "PUT", body: form }));
    if (missing.length) $("angle").value = missing[0];
  } catch (e) { fail(e.message, e.force); }
  setBusy(false);
}
$("file").onchange = (e) => {
  const f = e.target.files[0], angle = $("angle").value; e.target.value = "";
  if (f && (!taken.includes(angle) || confirm("Replace the photo already taken, and any damage marked on it?"))) send(f, angle, false);
};
$("force").onclick = () => send(...last, true);
call("/state").then((s) => { const m = show(s); if (m.length) $("angle").value = m[0]; }).catch((e) => fail(e.message, false));
</script></html>"""
