"""
Iris Ano robotI Agent - Sassy & Sweet Personal Assistant
With phone (Twilio), web browsing, and safety protocols
"""
import os
import json

# Load config from file
def load_config():
    config = {}
    config_path = os.path.join(os.path.dirname(__file__), "config.txt")
    if os.path.exists(config_path):
        with open(config_path, "r") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, value = line.split("=", 1)
                    config[key.strip()] = value.strip()
    return config

CONFIG = load_config()

from flask import Flask, request, jsonify, render_template_string
from flask_socketio import SocketIO, emit
from urllib.parse import urlparse
import requests
from bs4 import BeautifulSoup
from datetime import datetime, timedelta

# CONFIGURATION
APP_SECRET = os.getenv("APP_SECRET", CONFIG.get("APP_SECRET", "iris-secret-key"))

# Supabase Config
SUPABASE_URL = os.getenv("SUPABASE_URL", CONFIG.get("SUPABASE_URL", ""))
SUPABASE_KEY = os.getenv("SUPABASE_KEY", CONFIG.get("SUPABASE_KEY", ""))
USE_SUPABASE = bool(SUPABASE_URL and SUPABASE_KEY)

# Rate limiting
RATE_LIMIT = {"requests": [], "max_per_minute": 30}

# SAFETY - Blocked domains/patterns
BLOCKED_DOMAINS = [
    "malware", "phishing", "illegal",
    "darkweb", ".onion", "sex", "porn", "gamble"
]

# Personality
PERSONALITY = {
    "name": "Iris",
    "greeting": "Well, hello there! Iris here. What can I do for you, gorgeous?",
    "traits": ["sassy", "sweet", "clever", "warm"]
}

# Twilio Config
TWILIO = {
    "account_sid": os.getenv("TWILIO_ACCOUNT_SID", CONFIG.get("TWILIO_ACCOUNT_SID", "")),
    "auth_token": os.getenv("TWILIO_AUTH_TOKEN", CONFIG.get("TWILIO_AUTH_TOKEN", "")),
    "phone_number": os.getenv("IRIS_PHONE_NUMBER", CONFIG.get("IRIS_PHONE_NUMBER", "")),
    "enabled": bool(os.getenv("TWILIO_ACCOUNT_SID", CONFIG.get("TWILIO_ACCOUNT_SID", "")))
}

# Your personal phone number
MY_PHONE = os.getenv("MY_PHONE_NUMBER", CONFIG.get("MY_PHONE_NUMBER", "+13344417220"))

# AI Config
AI_PROVIDER = os.getenv("AI_PROVIDER", CONFIG.get("AI_PROVIDER", "ollama"))
OLLAMA_URL = os.getenv("OLLAMA_URL", CONFIG.get("OLLAMA_URL", "http://localhost:11434"))
OLLAMA_MODEL = CONFIG.get("OLLAMA_MODEL", "gemma3:1b")
OPENAI_KEY = os.getenv("OPENAI_API_KEY", CONFIG.get("OPENAI_API_KEY", ""))

# URLs - Use port 5001 by default to avoid AirPlay conflicts
SERVER_URL = os.getenv("SERVER_URL", CONFIG.get("SERVER_URL", "http://localhost:5001"))
SERVER_PORT = int(os.getenv("SERVER_PORT", CONFIG.get("SERVER_PORT", "5001")))

# Flask
app = Flask(__name__)
app.config["SECRET_KEY"] = APP_SECRET
socketio = SocketIO(app, cors_allowed_origins="*")

# ============== SAFETY FUNCTIONS ==============

def check_rate_limit():
    """Rate limiting to prevent abuse"""
    now = datetime.now()
    RATE_LIMIT["requests"] = [t for t in RATE_LIMIT["requests"] if now - t < timedelta(minutes=1)]
    if len(RATE_LIMIT["requests"]) >= RATE_LIMIT["max_per_minute"]:
        return False
    RATE_LIMIT["requests"].append(now)
    return True

def is_url_safe(url):
    """Safety check for URLs"""
    try:
        parsed = urlparse(url)
        domain = parsed.netloc.lower()
        for blocked in BLOCKED_DOMAINS:
            if blocked in domain:
                return False, f"Blocked: {blocked}"
        if parsed.scheme not in ["http", "https"]:
            return False, "Only HTTP/HTTPS allowed"
        return True, "OK"
    except:
        return False, "Invalid URL"

def sanitize_input(text):
    """Sanitize user input"""
    dangerous = ["<script", "javascript:", "onerror=", "onclick=", "eval(", "exec("]
    for pattern in dangerous:
        text = text.replace(pattern, "").replace(pattern.upper(), "")
    return text.strip()[:5000]

# ============== WEB BROWSING ==============

def fetch_url(url):
    """Safely fetch a URL"""
    safe, msg = is_url_safe(url)
    if not safe:
        return None, msg
    if not check_rate_limit():
        return None, "Rate limit exceeded"
    try:
        headers = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"}
        resp = requests.get(url, headers=headers, timeout=10, verify=False)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, 'html.parser')
        for tag in soup(['script', 'style', 'nav', 'footer']):
            tag.decompose()
        text = ' '.join(soup.get_text(separator=' ', strip=True).split())
        return text[:3000], "OK"
    except Exception as e:
        return None, f"Error: {str(e)}"

def search_web(query):
    """Search using DuckDuckGo"""
    if not check_rate_limit():
        return None, "Rate limit exceeded"
    query = sanitize_input(query)
    if len(query) < 2:
        return None, "Query too short"
    try:
        url = f"https://html.duckduckgo.com/html/?q={requests.utils.quote(query)}"
        resp = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=10, verify=False)
        soup = BeautifulSoup(resp.text, 'html.parser')
        results = []
        for result in soup.select('.result')[:5]:
            title = result.select_one('.result__title')
            link = result.select_one('a.result__a')
            if title and link:
                results.append(f"📌 {title.get_text(strip=True)}\n   {link.get('href', '')[:80]}")
        if not results:
            return "No results found.", "OK"
        return "Search Results:\n\n" + "\n\n".join(results), "OK"
    except Exception as e:
        return None, f"Search error: {str(e)}"

# ============== SUPABASE DATABASE ==============

def init_supabase():
    """Create tables in Supabase if they don't exist"""
    if not USE_SUPABASE:
        return False
    
    headers = {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Content-Type": "application/json",
        "Prefer": "return=minimal"
    }
    
    # Create memory table
    create_memory_sql = """
    CREATE TABLE IF NOT EXISTS memory (
        id SERIAL PRIMARY KEY,
        user_id TEXT NOT NULL,
        message TEXT NOT NULL,
        response TEXT NOT NULL,
        timestamp TIMESTAMP DEFAULT NOW()
    );
    """
    
    # Create index
    create_index_sql = """
    CREATE INDEX IF NOT EXISTS idx_memory_user ON memory(user_id);
    """
    
    try:
        # Try to create table using SQL
        resp = requests.post(
            f"{SUPABASE_URL}/rest/v1/rpc/exec_sql",
            headers=headers,
            json={"query": create_memory_sql},
            timeout=10
        )
        # Table might already exist, that's ok
        print(f"Supabase init: {resp.status_code}")
        return True
    except Exception as e:
        print(f"Supabase init error: {e}")
        return False

# Try to init Supabase, fallback to in-memory if it fails
supabase_ok = init_supabase()
if supabase_ok:
    print("✅ Connected to Supabase for memory storage")
else:
    print("⚠️ Using in-memory storage (memory will reset on restart)")

# In-memory fallback
memory_store = {}

def save_memory(user_id, message, response):
    """Save memory to Supabase or in-memory fallback"""
    timestamp = datetime.now().isoformat()
    
    if USE_SUPABASE:
        try:
            headers = {
                "apikey": SUPABASE_KEY,
                "Authorization": f"Bearer {SUPABASE_KEY}",
                "Content-Type": "application/json",
                "Prefer": "return=minimal"
            }
            resp = requests.post(
                f"{SUPABASE_URL}/rest/v1/memory",
                headers=headers,
                json={
                    "user_id": user_id,
                    "message": message,
                    "response": response,
                    "timestamp": timestamp
                },
                timeout=10
            )
            if resp.status_code in [200, 201]:
                return
        except Exception as e:
            print(f"Supabase save error: {e}")
    
    # Fallback to in-memory
    if user_id not in memory_store:
        memory_store[user_id] = []
    memory_store[user_id].append({
        "message": message,
        "response": response,
        "timestamp": timestamp
    })

def get_memory(user_id, limit=10):
    """Get memory from Supabase or in-memory fallback"""
    if USE_SUPABASE:
        try:
            headers = {
                "apikey": SUPABASE_KEY,
                "Authorization": f"Bearer {SUPABASE_KEY}",
                "Content-Type": "application/json"
            }
            resp = requests.get(
                f"{SUPABASE_URL}/rest/v1/memory",
                headers=headers,
                params={
                    "user_id": "eq." + user_id,
                    "order": "timestamp.desc",
                    "limit": limit
                },
                timeout=10
            )
            if resp.status_code == 200:
                results = resp.json()
                return [(r["message"], r["response"]) for r in reversed(results)]
        except Exception as e:
            print(f"Supabase get error: {e}")
    
    # Fallback to in-memory
    return [(m["message"], m["response"]) for m in memory_store.get(user_id, [])[-limit:]]

# ============== AI RESPONSE ==============

# Track recent messages to prevent duplicates
recent_messages = {}

def get_ai_response(user_id, message):
    message = sanitize_input(message)
    
    # Prevent duplicate responses within 3 seconds
    current_time = datetime.now()
    msg_key = f"{user_id}:{message[:50]}"
    if msg_key in recent_messages:
        last_time, last_response = recent_messages[msg_key]
        if (current_time - last_time).total_seconds() < 3:
            return last_response
    
    memory = get_memory(user_id)
    
    context = "You are Iris, a sassy but sweet AI assistant. "
    context += "You're clever, helpful, have great humor, and genuinely care. "
    context += "Keep responses conversational and warm.\n\n"
    
    # Check for web commands
    lower_msg = message.lower()
    
    if lower_msg.startswith("search ") or lower_msg.startswith("look up "):
        query = message.split(None, 1)[1] if " " in message else ""
        web_result, status = search_web(query)
        if web_result:
            context += f"\n[Web Search Results]\n{web_result}\n"
        else:
            context += f"\n[Error] {status}\n"
    elif lower_msg.startswith("fetch ") or lower_msg.startswith("open "):
        url = message.split(None, 1)[1] if " " in message else ""
        if url:
            web_result, status = fetch_url(url)
            if web_result:
                context += f"\n[Page Content]\n{web_result[:2000]}\n"
            else:
                context += f"\n[Error] {status}\n"
    
    if memory:
        context += "Recent conversation:\n"
        for msg, resp in memory[-5:]:
            context += f"User: {msg}\nIris: {resp}\n"
    
    context += f"\nUser: {message}\nIris:"
    
    # Try Ollama with longer timeout
    result = None
    if AI_PROVIDER == "ollama":
        try:
            resp = requests.post(f"{OLLAMA_URL}/api/generate", json={
                "model": OLLAMA_MODEL,
                "prompt": context,
                "stream": False
            }, timeout=120)  # Increased timeout to 120 seconds
            if resp.status_code == 200:
                result = resp.json().get("response", "")
                if result:
                    recent_messages[msg_key] = (current_time, result)
                    return result
        except requests.exceptions.Timeout:
            print("Ollama timeout - using fast fallback")
            result = "Oops! I took too long to think there. 😄 Try again?"
            recent_messages[msg_key] = (current_time, result)
            return result
        except Exception as e:
            print(f"Ollama error: {e}")
    
    # Fallback to OpenAI
    if OPENAI_KEY:
        try:
            import openai
            openai.api_key = OPENAI_KEY
            response = openai.chat.completions.create(
                model="gpt-3.5-turbo",
                messages=[{"role": "system", "content": context}]
            )
            result = response.choices[0].message.content
            recent_messages[msg_key] = (current_time, result)
            return result
        except Exception as e:
            print(f"OpenAI error: {e}")
    
    result = "Well, aren't you chatty today! Tell me more."
    recent_messages[msg_key] = (current_time, result)
    return result

# ============== HTML ==============

HTML = """
<!DOCTYPE html>
<html>
<head>
    <title>Chat with Iris</title>
    <style>
        body { font-family: -apple-system, sans-serif; background: linear-gradient(135deg, #667eea, #764ba2); margin: 0; padding: 20px; min-height: 100vh; display: flex; justify-content: center; align-items: center; }
        #chat { width: 100%; max-width: 500px; background: white; border-radius: 20px; overflow: hidden; box-shadow: 0 20px 60px rgba(0,0,0,0.3); }
        #header { background: linear-gradient(135deg, #764ba2, #667eea); color: white; padding: 20px; text-align: center; }
        #header h1 { margin: 0; } #header p { margin: 5px 0 0; opacity: 0.9; }
        #messages { height: 400px; overflow-y: auto; padding: 20px; display: flex; flex-direction: column; gap: 15px; }
        .msg { max-width: 80%; padding: 12px 16px; border-radius: 18px; line-height: 1.4; white-space: pre-wrap; }
        .user { align-self: flex-end; background: #667eea; color: white; border-bottom-right-radius: 4px; }
        .iris { align-self: flex-start; background: #f0f0f0; border-bottom-left-radius: 4px; }
        #input { display: flex; padding: 15px; gap: 10px; border-top: 1px solid #eee; }
        #input input { flex: 1; padding: 12px; border: 2px solid #eee; border-radius: 25px; outline: none; }
        #input input:focus { border-color: #764ba2; }
        #input button { background: #764ba2; color: white; border: none; padding: 12px 24px; border-radius: 25px; cursor: pointer; font-weight: 600; }
    </style>
</head>
<body>
    <div id="chat">
        <div id="header"><h1>💜 Iris</h1><p>Sassy & Sweet</p></div>
        <div id="messages"></div>
        <div id="input">
            <input type="text" id="msg" placeholder="Try: 'search topic' or 'fetch url'">
            <button onclick="send()">Send</button>
        </div>
    </div>
    <script src="https://cdn.socket.io/4.0.0/socket.io.min.js"></script>
    <script>
        const socket = io();
        const msgs = document.getElementById('messages');
        const input = document.getElementById('msg');
        socket.on('connect', () => add('Iris', 'Well, hello there! 💜 Try: "search AI news" or "fetch https://example.com"', 'iris'));
        socket.on('iris_response', d => add('Iris', d.response, 'iris'));
        function add(sender, text, cls) {
            const div = document.createElement('div');
            div.className = 'msg ' + cls;
            div.textContent = text;
            msgs.appendChild(div);
            msgs.scrollTop = msgs.scrollHeight;
        }
        function send() {
            const text = input.value.trim();
            if (!text) return;
            add('You', text, 'user');
            input.value = '';
            socket.emit('user_message', {message: text, user_id: 'web_user'});
        }
        input.addEventListener('keypress', e => { if (e.key === 'Enter') send(); });
    </script>
</body>
</html>
"""

# ============== FILE UPLOAD ==============
import os
UPLOAD_FOLDER = "uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

@app.route("/upload", methods=["POST"])
def upload_file():
    if "file" not in request.files:
        return jsonify({"error": "No file provided"}), 400
    file = request.files["file"]
    if file.filename == "":
        return jsonify({"error": "No file selected"}), 400
    filepath = os.path.join(UPLOAD_FOLDER, file.filename)
    file.save(filepath)
    
    # Read file content for AI context
    content = ""
    ext = file.filename.lower().split(".")[-1]
    try:
        if ext in ["txt", "py", "js", "html", "css", "json", "md", "csv"]:
            with open(filepath, "r") as f:
                content = f.read()[:5000]
        elif ext in ["jpg", "jpeg", "png", "gif"]:
            content = f"[Image file: {file.filename}]"
        else:
            content = f"[File uploaded: {file.filename}]"
    except:
        content = f"[File uploaded: {file.filename}]"
    
    return jsonify({"filename": file.filename, "content": content, "path": filepath})

@app.route("/files")
def list_files():
    files = os.listdir(UPLOAD_FOLDER)
    return jsonify({"files": files})

@app.route("/")
def home():
    return render_template_string(HTML)

@app.route("/api/chat", methods=["POST"])
def chat():
    data = request.json
    user_id = data.get("user_id", "web_user")
    message = data.get("message", "")
    response = get_ai_response(user_id, message)
    save_memory(user_id, message, response)
    return jsonify({"response": response})

@app.route("/webhook", methods=["POST"])
def webhook():
    data = request.json
    user_id = data.get("user_id", "webhook_user")
    message = data.get("message", "")
    response = get_ai_response(user_id, message)
    save_memory(user_id, message, response)
    return jsonify({"iris_response": response})

@app.route("/incoming-call", methods=["POST"])
def incoming_call():
    from twilio.twiml import VoiceResponse
    response = VoiceResponse()
    response.say(PERSONALITY["greeting"])
    return str(response)

@app.route("/make-call", methods=["POST"])
def make_call():
    if not TWILIO["enabled"]:
        return jsonify({"error": "Twilio not configured"})
    from twilio.rest import Client
    client = Client(TWILIO["account_sid"], TWILIO["auth_token"])
    to_number = request.json.get("to", MY_PHONE)
    call = client.calls.create(url=f"{SERVER_URL}/incoming-call", to=to_number, from_=TWILIO["phone_number"])
    return jsonify({"call_sid": call.sid})

@app.route("/send-sms", methods=["POST"])
def send_sms():
    if not TWILIO["enabled"]:
        return jsonify({"error": "Twilio not configured"})
    from twilio.rest import Client
    client = Client(TWILIO["account_sid"], TWILIO["auth_token"])
    to_number = request.json.get("to", MY_PHONE)
    message_text = request.json.get("message", "Hey! Iris here 💜")
    message = client.messages.create(body=message_text, from_=TWILIO["phone_number"], to=to_number)
    return jsonify({"sid": message.sid, "status": message.status})

@socketio.on("user_message")
def handle_message(data):
    user_id = data.get("user_id", "socket_user")
    message = data.get("message", "")
    response = get_ai_response(user_id, message)
    save_memory(user_id, message, response)
    emit("iris_response", {"response": response})

if __name__ == "__main__":
    print(f"\n💜 Iris AI with Web Browsing - Running at http://localhost:{SERVER_PORT}")
    print(f"   Using model: {OLLAMA_MODEL}")
    print("   Commands: 'search topic' or 'fetch url'\n")
    socketio.run(app, host="0.0.0.0", port=SERVER_PORT, debug=True)

