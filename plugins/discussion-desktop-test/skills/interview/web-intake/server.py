#!/usr/bin/env python3
"""收需求網頁：本機對話視窗

需求者在網頁上和「PM 助理」對話；對話結束後，在背景產生：
  對話紀錄.md、需求者角色卡.md、驗證_情境題.md（AI 扮演者 vs 本人的回答比對）
需求者看不到角色卡與驗證結果，檔案只存在這台電腦的資料夾（預設 ~/.requirement-intake/sessions/，
可用環境變數 INTAKE_DATA_DIR 改位置）。

背後用這台電腦的 Claude Code（claude -p），不需要 API key。

用法：
  python3 -I server.py                 # 只有這台電腦能開：http://localhost:8765
  python3 -I server.py --lan           # 同一個網路的電腦也能開（用這台電腦的 IP）
  python3 -I server.py --port 9000 --model sonnet
  python3 -I server.py --finalize <資料夾名稱>   # 對話中斷時，手動補產角色卡與驗證
  python3 -I server.py --list                    # 列出已完成的收需求紀錄（含是否已放進議題資料夾）
  python3 -I server.py --export <資料夾名稱> <目的資料夾>
                                                 # 去識別化後複製角色卡、驗證、對話紀錄到議題資料夾
需求者畫面不會顯示任何後續資訊；給 PM（人）的下一步只印在這個終端機、並寫進該場的 下一步.md。
"""
import argparse, base64, datetime, http.server, hmac, json, os, re, secrets, shutil, socket, subprocess, sys, tempfile, \
    threading, urllib.parse, uuid

BASE = os.path.dirname(os.path.abspath(__file__))
SESS = os.path.join(os.path.expanduser(os.environ.get('INTAKE_DATA_DIR', '~/.requirement-intake')), 'sessions')
PROMPTS = os.path.join(BASE, 'prompts')
STATIC = os.path.join(BASE, 'static')
# 角色庫索引：這個資料夾在 skills/interview/web-intake/ 底下，discussion 是隔壁的 skill
PERSONAS_INDEX = os.path.join(BASE, '..', '..', 'discussion', 'references', 'personas.md')

OPENING = ('你好，我是 PM 助理，接下來會用幾分鐘了解你的需求，整理好之後交給 PM 團隊評估。\n'
           '過程中不用寫得很正式，想到什麼說什麼就好；請不要輸入姓名、電話、email 或客戶個資。\n\n'
           '先請你用幾句話說說，這次想提出什麼需求？')
PHASE_RE = re.compile(r'<<\s*階段\s*[:：]\s*(訪談|確認理解|情境題|結束)\s*>>')
MODEL = None
VOICE = False      # 這台電腦有語音工具才開語音模式（啟動時檢查）
KEY = None         # --lan 時的通行碼（網址 ?k=…），只在這次啟動有效
SAMPLES = 3       # 每題讓 AI 分開回答幾次
THRESHOLD = 0.8   # 整體一致率門檻
LOCK = threading.Lock()


def read(path):
    with open(path, encoding='utf-8') as f:
        return f.read()


IMG_TYPES = {'image/png': 'png', 'image/jpeg': 'jpg', 'image/webp': 'webp', 'image/gif': 'gif'}
MAX_IMGS = 3                    # 一則訊息最多幾張
MAX_IMG_BYTES = 5 * 1024 * 1024  # 單張上限（前端會先縮圖，正常遠低於此）
MAX_TEXT = 6000                  # 一則文字上限（字）


# ---------- 語音模式（選用，只支援 macOS）：全部在這台電腦上跑；用環境變數設定，見 README ----------

ASR_MODEL = os.path.expanduser(os.environ.get('INTAKE_ASR_MODEL', ''))  # whisper.cpp 格式的模型檔；沒設定就不開語音模式
VAD_MODEL = os.path.expanduser(os.environ.get('INTAKE_VAD_MODEL', ''))  # 人聲偵測；沒有也能跑，只是靜音較易幻聽
TTS_VOICE = os.environ.get('INTAKE_SAY_VOICE', 'Meijia')  # macOS say 的聲音
NEURAL_VOICE = os.environ.get('INTAKE_NEURAL_VOICE', '')  # AVSpeech 的聲音識別碼；沒設定就用 say
NEURAL_RATE = os.environ.get('INTAKE_NEURAL_RATE', '1.0')  # 語速倍率
AVSPEAK = os.path.join(BASE, 'tools', 'avspeak.swift')
VOICE_MODEL = 'sonnet'            # 語音模式用比較快的模型回覆（--voice-model 可改）
MAX_AUDIO_BYTES = 10 * 1024 * 1024  # 約 2 分鐘以內的錄音
ASR_JUNK = re.compile(r'[\[(（【].*?[\])）】]|字幕(?:由|製作).*|(?:謝謝|感謝)(?:收看|觀看|大家)[。！!]*')  # whisper 遇到靜音常見的幻聽


def voice_ok():
    return all(shutil.which(c) for c in ('whisper-cli', 'ffmpeg', 'say')) and os.path.exists(ASR_MODEL)


def transcribe(data, hint=''):
    """錄音 → 文字。錄音只放暫存資料夾，轉完就刪，不保留。hint：上一句 PM 的話，讓專有名詞比較認得出來。"""
    with tempfile.TemporaryDirectory() as td:
        src, wav = os.path.join(td, 'in'), os.path.join(td, 'in.wav')
        with open(src, 'wb') as f:
            f.write(data)
        subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', '-i', src, '-ar', '16000', '-ac', '1',
                        '-c:a', 'pcm_s16le', wav], check=True, timeout=60)
        cmd = ['whisper-cli', '-m', ASR_MODEL, '-l', 'zh', '-f', wav, '-nt']
        if os.path.exists(VAD_MODEL):  # 先偵測有沒有人聲，避免靜音被「聽」成文字
            cmd += ['--vad', '--vad-model', VAD_MODEL]
        if hint:
            cmd += ['--prompt', hint[-200:]]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    text = ' '.join(l.strip() for l in r.stdout.splitlines() if l.strip())
    text = ASR_JUNK.sub('', text).strip()
    if hint and len(text) >= 4 and re.sub(r'\W', '', text) in re.sub(r'\W', '', hint):
        return ''  # 沒講話時 whisper 會把提示句照抄出來，當成沒聽到
    if re.search(r'(.{1,6}?)(?:\W*\1){3,}', text):
        return ''  # 同一小段重複 4 次以上（「你是... 你是...」），是靜音幻聽
    return re.sub(r'(?<=[一-鿿])\s+(?=[一-鿿])', '，', text).strip()  # 有些模型用空白斷句，改成逗號


class NeuralTTS:
    """常駐的 avspeak（swift 直譯），省掉每次約 2 秒的啟動。掛掉就自動重開；開不起來就回 None 讓呼叫端改用 say。"""
    def __init__(self):
        self.proc, self.lock, self.broken = None, threading.Lock(), False

    def _start(self):
        self.proc = subprocess.Popen(['swift', AVSPEAK, '--serve', NEURAL_VOICE, NEURAL_RATE], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        if self.proc.stdout.readline().strip() != 'ready':
            self.proc.kill(); self.proc = None
            raise RuntimeError('神經網路聲音無法使用')

    def wav(self, text):
        if self.broken:
            return None
        with self.lock:
            for _ in range(2):
                try:
                    if not self.proc or self.proc.poll() is not None:
                        self._start()
                    with tempfile.TemporaryDirectory() as td:
                        p = os.path.join(td, 'o.wav')
                        self.proc.stdin.write(json.dumps({'text': text, 'out': p}, ensure_ascii=False) + '\n')
                        self.proc.stdin.flush()
                        if self.proc.stdout.readline().strip() == 'ok':
                            with open(p, 'rb') as f:
                                return f.read()
                except Exception as e:
                    print(f'[神經網路聲音] {e}', file=sys.stderr, flush=True)
                    if self.proc:
                        self.proc.kill(); self.proc = None
            self.broken = True
            print('[神經網路聲音] 連續失敗，改用 macOS say', file=sys.stderr, flush=True)
            return None


TTS = NeuralTTS()


def speak_wav(text):
    """文字 → WAV（瀏覽器都能播）。先用神經網路聲音，不行才用 say。"""
    t = re.sub(r'[*#`>|_「」『』（）()]', '', text).strip()
    # 念之前把縮寫拆成單一字母：「PM」會被當成時間念成「下午」，API、IT 這類也容易念錯（畫面上的字不受影響）
    t = re.sub(r'(?<![A-Za-z])(pm|am)(?![A-Za-z])', lambda m: m.group(1).upper(), t, flags=re.I)
    t = re.sub(r'(?<![A-Za-z])[A-Z]{2,5}(?![A-Za-z])', lambda m: ' '.join(m.group(0)), t)
    b = TTS.wav(t) if NEURAL_VOICE and shutil.which('swift') and os.path.exists(AVSPEAK) else None
    if b:
        return b
    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, 'o.wav')
        subprocess.run(['say', '-v', TTS_VOICE, '--file-format=WAVE', '--data-format=LEI16@22050', '-o', p, '-f', '-'],
                       input=t, text=True, check=True, timeout=120)
        with open(p, 'rb') as f:
            return f.read()


def speech_parts(m):
    """一則 PM 訊息要念的內容，依句子切段：第一段先念，後面邊念邊產生。選項念短版。"""
    text = m['text']
    parts = [p.strip() for p in re.split(r'(?<=[。？！?!；\n])', text) if p.strip()]
    merged = []
    for p in parts:  # 太短的段落併到前一段，避免一直停頓
        if merged and (len(p) < 8 or len(merged[-1]) < 8):
            merged[-1] += p
        else:
            merged.append(p)
    if m.get('options'):
        merged.append('可以說：' + '、'.join(m['options']) + '，或其他想法。')
    return merged or ['']


def call_claude_images(system, text, images, timeout=300):
    """帶圖片呼叫：images = [(media_type, base64)]。claude -p 只有 stream-json 輸入能放圖片。"""
    content = [{'type': 'image', 'source': {'type': 'base64', 'media_type': mt, 'data': b64}} for mt, b64 in images]
    content.append({'type': 'text', 'text': text})
    msg = {'type': 'user', 'message': {'role': 'user', 'content': content}}
    cmd = ['claude', '-p', '--system-prompt', system, '--tools', '', '--no-session-persistence',
           '--strict-mcp-config', '--input-format', 'stream-json', '--output-format', 'stream-json', '--verbose']
    if MODEL:
        cmd += ['--model', MODEL]
    r = subprocess.run(cmd, input=json.dumps(msg, ensure_ascii=False) + '\n', capture_output=True, text=True,
                       timeout=timeout, cwd=SESS)
    for line in reversed(r.stdout.splitlines()):
        try:
            d = json.loads(line)
        except json.JSONDecodeError:
            continue
        if d.get('type') == 'result':
            if d.get('is_error'):
                raise RuntimeError('Claude 回傳錯誤：' + str(d.get('result'))[-500:])
            return (d.get('result') or '').strip()
    raise RuntimeError('Claude 沒有回應：' + (r.stderr or r.stdout)[-500:])


def call_claude(system, user, timeout=300, model=None):
    cmd = ['claude', '-p', '--system-prompt', system, '--tools', '', '--no-session-persistence',
           '--strict-mcp-config', '--output-format', 'json']
    if model or MODEL:
        cmd += ['--model', model or MODEL]
    r = subprocess.run(cmd, input=user, capture_output=True, text=True, timeout=timeout, cwd=SESS)
    try:
        d = json.loads(r.stdout)
    except json.JSONDecodeError:
        raise RuntimeError('Claude 沒有回應：' + (r.stderr or r.stdout)[-500:])
    if d.get('is_error'):
        raise RuntimeError('Claude 回傳錯誤：' + str(d.get('result'))[-500:])
    return d.get('result', '').strip()


# ---------- 對話資料 ----------

def sess_dir(sid):
    if not re.fullmatch(r'[\w\-一-鿿]+', sid or ''):
        raise ValueError('bad id')
    return os.path.join(SESS, sid)


def load(sid):
    return json.loads(read(os.path.join(sess_dir(sid), 'session.json')))


def save(s):
    d = sess_dir(s['id'])
    os.makedirs(d, exist_ok=True)
    tmp = os.path.join(d, 'session.json.tmp')
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(s, f, ensure_ascii=False, indent=1)
    os.replace(tmp, os.path.join(d, 'session.json'))


def transcript(s, upto=None, with_phase=False):
    """把對話整理成文字，輪數＝需求者第幾次回覆。"""
    lines, rnd = [], 0
    for m in s['messages'][:upto]:
        if m['role'] == 'requester':
            rnd += 1
            via = {'option': '，點選', 'voice': '，語音轉文字'}.get(m.get('via'), '')
            line = f'需求者（第 {rnd} 輪{via}）：{m["text"] or "（只附圖，沒有文字）"}'
            for im in m.get('images', []):
                pii = '；圖中有個資，已改成代號' if im.get('pii') == '是' else ''
                line += f'\n〔附圖 {im["file"]}（AI 看圖整理，不是本人說的{pii}）：\n{im["desc"]}\n〕'
            lines.append(line)
        else:
            tag = f'〔{m.get("phase", "")}〕' if with_phase else ''
            lines.append(f'PM{tag}（第 {rnd + 1} 輪提問）：{m["text"]}')
    return '\n\n'.join(lines)


def requester_info(s):
    return f'單位：{s["bu"]}；部門／職務：{s["dept"]}'


# ---------- 輸出防護：模型偶爾把思考過程、英文草稿寫進輸出，不能直接給需求者看 ----------

MAX_TRIES = 3
THINK_RE = re.compile(r'<(thinking|think|reasoning)>.*?(?:</\1>|$)', re.S | re.I)
EN_RUN_RE = re.compile(r"[A-Za-z]+(?:[\s,.:;'’/()\-]+[A-Za-z]+){4,}")  # 連續 5 個以上英文字


def tagged(raw, tag):
    """取最後一組 <tag>…</tag> 的內容；沒有就回 None。標記外的文字（思考、草稿）一律丟掉。"""
    m = re.findall(rf'<{tag}>(.*?)</{tag}>', raw, re.S)
    return m[-1].strip() if m else None


def parse_options(raw):
    """取 <選項> 內容：一行一個，去掉項目符號，最多 4 個；「其他」由網頁自動加，這裡濾掉。"""
    body = tagged(raw, '選項')
    if not body:
        return []
    out = []
    for line in body.splitlines():
        o = re.sub(r'^\s*(?:[-*•・]|\d+[.)、]|[A-Da-d][.)、．])\s*', '', line).strip()
        if o and len(o) <= 30 and not o.startswith('其他') and not EN_RUN_RE.search(o) and o not in out:
            out.append(o)
    return out[:4] if len(out) >= 2 else []


def question_count(text):
    return len(re.findall(r'[？?]', text))


def leak_reason(text, need_question):
    """回傳不合格原因；合格回 None。"""
    if not text or len(text) < 5:
        return '太短或空白'
    if re.search(r'</?(thinking|think|reasoning)\b', text, re.I):
        return '含思考標記'
    if EN_RUN_RE.search(text):
        return '含連續英文'
    if need_question and not re.search(r'[？?]', text):
        return '沒有問句'
    return None


def pm_reply(s, voice=False):
    user = (f'【需求者資訊】{requester_info(s)}\n\n【目前為止的對話】\n{transcript(s)}\n\n'
            '請寫出你的下一則訊息：放在 <訊息>…</訊息> 裡，需要選項就接著寫 <選項>…</選項>，最後一行加階段標記。')
    if voice and s.get('phase') != '確認理解':
        user += ('\n\n【對方正在用語音模式，訊息會被念出來】像講電話一樣：這則訊息一兩句話、60 字以內；'
                 '選項最多 3 個、每個 8 個字以內。（「確認理解」那則整理不受字數限制。）')
    system = read(os.path.join(PROMPTS, 'pm_intake.md'))
    why, fallback = '', None
    for n in range(1, MAX_TRIES + 1):
        raw = call_claude(system, user, model=VOICE_MODEL if voice else None)
        m = PHASE_RE.findall(raw)
        phase = m[-1] if m else s.get('phase', '訪談')
        text = tagged(raw, '訊息')
        text = PHASE_RE.sub('', text).strip() if text is not None else None
        options = parse_options(raw) if phase != '結束' else []
        why = '沒有 <訊息> 標記' if text is None else leak_reason(text, phase != '結束')
        if not why and phase in ('訪談', '情境題') and question_count(text) > 1:
            # 一次多問是「體驗」問題、不是外洩：重試，但都沒改善時仍可送出，不卡住需求者
            fallback = fallback or (text, phase, options)
            why = '一則超過一個問題'
        if not why:
            return text, phase, options
        s.setdefault('rejected', []).append({'at': datetime.datetime.now().isoformat(timespec='seconds'),
                                             'reason': why, 'raw': raw})
        print(f'[擋下] PM 回覆第 {n} 次不合格（{why}），重新產生', flush=True)
    if fallback:
        return fallback
    raise RuntimeError(f'PM 回覆連續 {MAX_TRIES} 次不合格（{why}）')


def parse_data_urls(items):
    """前端送來的 data URL → [(media_type, base64, bytes)]；不合規定就丟 ValueError（訊息給需求者看）。"""
    if not isinstance(items, list):
        return []
    if len(items) > MAX_IMGS:
        raise ValueError(f'一次最多附 {MAX_IMGS} 張圖')
    out = []
    for it in items:
        m = re.fullmatch(r'data:(image/[a-z]+);base64,([A-Za-z0-9+/=]+)', str(it))
        if not m or m.group(1) not in IMG_TYPES:
            raise ValueError('只能附 PNG、JPG、WEBP、GIF 圖片')
        data = base64.b64decode(m.group(2))
        if len(data) > MAX_IMG_BYTES:
            raise ValueError('圖片太大，請縮小後再附')
        out.append((m.group(1), m.group(2), data))
    return out


def save_images(s, imgs):
    """存到 sessions/<id>/images/img_NNN.ext（本機、不進 git），回傳檔名。"""
    d = os.path.join(sess_dir(s['id']), 'images')
    os.makedirs(d, exist_ok=True)
    n = len(os.listdir(d))
    names = []
    for mt, _, data in imgs:
        n += 1
        name = f'img_{n:03d}.{IMG_TYPES[mt]}'
        with open(os.path.join(d, name), 'wb') as f:
            f.write(data)
        names.append(name)
    return names


def describe_image(mt, b64, text):
    """AI 看圖整理成文字（個資改代號）。失敗不擋對話，回傳待人工看原圖的說明。"""
    system = read(os.path.join(PROMPTS, 'describe_image.md'))
    user = f'需求者跟這張圖一起送出的文字：{text or "（沒有附文字）"}\n\n請照規則整理這張圖。'
    for _ in range(MAX_TRIES):
        try:
            raw = call_claude_images(system, user, [(mt, b64)])
        except Exception as e:
            print(f'[看圖失敗] {e}', file=sys.stderr, flush=True)
            continue
        desc = tagged(raw, '圖片說明')
        if desc and len(desc) >= 5 and not re.search(r'</?(thinking|think|reasoning)\b', desc, re.I):
            pii = (tagged(raw, '含個資') or '').strip()
            return {'desc': desc, 'pii': '是' if pii.startswith('是') else ('否' if pii.startswith('否') else '不確定')}
    return {'desc': '（圖片無法自動判讀，PM 團隊會再看原圖）', 'pii': '不確定'}


def actor_answer(actor_sys, q):
    """AI 扮需求者回答情境題；同樣只取標記內的內容並檢查。"""
    why = ''
    for _ in range(MAX_TRIES):
        raw = call_claude(actor_sys, f'PM：{q}')
        text = tagged(raw, '回答')
        why = '沒有 <回答> 標記' if text is None else leak_reason(text, False)
        if not why:
            return text
    return f'（AI 回答連續 {MAX_TRIES} 次不合格：{why}，這次不計）'


# ---------- 對話結束後：角色卡＋驗證 ----------

def finalize(sid):
    s = load(sid)
    d = sess_dir(sid)
    msgs = s['messages']
    # 情境題開始前的對話才拿來產角色卡（情境題答案保留給驗證用）
    cut = next((i for i, m in enumerate(msgs) if m['role'] == 'pm' and m.get('phase') == '情境題'), len(msgs))
    pairs = []
    for i, m in enumerate(msgs):
        if i >= cut and m['role'] == 'pm' and m.get('phase') == '情境題' and i + 1 < len(msgs) \
                and msgs[i + 1]['role'] == 'requester':
            pairs.append((m['text'], msgs[i + 1]['text']))

    with open(os.path.join(d, '對話紀錄.md'), 'w', encoding='utf-8') as f:
        f.write(f'# 收需求對話紀錄\n\n- {requester_info(s)}\n- 開始：{s["created"]}\n- 狀態：{s["phase"]}\n\n'
                + transcript(s, with_phase=True) + '\n')

    s['status'] = '產生角色卡中'; save(s)
    index = read(PERSONAS_INDEX) if os.path.exists(PERSONAS_INDEX) else '（找不到角色庫索引）'
    user = (f'日期：{s["created"][:10]}\n需求者資訊：{requester_info(s)}\n\n'
            f'【收需求對話（不含最後的情境題）】\n{transcript(s, upto=cut)}\n\n'
            f'【角色庫索引 personas.md】\n{index}')
    card = THINK_RE.sub('', call_claude(read(os.path.join(PROMPTS, 'gen_persona.md')), user, timeout=600)).strip()
    if card.find('#') > 0:  # 標題前若有前言或草稿，切掉
        card = card[card.find('#'):]
    with open(os.path.join(d, '需求者角色卡.md'), 'w', encoding='utf-8') as f:
        f.write(card + '\n')

    s['status'] = '驗證中'; save(s)
    actor_sys = ('你要扮演下面這份角色卡裡的需求者，回答 PM 的問題。嚴格遵守卡中的「代言規則」。\n'
                 '只輸出回答本文，放在 <回答>…</回答> 裡；不要寫出思考過程，不要用英文。\n\n' + card)
    judge_sys = read(os.path.join(PROMPTS, 'judge.md'))
    score = {'一致': 1.0, '部分一致': 0.5, '不一致': 0.0}
    total, n_samples, unstable, soft = 0.0, 0, [], []
    out = ['# 驗證：AI 扮演的需求者 vs 本人\n',
           f'> 情境題是在需求者確認理解之後才問的新取捨，產生角色卡時**沒有**用到這些答案。每題讓 AI 分開回答 {SAMPLES} 次，看結論對不對、穩不穩定。\n']
    for n, (q, real) in enumerate(pairs, 1):
        ais = [actor_answer(actor_sys, q) for _ in range(SAMPLES)]
        body = '\n\n'.join(f'【AI 答 {i}】{a}' for i, a in enumerate(ais, 1))
        raw = call_claude(judge_sys, f'【情境題】{q}\n\n【本人的回答】{real}\n\n{body}')
        try:
            j = json.loads(raw[raw.find('{'):raw.rfind('}') + 1])
        except Exception:
            j = {'各次判定': ['無法判讀'] * SAMPLES, '穩定': '-', 'AI 比本人好說話': '-', '差異': raw[:300], '角色卡建議補充': '-'}
        vs = list(j.get('各次判定') or [])[:SAMPLES]
        for v in vs:
            total += score.get(v, 0.0); n_samples += 1
        if j.get('穩定') != '是':
            unstable.append(n)
        if j.get('AI 比本人好說話') == '是':
            soft.append(n)
        out += [f'\n## 情境題 {n}\n', f'**PM 問**：{q}\n', f'**本人**：{real}\n']
        out += [f'**AI 答 {i}**：{a}\n' for i, a in enumerate(ais, 1)]
        out += [f'- 各次判定：**{"、".join(vs)}**（穩定：{j.get("穩定")}；AI 比本人好說話：{j.get("AI 比本人好說話")}）',
                f'- 差異：{j.get("差異")}', f'- 角色卡建議補充：{j.get("角色卡建議補充")}\n']
    if pairs and n_samples:
        rate = total / n_samples
        ok = rate >= THRESHOLD
        out.insert(2, f'\n**整體一致率：{rate:.0%}**（門檻 {THRESHOLD:.0%}，一致算 1、部分一致算 0.5）→ '
                      + ('達門檻' if ok else '**未達門檻：開場前檢查要停下來，請 PM（人）決定要不要先補問本人或請本人再聊一次**')
                      + f'\n\n- 結論不穩定的題目：{"、".join(map(str, unstable)) or "無"}'
                      + f'\n- AI 比本人好說話的題目：{"、".join(map(str, soft)) or "無"}'
                      + '\n- 不一致、不穩定、比本人好說話的題目，都要寫進角色卡「要問本人的項目」。\n')
    else:
        out.append('\n（這場沒有完成情境題，無法驗證。開場前檢查要停下來請 PM（人）決定。）\n')
    with open(os.path.join(d, '驗證_情境題.md'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(out) + '\n')
    s['status'] = '完成'; save(s)
    print(f'[完成] {sid}：角色卡與驗證已產生 → {d}', flush=True)
    write_next_step(sid)


def finalize_bg(sid):
    def run():
        try:
            finalize(sid)
        except Exception as e:
            print(f'[錯誤] {sid} 產生角色卡失敗：{e}', file=sys.stderr, flush=True)
            try:
                s = load(sid); s['status'] = f'失敗：{e}'[:200]; save(s)
            except Exception:
                pass
    threading.Thread(target=run, daemon=True).start()


# ---------- 給 PM（人）：下一步、列表、去識別化匯出 ----------

def mask(t):
    """email、長數字（客訴個案號、訂單號）、手機去識別化。"""
    t = re.sub(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+', '***@***', t)
    t = re.sub(r'(?<![A-Za-z0-9])[A-Z][12]\d{8}(?!\d)', '[身分證號]', t)
    t = re.sub(r'(?<!\d)\d{4}[- ]\d{4}[- ]\d{4}[- ]\d{4}(?!\d)', '[卡號]', t)
    t = re.sub(r'(?<!\d)09\d{2}-?\d{3}-?\d{3}(?!\d)', '09XX-XXX-XXX', t)
    t = re.sub(r'(?<![\d-])\(?0\d{1,2}\)?[- ]\d{3,4}[- ]?\d{4}(?!\d)', '0X-XXXX-XXXX', t)
    t = re.sub(r'(?<!\d)0\d{7,}(?!\d)', '[個案號]', t)
    return re.sub(r'(?<![\d-])\d{6,}(?![\d-])', '[單號]', t)


# 規則擋不乾淨、要人看一眼的片段
REVIEW = [(r'[一-鿿]{1,3}(?:先生|小姐|女士|太太|經理|主任|老師|同學)', '疑似人名＋稱謂'),
          (r'(?:姓|叫做?|名字是)[一-鿿]{1,3}', '疑似人名'),
          (r'[一-鿿]{2,3}(?:市|縣)[一-鿿]{1,4}(?:區|鄉|鎮|市)[一-鿿0-9]{0,12}(?:路|街|大道|段|巷|弄|號)', '疑似地址'),
          (r'(?:病|診斷|住院|服藥|健康檢查|前科)', '可能是特種個資（病歷、健康、犯罪前科）—不能匯出'),
          (r'(?:地址|住在|住址)', '提到地址')]


def review_list(text, offset=0):
    """只回傳（原因、行號），不把片段本身再抄一次。"""
    hits = set()
    for pat, why in REVIEW:
        for m in re.finditer(pat, text):
            hits.add((why, text[:m.start()].count('\n') + 1 + offset))
    return sorted(hits, key=lambda h: h[1])


def one_line(sid):
    p = os.path.join(sess_dir(sid), '需求者角色卡.md')
    if not os.path.exists(p):
        return ''
    m = re.search(r'這次需求一句話[：:]\s*(.+)', read(p))
    return (m.group(1).strip() if m else '')[:80]


def write_next_step(sid):
    s = load(sid)
    txt = (f'# 下一步（給 PM，需求者看不到）\n\n'
           f'收需求已完成：{requester_info(s)}，{s["created"][:16].replace("T", " ")}\n\n'
           f'- 需求一句話：{one_line(sid) or "（見角色卡）"}\n'
           f'- 在 Claude Code 輸入：`/interview 用收需求結果 {sid}`\n'
           f'  它會用 /issue-resolve 建（或併入）議題資料夾、把去識別化的角色卡放進「需求者/」、做開場前檢查，再接到 /discussion。\n')
    with open(os.path.join(sess_dir(sid), '下一步.md'), 'w', encoding='utf-8') as f:
        f.write(txt)
    print(f'[下一步] 在 Claude Code 輸入：/interview 用收需求結果 {sid}', flush=True)


def list_sessions():
    rows = []
    for sid in sorted(os.listdir(SESS), reverse=True):
        try:
            s = load(sid)
        except Exception:
            continue
        exp = s.get('exported') or []
        rows.append((sid, s.get('status', ''), requester_info(s), one_line(sid),
                     '、'.join(e['to'] for e in exp) if exp else '尚未放進議題資料夾'))
    for r in rows:
        print(' | '.join(r))
    if not rows:
        print('（沒有任何收需求紀錄）')


def export(sid, dest):
    s = load(sid)
    if s.get('status') != '完成':
        raise SystemExit(f'這場還沒產生完角色卡（狀態：{s.get("status")}），可先用 --finalize {sid}')
    d = sess_dir(sid)
    os.makedirs(dest, exist_ok=True)
    day = s['created'][:10].replace('-', '')
    pairs = [('需求者角色卡.md', f'角色卡_{day}.md'), ('驗證_情境題.md', f'驗證結果_{day}.md'),
             ('對話紀錄.md', f'收需求紀錄_{day}.md')]
    out, hits = [], []
    for src, name in pairs:
        p = os.path.join(d, src)
        if os.path.exists(p):
            head = f'> 來源：收需求紀錄 {sid}（已自動去識別化：email、手機、市話、身分證號、卡號、個案號、單號；姓名與地址請看人工複核清單）\n\n'
            body = mask(read(p))
            with open(os.path.join(dest, name), 'w', encoding='utf-8') as f:
                f.write(head + body)
            out.append(os.path.join(dest, name))
            hits += [(name, w, ln) for w, ln in review_list(body, offset=head.count('\n'))]
    # 附圖：圖片無法自動遮罩。AI 判斷「沒有個資」的才複製到 附圖/，給需求討論當參考；其餘只列清單，人工塗黑後自己放
    img_rows, rnd = [], 0
    for m in s['messages']:
        if m['role'] != 'requester':
            continue
        rnd += 1
        for im in m.get('images', []):
            src = os.path.join(d, 'images', im['file'])
            if im.get('pii') == '否' and os.path.exists(src):
                os.makedirs(os.path.join(dest, '附圖'), exist_ok=True)
                shutil.copy2(src, os.path.join(dest, '附圖', im['file']))
                out.append(os.path.join(dest, '附圖', im['file']))
                img_rows.append(f'| {im["file"]} | 第 {rnd} 輪 | AI 判斷沒有個資 | 已複製到 `附圖/`，請快速看過一次 |\n')
            else:
                why = 'AI 判斷有個資' if im.get('pii') == '是' else 'AI 無法判斷有沒有個資'
                img_rows.append(f'| {im["file"]} | 第 {rnd} 輪 | {why} | **沒有複製**。原圖：`{src}`，塗黑個資後再手動放進 `附圖/` |\n')
    rv = os.path.join(dest, f'人工複核清單_{day}.md')
    with open(rv, 'w', encoding='utf-8') as f:
        f.write('# 人工複核清單（匯出後請人看過再使用）\n\n'
                '> 自動去識別化擋不乾淨的地方：疑似人名、地址、特種個資。這份清單只記行號、不抄內容；請打開檔案看那一行，有個資就手動改成代號，確認後把最下面的「確認」改成日期。\n\n'
                '| 檔案 | 第幾行 | 原因 |\n|---|---|---|\n'
                + ''.join(f'| {n} | {ln} | {w} |\n' for n, w, ln in hits)
                + ('' if hits else '| — | — | 沒有找到疑似片段 |\n')
                + (('\n## 附圖\n\n> 圖片無法自動去識別化。收需求紀錄裡的〔附圖 img_NNN〕是 AI 看圖整理的文字（個資已改代號），對應的原圖放在 `附圖/`；需求討論時可以當參考資料。\n\n'
                    '| 圖檔 | 出現在 | 個資判斷 | 處理 |\n|---|---|---|---|\n' + ''.join(img_rows)) if img_rows else '')
                + '\n確認：（待人工複核）\n')
    out.append(rv)
    s.setdefault('exported', []).append({'to': os.path.abspath(dest),
                                          'at': datetime.datetime.now().isoformat(timespec='seconds')})
    save(s)
    print('\n'.join(out))
    print(f'[人工複核] 找到 {len(hits)} 個疑似片段，請先看 {rv}' if hits else '[人工複核] 沒有找到疑似片段，仍請快速看過一次')
    held = sum('沒有複製' in r for r in img_rows)
    if held:
        print(f'[附圖] {held} 張圖可能有個資，沒有複製，見人工複核清單')


# ---------- 網頁 ----------

def public_view(s):
    msgs = [{'role': m['role'], 'text': m['text'],
             'images': [f'/api/image?id={urllib.parse.quote(s["id"])}&f={im["file"]}' for im in m.get('images', [])]}
            for m in s['messages']]
    last = s['messages'][-1] if s['messages'] else {}
    done = s['phase'] == '結束'
    return {'id': s['id'], 'done': done, 'messages': msgs, 'voice': VOICE,
            'options': [] if done or last.get('role') != 'pm' else last.get('options', [])}


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, fmt, *a):
        pass

    def send_json(self, obj, code=200):
        b = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def key_ok(self):
        if not KEY:
            return True
        # <img> 帶不了 header，圖片網址改用 ?k=
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get('k', [''])[0]
        return hmac.compare_digest(self.headers.get('X-Key', '') or q, KEY)

    def do_GET(self):
        if self.path.split('?')[0] in ('/', '/index.html'):
            b = read(os.path.join(STATIC, 'index.html')).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(b)))
            self.end_headers()
            self.wfile.write(b)
        elif self.path.startswith('/api/session?id='):
            if not self.key_ok():
                return self.send_json({'error': '網址缺少通行碼，請用 PM 給你的完整網址開啟'}, 403)
            try:
                self.send_json(public_view(load(self.path.split('=', 1)[1])))
            except Exception:
                self.send_json({'error': 'not found'}, 404)
        elif self.path.startswith('/api/tts?'):
            # 把第 n 則 PM 訊息的第 part 段念出來，回傳 WAV；X-Parts 告訴前端總共幾段
            if not VOICE or not self.key_ok():
                return self.send_error(403)
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            try:
                s = load(q.get('id', [''])[0])
                m = s['messages'][int(q.get('n', ['-1'])[0])]
                if m['role'] != 'pm':
                    raise ValueError
                parts = speech_parts(m)
                part = parts[int(q.get('part', ['0'])[0])]
            except (ValueError, IndexError, OSError, KeyError):
                return self.send_error(404)
            try:
                b = speak_wav(part)
            except Exception as e:
                print(f'[念出來失敗] {e}', file=sys.stderr, flush=True)
                return self.send_error(500)
            self.send_response(200)
            self.send_header('Content-Type', 'audio/wav')
            self.send_header('X-Parts', str(len(parts)))
            self.send_header('Access-Control-Expose-Headers', 'X-Parts')
            self.send_header('Content-Length', str(len(b)))
            self.send_header('Cache-Control', 'private, max-age=3600')
            self.end_headers()
            self.wfile.write(b)
        elif self.path.startswith('/api/image?'):
            if not self.key_ok():
                return self.send_error(403)
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            f = q.get('f', [''])[0]
            if not re.fullmatch(r'img_\d{3}\.(png|jpg|webp|gif)', f):
                return self.send_error(404)
            try:
                p = os.path.join(sess_dir(q.get('id', [''])[0]), 'images', f)
                with open(p, 'rb') as fh:
                    b = fh.read()
            except (ValueError, OSError):
                return self.send_error(404)
            ext = f.rsplit('.', 1)[1]
            self.send_response(200)
            self.send_header('Content-Type', {v: k for k, v in IMG_TYPES.items()}[ext])
            self.send_header('Content-Length', str(len(b)))
            self.send_header('Cache-Control', 'private, max-age=3600')
            self.end_headers()
            self.wfile.write(b)
        else:
            self.send_error(404)

    def do_POST(self):
        try:
            n = int(self.headers.get('Content-Length', 0))
            if n > MAX_IMGS * MAX_IMG_BYTES * 4 // 3 + 100000:  # 圖片是 base64，約原檔 4/3
                return self.send_json({'error': '內容太大，請減少圖片或縮小後再送'}, 413)
            body = json.loads(self.rfile.read(n) or b'{}')
            if not self.key_ok():
                return self.send_json({'error': '網址缺少通行碼，請用 PM 給你的完整網址開啟'}, 403)
            if self.path == '/api/start':
                bu = str(body.get('bu', '')).strip()[:20]
                dept = str(body.get('dept', '')).strip()[:40]
                if not bu or not dept:
                    return self.send_json({'error': '請填寫單位與部門／職務'}, 400)
                now = datetime.datetime.now()
                safe = re.sub(r'[^\w一-鿿]', '', bu)[:10] or 'x'
                sid = f'{now:%Y%m%d-%H%M%S}_{safe}_{uuid.uuid4().hex[:12]}'
                s = {'id': sid, 'created': now.isoformat(timespec='seconds'), 'bu': bu, 'dept': dept,
                     'phase': '訪談', 'status': '對話中',
                     'messages': [{'role': 'pm', 'text': OPENING, 'phase': '訪談'}]}
                save(s)
                print(f'[開始] {sid}（{bu}／{dept}）', flush=True)
                return self.send_json(public_view(s))
            if self.path == '/api/stt':
                if not VOICE:
                    return self.send_json({'error': '這台電腦沒有開語音模式'}, 400)
                m = re.fullmatch(r'data:audio/[\w.+-]+(?:;[^,;]*)*;base64,([A-Za-z0-9+/=]+)', str(body.get('audio', '')))
                if not m:
                    return self.send_json({'error': '錄音格式不對，請再錄一次'}, 400)
                data = base64.b64decode(m.group(1))
                if len(data) > MAX_AUDIO_BYTES:
                    return self.send_json({'error': '錄音太長，請分段說'}, 413)
                with LOCK:
                    s = load(body.get('id'))
                if s['phase'] == '結束':
                    return self.send_json({'error': '對話已結束'}, 400)
                hint = next((x['text'] for x in reversed(s['messages']) if x['role'] == 'pm'), '')
                text = transcribe(data, hint)
                return self.send_json({'text': text})
            if self.path == '/api/send':
                sid = body.get('id')
                text = str(body.get('text', '')).strip()
                try:
                    imgs = parse_data_urls(body.get('images'))
                except ValueError as e:
                    return self.send_json({'error': str(e)}, 400)
                if not text and not imgs:
                    return self.send_json({'error': '請輸入內容'}, 400)
                if len(text) > MAX_TEXT:
                    return self.send_json({'error': '內容太長，請分段輸入'}, 413)
                with LOCK:
                    s = load(sid)
                if s['phase'] == '結束':
                    return self.send_json(public_view(s))
                rq = {'role': 'requester', 'text': text}
                if body.get('via') in ('option', 'voice'):
                    rq['via'] = body['via']
                if imgs:
                    names = save_images(s, imgs)
                    rq['images'] = [dict(file=n, **describe_image(mt, b64, text))
                                    for n, (mt, b64, _) in zip(names, imgs)]
                    print(f'[附圖] {sid}：{"、".join(names)}', flush=True)
                s['messages'].append(rq)
                with LOCK:
                    save(s)
                try:
                    reply, phase, options = pm_reply(s, voice=bool(body.get('voice_mode')) and VOICE)
                except Exception:
                    s['messages'].pop()  # 失敗就撤回，需求者重送時不會重複（圖片檔也刪掉，重送會再存一次）
                    for im in rq.get('images', []):
                        try:
                            os.remove(os.path.join(sess_dir(sid), 'images', im['file']))
                        except OSError:
                            pass
                    with LOCK:
                        save(s)
                    raise
                s['messages'].append({'role': 'pm', 'text': reply, 'phase': phase, 'options': options})
                s['phase'] = phase
                with LOCK:
                    save(s)
                if phase == '結束':
                    print(f'[對話結束] {sid}，背景產生角色卡與驗證…', flush=True)
                    finalize_bg(sid)
                return self.send_json(public_view(s))
            self.send_error(404)
        except Exception as e:
            print(f'[錯誤] {e}', file=sys.stderr, flush=True)
            self.send_json({'error': '系統忙碌，請再送一次'}, 500)


def lan_ip():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as so:
            so.connect(('8.8.8.8', 80))
            return so.getsockname()[0]
    except Exception:
        return '（請查這台電腦的 IP）'


def main():
    global MODEL, KEY, VOICE, VOICE_MODEL
    ap = argparse.ArgumentParser()
    ap.add_argument('--no-voice', action='store_true', help='關掉語音模式')
    ap.add_argument('--voice-model', default=VOICE_MODEL, help='語音模式回覆用的模型（預設 sonnet，求快）')
    ap.add_argument('--port', type=int, default=8765)
    ap.add_argument('--lan', action='store_true', help='允許同網路其他電腦連線')
    ap.add_argument('--model', default=None)
    ap.add_argument('--finalize', metavar='資料夾名稱')
    ap.add_argument('--list', action='store_true', help='列出收需求紀錄')
    ap.add_argument('--export', nargs=2, metavar=('資料夾名稱', '目的資料夾'))
    a = ap.parse_args()
    MODEL = a.model
    os.makedirs(SESS, exist_ok=True)
    if a.list:
        list_sessions()
        return
    if a.export:
        export(*a.export)
        return
    if a.finalize:
        finalize(a.finalize)
        return
    host = '0.0.0.0' if a.lan else '127.0.0.1'
    if a.lan:
        KEY = secrets.token_urlsafe(8)
    srv = http.server.ThreadingHTTPServer((host, a.port), H)
    print(f'收需求網頁已啟動：http://localhost:{a.port}')
    if a.lan:
        print(f'同網路的電腦請開（含通行碼，只給需求者本人）：http://{lan_ip()}:{a.port}/?k={KEY}')
        print('通行碼每次啟動都會換；用完記得按 Ctrl+C 關掉')
    VOICE = not a.no_voice and voice_ok()
    VOICE_MODEL = a.voice_model
    if VOICE:  # 先把神經網路聲音暖機，第一句才不會多等
        threading.Thread(target=lambda: speak_wav('你好'), daemon=True).start()
    print('語音模式：' + (f'開（聽：{os.path.basename(ASR_MODEL)}；念：{NEURAL_VOICE or TTS_VOICE}；回覆模型：{VOICE_MODEL}）'
                         if VOICE else
                         '關' + ('' if a.no_voice else '（選用功能；要開請看 README「語音模式」）')))
    if VOICE and a.lan:
        print('  注意：瀏覽器只有在 localhost 或 https 下才給麥克風；區網網址只能用「念出來」，不能用語音輸入')
    print(f'對話與角色卡存在：{SESS}\n按 Ctrl+C 結束')
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print('\n已關閉')


if __name__ == '__main__':
    main()
