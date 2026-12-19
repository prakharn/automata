"""Local hardware inventory, live model selection and resumable single-file downloads."""
import concurrent.futures
import csv
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shlex
import shutil
import subprocess
import threading
import time
import urllib.parse
import urllib.request

GIB = 1024 ** 3
HUB = "https://huggingface.co"
ENGINES = {
    "basalt": ("Basalt-Ada", "basalt", "https://github.com/KurrynDev13/Basalt-Ada/releases"),
    "strata": ("Strata", "strata", "https://github.com/Niko1221/Strata/releases"),
    "gguf": ("llama.cpp", "llama-server", "https://github.com/ggml-org/llama.cpp/releases"),
}


def run(*args):
    try:
        return subprocess.check_output(args, text=True, stderr=subprocess.DEVNULL, timeout=4).strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def hardware():
    cpu, ram, avx = platform.processor(), 0, False
    system = platform.system()
    if system == "Linux":
        info = Path("/proc/cpuinfo").read_text()
        cpu = next((x.split(":", 1)[1].strip() for x in info.splitlines() if x.startswith("model name")), cpu)
        avx = " avx2 " in info
        ram = int(Path("/proc/meminfo").read_text().split()[1]) * 1024
    elif system == "Darwin":
        ram = int(run("sysctl", "-n", "hw.memsize") or 0)
        cpu = run("sysctl", "-n", "machdep.cpu.brand_string") or cpu
    elif system == "Windows":
        ram = int(run("powershell.exe", "-NoProfile", "-Command",
                      "(Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory") or 0)
        import ctypes
        avx = bool(ctypes.windll.kernel32.IsProcessorFeaturePresent(40))
    devices = []
    rows = run("nvidia-smi", "--query-gpu=name,memory.total,compute_cap,driver_version",
               "--format=csv,noheader,nounits")
    for row in csv.reader(rows.splitlines(), skipinitialspace=True):
        try:
            name, mib, cap, driver = row
            devices.append(dict(name=name, memory=int(mib)*1024**2, cap=cap, driver=driver))
        except ValueError:
            continue
    for path in Path("/sys/class/drm").glob("card[0-9]*/device/mem_info_vram_total"):
        try:
            devices.append(dict(name=path.parent.parent.name + " (DRM)", memory=int(path.read_text()), cap="", driver=""))
        except (OSError, ValueError):
            continue
    return dict(cpu=cpu or platform.machine(), system=system, ram=ram, devices=devices, avx=avx)


def engines(hw):
    ada = any(g["cap"] == "8.9" and int(g["driver"].split(".")[0] or 0) >= 580
              for g in hw["devices"] if g["driver"].split(".")[0].isdigit())
    x64 = platform.machine().lower() in ("amd64", "x86_64")
    basalt = ada and x64 and hw["avx"] and hw["system"] in ("Windows", "Linux")
    strata = x64 and hw["system"] in ("Windows", "Linux") and any(g["cap"] for g in hw["devices"])
    options = []
    for key, (label, exe, url) in ENGINES.items():
        candidates = [Path.home()/".local/bin"/exe]
        if key == "basalt":
            candidates.insert(0, Path.home()/"strata-tune/basalt-ada/bin/basalt")
        binary = next((str(f) for f in candidates if f.is_file() and os.access(f, os.X_OK)), shutil.which(exe))
        compatible = {"basalt": basalt, "strata": strata, "gguf": True}[key]
        reason = {
            "basalt": ("Ada GPU and AVX2 detected. Offloads experts to RAM. Check CUDA 13 and pack compatibility."
                       if basalt else "Needs an Ada GPU (8.9), driver 580+, x64 and AVX2 on Linux or Windows."),
            "strata": ("NVIDIA detected. Strata can split supported models across RAM and VRAM. Verify with its launch plan."
                       if strata else "Hardware support unconfirmed. Check the Strata release for your machine."),
            "gguf": "Broad GGUF support with CPU fallback. GPU acceleration depends on the build.",
        }[key]
        options.append(dict(key=key, label=label, binary=binary, url=url, compatible=compatible, reason=reason))
    return sorted(options, key=lambda o: (not o["compatible"], not o["binary"]))


def metadata(path):
    req = urllib.request.Request(HUB + "/api/models" + path, headers={"User-Agent":"Automata-Model-Manager/1"})
    with urllib.request.urlopen(req, timeout=9) as response:
        return json.loads(response.read(12*1024*1024))


def files(repo, engine):
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo) or ".." in repo:
        return []
    data = metadata("/"+repo+"?blobs=true")
    sha = data.get("sha","")
    if not re.fullmatch("[a-f0-9]{40}", sha) or data.get("gated") or data.get("private"):
        return []
    result = []
    for f in data.get("siblings", []):
        name = f["rfilename"]
        size = f.get("size") or 0
        digest = (f.get("lfs") or {}).get("sha256","")
        if (not name.lower().endswith("."+engine) or size < 100_000_000 or
                not re.fullmatch(r"[\w./ +()-]+", name) or ".." in name or name.startswith("/") or
                re.search(r"mmproj|projector|draft|embed|rerank|-\d+-of-\d+|vision.encoder", name, re.I) or
                not re.fullmatch("[a-f0-9]{64}", digest)):
            continue
        result.append(dict(repo=repo, name=name, size=size, sha=sha, digest=digest, engine=engine,
                           # One repository can contain both dense and expert models.
                           moe=bool(re.search(r"(?:[-_. ]a[0-9.]+b|[-_. ]moe\b|\d+x\d+b)",name,re.I))
                           or ("moe" in data.get("tags",[]) and not re.search(r"\d+b\b",name,re.I)),
                           downloads=data.get("downloads") or 0, license=next((t[8:] for t in data.get("tags",[])
                                                                          if t.startswith("license:")), "See model card")))
    return result


def catalog(engine, query):
    params = dict(filter=engine, sort="downloads", limit=18)
    if query:
        params["search"] = query
    elif engine == "gguf":
        params["pipeline_tag"] = "text-generation"
    repos = metadata("?"+urllib.parse.urlencode(params))
    results, failures = [], 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        tasks = [pool.submit(files, r["id"], engine) for r in repos if not r.get("gated") and not r.get("private")]
        for task in tasks:
            try:
                results.extend(task.result())
            except (OSError, ValueError, KeyError):
                failures += 1
    if failures and not results:
        raise ValueError("Could not fetch file details. Try refreshing later.")
    return results


def rank(rows, hw, free, mode):
    ram = hw["ram"]
    gpu = max((g["memory"] for g in hw["devices"]), default=0)
    fast = max(0, gpu - 2*GIB)
    budget = int(ram*.74 + fast*.85)
    target = fast if mode == "speed" and fast else budget * (.45 if mode == "speed" else .82)
    def fits_memory(f):
        if f["engine"] == "basalt" and f["size"] > fast and not f.get("moe"):
            return False
        return bool(ram and f["size"] <= budget)

    def room(f):
        return f["size"]-f.get("partial",0) <= free-GIB

    def score(f):
        size = f["size"]
        fits = fits_memory(f)
        space = room(f)
        penalty = .16 if re.search(r"iq[12]|q[12]_|bf16|fp16", f["name"], re.I) else 0
        return (not (space and fits), not space, abs(size-target)/max(target,1)+penalty, -f["downloads"])
    by_repo = {}
    for row in sorted(rows, key=score):
        f = row.copy()
        f.update(space=room(f), fits=fits_memory(f),
                 tier="GPU-sized" if f["size"] <= fast else "Hybrid" if gpu else "System RAM")
        by_repo.setdefault(f["repo"], []).append(f)
    ordered = [group[i] for i in range(max(map(len,by_repo.values()),default=0))
               for group in by_repo.values() if len(group)>i]
    return sorted(ordered,key=lambda f: (not (f["fits"] and f["space"]),not f["space"]))[:60]


def launch(engine, binary, path):
    args = {"basalt":["serve","--model",str(path),"--host","127.0.0.1","--port","8091"],
            "strata":["launch","--model-path",str(path),"--access","local","--port","8091"],
            "gguf":["-m",str(path),"--host","127.0.0.1","--port","8091"]}[engine]
    command = [binary or ENGINES[engine][1], *args]
    return subprocess.list2cmdline(command) if os.name == "nt" else shlex.join(command)


class Manager:
    def __init__(self, root=None):
        self.root = root or Path.home()/"models"/"Automata"
        self.lock = threading.RLock()
        self.cache = {}
        self.job = {}
        self.stop = threading.Event()
        self.hw = None

    def free(self):
        return shutil.disk_usage(next(p for p in (self.root,*self.root.parents) if p.exists())).free

    def inventory(self):
        self.hw = hardware()
        options = engines(self.hw)
        local = []
        for option in options:
            key = option["key"]
            for folder, pattern in [(self.root.parent,"*."+key),(self.root,"*/*."+key)]:
                for path in folder.glob(pattern):
                    if path.is_file():
                        local.append(dict(name=path.name, size=path.stat().st_size, engine=key,
                                          command=launch(key,option["binary"],path), path=str(path)))
        return dict(hw=self.hw, engines=options, local=local, folder=str(self.root), free=self.free(), job=self.status())

    def search(self, engine, query, mode, refresh=False):
        if not isinstance(engine,str) or engine not in ENGINES or not isinstance(query,str) or len(query)>100:
            raise ValueError("Choose an engine and a shorter search.")
        key = (engine, query.strip())
        with self.lock:
            stamp, rows = self.cache.get(key,(0,None))
        stale = False
        if rows is None or refresh or time.time()-stamp>3600:
            try:
                rows = catalog(*key)
            except (OSError, ValueError):
                if rows is None:
                    raise ValueError("Hugging Face is unavailable. Check connectivity and try again.") from None
                stale = True
            else:
                with self.lock:
                    if len(self.cache)>=16:
                        self.cache.pop(next(iter(self.cache)))
                    stamp = time.time()
                    self.cache[key]=(stamp,rows)
        candidates = []
        for row in rows:
            partial = self.root/row["digest"][:16]/"download.part"
            try:
                count = partial.stat().st_size
            except FileNotFoundError:
                count = 0
            candidates.append(dict(row, partial=count))
        return dict(items=rank(candidates,self.hw or hardware(),self.free(),mode), stale=stale, updated=stamp)

    def status(self):
        with self.lock:
            return self.job.copy()

    def start(self, digest):
        with self.lock:
            if self.job.get("active"):
                raise ValueError("Pause the current download first.")
            f = next((f for _,rows in self.cache.values() for f in rows if f["digest"]==digest),None)
            if not f and self.job.get("digest") == digest and digest:
                f = {k:v for k,v in self.job.items() if k not in ("active","state","done")}
            if not f:
                raise ValueError("Refresh the catalog and select the file again.")
            folder = self.root/f["digest"][:16]
            folder.mkdir(parents=True,exist_ok=True)
            path = folder/Path(f["name"]).name
            part = folder/"download.part"
            if path.exists() or path.is_symlink() or part.is_symlink() or folder.is_symlink():
                raise ValueError("Already present or unsafe destination. Check local models.")
            done = part.stat().st_size if part.exists() else 0
            if self.free() < f["size"]-done+GIB:
                raise ValueError("Insufficient space. Leave at least 1 GiB free.")
            self.stop.clear()
            self.job = dict(active=True,state="Downloading",done=done,**f)
            threading.Thread(target=self.transfer,args=(f,path,part),daemon=True).start()
            return self.status()

    def transfer(self, f, path, part):
        url = HUB+"/"+f["repo"]+"/resolve/"+f["sha"]+"/"+urllib.parse.quote(f["name"])
        state = "Paused"
        try:
            offset = self.status()["done"]
            if offset < f["size"]:
                req = urllib.request.Request(url, headers={"Range":f"bytes={offset}-"} if offset else {})
                with urllib.request.urlopen(req,timeout=30) as response:
                    if response.status == 200:
                        offset = 0
                    elif response.status != 206 or not response.headers.get("Content-Range","").startswith(f"bytes {offset}-"):
                        raise ValueError("Server returned an invalid range.")
                    with part.open("ab" if offset else "wb") as out:
                        while not self.stop.is_set():
                            chunk = response.read(1024**2)
                            if not chunk:
                                break
                            offset += len(chunk)
                            if offset > f["size"]:
                                raise ValueError("Unexpected download length.")
                            out.write(chunk)
                            with self.lock:
                                self.job["done"] = offset
            if self.stop.is_set():
                return
            if offset != f["size"]:
                raise ValueError("Incomplete file. Resume to continue.")
            with self.lock:
                self.job["state"] = "Verifying SHA-256"
            sha = hashlib.sha256()
            with part.open("rb") as src:
                for chunk in iter(lambda:src.read(4*1024**2),b""):
                    if self.stop.is_set():
                        return
                    sha.update(chunk)
            if sha.hexdigest() != f["digest"]:
                part.unlink()
                raise ValueError("Checksum failed. Retry to download a fresh copy.")
            os.link(part,path)
            part.unlink()
            state = "Installed"
        except (OSError,ValueError) as exc:
            state = str(exc) if isinstance(exc,ValueError) else "Transfer failed. Check the network and disk, then retry."
        finally:
            with self.lock:
                self.job.update(state=state,active=False)
