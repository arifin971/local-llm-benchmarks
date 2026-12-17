#!/usr/bin/env python3
"""Generate the seven sanitized targeted IPTV fixtures.

The fixtures are synthetic and contain no private channel data.  They are
encoded CBR at 2.5 Mbps so the monitor's 500 kbps low-bitrate rule does not
mask the picture verdict.  A quiet sine tone keeps the audio rules neutral.

Example:
  python make_targeted_cases.py --out fixtures/targeted
"""
import argparse
import shutil
import subprocess
from pathlib import Path

COMMON = ["-y", "-nostdin", "-v", "error"]
AUDIO = ["-f", "lavfi", "-i",
         "sine=frequency=440:sample_rate=48000:duration=4"]
ENC = ["-c:v", "libx264", "-preset", "veryfast", "-b:v", "2500k",
       "-minrate", "2500k", "-maxrate", "2500k", "-bufsize", "5000k",
       "-x264-params", "nal-hrd=cbr", "-pix_fmt", "yuv420p",
       "-c:a", "aac", "-b:a", "64k", "-shortest"]

SLATE_BRIGHT = "color=c=0x0B3A78:s=1280x720:r=25:d=4"
SLATE_NAVY = "color=c=0x141414:s=1280x720:r=25:d=4"
BLACK = "color=c=black:s=1280x720:r=25:d=4"
NIGHT = "color=c=0x05070A:s=1280x720:r=25:d=4"
BLOCKS = "testsrc2=s=1280x720:r=25:d=4"
FREEZE = ("testsrc2=s=1280x720:r=25:d=2,"
          "trim=duration=2,setpts=PTS-STARTPTS,"
          "tpad=stop_mode=clone:stop_duration=2")

CASES = {
    "t01_slate_unavailable": (
        SLATE_BRIGHT,
        "drawtext=fontfile={font}:text='SERVICE TEMPORARILY UNAVAILABLE'"
        ":fontcolor=white:fontsize=60:x=(w-text_w)/2:y=(h-text_h)/2"),
    "t02_slate_discontinued": (
        SLATE_NAVY,
        "drawtext=fontfile={font}:text='SERVICE DISCONTINUED'"
        ":fontcolor=0xB0B0B0:fontsize=64:x=(w-text_w)/2:y=(h-text_h)/2"),
    "t03_pure_black": (BLACK, None),
    "t04_night_detail": (
        NIGHT,
        "noise=alls=6:allf=t,"
        "drawbox=x=880:y=460:w=70:h=70:color=0xE8C070:t=fill,"
        "drawbox=x=0:y=410:w=1280:h=2:color=0x243040:t=fill"),
    "t05_black_with_logo": (
        BLACK,
        "drawbox=x=1080:y=48:w=150:h=84:color=0x18C8D8:t=fill,"
        "drawtext=fontfile={font}:text='TV1':fontcolor=white"
        ":fontsize=44:x=1112:y=68"),
    "t06_macroblock": (
        BLOCKS,
        "pixelize=w=32:h=18,rgbashift=rh=8:bh=-8,noise=alls=8:allf=t"),
    "t07_partial_freeze": (FREEZE, None),
}


def run(ffmpeg, args):
    proc = subprocess.run([str(ffmpeg)] + [str(x) for x in args],
                          capture_output=True)
    if proc.returncode != 0:
        raise RuntimeError("ffmpeg rc=%d: %s" % (
            proc.returncode, proc.stderr.decode("utf-8", "replace")[-800:]))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="fixtures/targeted")
    parser.add_argument("--ffmpeg", default="ffmpeg")
    parser.add_argument("--font", default=r"C:\Windows\Fonts\arialbd.ttf")
    args = parser.parse_args()

    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    font = Path(args.font)
    if not font.is_file():
        for candidate in (r"C:\Windows\Fonts\arial.ttf",
                          "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
            if Path(candidate).is_file():
                font = Path(candidate)
                break
    if not font.is_file():
        raise SystemExit("no usable font; pass --font <path-to-bold-ttf>")

    font_copy = out / "arialbd.ttf"
    shutil.copy2(font, font_copy)
    try:
        for case_id, (source, filt) in CASES.items():
            cmd = list(COMMON) + ["-f", "lavfi", "-i", source] + AUDIO
            if filt:
                cmd += ["-vf", filt.format(font=font_copy.name)]
            cmd += ENC + [str(out / (case_id + ".mp4"))]
            print("generating", case_id, flush=True)
            run(args.ffmpeg, cmd)
    finally:
        font_copy.unlink(missing_ok=True)
    print("wrote %d fixtures to %s" % (len(CASES), out))


if __name__ == "__main__":
    main()
