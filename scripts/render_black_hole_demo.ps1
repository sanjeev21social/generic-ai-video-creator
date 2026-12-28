# Render the 42-second "What Happens Inside a Black Hole?" motion-graphics demo MP4 on Windows.
# Uses Remotion (1280x720 @ 24 FPS, concurrency=1) + local Windows SAPI5 TTS + evolving CC0 music + FFmpeg.
$ErrorActionPreference = "Stop"

$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$DemoDir = Join-Path $Root "demo"
$RemotionDir = Join-Path $Root "remotion"
$PythonExe = Join-Path $Root ".venv\Scripts\python.exe"
$RemotionCmd = Join-Path $RemotionDir "node_modules\.bin\remotion.cmd"

if (-not (Test-Path $RemotionCmd)) {
    Write-Host "[ERROR] Remotion is not installed. Run: npm --prefix remotion install" -ForegroundColor Red
    exit 1
}
if (-not (Test-Path $PythonExe)) {
    Write-Host "[ERROR] Python .venv not found. Run: .\scripts\install_dependencies.ps1" -ForegroundColor Red
    exit 1
}
if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
    Write-Host "[ERROR] FFmpeg not found. Run: winget install Gyan.FFmpeg" -ForegroundColor Red
    exit 1
}

New-Item -ItemType Directory -Force -Path $DemoDir | Out-Null

Write-Host "=== Rendering Black Hole Motion Graphics Demo (720p @ 24 FPS) ===" -ForegroundColor Cyan

# Step 1: Generate narration WAVs (Windows SAPI5) + evolving cosmic music + exact synced props JSON
$pyScript = @'
import json
from pathlib import Path
from backend.providers.tts import LocalTTSProvider, concatenate_wavs
from backend.providers.music import LocalMusicLibraryProvider

root = Path(r"__ROOT__")
demo_dir = root / "demo"
demo_dir.mkdir(parents=True, exist_ok=True)
base_props = json.loads((root / "remotion" / "sample-black-hole.json").read_text(encoding="utf-8"))

tts = LocalTTSProvider()
segs = []
cursor = 0.0
subtitles = []
for scene in base_props["scenes"]:
    seg_path = demo_dir / f"scene_{scene['scene_number']:03d}.wav"
    res = tts.synthesize(scene["narration_text"], seg_path, language="English")
    dur = max(3.0, round(res.duration_sec + 0.35, 3))
    scene["duration_sec"] = dur
    segs.append(seg_path)
    # Build synced subtitle cues split roughly across sentences
    parts = [p.strip() for p in scene["narration_text"].split(". ") if p.strip()]
    total_chars = max(1, sum(len(p) for p in parts))
    sub_cur = cursor
    for i, part in enumerate(parts):
        sdur = dur * (len(part) / total_chars)
        end = cursor + dur if i == len(parts) - 1 else sub_cur + sdur
        subtitles.append({"start_sec": round(sub_cur, 3), "end_sec": round(end, 3), "text": part.rstrip(".") + "."})
        sub_cur = end
    cursor += dur

base_props["subtitles"] = subtitles
narration_wav = demo_dir / "narration_master.wav"
total_dur = concatenate_wavs(segs, narration_wav, pause_sec=0.35)

music_wav = demo_dir / "background_music.wav"
LocalMusicLibraryProvider().ensure_background_track(music_wav, duration_sec=max(10.0, total_dur), mood="cosmic")
base_props["music_enabled"] = True

props_out = demo_dir / "black_hole_props.json"
props_out.write_text(json.dumps(base_props, indent=2, ensure_ascii=False), encoding="utf-8")
print(f"AUDIO_READY duration={total_dur:.2f}s scenes={len(segs)}")
'@
$pyScript = $pyScript.Replace("__ROOT__", $Root)
$tmpPy = Join-Path $DemoDir "_prep_demo.py"
Set-Content -Path $tmpPy -Value $pyScript -Encoding UTF8

& $PythonExe $tmpPy
if ($LASTEXITCODE -ne 0) { throw "Failed preparing demo narration/music." }
Remove-Item $tmpPy -Force -ErrorAction SilentlyContinue

# Step 2: Render animated video via Remotion (reuse Chrome or Edge if installed)
$SilentMp4 = Join-Path $DemoDir "black_hole_silent.mp4"
$FinalMp4 = Join-Path $DemoDir "black-hole-motion-demo.mp4"
$PropsJson = Join-Path $DemoDir "black_hole_props.json"

$browserCandidates = @(
    "$env:PROGRAMFILES\Google\Chrome\Application\chrome.exe",
    "${env:PROGRAMFILES(X86)}\Google\Chrome\Application\chrome.exe",
    "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe",
    "${env:PROGRAMFILES(X86)}\Microsoft\Edge\Application\msedge.exe",
    "$env:PROGRAMFILES\Microsoft\Edge\Application\msedge.exe"
)
$browser = $browserCandidates | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1

$remArgs = @(
    "render", "src/index.ts", "MotionVideo", $SilentMp4,
    "--props=$PropsJson", "--concurrency=1",
    "--codec=h264", "--pixel-format=yuv420p", "--crf=23", "--overwrite"
)
if ($browser) {
    Write-Host "Reusing installed browser: $browser" -ForegroundColor Gray
    $remArgs += "--browser-executable=$browser"
}

Push-Location $RemotionDir
& $RemotionCmd @remArgs
$remExit = $LASTEXITCODE
Pop-Location
if ($remExit -ne 0) { throw "Remotion render failed with exit code $remExit" }

# Step 3: Mux narration + ducked cosmic background music with FFmpeg
$NarrationWav = Join-Path $DemoDir "narration_master.wav"
$MusicWav = Join-Path $DemoDir "background_music.wav"
& ffmpeg -y -i $SilentMp4 -i $NarrationWav -stream_loop -1 -i $MusicWav `
    -filter_complex "[1:a]loudnorm=I=-16:TP=-1.5:LRA=11[nar];[2:a]volume=0.14[mus];[nar][mus]amix=inputs=2:duration=first:dropout_transition=2[aout]" `
    -map "0:v" -map "[aout]" -c:v copy -c:a aac -b:a 128k -shortest -movflags +faststart $FinalMp4
if ($LASTEXITCODE -ne 0) { throw "FFmpeg mux failed." }

Remove-Item $SilentMp4 -Force -ErrorAction SilentlyContinue

# Step 4: Write quality report via ffprobe
$ReportPath = Join-Path $DemoDir "render_quality_report.json"
& ffprobe -v quiet -print_format json -show_format -show_streams $FinalMp4 | Set-Content -Path $ReportPath -Encoding UTF8

Write-Host "`n[OK] Demo video ready: $FinalMp4" -ForegroundColor Green
Write-Host "[OK] Quality report : $ReportPath" -ForegroundColor Green
