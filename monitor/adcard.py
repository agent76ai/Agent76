"""Buy-alert card renderer: top art, buy info, big sponsored slot with the
advertiser's logo/name/link — one image, mockup v2 layout (Will, Dec 26 2026).
Buttons (Visit + Chart/Buy/Check) stay as Telegram inline buttons below."""
import io, os, re
from PIL import Image, ImageDraw, ImageFont

_HERE = os.path.dirname(__file__)
W = 900

def _font(sz, bold=False):
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    for base in (os.path.join(_HERE, "fonts"), "/usr/share/fonts/truetype/dejavu"):
        p = os.path.join(base, name)
        if os.path.exists(p):
            return ImageFont.truetype(p, sz)
    return ImageFont.load_default()

def plain_lines(html_text):
    """Alert HTML -> clean display lines (links keep their label)."""
    t = re.sub(r'<a href="[^"]*">([^<]*)</a>', r"\1", html_text or "")
    t = re.sub(r"</?(b|code|i)>", "", t)
    t = t.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
    lines = []
    for raw in t.split("\n"):
        line = raw.strip()
        # drop leading emoji/symbols the bundled font cannot render
        line = re.sub(r"^[^\w$@|]+", "", line).strip()
        if line:
            lines.append(line)
    return lines

def render(top_img, info_lines, slot, logo_img):
    """top_img/logo_img: PIL images. slot: {name, link}. Returns JPEG bytes."""
    top_h = 780
    info_h = 54 + 44 * len(info_lines)
    ad_h = 300 if slot else 0
    H = top_h + info_h + ad_h + 36
    img = Image.new("RGB", (W, H), (13, 17, 28))
    d = ImageDraw.Draw(img)
    # contain whole top art in W x top_h, letterboxed: nothing cut off
    top = top_img.convert("RGB")
    scale = min(W / top.width, top_h / top.height)
    top = top.resize((int(top.width * scale), int(top.height * scale)))
    img.paste(top, ((W - top.width) // 2, (top_h - top.height) // 2))
    y = top_h + 18
    for i, line in enumerate(info_lines):
        if i == 0:
            d.text((36, y), line[:52], font=_font(36, True), fill=(255, 255, 255))
        elif line.startswith("by @"):
            d.text((36, y), line[:52], font=_font(28), fill=(140, 180, 255))
        elif line.startswith("Contract:"):
            d.text((36, y), line[:58], font=_font(26), fill=(200, 210, 230))
        else:
            d.text((36, y), line[:52], font=_font(31), fill=(240, 244, 252))
        y += 44
    if not slot:
        out = io.BytesIO(); img.save(out, "JPEG", quality=88); return out.getvalue()
    y += 16
    d.rounded_rectangle([20, y, W - 20, y + ad_h], radius=22,
                        fill=(38, 24, 54), outline=(255, 180, 60), width=5)
    if logo_img is not None:
        logo = logo_img.convert("RGB").resize((272, 272))
        img.paste(logo, (36, y + 14))
    tx = 336
    d.text((tx, y + 34), "— Sponsored —", font=_font(38, True), fill=(255, 200, 90))
    name = (slot.get("name") or "")[:24]
    d.text((tx, y + 96), name, font=_font(54, True), fill=(255, 255, 255))
    link = re.sub(r"^https://", "", slot.get("link") or "")[:34]
    d.text((tx, y + 172), link, font=_font(38), fill=(140, 180, 255))
    d.text((tx, y + 232), "Tap Visit below", font=_font(30), fill=(200, 210, 230))
    out = io.BytesIO()
    img.save(out, "JPEG", quality=88)
    return out.getvalue()

def render_gif(info_lines, slot, logo_img):
    """Animated card: money-throw video on top, info + sponsored slot below.
    Frames bundled in assets/buyvideo (3fps, 10s). Returns GIF bytes or None."""
    import glob
    paths = sorted(glob.glob(os.path.join(_HERE, "assets", "buyvideo", "frame-*.jpg")))
    if not paths:
        return None
    # static lower section from the normal card render
    card = Image.open(io.BytesIO(render(Image.new("RGB", (900, 780), (13, 17, 28)),
                                        info_lines, slot, logo_img))).convert("RGB")
    lower = card.crop((0, 780, W, card.height))
    frames = []
    for p in paths[::2]:  # 15 frames, 5s loop
        top = Image.open(p).convert("RGB")
        scale = min(W / top.width, 780 / top.height)
        top = top.resize((int(top.width * scale), int(top.height * scale)))
        frame = Image.new("RGB", (W, 780 + lower.height), (13, 17, 28))
        frame.paste(top, ((W - top.width) // 2, (780 - top.height) // 2))
        frame.paste(lower, (0, 780))
        frames.append(frame.resize((480, int(frame.height * 480 / W))).quantize(colors=128))
    out = io.BytesIO()
    frames[0].save(out, "GIF", save_all=True, append_images=frames[1:],
                   duration=333, loop=0, optimize=True)
    return out.getvalue()

def render_mp4(info_lines, slot, logo_img):
    """Smooth card video: real money-throw MP4 on top, info+ad below.
    Returns MP4 bytes, or None if ffmpeg/video unavailable."""
    import shutil, subprocess, tempfile
    video = os.path.join(_HERE, "assets", "buyvideo.mp4")
    if not shutil.which("ffmpeg") or not os.path.exists(video):
        return None
    card = Image.open(io.BytesIO(render(Image.new("RGB", (900, 780), (13, 17, 28)),
                                        info_lines, slot, logo_img))).convert("RGB")
    lower = card.crop((0, 780, W, card.height))
    lower = lower.resize((640, int(lower.height * 640 / W) // 2 * 2))
    with tempfile.TemporaryDirectory() as td:
        lp, op = os.path.join(td, "lower.png"), os.path.join(td, "card.mp4")
        lower.save(lp)
        cmd = ["ffmpeg", "-y", "-v", "error", "-i", video, "-i", lp,
               "-filter_complex",
               "[0:v]scale=640:640,fps=24[top];[top][1:v]vstack=inputs=2,format=yuv420p[v]",
               "-map", "[v]", "-t", "6", "-c:v", "libx264", "-preset", "veryfast",
               "-crf", "26", "-movflags", "+faststart", op]
        r = subprocess.run(cmd, capture_output=True, timeout=60)
        if r.returncode != 0 or not os.path.exists(op):
            return None
        return open(op, "rb").read()

def render_slot(slot, logo_img):
    """Big sponsored slot image only: advertiser logo/name/link."""
    img = Image.new("RGB", (W, 300), (24, 28, 40))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([10, 10, W - 10, 290], radius=22,
                        fill=(38, 24, 54), outline=(255, 180, 60), width=5)
    if logo_img is not None:
        img.paste(logo_img.convert("RGB").resize((250, 250)), (30, 25))
    d.text((306, 40), "— Sponsored —", font=_font(38, True), fill=(255, 200, 90))
    d.text((306, 98), (slot.get("name") or "")[:26], font=_font(50, True), fill=(255, 255, 255))
    link = re.sub(r"^https://", "", slot.get("link") or "")[:36]
    d.text((306, 168), link, font=_font(38), fill=(140, 180, 255))
    d.text((306, 228), "Tap Visit below", font=_font(30), fill=(200, 210, 230))
    out = io.BytesIO(); img.save(out, "JPEG", quality=90); return out.getvalue()
