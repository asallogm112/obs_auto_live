import os
import json
import random
from flask import Flask, render_template_string, request, jsonify, send_file
from obswebsocket import obsws, requests
from multiprocessing import Process

app = Flask(__name__)

OBS_HOST = "localhost"
OBS_PORT = 4455
OBS_PASSWORD = ""
DB_FILE = "playlist_db.json"
MEDIA_DIR = "/Users/chen/Downloads"

PLAY_MODE = "order"

def load_data():
    if os.path.exists(DB_FILE):
        try:
            with open(DB_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            pass
    return []

def save_data(playlist):
    with open(DB_FILE, 'w', encoding='utf-8') as f:
        json.dump(playlist, f, ensure_ascii=False, indent=4)

playlist_memory = load_data()

def get_obs_client():
    return obsws(OBS_HOST, OBS_PORT, OBS_PASSWORD)

def call_obs(payload):
    try:
        ws = get_obs_client()
        ws.connect()
        res = ws.call(payload)
        ws.disconnect()
        return res
    except:
        return None

def add_to_obs_task(file_path, scene_name):
    try:
        ws = get_obs_client()
        ws.connect()
        ws.call(requests.CreateScene(sceneName=scene_name))
        ws.call(requests.CreateInput(
            sceneName=scene_name,
            inputName=f"SRC_{scene_name}",
            inputKind="ffmpeg_source",
            inputSettings={
                "local_file": file_path,
                "looping": False,
                "restart_on_activate": True,
                "close_when_inactive": False
            }
        ))
        ws.disconnect()
    except Exception as e:
        print("添加OBS场景失败:", e)

HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <title>OBS 播控系统</title>
    <style>
        * { box-sizing: border-box; margin: 0; padding: 0; }
        body {
            font-family: -apple-system, sans-serif;
            background-color: #f0f2f5;
            display: flex; justify-content: center;
            height: 100vh;
            padding: 0;
        }
        /* 核心：外层全屏Flex，左右布局 */
        .main-container {
            width: 95%;
            max-width: 1400px;
            display: flex;
            gap: 24px;
            height: 100vh;
            padding: 20px 0;
        }
        /* 左侧固定：不压缩、不滚动 */
        .left-panel {
            width: 420px;
            flex: none;
            flex-shrink: 0;
            display: flex;
            flex-direction: column;
            gap: 12px;
            overflow: hidden;
        }
        /* 右侧独立滚动：占满剩余空间，内容超出滚动 */
        .right-panel {
            flex: 1;
            min-width: 0;
            overflow-y: auto;
            padding-right: 8px;
        }
        .card {
            background: #fff; padding: 16px 20px; border-radius: 12px;
            box-shadow: 0 4px 15px rgba(0,0,0,0.06);
        }
        .video-box {
            width: 100%; background: #000; border-radius: 8px;
            aspect-ratio: 16/9; position: relative; display: flex;
            align-items: center; justify-content: center; overflow: hidden;
        }
        #music-icon { display: none; width: 60px; height: 60px; fill: #ff4d4f; position: absolute; z-index: 1; }
        video { width: 100%; height: 100%; z-index: 2; object-fit: contain; }
        
        .progress-container { margin-top: 10px; background: #eee; height: 6px; border-radius: 3px; cursor: pointer; }
        #progress-fill { height: 100%; background: #ff4d4f; width: 0%; border-radius: 3px; transition: width 0.1s linear; }

        .play-control {
            margin-top: 12px;
            display: flex;
            align-items: center;
            gap: 10px;
        }
        .play-btn {
            width: 36px; height: 36px; border-radius: 50%;
            background: #ff4d4f; color: white; border: none;
            font-size: 16px; cursor: pointer;
            display: flex; align-items: center; justify-content: center;
            flex-shrink: 0;
        }
        .play-btn:hover { opacity: 0.9; }
        .progress-wrapper { flex: 1; }

        .btn-black { width: 120px; height: 40px; background: #000; color: #fff; border: none; border-radius: 6px; cursor: pointer; font-weight: bold; }
        .input-main { width: 100%; padding: 12px; border: 1px solid #ddd; border-radius: 6px; outline: none; margin-top: 10px; }
        .btn-green { width: 100%; padding: 12px; background: #28a745; color: #fff; border: none; border-radius: 6px; cursor: pointer; font-weight: bold; margin-top: 10px; }

        table { width: 100%; border-collapse: collapse; }
        th { text-align: left; padding: 12px; color: #666; font-size: 13px; border-bottom: 2px solid #f0f2f5; }
        td { padding: 12px 10px; border-bottom: 1px solid #eee; vertical-align: top; }

        .col-play { width: 90px; }
        .col-note { flex: 1; min-width: 0; } 
        .col-key { width: 60px; padding-right: 8px !important;}
        .col-manage { width: 160px; text-align: right; padding-left: 0 !important;}

        .flex-cell { display: flex; align-items: flex-start; gap: 8px; }
        .flex-cell.right { justify-content: flex-end; }
        
        .badge { display: none; }

        .note-text {
            font-weight:500; padding:8px 0; cursor:default;
            display:flex; align-items:center; justify-content:space-between;
        }
        .edit-pen {
            width:18px; height:18px; cursor:pointer;
            display:flex; align-items:center; justify-content:center;
            flex-shrink:0; margin-left:8px;
        }
        .edit-pen svg { fill: #999; transition: fill 0.2s; }
        .edit-pen:hover svg { fill: #ff4d4f; }
        .note-edit {
            width:100%; border:1px solid #ff4d4f; background:#fff;
            padding:8px; border-radius:4px; font-weight:500;
            outline:none;
        }

        .desc-wrapper {
            margin-top: 8px;
            padding-top: 8px;
            border-top: 1px dashed #eee;
        }
        .desc-text {
            font-size: 13px;
            color: #555;
            line-height: 1.5;
            max-height: 4.5em;
            overflow: hidden;
            word-break: break-word;
            display: flex;
            justify-content: space-between;
            align-items: flex-start;
        }
        .desc-text.expanded {
            max-height: none;
        }
        .desc-edit {
            width: 100%;
            min-height: 60px;
            border: 1px solid #ff4d4f;
            border-radius: 4px;
            padding: 6px;
            outline: none;
            resize: vertical;
            font-size: 13px;
        }
        .more-btn {
            font-size: 12px;
            color: #007bff;
            cursor: pointer;
            margin-top: 4px;
            display: block;
        }

        tr.active { background: #fff1f1 !important; }
        .btn-sm { padding: 6px 10px; border-radius: 4px; border: none; cursor: pointer; font-size: 11px; font-weight: bold; transition: 0.2s; }
        .btn-play { background: #ff4d4f; color: #fff; min-width: 32px; }
        .btn-obs-add { background: #007bff; color: #fff; }
        .btn-obs-del { background: #dc3545; color: #fff; }
        .btn-sm:hover { opacity: 0.8; transform: translateY(-1px); }
        .key-input { width: 40px; text-align: center; border: 1px solid #ccc; border-radius: 4px; padding: 4px 0; font-size: 11px; cursor: pointer; background: #fff; font-weight: bold; }
        
        #obs-status { font-size: 12px; color: #888; display: flex; align-items: center; cursor: pointer; padding: 4px 8px; border-radius: 4px; transition: 0.2s; }
        #obs-status:hover { background: #f0f0f0; }
        .status-dot { display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 6px; }
        .online { background: #28a745; box-shadow: 0 0 5px rgba(40,167,69,0.5); }
        .offline { background: #dc3545; }

        .mode-btn-group {
            margin-top:10px;
            display:flex;
            gap:8px;
        }
        .mode-btn {
            flex:1;
            padding:8px 0;
            border-radius:6px;
            border:none;
            cursor:pointer;
            font-weight:bold;
            font-size:12px;
        }
        .mode-normal { background:#eee; color:#333; }
        .mode-active { background:#ff4d4f; color:#fff; }
    </style>
</head>
<body>
    <div class="main-container">
        <div class="left-panel">
            <div class="card">
                <div id="playing-title" style="font-size:13px; font-weight:bold; margin-bottom:8px; color:#333;">准备就绪</div>
                <div class="video-box">
                    <svg id="music-icon" viewBox="0 0 24 24"><path d="M12 3v10.55c-.59-.34-1.27-.55-2-.55-2.21 0-4 1.79-4 4s1.79 4 4 4 4-1.79 4-4V7h4V3h-6z" /></svg>
                    <video id="v-player"></video>
                </div>

                <div class="play-control">
                    <button class="play-btn" id="playPauseBtn" onclick="togglePlay()">▶</button>
                    <div class="progress-wrapper">
                        <div class="progress-container" id="p-container">
                            <div id="progress-fill"></div>
                        </div>
                    </div>
                </div>

                <div style="display:flex; justify-content:space-between; font-size:12px; color:#888; margin-top:6px;">
                    <span id="cur-time">00:00</span>
                    <span id="total-time">00:00</span>
                </div>

                <div class="mode-btn-group">
                    <button class="mode-btn mode-active" id="btnOrder" onclick="setPlayMode('order')">顺序播放</button>
                    <button class="mode-btn mode-normal" id="btnRandom" onclick="setPlayMode('random')">随机播放</button>
                </div>
            </div>

            <div class="card">
                <div style="display:flex; align-items:center; gap:12px;">
                    <button id="sel-btn" class="btn-black" onclick="selectFile()">选择文件</button>
                    <span id="file-label" style="font-size:12px; color:#999; flex:1; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">未选择</span>
                </div>
                <input type="text" id="note-in" class="input-main" placeholder="备注 (对应 OBS 场景名)">
                <button class="btn-green" onclick="confirmAdd()">添加到列表</button>
            </div>
        </div>

        <div class="right-panel card">
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:15px;">
                <h3 style="font-size:1.1rem; color: #1a1a1a;">播放列表</h3>
                <div id="obs-status" onclick="fetchObsScenes()">
                    <span class="status-dot offline" id="dot"></span>
                    <span id="status-text">OBS 未连接</span>
                    <span style="margin-left:8px; font-size:10px; color:#bbb;">(点击刷新)</span>
                </div>
            </div>
            <table>
                <thead>
                    <tr>
                        <th class="col-play">播放</th>
                        <th class="col-note">备注信息 & 描述</th>
                        <th class="col-key">按键</th>
                        <th class="col-manage" style="text-align: right;">管理与同步</th>
                    </tr>
                </thead>
                <tbody id="list-body"></tbody>
            </table>
        </div>
    </div>

    <script>
        let playlist = [];
        let curIdx = -1;
        let tempFileName = "";
        let obsScenes = [];
        let playMode = "order";

        const player = document.getElementById('v-player');
        const pFill = document.getElementById('progress-fill');
        const mIcon = document.getElementById('music-icon');
        const playPauseBtn = document.getElementById('playPauseBtn');

        window.addEventListener('DOMContentLoaded', async () => {
            const res = await fetch('/api/init');
            playlist = await res.json();
            await fetchObsScenes();
        });

        function setPlayMode(mode){
            playMode = mode;
            if(mode === 'order'){
                document.getElementById('btnOrder').className = "mode-btn mode-active";
                document.getElementById('btnRandom').className = "mode-btn mode-normal";
            }else{
                document.getElementById('btnRandom').className = "mode-btn mode-active";
                document.getElementById('btnOrder').className = "mode-btn mode-normal";
            }
        }

        function togglePlay() {
            if (!player.src) return;
            player.paused ? player.play() : player.pause();
        }

        player.onplay = () => playPauseBtn.innerHTML = "⏸";
        player.onpause = () => playPauseBtn.innerHTML = "▶";
        
        player.onended = () => {
            playPauseBtn.innerHTML = "▶";
            if(playlist.length === 0) return;
            if(playMode === 'order'){
                let nextIdx = curIdx + 1;
                if(nextIdx >= playlist.length) nextIdx = 0;
                play(nextIdx);
            }else{
                let rndIdx;
                do{
                    rndIdx = Math.floor(Math.random() * playlist.length);
                }while(rndIdx === curIdx && playlist.length > 1);
                play(rndIdx);
            }
        };

        async function fetchObsScenes() {
            try {
                const res = await fetch('/api/obs_scenes');
                const data = await res.json();
                obsScenes = data.scenes || [];
                data.connected ? 
                (document.getElementById('dot').className="status-dot online", document.getElementById('status-text').innerText="OBS 已连接") :
                (document.getElementById('dot').className="status-dot offline", document.getElementById('status-text').innerText="OBS 未连接");
                render();
            } catch(e) {}
        }

        async function selectFile() {
            const fileInput = document.createElement('input');
            fileInput.type = 'file';
            fileInput.accept = "video/*,audio/*";
            fileInput.onchange = async (e) => {
                const file = e.target.files[0];
                if(!file) return;
                tempFileName = file.name;
                document.getElementById('file-label').innerText = file.name;
                let baseName = file.name.lastIndexOf('.') > 0 ? file.name.slice(0, file.name.lastIndexOf('.')) : file.name;
                document.getElementById('note-in').value = baseName;
            };
            fileInput.click();
        }

        async function confirmAdd() {
            if(!tempFileName) return alert("请先选择文件");
            const note = document.getElementById('note-in').value || "未命名";
            const res = await fetch('/api/add', {
                method:'POST',
                headers:{'Content-Type':'application/json'},
                body:JSON.stringify({"fname":tempFileName,"note":note})
            });
            playlist = await res.json();
            tempFileName = "";
            document.getElementById('file-label').innerText = "未选择";
            document.getElementById('note-in').value = "";
            await fetchObsScenes();
        }

        function render() {
            const body = document.getElementById('list-body');
            body.innerHTML = playlist.map((it,i)=>`
                <tr class="${i===curIdx?'active':''}">
                    <td><div class="flex-cell"><button class="btn-sm btn-play" onclick="play(${i})">▶</button></div></td>
                    <td>
                        <div class="note-view" data-idx="${i}">
                            <div class="note-text">${it.note}
                                <div class="edit-pen" onclick="startEdit(${i},'note')">
                                    <svg viewBox="0 0 24 24" width="18" height="18"><path d="M3 17.25V21h3.75L17.81 9.94l-3.75-3.75L3 17.25z"/></svg>
                                </div>
                            </div>
                            <input class="note-edit" type="text" value="${it.note}" style="display:none;" 
                                onblur="saveEdit(${i},'note',this)" 
                                onkeydown="if(event.key==='Enter')saveEdit(${i},'note',this)">
                        </div>

                        <div class="desc-wrapper">
                            <div class="desc-view" data-idx="${i}">
                                <div class="desc-text ${it.desc_expanded ? 'expanded' : ''}" id="desc-${i}">
                                    ${it.desc || '暂无描述'}
                                    <div class="edit-pen" onclick="startEdit(${i},'desc')">
                                        <svg viewBox="0 0 24 24" width="16" height="16"><path d="M3 17.25V21h3.75L17.81 9.94l-3.75-3.75L3 17.25z"/></svg>
                                    </div>
                                </div>
                                ${(it.desc||'').length > 30 ? `<div class="more-btn" id="more-${i}" onclick="toggleDesc(${i})">${it.desc_expanded ? '收起' : '更多'}</div>` : ''}
                                <textarea class="desc-edit" style="display:none;" onblur="saveEdit(${i},'desc',this)">${it.desc || ''}</textarea>
                            </div>
                        </div>
                    </td>
                    <td><div class="key-input" onclick="setKey(${i},this)">${it.key}</div></td>
                    <td class="col-manage">
                        <div class="flex-cell right">
                            ${obsScenes.includes(it.note)
                                ?`<button class="btn-sm btn-obs-del" onclick="removeFromObs(${i})">删除场景</button>`
                                :`<button class="btn-sm btn-obs-add" onclick="syncToObs(${i})">添加场景</button>`}
                            <button class="btn-sm" style="background:#eee" onclick="replace(${i})">换</button>
                            <button class="btn-sm" style="background:#fff0f0;color:#ff4d4f" onclick="del(${i})">删</button>
                        </div>
                    </td>
                </tr>
            `).join('');
        }

        function startEdit(i, type){
            const view = document.querySelector(`.${type}-view[data-idx="${i}"]`);
            const text = view.querySelector(`.${type}-text`);
            const input = view.querySelector(`.${type}-edit`);
            text.style.display = 'none';
            input.style.display = 'block';
            input.focus();
        }

        function toggleDesc(i){
            const item = playlist[i];
            item.desc_expanded = !item.desc_expanded;
            
            const el = document.getElementById(`desc-${i}`);
            const btn = document.getElementById(`more-${i}`);
            
            el.classList.toggle('expanded', item.desc_expanded);
            btn.textContent = item.desc_expanded ? '收起' : '更多';
            
            updateItem(i, { desc_expanded: item.desc_expanded });
        }

        async function saveEdit(i, type, inp){
            const val = inp.value.trim();
            await updateItem(i, {[type]: val});
        }

        async function updateItem(i,chg){
            const res = await fetch('/api/update',{
                method:'POST',
                headers:{'Content-Type':'application/json'},
                body:JSON.stringify({index:i,changes:chg})
            });
            playlist = await res.json();
            render();
        }

        async function syncToObs(i){
            const it = playlist[i];
            await fetch('/api/obs_create_manual', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ fname: it.fname, scene: it.note })
            });
            setTimeout(fetchObsScenes, 800);
        }

        async function removeFromObs(i){
            const it = playlist[i];
            await fetch('/api/obs_del',{
                method:'POST',
                headers:{'Content-Type':'application/json'},
                body:JSON.stringify({scene:it.note})
            });
            setTimeout(fetchObsScenes,800);
        }

        function play(i){
            curIdx = i;
            const it = playlist[i];
            mIcon.style.display = it.type==='audio'?'block':'none';
            player.style.opacity = it.type==='audio'?'0':'1';

            player.src = `/media/${encodeURIComponent(it.fname)}`;
            document.getElementById('playing-title').innerText = "当前播放: "+it.note;
            render();

            player.load();
            player.oncanplay = ()=>player.play();

            if(it.type==='video'){
                fetch('/api/obs_switch',{
                    method:'POST',
                    headers:{'Content-Type':'application/json'},
                    body:JSON.stringify({scene:it.note})
                });
            }else{
                fetch('/api/obs_stop');
            }
        }

        async function del(i){
            if(!confirm('确定删除?'))return;
            const res = await fetch('/api/del',{
                method:'POST',
                headers:{'Content-Type':'application/json'},
                body:JSON.stringify({index:i})
            });
            playlist = await res.json();
            if(curIdx===i){player.pause();player.src="";curIdx=-1;mIcon.style.display='none';playPauseBtn.innerHTML="▶";}
            await fetchObsScenes();
        }

        player.ontimeupdate = ()=>{
            if(!player.duration)return;
            let p = player.currentTime/player.duration*100;
            pFill.style.width = p+"%";
            document.getElementById('cur-time').innerText = fmt(player.currentTime);
            document.getElementById('total-time').innerText = fmt(player.duration);
        };
        const fmt = s=>`${Math.floor(s/60).toString().padStart(2,'0')}:${Math.floor(s%60).toString().padStart(2,'0')}`;

        function setKey(i,el){
            el.innerText="...";
            const handler = e=>{
                e.preventDefault();
                updateItem(i,{key:e.key.toUpperCase()});
                window.removeEventListener('keydown',handler);
            };
            window.addEventListener('keydown',handler);
        }

        window.addEventListener('keydown',e=>{
            if(e.target.tagName==='INPUT')return;
            let idx = playlist.findIndex(x=>x.key===e.key.toUpperCase());
            if(idx>-1)play(idx);
        });

        async function replace(i){
            const inp = document.createElement('input');
            inp.type='file';
            inp.accept="video/*,audio/*";
            inp.onchange = async e=>{
                const f = e.target.files[0];
                if(!f)return;
                const oldNote = playlist[i].note;
                await fetch('/api/obs_del',{
                    method:'POST',
                    headers:{'Content-Type':'application/json'},
                    body:JSON.stringify({scene:oldNote})
                });
                let newNote = f.name.lastIndexOf('.')>0 ? f.name.slice(0,f.name.lastIndexOf('.')) : f.name;
                await updateItem(i,{fname:f.name, note:newNote});
            };
            inp.click();
        }

        document.getElementById('p-container').onclick = e=>{
            if(!player.duration)return;
            const rect = e.currentTarget.getBoundingClientRect();
            let pos = (e.clientX - rect.left)/rect.width;
            player.currentTime = pos * player.duration;
        };
    </script>
</body>
</html>
"""

@app.route('/')
def index():
    return render_template_string(HTML_TEMPLATE)

@app.route('/api/init')
def api_init():
    return jsonify(playlist_memory)

@app.route('/api/obs_scenes')
def api_obs_scenes():
    res = call_obs(requests.GetSceneList())
    if res:
        scenes = [s['sceneName'] for s in res.getScenes()]
        return jsonify({"connected":True,"scenes":scenes})
    return jsonify({"connected":False,"scenes":[]})

@app.route('/api/add', methods=['POST'])
def api_add():
    d = request.json
    fname = d.get('fname')
    note = d.get('note')
    ext = os.path.splitext(fname)[1].lower()
    item = {
        "fname":fname,
        "note":note,
        "desc": "",
        "desc_expanded": False,
        "type":"video" if ext in ['.mp4','.mkv','.mov','.avi'] else "audio",
        "key":str(len(playlist_memory)+1)
    }
    playlist_memory.append(item)
    save_data(playlist_memory)
    return jsonify(playlist_memory)

@app.route('/api/obs_create_manual', methods=['POST'])
def api_obs_add():
    data = request.json
    fname = data.get('fname')
    scene = data.get('scene')
    full_path = os.path.join(MEDIA_DIR, fname)
    Process(target=add_to_obs_task, args=(full_path, scene)).start()
    return jsonify({"ok": True})

@app.route('/api/obs_del', methods=['POST'])
def api_obs_del():
    scene = request.json.get('scene')
    call_obs(requests.RemoveScene(sceneName=scene))
    return jsonify({"ok":True})

@app.route('/api/update', methods=['POST'])
def api_update():
    d = request.json
    idx = d.get('index')
    chg = d.get('changes')
    if 0<=idx<len(playlist_memory) and "note" in chg:
        old_note = playlist_memory[idx]["note"]
        new_note = chg["note"]
        if old_note != new_note:
            call_obs(requests.RemoveScene(sceneName=old_note))
    if 0<=idx<len(playlist_memory):
        playlist_memory[idx].update(chg)
        save_data(playlist_memory)
    return jsonify(playlist_memory)

@app.route('/api/del', methods=['POST'])
def api_del():
    idx = request.json.get('index')
    if 0<=idx<len(playlist_memory):
        scene_name = playlist_memory[idx]["note"]
        call_obs(requests.RemoveScene(sceneName=scene_name))
        playlist_memory.pop(idx)
        save_data(playlist_memory)
    return jsonify(playlist_memory)

@app.route('/api/obs_switch', methods=['POST'])
def api_obs_switch():
    scene = request.json.get('scene')
    call_obs(requests.SetCurrentProgramScene(sceneName=scene))
    return jsonify({"ok":True})

@app.route('/api/obs_stop')
def api_obs_stop():
    call_obs(requests.SetCurrentProgramScene(sceneName="Idle"))
    return jsonify({"ok":True})

@app.route('/media/<path:filename>')
def serve_media(filename):
    return send_file(os.path.join(MEDIA_DIR, filename))

if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5001, debug=True)