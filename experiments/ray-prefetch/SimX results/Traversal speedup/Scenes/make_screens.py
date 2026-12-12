"""Two deterministic meshes of thin diagonal slats in several depth layers."""
from math import cos, sin
from pathlib import Path
from random import Random


def write_screen(path, seed, layers, slats, tilt):
    rng = Random(seed)
    lines = ["# Layered diagonal strips, coordinates in scene units"]
    vertices = 0
    for layer in range(layers):
        z = (layer - (layers - 1) / 2) * 0.115
        for slat in range(slats):
            # The slats of each layer are nearly parallel. Adjacent layers cross.
            angle = (-1 if layer % 2 else 1) * (tilt + rng.uniform(-0.07, 0.07))
            ux, uy = cos(angle), sin(angle)
            cx = rng.uniform(-0.22, 0.22)
            cy = (slat / (slats - 1) - 0.5) * 1.56 + rng.uniform(-0.05, 0.05)
            half_len = rng.uniform(0.90, 1.14)
            half_width = rng.uniform(0.010, 0.019)
            slope = rng.uniform(-0.018, 0.018)
            for a, b in [(-1, -1), (1, -1), (1, 1), (-1, 1)]:
                x = cx + a * half_len * ux - b * half_width * uy
                y = cy + a * half_len * uy + b * half_width * ux
                lines.append(f"v {x:.8f} {y:.8f} {z+a*slope:.8f}")
            v = vertices + 1
            lines.extend((f"f {v} {v+1} {v+2}", f"f {v} {v+2} {v+3}"))
            vertices += 4
    path.write_text("\n".join(lines) + "\n", encoding="ascii")


if __name__ == "__main__":
    out = Path(__file__).resolve().parent
    write_screen(out / "crossed_screen_144.obj", 254, 8, 9, 0.54)
    write_screen(out / "crossed_screen_160.obj", 961, 10, 8, 0.72)
