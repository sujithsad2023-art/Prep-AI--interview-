# Deploy PrepAI Worldwide for Free (Option A — Streamlit Community Cloud)

Your app now supports **dual mode automatically**:
- **Local laptop (no API keys set)** → `Ollama (qwen2.5:3b)` + `faster-whisper` + **Piper ONNX voices**
- **Streamlit Community Cloud (`GROQ_API_KEY` set in Secrets)** → **Groq Free Tier LLM** + **Groq `whisper-large-v3-turbo` STT** + **Browser Voice TTS** (public HTTPS URL, \$0, works on desktop & mobile!)

---

## Step 1 — Get a Free Groq API Key (1 minute, no credit card)
1. Go to https://console.groq.com/keys
2. Sign in and click **Create API Key**.
3. Copy your `gsk_...` key *(keep it private — never commit it to GitHub!)*.

*(Optional fallback)* You can also get a free Gemini API key at https://aistudio.google.com/app/apikey.

---

## Step 2 — Push This Project to GitHub
Make sure `.gitignore` excludes `.env`, `.streamlit/secrets.toml`, `data/*.db`, and `models/` (already configured!).

```powershell
git init
git add .
git commit -m "PrepAI v2 voice-first AI interview platform"
git branch -M main
git remote add origin https://github.com/<YOUR_USERNAME>/<YOUR_REPO>.git
git push -u origin main
```

---

## Step 3 — Deploy on Streamlit Community Cloud (Free HTTPS URL)
1. Visit https://share.streamlit.io and sign in with GitHub.
2. Click **Create app** → select your repository, branch `main`, and main file **`app.py`**.
3. Click **Advanced settings** → **Secrets** and paste:
   ```toml
   LLM_PROVIDER = "auto"
   STT_PROVIDER = "auto"
   GROQ_API_KEY = "gsk_your_actual_key_here"
   ```
   *(If you prefer Gemini instead, set `GEMINI_API_KEY = "AIza_..."`.)*
4. Click **Deploy!** — Streamlit installs the slim `requirements.txt` in ~30–60 seconds and publishes your worldwide `https://<your-app>.streamlit.app` URL (HTTPS enables browser microphone recording automatically!).

---

## Important Free-Tier Notes
- **Voice Input (STT)**: Works worldwide via Groq's free `whisper-large-v3-turbo` API (zero server RAM/GPU needed). Text fallback remains available if rate-limited.
- **Voice Output (TTS)**: Uses each visitor's built-in **Browser Web Speech API** (Aiden/Sophia/Alex voice hints + speed & volume controls). Local Piper neural voices remain active when running on your laptop.
- **Storage**: SQLite on Streamlit Community Cloud is ephemeral across container restarts/sleep. Users can download Markdown/JSON reports anytime; for permanent multi-user cloud storage, connect a free Supabase Postgres database in a future upgrade.
- **Rate Limits & Privacy**: Groq and Gemini free tiers enforce RPM/RPD caps and may use free-tier prompts for service improvement.
