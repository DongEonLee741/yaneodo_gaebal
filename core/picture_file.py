"""글자 지도(지도 · 그림 블록의 글)를 이미지 파일로 만든다(버그 B-4 · 사용자 체험 29 · 30번 · 2026-11-23).

요구 번호: REQ-H02-58 · REQ-H02-62.
사용자 화면(휴대폰 원격 · 컴퓨터 앱)에서 글자 블록은 그림으로 보이지 않았고, 답 안에 그린 그림은 나오지 않았으며, 이미지 파일을 보내니 보였다.
그래서 그림이 필요한 순간에는 글자 지도와 함께 이 도구로 이미지를 만들어, 파일을 보여 주는 기능이 있는 도구에서 보낸다.

쓰는 법: python core/picture_file.py --text <글자 지도 파일> --out <그림 파일(.png 또는 .svg)>
- 줄마다 상자 하나. 줄 안의 표시로 색을 고른다: ✓ 끝(초록) · ▶ 하는 중(주황) · ✕ 막힘(빨강) · 그 밖(회색). 앞 빈칸 두 칸마다 한 단계 들여 그린다.
- .png 는 PIL(Pillow)이 있을 때만 만든다. 없으면 같은 이름의 .svg 를 만들고 그렇다고 알린다(표준 라이브러리만으로 그림).
시험 = core/test_picture_file.py.
"""
import argparse
import os
import sys
from xml.sax.saxutils import escape

COLORS = {"✓": ("#E1F5EE", "#0F6E56"), "▶": ("#FAEEDA", "#854F0B"), "✕": ("#FCEBEB", "#A32D2D")}
OTHER = ("#F1EFE8", "#5F5E5A")
ROW, GAP, INDENT, WIDTH = 44, 10, 28, 720
FONTS = ("C:/Windows/Fonts/malgun.ttf", "/System/Library/Fonts/AppleSDGothicNeo.ttc", "/usr/share/fonts/truetype/nanum/NanumGothic.ttf")


def rows(text):
    """→ [(들여쓰기 단계, 글, (채움색, 선색)), …]. 빈 줄은 뺀다."""
    out = []
    for line in text.splitlines():
        if not line.strip():
            continue
        level = (len(line) - len(line.lstrip(" "))) // 2
        mark = next((m for m in COLORS if m in line), None)
        out.append((level, line.strip(), COLORS.get(mark, OTHER)))
    return out


def svg(items):
    h = len(items) * (ROW + GAP) + GAP
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{h}" viewBox="0 0 {WIDTH} {h}">',
             f'<rect width="{WIDTH}" height="{h}" fill="white"/>']
    for i, (level, label, (fill, line)) in enumerate(items):
        x, y = 10 + level * INDENT, GAP + i * (ROW + GAP)
        parts.append(f'<rect x="{x}" y="{y}" width="{WIDTH - x - 10}" height="{ROW}" rx="8" fill="{fill}" stroke="{line}" stroke-width="1.5"/>')
        parts.append(f'<text x="{x + 16}" y="{y + ROW // 2 + 6}" font-family="Malgun Gothic, sans-serif" font-size="18" fill="{line}">{escape(label)}</text>')
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def png(items, out):
    from PIL import Image, ImageDraw, ImageFont  # 없으면 ImportError → make 가 svg 로 바꿔 만든다
    font_path = next((p for p in FONTS if os.path.exists(p)), None)
    if font_path is None:
        raise ImportError("한글 글꼴이 없어 png 글자가 깨집니다")  # 같은 길(svg)로 물러나게 ImportError 로 알린다
    font = ImageFont.truetype(font_path, 18)
    h = len(items) * (ROW + GAP) + GAP
    img = Image.new("RGB", (WIDTH, h), "white")
    d = ImageDraw.Draw(img)
    for i, (level, label, (fill, line)) in enumerate(items):
        x, y = 10 + level * INDENT, GAP + i * (ROW + GAP)
        d.rounded_rectangle([x, y, WIDTH - 10, y + ROW], radius=8, fill=fill, outline=line, width=2)
        d.text((x + 16, y + ROW // 2), label, font=font, fill=line, anchor="lm")
    img.save(out)


def make(text, out):
    """→ 실제로 만든 파일 경로. .png 를 바랐는데 PIL 이나 한글 글꼴이 없으면 .svg 로 만든다."""
    items = rows(text)
    if not items:
        raise ValueError("그릴 줄이 없습니다(글자 지도가 비어 있습니다)")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    if out.lower().endswith(".png"):
        try:
            png(items, out)
            return out
        except ImportError as _err:  # PIL 이나 한글 글꼴이 없으면 svg 로 바꿔 만들고, 그 사실을 표준 오류에 한 줄로 알린다
            sys.stderr.buffer.write(f"png 를 만들지 못해 svg 로 만듭니다({_err})\n".encode("utf-8"))
            out = out[:-4] + ".svg"
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(svg(items))
    return out


def main(argv):
    p = argparse.ArgumentParser()
    p.add_argument("--text", required=True)
    p.add_argument("--out", required=True)
    a = p.parse_args(argv)
    with open(a.text, encoding="utf-8") as f:
        made = make(f.read(), a.out)
    sys.stdout.buffer.write(f"그림 파일을 만들었습니다: {made}\n".encode("utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
