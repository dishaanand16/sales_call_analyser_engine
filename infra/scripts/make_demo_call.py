"""Make a synthetic two-channel call from a script with Windows text-to-speech (SAPI).

Agent on the left channel, customer on the right. For testing only: synthetic voices are much
cleaner than real phone audio, so results here say little about real-call accuracy.

    python infra/scripts/make_demo_call.py infra/demo/call_fleet.json data/demo/call_fleet.wav
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

PS = r"""
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$v = $s.GetInstalledVoices() |
  Where-Object { $_.VoiceInfo.Name -like "*{voice}*" } | Select-Object -First 1
if ($v) { $s.SelectVoice($v.VoiceInfo.Name) }
$s.Rate = 1
$s.SetOutputToWaveFile('{out}')
$s.Speak([IO.File]::ReadAllText('{text}'))
$s.Dispose()
"""


def main(script: Path, out: Path) -> None:
    spec = json.loads(script.read_text(encoding="utf-8"))
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp())
    inputs, filters, t = [], [], 0.4
    for i, (role, text) in enumerate(spec["lines"]):
        wav, txt = tmp / f"{i}.wav", tmp / f"{i}.txt"
        txt.write_text(text, encoding="utf-8")
        voice = spec["agent_voice"] if role == "agent" else spec["customer_voice"]
        ps = PS.replace("{voice}", voice).replace("{out}", str(wav)).replace("{text}", str(txt))
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True)
        dur = float(
            subprocess.run(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-show_entries",
                    "format=duration",
                    "-of",
                    "csv=p=0",
                    str(wav),
                ],
                capture_output=True,
                text=True,
                check=True,
            ).stdout
        )
        side = "c0=c0|c1=0*c0" if role == "agent" else "c0=0*c0|c1=c0"
        inputs += ["-i", str(wav)]
        filters.append(f"[{i}]aresample=16000,pan=stereo|{side},adelay={int(t * 1000)}:all=1[a{i}]")
        t += dur + 0.5
    mix = "".join(f"[a{i}]" for i in range(len(spec["lines"])))
    graph = ";".join(filters) + f";{mix}amix=inputs={len(spec['lines'])}:normalize=0[out]"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            *inputs,
            "-filter_complex",
            graph,
            "-map",
            "[out]",
            "-ar",
            "16000",
            str(out),
        ],
        check=True,
    )
    print(f"Wrote {out} ({t:.0f} s)")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
