#!/usr/bin/env python3
"""One Image: a snowman patiently queuing for hot coffee.
Stdlib-only deterministic renderer: supersampled vector shapes -> PNG.
"""
import math, os, struct, zlib

W = H = 1024
S = 2                      # supersample factor
IW, IH = W * S, H * S
buf = bytearray(IW * IH * 3)

def C(hexs):
    return (int(hexs[1:3], 16), int(hexs[3:5], 16), int(hexs[5:7], 16))

def blend(x, y, col, a):
    if 0 <= x < IW and 0 <= y < IH:
        i = (y * IW + x) * 3
        if a >= 1.0:
            buf[i], buf[i+1], buf[i+2] = col
        else:
            buf[i]   = int(buf[i]   * (1-a) + col[0] * a)
            buf[i+1] = int(buf[i+1] * (1-a) + col[1] * a)
            buf[i+2] = int(buf[i+2] * (1-a) + col[2] * a)

def rect(x0, y0, x1, y1, col, a=1.0):
    x0, y0, x1, y1 = int(x0*S), int(y0*S), int(x1*S), int(y1*S)
    for y in range(max(0, y0), min(IH, y1)):
        base = y * IW
        for x in range(max(0, x0), min(IW, x1)):
            blend(x, y, col, a)

def rrect(x0, y0, x1, y1, r, col, a=1.0):
    for yy in range(int(y0), int(y1)):
        for xx in range(int(x0), int(x1)):
            dx = max(x0 + r - xx, 0, xx - (x1 - r))
            dy = max(y0 + r - yy, 0, yy - (y1 - r))
            if dx*dx + dy*dy <= r*r:
                rect(xx, yy, xx+1, yy+1, col, a)

def ellipse(cx, cy, rx, ry, col, a=1.0):
    x0, x1 = int((cx-rx)*S), int((cx+rx)*S)
    y0, y1 = int((cy-ry)*S), int((cy+ry)*S)
    for y in range(max(0, y0), min(IH, y1)):
        v = ((y/S - cy) / ry) ** 2
        if v > 1: continue
        half = rx * math.sqrt(1 - v)
        xa, xb = int((cx-half)*S), int((cx+half)*S)
        for x in range(max(0, xa), min(IW, xb)):
            blend(x, y, col, a)

def circle(cx, cy, r, col, a=1.0):
    ellipse(cx, cy, r, r, col, a)

def poly(pts, col, a=1.0):
    ys = [p[1] for p in pts]
    for yy in range(int(min(ys)), int(max(ys)) + 1):
        nodes = []
        n = len(pts)
        for i in range(n):
            x1, y1 = pts[i]; x2, y2 = pts[(i+1) % n]
            if (y1 <= yy < y2) or (y2 <= yy < y1):
                nodes.append(x1 + (yy - y1) * (x2 - x1) / (y2 - y1))
        nodes.sort()
        for i in range(0, len(nodes) - 1, 2):
            rect(nodes[i], yy, nodes[i+1], yy + 1, col, a)

def line(x1, y1, x2, y2, w, col, a=1.0):
    steps = max(2, int(math.hypot(x2-x1, y2-y1) * S))
    for i in range(steps + 1):
        t = i / steps
        circle(x1 + (x2-x1)*t, y1 + (y2-y1)*t, w/2, col, a)

def curve(pts, w, col, a=1.0):
    # Catmull-Rom through pts
    p = [pts[0]] + list(pts) + [pts[-1]]
    for i in range(len(p) - 3):
        for j in range(64):
            t = j / 64; t2, t3 = t*t, t*t*t
            x = 0.5*((2*p[i+1][0]) + (-p[i][0]+p[i+2][0])*t +
                     (2*p[i][0]-5*p[i+1][0]+4*p[i+2][0]-p[i+3][0])*t2 +
                     (-p[i][0]+3*p[i+1][0]-3*p[i+2][0]+p[i+3][0])*t3)
            y = 0.5*((2*p[i+1][1]) + (-p[i][1]+p[i+2][1])*t +
                     (2*p[i][1]-5*p[i+1][1]+4*p[i+2][1]-p[i+3][1])*t2 +
                     (-p[i][1]+3*p[i+1][1]-3*p[i+2][1]+p[i+3][1])*t3)
            circle(x, y, w/2, col, a)

def arc(cx, cy, r, a0, a1, w, col, alpha=1.0):
    steps = max(8, int(abs(a1-a0) * r))
    for i in range(steps + 1):
        t = a0 + (a1-a0) * i / steps
        circle(cx + r*math.cos(t), cy + r*math.sin(t), w/2, col, alpha)

# ---------- tiny 5x7 font ----------
FONT = {
 'A':["01110","10001","10001","11111","10001","10001","10001"],
 'C':["01110","10001","10000","10000","10000","10001","01110"],
 'E':["11111","10000","10000","11110","10000","10000","11111"],
 'F':["11111","10000","10000","11110","10000","10000","10000"],
 'H':["10001","10001","10001","11111","10001","10001","10001"],
 'N':["10001","11001","10101","10011","10001","10001","10001"],
 'O':["01110","10001","10001","10001","10001","10001","01110"],
 'R':["11110","10001","10001","11110","10100","10010","10001"],
 'T':["11111","00100","00100","00100","00100","00100","00100"],
 'X':["10001","01010","00100","00100","00100","01010","10001"],
 ' ':["00000"]*7,
}
def text(s, cx, y, scale, col):
    wch = 6 * scale
    x = cx - len(s) * wch / 2
    for ch in s:
        g = FONT[ch]
        for r in range(7):
            for c in range(5):
                if g[r][c] == '1':
                    rect(x + c*scale, y + r*scale,
                         x + (c+1)*scale + 0.6, y + (r+1)*scale + 0.6, col)
        x += wch

def steam(cx, cy, hgt, col, w=7, a=0.85):
    curve([(cx, cy), (cx-14, cy-hgt*0.33), (cx+14, cy-hgt*0.66),
           (cx-6, cy-hgt)], w, col, a)

def cup(cx, cy, s, body, sleeve):
    # takeaway cup centred cx, top edge cy, s = half top width
    poly([(cx-s, cy), (cx+s, cy), (cx+s*0.72, cy+s*2.5), (cx-s*0.72, cy+s*2.5)], body)
    poly([(cx-s*0.92, cy+s*0.85), (cx+s*0.92, cy+s*0.85),
          (cx+s*0.82, cy+s*1.75), (cx-s*0.82, cy+s*1.75)], sleeve)
    rrect(cx-s*1.08, cy-s*0.34, cx+s*1.08, cy+s*0.08, s*0.16, C("#5b3a29"))
    circle(cx, cy+s*1.3, s*0.34, C("#fff6e8"))
    circle(cx, cy+s*1.3, s*0.2, C("#8a5a34"))

# ================= scene =================
# warm wall gradient
top, bot = C("#f7dfba"), C("#eec493")
for y in range(0, 850):
    t = y / 850
    rect(0, y, W, y+1, tuple(int(top[i]*(1-t)+bot[i]*t) for i in range(3)))
# teal wainscot band behind queue
rect(0, 700, W, 852, C("#2e6f6a"))
rect(0, 700, W, 716, C("#245a56"))
# floor
rect(0, 852, W, H, C("#9a6238"))
for i in range(9):
    y = 866 + i*19
    line(0, y, W, y, 3, C("#7c4c28"), 0.7)
for x in range(-200, 1200, 150):
    line(x, H, x+90, 852, 3, C("#7c4c28"), 0.55)
ellipse(512, 940, 560, 90, C("#b57a45"), 0.35)

# window (cold outside) top-left
rrect(48, 70, 300, 400, 26, C("#7a4a2b"))
rrect(66, 88, 282, 382, 18, C("#bfe0f2"))
rect(66, 300, 282, 382, C("#eaf6fd"))
ellipse(140, 338, 72, 34, C("#ffffff"))
ellipse(232, 350, 52, 28, C("#ffffff"))
line(174, 88, 174, 382, 12, C("#7a4a2b"))
line(66, 235, 282, 235, 12, C("#7a4a2b"))
for (x, y, r) in [(100,130,7),(140,190,5),(230,140,6),(255,215,5),
                  (105,275,5),(215,270,7),(150,120,4),(250,110,4)]:
    circle(x, y, r, C("#ffffff"), 0.95)
# tiny snowman silhouette outside window
circle(232, 318, 17, C("#ffffff")); circle(232, 292, 12, C("#ffffff"))
circle(228, 290, 2.4, C("#333333")); circle(237, 290, 2.4, C("#333333"))

# garland + lamps
curve([(0, 26), (260, 78), (512, 30), (770, 80), (1024, 24)], 5, C("#2e6f6a"))
for i, x in enumerate(range(60, 1000, 82)):
    y = 52 + 26*math.sin(x/150)
    circle(x, y+14, 11, [C("#e4573d"), C("#f2b544"), C("#3f9d8f")][i % 3])
    circle(x-3, y+10, 3.5, C("#ffffff"), 0.8)
for lx in (415, 575):
    line(lx, 0, lx, 92, 6, C("#5b3a29"))
    poly([(lx-52, 140), (lx+52, 140), (lx+24, 92), (lx-24, 92)], C("#274d4a"))
    circle(lx, 148, 17, C("#ffd98a"))
    ellipse(lx, 190, 95, 46, C("#ffdf9e"), 0.20)

# menu board top-right
rrect(700, 64, 992, 300, 20, C("#5b3a29"))
rrect(716, 80, 976, 284, 14, C("#22413f"))
text("COFFEE", 846, 108, 6.4, C("#ffe9bd"))
line(760, 178, 932, 178, 5, C("#f2b544"))
text("EXTRA HOT", 846, 198, 4.3, C("#ff9d76"))
cup(846, 244, 13, C("#ffffff"), C("#e4573d"))

# shelf with mugs
rect(372, 302, 652, 316, C("#7a4a2b"))
for i, (jx, jc) in enumerate([(404,"#e4573d"),(462,"#2e6f6a"),(520,"#f2b544"),(578,"#b83a2e")]):
    rrect(jx, 262, jx+38, 302, 6, C(jc))
    arc(jx+44, 282, 13, -1.2, 1.2, 7, C(jc))
    rect(jx+6, 272, jx+32, 280, C("#ffffff"), 0.35)
# ---------- counter (right) ----------
# barista behind counter
bx = 884
ellipse(bx, 560, 86, 130, C("#f2f0e6"))                    # shirt
poly([(bx-58, 470), (bx+58, 470), (bx+70, 660), (bx-70, 660)], C("#2e6f6a"))  # apron
rect(bx-58, 470, bx+58, 492, C("#245a56"))
circle(bx, 388, 60, C("#3a2a20"))                          # hair mass
circle(bx, 408, 54, C("#c98a5e"))                          # face
circle(bx, 330, 24, C("#3a2a20"))                          # bun
circle(bx-20, 404, 6, C("#26221f")); circle(bx+20, 404, 6, C("#26221f"))
arc(bx, 420, 20, 0.25, math.pi-0.25, 6, C("#7c4a30"))
ellipse(bx-36, 426, 11, 7, C("#e59a7a"), 0.8)
ellipse(bx+36, 426, 11, 7, C("#e59a7a"), 0.8)
# barista arm reaching left with the steaming cup
line(bx-58, 512, 766, 540, 34, C("#f2f0e6"))
circle(762, 542, 19, C("#c98a5e"))
cup(738, 502, 27, C("#ffffff"), C("#e4573d"))
steam(726, 490, 74, C("#c9b299"), 8, 0.95)
steam(752, 490, 92, C("#c9b299"), 8, 0.8)
# counter body
rrect(676, 600, 1024, 640, 10, C("#6e4525"))
rect(688, 640, 1024, 900, C("#8a5a34"))
for x in range(724, 1024, 62):
    line(x, 652, x, 888, 5, C("#6e4525"), 0.8)
rect(688, 872, 1024, 900, C("#6e4525"))
# NEXT plaque
rrect(770, 700, 948, 782, 16, C("#22413f"))
text("NEXT", 859, 724, 6.2, C("#ffe9bd"))
# espresso machine + cup stack on counter
rrect(918, 492, 1012, 600, 12, C("#9aa7ad"))
rrect(932, 512, 998, 560, 8, C("#5d6a70"))
circle(965, 585, 10, C("#e4573d"))
rect(952, 556, 978, 572, C("#3d474d"))
cup(965, 572, 11, C("#ffffff"), C("#2e6f6a"))
steam(965, 486, 56, C("#c9b299"), 7, 0.85)
for i in range(3):
    rrect(700, 578-i*22, 748, 600-i*22, 6, C("#ffffff"))
    rect(700, 590-i*22, 748, 596-i*22, C("#e4573d"))

# dotted queue path on the floor toward the counter
for i in range(7):
    ellipse(452 + i*34, 946 - (i % 2)*10, 11, 5, C("#f2d8ae"), 0.8)

# ---------- customer 2: man with cap (middle) ----------
mx = 512
ellipse(mx, 892, 66, 16, C("#000000"), 0.18)
ellipse(mx, 580, 56, 40, C("#3f6d4e"))
poly([(mx-54, 576), (mx+54, 576), (mx+62, 820), (mx-62, 820)], C("#3f6d4e"))
rect(mx-62, 790, mx+62, 820, C("#355c41"))
line(mx-40, 820, mx-42, 892, 30, C("#3c4654")); line(mx+40, 820, mx+42, 892, 30, C("#3c4654"))
ellipse(mx-44, 898, 30, 11, C("#26221f")); ellipse(mx+44, 898, 30, 11, C("#26221f"))
circle(mx, 492, 50, C("#e8b48c"))
circle(mx, 480, 52, C("#274d4a"))
circle(mx, 500, 47, C("#e8b48c"))
ellipse(mx+54, 466, 38, 10, C("#274d4a"))                          # brim toward counter
circle(mx+18, 496, 5.5, C("#26221f"))
arc(mx+14, 512, 15, 0.3, math.pi-0.6, 5, C("#9a6238"))
ellipse(mx+34, 514, 10, 6, C("#e59a7a"), 0.7)
rrect(mx-24, 540, mx+28, 570, 13, C("#f2b544"))                     # scarf
line(mx+44, 610, mx+70, 668, 30, C("#3f6d4e"))                      # arm fwd
circle(mx+72, 672, 16, C("#e8b48c"))
cup(mx+74, 624, 22, C("#ffffff"), C("#2e6f6a"))
steam(mx+74, 614, 58, C("#c9b299"), 7, 0.9)

# ---------- customer 1: woman at front ----------
wx = 668
ellipse(wx, 900, 62, 15, C("#000000"), 0.18)
ellipse(wx, 594, 54, 40, C("#e0a32e"))
poly([(wx-52, 590), (wx+52, 590), (wx+66, 826), (wx-66, 826)], C("#e0a32e"))
rect(wx-66, 796, wx+66, 826, C("#c98d22"))
line(wx-36, 826, wx-38, 894, 28, C("#5b3a4a")); line(wx+36, 826, wx+38, 894, 28, C("#5b3a4a"))
ellipse(wx-40, 900, 29, 11, C("#26221f")); ellipse(wx+40, 900, 29, 11, C("#26221f"))
circle(wx, 506, 48, C("#8a5a3b"))
circle(wx, 494, 52, C("#241a14"))
circle(wx, 514, 46, C("#8a5a3b"))
circle(wx-6, 442, 22, C("#241a14"))                                  # bun
circle(wx+18, 510, 5.5, C("#1d1712"))
arc(wx+14, 526, 15, 0.3, math.pi-0.6, 5, C("#5e3a24"))
ellipse(wx+34, 528, 10, 6, C("#d98a68"), 0.8)
rrect(wx-26, 552, wx+28, 582, 13, C("#b83a2e"))                     # scarf
line(wx+42, 614, wx+66, 566, 28, C("#e0a32e"))                      # arm up to cup
circle(wx+68, 560, 15, C("#8a5a3b"))
line(mx-50, 610, mx-62, 730, 26, C("#355c41")); circle(mx-63, 738, 14, C("#e8b48c"))
line(wx-48, 624, wx-60, 738, 26, C("#c98d22")); circle(wx-61, 746, 14, C("#8a5a3b"))
line(mx, 586, mx, 792, 5, C("#2c4f38"), 0.8)
line(wx, 600, wx, 800, 5, C("#b57f1c"), 0.8)
for by in (640, 700, 760):
    circle(mx+16, by, 6, C("#22402c")); circle(wx+16, by+14, 6, C("#8a5f14"))
rrect(mx-46, 716, mx-14, 752, 6, C("#355c41"))
rrect(wx+22, 730, wx+54, 766, 6, C("#c98d22"))

# ---------- THE SNOWMAN (hero, front-left) ----------
sx = 268
ellipse(sx, 916, 190, 34, C("#000000"), 0.20)
# melt puddle
ellipse(sx+16, 908, 178, 30, C("#a8d4ea"))
ellipse(sx+16, 902, 150, 22, C("#c9e7f6"))
ellipse(sx-60, 900, 52, 9, C("#ffffff"), 0.85)
ellipse(sx+96, 910, 40, 7, C("#ffffff"), 0.7)
# body: three snowballs with soft shading
ellipse(sx, 788, 158, 128, C("#dceef8"))       # base shade
ellipse(sx-10, 778, 152, 124, C("#ffffff"))
ellipse(sx, 618, 122, 112, C("#dceef8"))
ellipse(sx-8, 608, 116, 108, C("#ffffff"))
ellipse(sx+72, 660, 34, 62, C("#cfe6f4"), 0.8)  # warm-side shade
# twig arms (behind scarf, over body)
line(sx-104, 600, sx-196, 676, 15, C("#6e4525"))
line(sx-196, 676, sx-228, 644, 10, C("#6e4525"))
line(sx-196, 676, sx-222, 700, 10, C("#6e4525"))
line(sx+104, 592, sx+168, 552, 15, C("#6e4525"))   # reaching arm
line(sx+168, 552, sx+192, 526, 10, C("#6e4525"))
line(sx+168, 552, sx+198, 562, 10, C("#6e4525"))
# gold coin pinched in twig fingers
circle(sx+186, 538, 25, C("#c9973f"))
circle(sx+186, 538, 20, C("#f2c14e"))
circle(sx+186, 538, 12, C("#ffd98a"))
text("C", sx+186, 526, 3.4, C("#a87a28"))
# coal buttons
for by in (612, 668, 724):
    circle(sx+6, by, 13, C("#2b2b30"))
    circle(sx+2, by-4, 4, C("#ffffff"), 0.7)
# head
circle(sx, 428, 104, C("#dceef8"))
circle(sx-8, 418, 100, C("#ffffff"))
ellipse(sx+66, 468, 30, 52, C("#f6ddc4"), 0.55)    # warm glow from cafe
# bowler hat perched hopefully on top
ellipse(sx-4, 322, 62, 54, C("#34343c"))
rect(sx-66, 330, sx+58, 362, C("#b83a2e"))
ellipse(sx-4, 364, 104, 20, C("#2b2b30"))
ellipse(sx-4, 358, 104, 18, C("#3d3d46"))
# scarf
rrect(sx-92, 500, sx+92, 552, 26, C("#d64533"))
for i in range(5):
    rect(sx-92+i*38, 500, sx-74+i*38, 552, C("#f2b544"))
poly([(sx+44, 540), (sx+96, 540), (sx+88, 668), (sx+40, 656)], C("#d64533"))
for i, fy in enumerate((566, 600, 634)):
    line(sx+44, fy, sx+92, fy+6, 13, C("#f2b544"))
for fx in range(46, 90, 11):
    line(sx+fx, 660, sx+fx-2, 688, 6, C("#d64533"))
# face: hopeful, eyes locked on the coffee (to the right)
circle(sx-34, 424, 11, C("#26221f")); circle(sx+34, 420, 11, C("#26221f"))
circle(sx-29, 419, 4, C("#ffffff")); circle(sx+39, 415, 4, C("#ffffff"))
arc(sx-34, 402, 20, math.pi*1.15, math.pi*1.75, 7, C("#5b7a8c"))   # raised brows
arc(sx+34, 398, 20, math.pi*1.25, math.pi*1.85, 7, C("#5b7a8c"))
# carrot nose pointing at the counter
poly([(sx+2, 438), (sx+128, 462), (sx+0, 466)], C("#e8762b"))
line(sx+34, 446, sx+40, 460, 5, C("#c95a1a"))
line(sx+66, 452, sx+70, 462, 5, C("#c95a1a"))
# small hopeful smile + rosy cheeks
arc(sx+16, 478, 26, 0.35, math.pi*0.72, 7, C("#7a4a3a"))
ellipse(sx-62, 470, 20, 12, C("#f4a48c"), 0.85)
ellipse(sx+58, 486, 17, 10, C("#f4a48c"), 0.7)
# melt drip from chin + sweat drop of anticipation
curve([(sx+90, 506), (sx+94, 534), (sx+90, 556)], 9, C("#a8d4ea"), 0.95)
circle(sx+90, 566, 9, C("#a8d4ea"))
poly([(sx-88, 392), (sx-74, 420), (sx-102, 420)], C("#a8d4ea"))
circle(sx-88, 420, 14, C("#a8d4ea"))
# wet footprints trailing behind him in the queue
for (fx, fy) in [(96, 952), (150, 972), (60, 986)]:
    ellipse(fx, fy, 26, 9, C("#a8d4ea"), 0.75)

# heat shimmer over counter + sparkle on coin
for (px, py) in [(sx+146, 506), (sx+182, 494)]:
    line(px-13, py, px+13, py, 6, C("#ffd98a"))
    line(px, py-13, px, py+13, 6, C("#ffd98a"))

# vignette
for i in range(46):
    a = 0.16 * (1 - i/46)
    rect(0, i, W, i+1, C("#5b3a29"), a*0.5)
    rect(0, H-1-i, W, H-i, C("#5b3a29"), a)

# ---------- downsample + PNG ----------
raw = bytearray()
for y in range(H):
    raw.append(0)
    for x in range(W):
        r = g = b = 0
        for dy in range(S):
            base = ((y*S+dy) * IW + x*S) * 3
            for dx in range(S):
                i = base + dx*3
                r += buf[i]; g += buf[i+1]; b += buf[i+2]
        n = S*S
        raw += bytes((r//n, g//n, b//n))

def chunk(tag, data):
    return (struct.pack(">I", len(data)) + tag + data +
            struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff))

png = (b"\x89PNG\r\n\x1a\n" +
       chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)) +
       chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
       chunk(b"IEND", b""))

out = "/output/entry.png" if os.path.isdir("/output") else "output/entry.png"
os.makedirs(os.path.dirname(out), exist_ok=True)
with open(out, "wb") as f:
    f.write(png)
print(out, len(png))
