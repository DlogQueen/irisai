# Iris AI Agent 💜

A sassy & sweet personal AI assistant with phone, web browsing, and safety protocols.

## Features
- 💬 **Web Chat** - Chat at http://localhost:5001
- 🔍 **Web Search** - "search topic" to search DuckDuckGo
- 🌐 **Fetch URLs** - "fetch url" to get page content
- 📞 **Phone Calls** - Twilio integration
- 💬 **SMS** - Send text messages
- 🔗 **Webhooks** - HTTP POST endpoints
- 🧠 **Memory** - Remembers conversations
- 🛡️ **Safety** - Rate limiting, input sanitization, blocked domains

## Commands
```
search AI news    # Search DuckDuckGo
fetch https://example.com  # Get page content
```

## Safety Protocols
- ✅ Rate limiting (30 requests/minute)
- ✅ Input sanitization (blocks scripts/injections)
- ✅ Blocked dangerous domains
- ✅ Only HTTP/HTTPS allowed
- ✅ Content filtering

## To Run
```bash
cd /Users/ryleighjade/Desktop/iris_ai
python main.py
```

Then open http://localhost:5001

