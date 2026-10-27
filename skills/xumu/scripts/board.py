#!/usr/bin/env python3
"""本地网页看板：频道档案、创作决策书、素材缩略图墙、风格画廊、镜头进度与确认点，一页看完。

只看和选，不是第二个对话框。写操作只有三种，每一种都转调 director.py，JSON 仍是唯一事实源：
  点风格方向   → director.py update（第 6 格 style_choice）+ confirm --grids 6
  确认某一格   → director.py confirm --grids N
  确认点通过   → director.py gate pass|skip <名> [--note]
改文字仍在对话框说；看板读到的文件变了，刷新页面即可。

  python board.py serve --workspace <工作区> [--edit <edit>] [--port 8765] [--media <媒体目录>]
只监听 127.0.0.1；标准库实现，没有构建步骤。
"""
import argparse
import html
import json
import mimetypes
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, unquote

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
sys.path.insert(0, str(HERE))
import director  # noqa: E402
import style_tools  # noqa: E402

PY = sys.executable


def run_director(*argv):
    """转调 director.py 的命令行，保证和手工操作走同一条路。"""
    res = subprocess.run([PY, str(HERE / 'director.py'), *argv], capture_output=True, text=True, encoding='utf-8', errors='replace')
    return res.returncode == 0, (res.stdout + res.stderr).strip()


def safe_child(root, rel):
    """root 下的相对路径；跳出 root 的一律拒绝。"""
    root = Path(root).resolve()
    target = (root / unquote(rel).lstrip('/')).resolve()
    if root != target and root not in target.parents:
        return None
    return target if target.is_file() else None


# ---------------------------------------------------------------- 状态

def read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


def channel_state(workspace):
    channel = Path(workspace) / 'channel'
    brand = read_json(channel / 'brand.json')
    if brand is None:
        return {'exists': False, 'path': str(channel)}
    series = [read_json(p) for p in sorted((channel / 'series').glob('*.json'))]
    log = (channel / 'changelog.md')
    lines = log.read_text(encoding='utf-8').splitlines()[-15:] if log.exists() else []
    return {'exists': True, 'path': str(channel), 'brand': brand, 'series': [s for s in series if s], 'changelog': lines}


def edit_state(edit, media):
    if not edit:
        return {'exists': False}
    edit = Path(edit)
    doc = read_json(edit / 'director.json')
    state = {'exists': edit.is_dir(), 'path': str(edit), 'director': doc,
             'grids': {k: {'page': v[0], 'title': v[1], 'required': list(v[2]), 'optional': list(v[3])} for k, v in director.GRIDS.items()},
             'mode_text': director.MODE_TEXT, 'gates': director.gate_table(doc) if doc else [],
             'footage_sheet': (edit / 'footage' / 'scan.html').is_file(),
             'decision_md': (edit / '创作决策书.md').is_file()}
    plan = read_json(edit / 'visual-plan.json')
    shots = []
    if plan:
        for s in plan.get('shots', []):
            frame = ''
            for cand in (edit / 'verify' / 'frames' / f'{s.get("id")}.png', edit / 'verify' / 'frames' / f'{s.get("id")}.jpg',
                         edit / 'shots' / str(s.get('id')) / 'still.png'):
                if cand.is_file():
                    frame = str(cand.relative_to(edit)).replace('\\', '/')
                    break
            shots.append({'id': s.get('id'), 'role': s.get('role'), 'route': s.get('route'), 'style': s.get('style', ''),
                          'status': s.get('status'), 'from_frame': s.get('from_frame'), 'duration_frames': s.get('duration_frames'),
                          'purpose': s.get('purpose', ''), 'frame': frame})
    state['plan'] = {'exists': plan is not None, 'fps': (plan or {}).get('timeline', {}).get('fps'), 'shots': shots}
    check = read_json(edit / 'verify' / 'style-check.json')
    state['style_check'] = check
    if doc:
        options = doc['grids'].get('6', {}).get('style_options') or []
        for o in options:
            o['frame_url'] = frame_url(o.get('frame', ''), media)
    return state


def frame_url(frame, media):
    """gallery.frame / style_options.frame → 看板能读到的 URL。"""
    if not frame:
        return ''
    p = Path(frame)
    try:
        if p.is_absolute():
            if media and (Path(media).resolve() in p.resolve().parents):
                return '/media/' + p.resolve().relative_to(Path(media).resolve()).as_posix()
            if SKILL in p.resolve().parents:
                return '/skill/' + p.resolve().relative_to(SKILL).as_posix()
            return ''
    except OSError:
        return ''
    if frame.startswith('assets/'):
        return '/skill/' + frame
    return '/media/' + frame


def gallery_state(media):
    specs = style_tools.all_specs()
    items = []
    for key, s in specs.items():
        if s.get('kind') == 'combo':
            continue
        g = s.get('gallery') or {}
        items.append({'key': key, 'name': s.get('name', key), 'family': s.get('family', ''), 'fits': s.get('fits', ''),
                      'frame_url': frame_url(g.get('frame', ''), media), 'frame_kind': g.get('frame_kind', ''),
                      'palette': s.get('spec', {}).get('palette') or [], 'template': bool(s.get('template')), 'reference': bool(s.get('reference'))})
    return items


def build_state(workspace, edit, media):
    return {'workspace': str(workspace), 'media': str(media) if media else '',
            'channel': channel_state(workspace), 'edit': edit_state(edit, media), 'gallery': gallery_state(media)}


# ---------------------------------------------------------------- 三种写操作

def choose_style(edit, key):
    with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False, encoding='utf-8') as f:
        json.dump({'grids': {'6': {'style_choice': key}}}, f, ensure_ascii=False)
        tmp = f.name
    ok, text = run_director('update', '--edit', str(edit), '--from', tmp)
    Path(tmp).unlink(missing_ok=True)
    if not ok:
        return False, text
    return run_director('confirm', '--edit', str(edit), '--grids', '6')


def confirm_grids(edit, grids):
    ids = ','.join(str(g) for g in grids)
    if not ids:
        return False, '没有要确认的格'
    return run_director('confirm', '--edit', str(edit), '--grids', ids)


def pass_gate(edit, gate, action, note=''):
    if action not in ('pass', 'skip'):
        return False, 'action 只能是 pass 或 skip'
    argv = ['gate', action, gate, '--edit', str(edit)]
    if note:
        argv += ['--note', note]
    return run_director(*argv)


# ---------------------------------------------------------------- 页面

PAGE = r'''<!doctype html><html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>序幕看板</title>
<style>
:root{--bg:#111;--card:#1c1c1c;--line:#2e2e2e;--fg:#eee;--mute:#999;--acc:#5aa9ff;--ok:#3fb950;--warn:#e3b341;--bad:#f85149}
body{margin:0;font-family:system-ui,-apple-system,"Segoe UI",sans-serif;background:var(--bg);color:var(--fg)}
header{display:flex;gap:16px;align-items:center;padding:10px 16px;border-bottom:1px solid var(--line);position:sticky;top:0;background:var(--bg)}
header h1{font-size:16px;margin:0 8px 0 0}nav button{background:none;border:1px solid var(--line);color:var(--fg);padding:6px 12px;border-radius:6px;cursor:pointer}
nav button.on{border-color:var(--acc);color:var(--acc)}main{padding:16px;max-width:1400px;margin:0 auto}
.card{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:12px;margin-bottom:12px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:12px}
figure{margin:0;background:var(--card);border:1px solid var(--line);border-radius:8px;padding:8px}
figure img{width:100%;aspect-ratio:16/9;object-fit:cover;border-radius:4px;display:block;background:#222}
figure .none{aspect-ratio:16/9;display:flex;align-items:center;justify-content:center;color:var(--mute);background:#222;border-radius:4px}
figcaption{font-size:13px;line-height:1.5;margin-top:6px}.pal i{display:inline-block;width:16px;height:10px;margin:4px 2px 0 0;border-radius:2px;border:1px solid #333}
button.act{background:var(--acc);color:#000;border:0;padding:5px 10px;border-radius:5px;cursor:pointer;font-size:13px}
button.act.sec{background:#333;color:var(--fg)}button.act:disabled{opacity:.4;cursor:default}
.tag{display:inline-block;font-size:12px;padding:1px 7px;border-radius:10px;border:1px solid var(--line);color:var(--mute);margin-left:6px}
.tag.ok{color:var(--ok);border-color:var(--ok)}.tag.warn{color:var(--warn);border-color:var(--warn)}.tag.bad{color:var(--bad);border-color:var(--bad)}
.mode{background:#15202b;border-left:3px solid var(--acc);padding:8px 12px;border-radius:6px;margin-bottom:12px}
table{width:100%;border-collapse:collapse;font-size:13px}td,th{text-align:left;padding:6px 8px;border-bottom:1px solid var(--line);vertical-align:top}
pre{white-space:pre-wrap;font-size:12px;color:#ccc;margin:0}.mute{color:var(--mute)}.kv{font-size:13px}.kv b{color:var(--mute);font-weight:500;margin-right:6px}
iframe{width:100%;height:80vh;border:1px solid var(--line);border-radius:8px;background:#000}#msg{position:fixed;bottom:16px;right:16px;background:#222;border:1px solid var(--line);padding:10px 14px;border-radius:8px;max-width:480px;display:none;white-space:pre-wrap;font-size:13px}
input.note{background:#222;color:var(--fg);border:1px solid var(--line);border-radius:5px;padding:5px 8px;width:260px;font-size:13px}
</style>
<header><h1>序幕看板</h1><nav id="nav"></nav><span class="mute" id="paths" style="margin-left:auto;font-size:12px"></span><button class="act sec" onclick="load()">刷新</button></header>
<main id="main">加载中…</main><div id="msg"></div>
<script>
const TABS=[['decision','创作决策书'],['channel','频道档案'],['footage','素材'],['gallery','风格画廊'],['progress','镜头与确认点']];
let S=null,tab=localStorage.getItem('xumu-tab')||'decision';
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
function fmt(v){if(v==null||v===''||(Array.isArray(v)&&!v.length))return '<span class="mute">（待填）</span>';
 if(typeof v==='boolean')return v?'是':'否';if(typeof v!=='object')return esc(v);
 if(Array.isArray(v))return '<ul style="margin:4px 0 0 18px;padding:0">'+v.map(x=>'<li>'+(typeof x==='object'?Object.entries(x).filter(([k,val])=>val!==''&&val!=null&&k!=='frame_url').map(([k,val])=>'<b class="mute">'+esc(k)+'</b> '+esc(typeof val==='object'?JSON.stringify(val):val)).join('，'):esc(x))+'</li>').join('')+'</ul>';
 return Object.entries(v).map(([k,val])=>'<div><b class="mute">'+esc(k)+'</b> '+(typeof val==='object'?fmt(val):esc(val))+'</div>').join('')}
function msg(t,ms=4000){const m=document.getElementById('msg');m.textContent=t;m.style.display='block';clearTimeout(m._t);m._t=setTimeout(()=>m.style.display='none',ms)}
async function load(){S=await (await fetch('/api/state')).json();document.getElementById('paths').textContent=(S.edit.exists?S.edit.path:'（没有打开的项目）');render()}
async function post(url,body){const r=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});const j=await r.json();msg(j.message||(j.ok?'已记录':'失败'));if(j.ok)await load();return j}
function render(){document.getElementById('nav').innerHTML=TABS.map(([k,t])=>'<button class="'+(k===tab?'on':'')+'" onclick="tab=\''+k+'\';localStorage.setItem(\'xumu-tab\',tab);render()">'+t+'</button>').join('');
 const m=document.getElementById('main');m.innerHTML=({decision,channel,footage,gallery,progress})[tab]()}
const statusTag=s=>({proposed:'<span class="tag">建议</span>',confirmed:'<span class="tag ok">已确认</span>',edited:'<span class="tag warn">已改</span>'}[s]||'');
function decision(){const e=S.edit;if(!e.exists||!e.director)return '<div class="card">这个项目还没有创作决策书。在对话框里让序幕 propose，或先建频道档案。</div>';
 const d=e.director;let out='<div class="mode"><b>当前模式</b> '+esc(e.mode_text[d.mode]||d.mode)+'<div class="mute" style="font-size:12px;margin-top:4px">决策书 v'+d.version+(d.confirmed_at?' · 已确认 '+esc(d.confirmed_at):' · 未全部确认')+(d.series?' · 栏目 '+esc(d.series):' · 未归属')+'</div></div>';
 let page='';for(const [gid,meta] of Object.entries(e.grids)){const g=d.grids[gid]||{};if(meta.page!==page){page=meta.page;out+='<h2 style="font-size:15px;margin:16px 0 8px">'+esc(page)+'</h2>'}
  out+='<div class="card"><div style="display:flex;align-items:center;gap:8px"><b>'+gid+'. '+esc(meta.title)+'</b>'+statusTag(g.status)+'<span style="margin-left:auto"></span>'+(g.status==='proposed'?'<button class="act" onclick="post(\'/api/confirm\',{grids:[\''+gid+'\']})">确认这一格</button>':'')+'</div><div class="kv" style="margin-top:8px">';
  if(gid==='6'){const opts=g.style_options||[];out+='<div><b>style_choice</b> '+(g.style_choice?esc(g.style_choice):'<span class="mute">还没点</span>')+'</div>';
   if(opts.length){out+='<div class="grid" style="margin-top:8px">'+opts.map(o=>'<figure>'+(o.frame_url?'<img src="'+esc(o.frame_url)+'">':'<div class="none">无代表帧，现场渲染草稿</div>')+'<figcaption><b>'+esc(o.key)+'</b><br>'+esc(o.diff||'')+'<div style="margin-top:6px"><button class="act" '+(g.style_choice===o.key?'disabled':'')+' onclick="post(\'/api/choose-style\',{key:\''+esc(o.key)+'\'})">'+(g.style_choice===o.key?'已选':'选这个')+'</button></div></figcaption></figure>').join('')+'</div>'}
   for(const f of ['style_notes'])if(g[f])out+='<div><b>'+f+'</b> '+esc(g[f])+'</div>'}
  else for(const f of meta.required.concat(meta.optional)){out+='<div><b>'+esc(f)+(meta.required.includes(f)&&(g[f]==null||g[f]===''||(Array.isArray(g[f])&&!g[f].length))?' <span class="tag bad">必填</span>':'')+'</b> '+fmt(g[f])+'</div>'}
  out+='</div></div>'}
 if(d.reasons&&d.reasons.length)out+='<div class="card"><b>理由记录</b><ul style="margin:6px 0 0 18px;padding:0;font-size:13px">'+d.reasons.map(r=>'<li>'+esc(r)+'</li>').join('')+'</ul></div>';
 return out}
function channel(){const c=S.channel;if(!c.exists)return '<div class="card">还没有频道档案（'+esc(c.path)+'）。在对话框里说「建档」，序幕会问三件事。</div>';
 let out='<div class="card"><b>品牌层</b> <span class="mute">'+esc(c.brand.name||'(未命名)')+'</span><div class="kv" style="margin-top:8px">'+fmt({人像:c.brand.creator,平台:c.brand.platforms,品牌色:c.brand.palette,字体:c.brand.typography,声音:c.brand.voice,禁区:c.brand.forbidden,参考:c.brand.references})+'</div></div>';
 out+='<div class="grid">'+c.series.map(s=>'<div class="card" style="margin:0"><b>'+esc(s.title)+'</b> <span class="mute">'+esc(s.key)+'</span><div class="kv" style="margin-top:6px">'+fmt({描述:s.description,脊梁:s.spine,主风格:s.style&&s.style.main,强度:s.style&&s.style.strength,避开:s.style&&s.style.avoid,时长:s.duration,自由度:s.freedom})+'</div></div>').join('')+'</div>';
 if(c.changelog.length)out+='<div class="card" style="margin-top:12px"><b>最近改动</b><pre style="margin-top:6px">'+esc(c.changelog.join('\n'))+'</pre></div>';return out}
function footage(){const e=S.edit;if(!e.exists)return '<div class="card">没有打开的项目。</div>';if(!e.footage_sheet)return '<div class="card">这个项目还没扫描素材。在对话框里让序幕跑 footage.py scan。</div>';return '<iframe src="/edit/footage/scan.html"></iframe>'}
function gallery(){const fams={};for(const g of S.gallery)(fams[g.family]=fams[g.family]||[]).push(g);const canPick=S.edit.exists&&S.edit.director;
 return Object.keys(fams).sort().map(f=>'<h2 style="font-size:15px;margin:16px 0 8px">'+esc(f)+'</h2><div class="grid">'+fams[f].map(g=>'<figure>'+(g.frame_url?'<img src="'+esc(g.frame_url)+'" loading="lazy">':'<div class="none">暂无代表帧</div>')+'<figcaption><b>'+esc(g.key)+'</b> '+esc(g.name)+(g.frame_kind?'<span class="tag">'+({render:'真帧',concept:'示意',reference:'参考片'}[g.frame_kind]||g.frame_kind)+'</span>':'')+(g.template?'<span class="tag ok">模板</span>':'')+(g.reference?'<span class="tag">参考片</span>':'')+'<br><span class="mute">'+esc(g.fits)+'</span><div class="pal">'+g.palette.map(c=>'<i style="background:'+esc(c)+'"></i>').join('')+'</div>'+(canPick?'<div style="margin-top:6px"><button class="act sec" onclick="post(\'/api/choose-style\',{key:\''+esc(g.key)+'\'})">选为主风格</button></div>':'')+'</figcaption></figure>').join('')+'</div>').join('')}
function progress(){const e=S.edit;if(!e.exists||!e.director)return '<div class="card">没有打开的项目。</div>';const mark={pending:'○',passed:'✓',skipped:'–'};
 let out='<div class="card"><b>确认点</b><table style="margin-top:6px"><tr><th></th><th>确认点</th><th>流程</th><th>本模式</th><th>状态</th><th></th></tr>'+e.gates.map(g=>'<tr><td>'+mark[g.status]+'</td><td>'+esc(g.title)+'<br><span class="mute">'+esc(g.gate)+'</span></td><td>'+esc(g.stage)+'</td><td>'+(g.required?'必过':'<span class="mute">不必</span>')+'</td><td>'+(g.status==='pending'?'<span class="mute">未过</span>':esc(g.status)+' '+esc(g.at)+' '+esc(g.note))+'</td><td>'+(g.status==='pending'?'<button class="act" onclick="post(\'/api/gate\',{gate:\''+g.gate+'\',action:\'pass\',note:this.parentNode.querySelector(\'input\').value})">通过</button> <button class="act sec" onclick="(n=>n?post(\'/api/gate\',{gate:\''+g.gate+'\',action:\'skip\',note:n}):msg(\'跳过要写理由\'))(this.parentNode.querySelector(\'input\').value)">跳过</button> <input class="note" placeholder="备注 / 跳过理由">':'')+'</td></tr>').join('')+'</table></div>';
 const p=e.plan;if(!p.exists)out+='<div class="card">还没有 visual-plan.json。</div>';else{out+='<div class="card"><b>镜头</b> <span class="mute">'+p.shots.length+' 个 · '+(p.fps||'')+' fps</span><div class="grid" style="margin-top:8px">'+p.shots.map(s=>'<figure>'+(s.frame?'<img src="/edit/'+esc(s.frame)+'">':'<div class="none">'+esc(s.route)+'</div>')+'<figcaption><b>'+esc(s.id)+'</b> '+esc(s.role)+' · '+esc(s.route)+(s.style?' · '+esc(s.style):'')+'<span class="tag '+({verified:'ok',rendered:'warn'}[s.status]||'')+'">'+esc(s.status)+'</span><br><span class="mute">帧 '+esc(s.from_frame)+' + '+esc(s.duration_frames)+'</span><br>'+esc(s.purpose)+'</figcaption></figure>').join('')+'</div></div>'}
 const c=e.style_check;if(c)out+='<div class="card"><b>风格合规检查</b> '+(c.ok?'<span class="tag ok">通过</span>':'<span class="tag bad">不通过</span>')+'<div class="kv" style="margin-top:6px">'+(c.errors.length?'<div><b>不通过</b>'+fmt(c.errors)+'</div>':'')+(c.warnings.length?'<div><b>提醒</b>'+fmt(c.warnings)+'</div>':'')+'</div></div>';
 return out}
load();
</script></html>'''


class Handler(BaseHTTPRequestHandler):
    workspace = None
    edit = None
    media = None

    def log_message(self, fmt, *args):  # 安静
        pass

    def send_json(self, data, code=200):
        body = json.dumps(data, ensure_ascii=False).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_file(self, path):
        if path is None:
            self.send_error(404)
            return
        ctype = mimetypes.guess_type(str(path))[0] or 'application/octet-stream'
        data = path.read_bytes()
        self.send_response(200)
        self.send_header('Content-Type', ctype + ('; charset=utf-8' if ctype.startswith('text/') else ''))
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        url = urlparse(self.path)
        if url.path == '/favicon.ico':
            self.send_error(404)
        elif url.path in ('/', '/index.html') or not url.path.startswith(('/api/', '/media/', '/skill/', '/edit/')):
            # 根、/index.html、以及 /decision 这类页名都回主页，页名由前端按 hash / 路径切换
            body = PAGE.encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif url.path == '/api/state':
            self.send_json(build_state(self.workspace, self.edit, self.media))
        elif url.path.startswith('/media/') and self.media:
            self.send_file(safe_child(self.media, url.path[len('/media/'):]))
        elif url.path.startswith('/skill/'):
            self.send_file(safe_child(SKILL, url.path[len('/skill/'):]))
        elif url.path.startswith('/edit/') and self.edit:
            self.send_file(safe_child(self.edit, url.path[len('/edit/'):]))
        else:
            self.send_error(404)

    def do_POST(self):
        url = urlparse(self.path)
        length = int(self.headers.get('Content-Length') or 0)
        try:
            body = json.loads(self.rfile.read(length) or b'{}')
        except ValueError:
            self.send_json({'ok': False, 'message': '不是 JSON'}, 400)
            return
        if not self.edit:
            self.send_json({'ok': False, 'message': '没有打开的项目'}, 400)
            return
        if url.path == '/api/choose-style':
            ok, text = choose_style(self.edit, str(body.get('key', '')).strip())
        elif url.path == '/api/confirm':
            ok, text = confirm_grids(self.edit, body.get('grids') or [])
        elif url.path == '/api/gate':
            ok, text = pass_gate(self.edit, str(body.get('gate', '')), str(body.get('action', 'pass')), str(body.get('note', '') or ''))
        else:
            self.send_json({'ok': False, 'message': '未知操作'}, 404)
            return
        self.send_json({'ok': ok, 'message': text}, 200 if ok else 400)


def make_server(workspace, edit, media, port=8765, host='127.0.0.1'):
    handler = type('BoardHandler', (Handler,), {'workspace': Path(workspace), 'edit': Path(edit) if edit else None,
                                               'media': Path(media) if media else None})
    return ThreadingHTTPServer((host, port), handler)


def cmd_serve(args):
    media = None
    try:
        media = style_tools.media_root(args.media)
    except SystemExit:
        pass
    server = make_server(args.workspace, args.edit, media, args.port)
    url = f'http://127.0.0.1:{server.server_address[1]}/'
    print(f'序幕看板：{url}' + (f'  项目 {args.edit}' if args.edit else '  （没有打开项目，只看频道与画廊）'), flush=True)
    print('只监听本机；Ctrl+C 停止。', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


def main(argv=None):
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('serve')
    p.add_argument('--workspace', required=True, help='含 channel/ 的工作区')
    p.add_argument('--edit', help='本片的 edit 目录')
    p.add_argument('--port', type=int, default=8765)
    p.add_argument('--media', help='媒体目录，默认按 learning.media_root')
    p.set_defaults(func=cmd_serve)
    args = parser.parse_args(argv)
    args.func(args)


if __name__ == '__main__':
    main()
