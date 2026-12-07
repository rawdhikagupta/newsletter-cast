"""Generates ../logo.svg: an envelope whose message becomes sound waves."""
import math

S = 512
OX = -22  # shift to optically center envelope + waves


def arc(cx, cy, r, deg=42):
    a = math.radians(deg)
    x, dy = cx + r * math.cos(a), r * math.sin(a)
    return f"M {x:.1f} {cy - dy:.1f} A {r} {r} 0 0 1 {x:.1f} {cy + dy:.1f}"


ex, ey, ew, eh = 96 + OX, 178, 220, 156          # envelope
cx, cy = ex + ew + 4, ey + eh / 2                 # waves start at its right edge
waves = [(58, "#FED7AA", 1), (100, "#FDBA74", 1), (142, "#FB923C", 1)]

svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {S} {S}" width="{S}" height="{S}">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#4338CA"/><stop offset="1" stop-color="#1E1B4B"/>
    </linearGradient>
  </defs>
  <rect width="{S}" height="{S}" rx="116" fill="url(#bg)"/>
  <rect x="{ex}" y="{ey}" width="{ew}" height="{eh}" rx="24" fill="#FFF7ED"/>
  <path d="M {ex + 18} {ey + 22} L {ex + ew / 2} {ey + eh * 0.56} L {ex + ew - 18} {ey + 22}"
        fill="none" stroke="#312E81" stroke-width="16" stroke-linecap="round" stroke-linejoin="round"/>
''' + "".join(
    f'  <path d="{arc(cx, cy, r)}" fill="none" stroke="{c}" stroke-width="22" stroke-linecap="round" opacity="{o}"/>\n'
    for r, c, o in waves
) + "</svg>\n"
open("../logo.svg", "w").write(svg)
