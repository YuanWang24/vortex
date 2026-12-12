"""Generate opaque panel racks with occlusion and gaps in front of deeper panels."""
from math import cos, sin, sqrt
from pathlib import Path
from random import Random


def unit(v):
    norm = sqrt(sum(x*x for x in v))
    return tuple(x / norm for x in v)


def cross(a, b):
    return (a[1]*b[2] - a[2]*b[1], a[2]*b[0] - a[0]*b[2], a[0]*b[1] - a[1]*b[0])


def write_panels(path, seed, layers, gap):
    rng = Random(seed)
    facing = unit((0.4, 0.35, 1.0))
    horizontal = unit(cross((0, 1, 0), facing))
    upward = cross(facing, horizontal)
    lines = ["# Depth-layered rack of opaque panels; fixed benchmark camera"]
    count = 0
    for layer in range(layers):
        depth = (layer - (layers - 1) / 2) * 0.155
        angle = rng.uniform(-0.14, 0.14)
        shift_x, shift_y = rng.uniform(-0.10, 0.10), rng.uniform(-0.08, 0.08)
        for iy in range(2):
            for ix in range(4):
                center_x, center_y = (ix - 1.5)*0.50, (iy - 0.5)*0.82
                half_x = 0.25 - gap * rng.uniform(0.7, 1.3)
                half_y = 0.41 - gap * rng.uniform(0.8, 1.2)
                z = depth + rng.uniform(-0.018, 0.018)
                for sx, sy in [(-1,-1), (1,-1), (1,1), (-1,1)]:
                    x, y = center_x + sx*half_x, center_y + sy*half_y
                    u = cos(angle)*x - sin(angle)*y + shift_x
                    v = sin(angle)*x + cos(angle)*y + shift_y
                    pt = (horizontal[i]*u + upward[i]*v + facing[i]*z for i in range(3))
                    lines.append("v " + " ".join(f"{p:.8f}" for p in pt))
                a = count + 1
                lines.extend((f"f {a} {a+1} {a+2}", f"f {a} {a+2} {a+3}"))
                count += 4
    path.write_text("\n".join(lines) + "\n", encoding="ascii")


if __name__ == "__main__":
    out = Path(__file__).resolve().parent
    write_panels(out / "panel_rack_144.obj", 409, 9, 0.018)
    write_panels(out / "panel_rack_160.obj", 2201, 10, 0.041)
