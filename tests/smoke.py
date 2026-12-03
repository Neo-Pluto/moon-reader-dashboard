import json, urllib.request, os, uuid
BASE = "http://127.0.0.1:8099"

def req(path, method="GET", data=None, ctype="application/json"):
    r = urllib.request.Request(BASE + path, data=data, method=method)
    if data is not None: r.add_header("Content-Type", ctype)
    with urllib.request.urlopen(r, timeout=30) as resp:
        return resp.status, resp.read(), dict(resp.headers)

def multipart(fields, files):
    b = "----t" + uuid.uuid4().hex
    out = b""
    for k, v in fields.items():
        out += f"--{b}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode()
    for k, (fn, blob) in files.items():
        out += (f"--{b}\r\nContent-Disposition: form-data; name=\"{k}\"; filename=\"{fn}\"\r\n"
                f"Content-Type: application/octet-stream\r\n\r\n").encode() + blob + b"\r\n"
    out += f"--{b}--\r\n".encode()
    return out, f"multipart/form-data; boundary={b}"

books = json.loads(req("/api/books?sort=time")[1])["books"]
bid = books[0]["id"]
png = open(os.path.join(os.path.dirname(__file__), "cover.png"), "rb").read()
body, ct = multipart({}, {"cover": ("c.png", png)})
st, raw, _ = req(f"/api/books/{bid}/cover", "POST", body, ct)
print("cover upload:", st, raw.decode())

cov = json.loads(raw)["cover"]
st, img, hdr = req(cov)
print("cover fetch:", st, len(img), hdr.get("Content-Type"))

mrpro_path = r"D:\BaiduNetdiskDownload\2026-11-24 (iFlytek EBook Cube2).mrpro"
blob = open(mrpro_path, "rb").read()
body, ct = multipart({"device_name": "Cube2"}, {"file": (os.path.basename(mrpro_path), blob)})
st, raw, _ = req("/api/import", "POST", body, ct)
print("import duplicate:", st, raw.decode()[:300])

body, ct = multipart({"device_name": "Cube2", "force": "0"}, {"file": ("note.txt", b"hello")})
try:
    st, raw, _ = req("/api/import", "POST", body, ct)
    print("bad ext:", st, raw.decode()[:200])
except urllib.error.HTTPError as e:
    print("bad ext rejected:", e.code, e.read().decode()[:200])
