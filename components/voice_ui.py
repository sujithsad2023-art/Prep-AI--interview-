"""Reusable browser voice UI components (anti-overlap TTS player & animated mic status)."""

from __future__ import annotations

import base64
import json
from typing import Any

import streamlit as st

from config import get_voice_profile
from utils.helpers import safe_html


def render_audio_player_widget(
    *,
    payload: dict[str, Any] | None,
    theme: str = "dark",
    speed: float = 1.0,
    volume: float = 1.0,
    auto_play: bool = False,
) -> None:
    """Render a persistent, anti-overlap AI speech player with waveform, speed & volume.

    Supports both:
      - Local WAV bytes synthesized by Piper TTS (base64 data URI)
      - Browser Web Speech API fallback when Piper audio bytes are unavailable
    """
    is_light = theme == "light"
    bg = "#FFFFFF" if is_light else "rgba(20, 27, 52, 0.72)"
    border = "#E8EAF2" if is_light else "rgba(148, 163, 184, 0.22)"
    fg = "#202334" if is_light else "#F1F5F9"
    muted = "#73788B" if is_light else "#94A3B8"
    accent = "#7775E8" if is_light else "#8B88FF"
    btn_bg = "#F1F3FA" if is_light else "rgba(255,255,255,0.08)"

    if not payload:
        return

    text = str(payload.get("text") or "")
    audio_b64 = ""
    audio_bytes: bytes | None = payload.get("audio_bytes")
    if audio_bytes:
        audio_b64 = base64.b64encode(audio_bytes).decode("ascii")

    mime = str(payload.get("mime_type") or "audio/wav")
    engine = str(payload.get("engine") or "web_speech")
    voice_id = str(payload.get("voice_id") or "aiden")
    profile = get_voice_profile(voice_id)
    play_id = str(payload.get("play_id") or "default")

    config_json = json.dumps(
        {
            "playId": play_id,
            "text": text,
            "audioB64": audio_b64,
            "mime": mime,
            "engine": engine,
            "speed": max(0.75, min(1.5, float(speed))),
            "volume": max(0.0, min(1.0, float(volume))),
            "autoPlay": bool(auto_play),
            "voiceName": profile.name,
            "hints": list(profile.web_speech_hint),
            "pitch": profile.web_speech_pitch,
            "label": str(payload.get("label") or f"{profile.name} is ready"),
        }
    )

    html_doc = f"""
    <!doctype html>
    <html>
    <head>
    <meta charset="utf-8" />
    <style>
      * {{ box-sizing: border-box; font-family: Inter, -apple-system, BlinkMacSystemFont, sans-serif; }}
      body {{ margin: 0; padding: 2px; background: transparent; color: {fg}; overflow: hidden; }}
      .player {{
        display: flex; align-items: center; justify-content: space-between; gap: 12px;
        flex-wrap: wrap;
        background: {bg};
        border: 1px solid {border};
        border-radius: 16px;
        padding: 10px 14px;
        backdrop-filter: blur(14px);
      }}
      .left {{ display: flex; align-items: center; gap: 10px; min-width: 170px; }}
      .wave {{ display: inline-flex; align-items: center; gap: 3px; height: 22px; }}
      .bar {{
        width: 3px; height: 6px; border-radius: 99px; background: {accent}; opacity: 0.45;
        transition: height 0.18s ease, opacity 0.18s ease;
      }}
      .speaking .bar {{ opacity: 1; animation: w 0.9s ease-in-out infinite; }}
      .speaking .bar:nth-child(2) {{ animation-delay: 0.12s; }}
      .speaking .bar:nth-child(3) {{ animation-delay: 0.24s; }}
      .speaking .bar:nth-child(4) {{ animation-delay: 0.36s; }}
      .speaking .bar:nth-child(5) {{ animation-delay: 0.18s; }}
      @keyframes w {{ 0%, 100% {{ height: 5px; }} 50% {{ height: 21px; }} }}
      .meta {{ line-height: 1.25; }}
      .status {{ font-size: 12px; font-weight: 700; color: {fg}; }}
      .sub {{ font-size: 11px; color: {muted}; }}
      .controls {{ display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }}
      button {{
        border: 1px solid {border}; background: {btn_bg}; color: {fg};
        border-radius: 10px; padding: 6px 10px; font-size: 12px; font-weight: 600;
        cursor: pointer; transition: all 0.16s ease;
      }}
      button:hover {{ border-color: {accent}; color: {accent}; }}
      button.primary {{ background: {accent}; color: #fff; border-color: {accent}; }}
      button.primary:hover {{ opacity: 0.92; color: #fff; }}
      .sliders {{ display: flex; align-items: center; gap: 8px; font-size: 11px; color: {muted}; }}
      input[type="range"] {{ width: 64px; accent-color: {accent}; cursor: pointer; }}
    </style>
    </head>
    <body>
      <div class="player" id="playerBox">
        <div class="left">
          <div class="wave" id="waveAnim">
            <div class="bar"></div><div class="bar"></div><div class="bar"></div><div class="bar"></div><div class="bar"></div>
          </div>
          <div class="meta">
            <div class="status" id="statusLabel">{safe_html(payload.get("label") or f"{profile.name} ready")}</div>
            <div class="sub" id="engineSub">{"Local Piper TTS" if audio_b64 else "Browser Voice Fallback"}</div>
          </div>
        </div>
        <div class="controls">
          <button class="primary" id="btnPlayPause">Play</button>
          <button id="btnReplay">Replay</button>
          <button id="btnStop">Stop</button>
          <div class="sliders">
            <label>Spd <span id="spdVal">1.0x</span></label>
            <input type="range" id="spdRange" min="0.75" max="1.45" step="0.05" value="{speed:.2f}" />
            <label>Vol</label>
            <input type="range" id="volRange" min="0" max="1" step="0.05" value="{volume:.2f}" />
          </div>
        </div>
      </div>

      <script>
        const cfg = {config_json};

        // Safely access window.parent; fall back to local window if cross-origin blocked
        function getSafeHostWindow() {{
          try {{
            const pw = window.parent;
            if (pw && pw !== window) {{
              // Probe property access to trigger SecurityError inside try/catch if cross-origin
              void pw.location.href;
              return pw;
            }}
          }} catch (e) {{}}
          return window;
        }}

        function getSpeechSynth(win) {{
          try {{
            if (win && win.speechSynthesis) return win.speechSynthesis;
          }} catch (e) {{}}
          try {{
            if (window.speechSynthesis) return window.speechSynthesis;
          }} catch (e) {{}}
          return null;
        }}

        const hostWin = getSafeHostWindow();
        const box = document.getElementById("playerBox");
        const statusEl = document.getElementById("statusLabel");
        const btnPlay = document.getElementById("btnPlayPause");
        const btnReplay = document.getElementById("btnReplay");
        const btnStop = document.getElementById("btnStop");
        const spdRange = document.getElementById("spdRange");
        const spdVal = document.getElementById("spdVal");
        const volRange = document.getElementById("volRange");

        let isPaused = false;
        let isSpeaking = false;
        let localAudio = null;
        spdVal.textContent = parseFloat(cfg.speed).toFixed(2).replace(/\\.00$/, "") + "x";

        function getSharedAudio() {{
          try {{ return hostWin.__prepaiAudio || localAudio; }} catch (e) {{ return localAudio; }}
        }}

        function setSharedAudio(audio) {{
          localAudio = audio;
          try {{ hostWin.__prepaiAudio = audio; }} catch (e) {{}}
        }}

        // Global anti-overlap controller shared safely across reruns/iframes
        function stopAllGlobal() {{
          try {{
            const prev = getSharedAudio();
            if (prev) {{
              prev.pause();
              prev.currentTime = 0;
              setSharedAudio(null);
            }}
          }} catch (e) {{}}
          try {{
            const synth = getSpeechSynth(hostWin);
            if (synth) synth.cancel();
          }} catch (e) {{}}
          setVisual(false, "Stopped");
        }}

        function setVisual(active, label) {{
          isSpeaking = active;
          box.classList.toggle("speaking", active);
          statusEl.textContent = label;
          btnPlay.textContent = active ? "Pause" : (isPaused ? "Resume" : "Play");
        }}

        function pickBrowserVoice(synth) {{
          try {{
            const voices = (synth && synth.getVoices()) || [];
            const english = voices.filter(v => (v.lang || "").toLowerCase().startsWith("en"));
            const pool = english.length ? english : voices;
            for (const hint of (cfg.hints || [])) {{
              const found = pool.find(v => v.name.toLowerCase().includes(hint.toLowerCase()));
              if (found) return found;
            }}
            return pool[0] || null;
          }} catch (e) {{
            return null;
          }}
        }}

        function playAudio() {{
          stopAllGlobal();
          isPaused = false;
          const speed = parseFloat(spdRange.value);
          const vol = parseFloat(volRange.value);

          if (cfg.audioB64) {{
            try {{
              const audio = new Audio("data:" + cfg.mime + ";base64," + cfg.audioB64);
              audio.playbackRate = speed;
              audio.volume = vol;
              setSharedAudio(audio);
              audio.onended = () => {{ isPaused = false; setVisual(false, cfg.voiceName + " finished"); }};
              audio.onerror = () => {{ setVisual(false, "Audio playback error"); }};
              audio.play().then(() => setVisual(true, cfg.voiceName + " speaking..."))
                .catch(() => setVisual(false, "Click Play to hear " + cfg.voiceName));
            }} catch (e) {{
              setVisual(false, "Audio playback unavailable");
            }}
            return;
          }}

          try {{
            const synth = getSpeechSynth(hostWin);
            if (synth && cfg.text) {{
              const utter = new SpeechSynthesisUtterance(cfg.text);
              const v = pickBrowserVoice(synth);
              if (v) utter.voice = v;
              utter.rate = speed;
              utter.volume = vol;
              utter.pitch = cfg.pitch || 1.0;
              utter.onstart = () => setVisual(true, cfg.voiceName + " speaking...");
              utter.onend = () => {{ isPaused = false; setVisual(false, cfg.voiceName + " finished"); }};
              utter.onerror = () => {{ isPaused = false; setVisual(false, "Speech unavailable"); }};
              synth.speak(utter);
            }} else {{
              setVisual(false, "Browser speech unavailable");
            }}
          }} catch (e) {{
            setVisual(false, "Browser speech unavailable");
          }}
        }}

        btnPlay.addEventListener("click", () => {{
          try {{
            const activeAudio = getSharedAudio();
            const synth = getSpeechSynth(hostWin);
            if (isSpeaking) {{
              if (activeAudio) {{ activeAudio.pause(); isPaused = true; setVisual(false, "Paused"); }}
              else if (synth) {{ synth.pause(); isPaused = true; setVisual(false, "Paused"); }}
            }} else if (isPaused) {{
              isPaused = false;
              if (activeAudio) {{ activeAudio.play(); setVisual(true, cfg.voiceName + " speaking..."); }}
              else if (synth) {{ synth.resume(); setVisual(true, cfg.voiceName + " speaking..."); }}
            }} else {{
              playAudio();
            }}
          }} catch (e) {{
            setVisual(false, "Playback error");
          }}
        }});

        btnReplay.addEventListener("click", playAudio);
        btnStop.addEventListener("click", () => {{ isPaused = false; stopAllGlobal(); }});

        spdRange.addEventListener("input", () => {{
          const s = parseFloat(spdRange.value);
          spdVal.textContent = s.toFixed(2).replace(/\\.00$/, "") + "x";
          try {{
            const activeAudio = getSharedAudio();
            if (activeAudio) activeAudio.playbackRate = s;
          }} catch (e) {{}}
        }});
        volRange.addEventListener("input", () => {{
          const v = parseFloat(volRange.value);
          try {{
            const activeAudio = getSharedAudio();
            if (activeAudio) activeAudio.volume = v;
          }} catch (e) {{}}
        }});

        window.addEventListener("beforeunload", stopAllGlobal);

        // Only auto-play each unique playId once (safely guarded against cross-origin errors)
        let shouldAutoPlay = false;
        if (cfg.autoPlay) {{
          try {{
            if (hostWin.__prepaiLastPlayId !== cfg.playId) {{
              hostWin.__prepaiLastPlayId = cfg.playId;
              shouldAutoPlay = true;
            }}
          }} catch (e) {{
            shouldAutoPlay = true;
          }}
        }}
        if (shouldAutoPlay) {{
          setTimeout(playAudio, 120);
        }}
      </script>
    </body>
    </html>
    """
    st.iframe(html_doc, height=76)


def render_mic_visualizer_banner(status_text: str, *, active: bool = False, theme: str = "dark") -> None:
    """Render an animated microphone status indicator above the voice recorder control."""
    is_light = theme == "light"
    fg = "#202334" if is_light else "#F1F5F9"
    muted = "#73788B" if is_light else "#94A3B8"
    accent = "#7775E8" if is_light else "#8B88FF"
    ring_bg = "rgba(119,117,232,0.12)" if is_light else "rgba(139,136,255,0.16)"
    dot = "#10B981" if active else accent

    st.iframe(
        f"""
        <!doctype html>
        <html><head><meta charset="utf-8"/>
        <style>
          * {{ box-sizing: border-box; font-family: Inter, sans-serif; }}
          body {{ margin: 0; background: transparent; overflow: hidden; }}
          .wrap {{ display:flex; align-items:center; justify-content:center; gap:14px; padding:10px 4px; }}
          .mic-circle {{
            width: 48px; height: 48px; border-radius: 50%;
            background: {ring_bg};
            border: 1.5px solid {dot};
            display:flex; align-items:center; justify-content:center;
            position: relative;
          }}
          .mic-circle.pulse::after {{
            content: ''; position: absolute; inset: -6px; border-radius: 50%;
            border: 2px solid {dot}; animation: pr 1.8s ease-out infinite;
          }}
          @keyframes pr {{ 0% {{ transform:scale(0.95); opacity:0.8; }} 100% {{ transform:scale(1.3); opacity:0; }} }}
          .txt {{ line-height: 1.3; }}
          .title {{ font-size: 13px; font-weight: 700; color: {fg}; }}
          .sub {{ font-size: 11px; color: {muted}; }}
        </style></head>
        <body>
          <div class="wrap">
            <div class="mic-circle {'pulse' if active else ''}">
              <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="{dot}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
                <path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z"/>
                <path d="M19 10v2a7 7 0 0 1-14 0v-2"/>
                <line x1="12" x2="12" y1="19" y2="22"/>
              </svg>
            </div>
            <div class="txt">
              <div class="title">{safe_html(status_text)}</div>
              <div class="sub">Speak naturally · Stop when finished to transcribe locally</div>
            </div>
          </div>
        </body></html>
        """,
        height=74,
    )
