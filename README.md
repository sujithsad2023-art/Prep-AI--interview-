# PrepAI — Voice-First AI Interview Studio

A modern, local-first, voice-enabled **AI Interview Preparation Platform** built with **Python**, **Streamlit**, **Ollama (`qwen2.5:3b`)**, **faster-whisper**, **Piper TTS**, **Plotly**, **Pydantic**, and **SQLite**.

No paid APIs. No API keys required. Everything runs privately on your machine.

---

## What's New in PrepAI v2

- **Voice-First Interview System**
  - Candidate voice recording via microphone with animated mic visualizer and local **faster-whisper** speech-to-text (auto-detects CUDA on RTX GPUs with CPU fallback).
  - Text fallback appears only when microphone/STT is unavailable or toggled open.
  - AI interviewer speaks welcomes, questions, follow-ups, transitions, and final feedback using **Piper TTS** (3 local neural ONNX voices on CPU, 0 VRAM used) with an anti-overlap waveform audio player (**Play / Pause / Replay / Stop**, **Speed**, **Volume**). Falls back to browser Web Speech API if local voice files are absent.
- **4-Item Fixed Bottom Navigation**
  - **Home**: Personalized dashboard, prominent live Ollama status banner, animated **Light / Dark theme toggle** (persisted in SQLite), KPIs, recent score trend, quick start / resume.
  - **Interview**: Setup → **Liquid-Glass Voice Interview Room** → Completion & spoken feedback. Active interviews survive tab switching.
  - **Stats**: Consolidated **Overview & Trends** (including Clarity & Confidence proxy trends), **Detailed Report** (Plotly radar & bars + Markdown/JSON downloads), and **History Archive** (filters, resume, delete, clear-all confirmation).
  - **Profile**: Profile editor, **Aiden / Sophia / Alex** voice profile selection & live preview, audio playback defaults, theme & Whisper model preferences, About & Help.
- **Refined Dual Themes & Transitions**
  - Soft minimal **Light Mode** (`#F6F7FB` canvas, `#FFFFFF` cards, `#202334` text, `#73788B` muted, `#7775E8` accent, `#E8EAF2` borders).
  - Sleek **Dark Studio Mode** with subtle **Liquid-Glass** styling on the Interview tab and lightweight CSS page transitions.
- **Security, State & Reliability Hardening**
  - Prompt-injection XML delimiter fencing + deterministic guardrail blocking score override attempts.
  - Few-shot calibrated `qwen2.5:3b` evaluation prompts + full answer length preservation (no silent 3,500-char truncation).
  - Fixed `Skip Question` loop (`is_skipped` persisted in SQLite), fixed cross-session state bleed on Resume, persisted follow-up counts, bounded Ollama retry budget, non-destructive versioned SQLite migrations (`PRAGMA user_version`), safe JSON parsing, `clamp_score` rejection of `bool`/`inf`, resume upload size/page/zip-bomb limits.

---

## Voice Profiles

| Voice | Persona | Best For | Local Piper Model |
| :--- | :--- | :--- | :--- |
| **Aiden** | Male · Calm, formal, clear | Technical Interviews | `en_US-ryan-medium` |
| **Sophia** | Female · Warm, natural, encouraging | HR & General Interviews | `en_US-amy-medium` |
| **Alex** | Neutral · Balanced, direct | Mixed Interviews | `en_US-libritts_r-medium` |

---

## Prerequisites & Hardware

- **Python 3.10+** (verified on Python `3.14.0`, Windows)
- **Ollama** running locally with `qwen2.5:3b`:
  ```powershell
  ollama serve
  ollama pull qwen2.5:3b
  ```
- **Recommended Hardware**: 16 GB RAM, 4–6 GB VRAM GPU (verified on RTX 3050 6GB Laptop GPU). Piper TTS runs on CPU (0 VRAM); faster-whisper auto-uses CUDA `int8_float16` or falls back to CPU `int8`.

---

## Setup & Installation

```powershell
pip install -r requirements.txt
```

Download the 3 local Piper ONNX voice models (~200 MB total into `models/piper/`):

```powershell
python -m piper_tts.download_voices --download-dir models/piper en_US-ryan-medium en_US-amy-medium en_US-libritts_r-medium
```

---

## Launch

```powershell
streamlit run app.py
```

*(On Windows systems where `python` points to the Microsoft Store stub:)*

```powershell
& "C:\Users\Sujith Sivakumar\AppData\Local\Programs\Python\Python314\python.exe" -m streamlit run app.py
```

---

## Run Tests

All tests use isolated temporary SQLite databases (never touching `data/interview_bot.db`):

```powershell
pytest -v
```

---

## Deploying Worldwide (Architecture Note)

PrepAI is currently architected as a **100% local single-user app** (local `localhost:11434` Ollama, local SQLite, local GPU Whisper). To publish publicly worldwide so any visitor can open a URL without installing Ollama:
1. Replace SQLite with managed Postgres (e.g. Supabase/Neon) with per-user auth so sessions are isolated.
2. Point `OLLAMA_BASE_URL` to a hosted LLM server (e.g., GPU VM running Ollama/vLLM, Modal, RunPod, or Groq/Gemini API adapter behind the existing service interface).
3. Run `faster-whisper` and `piper-tts` on a backend API container (FastAPI + GPU/CPU worker) or Hugging Face Spaces / Docker, keeping the Streamlit frontend lightweight.
4. Add HTTPS (required by browsers for `navigator.mediaDevices.getUserMedia` microphone access on non-`localhost` origins).
