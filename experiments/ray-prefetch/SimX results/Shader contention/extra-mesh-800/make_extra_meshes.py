"""Write two closed, smooth low-poly meshes under SOURCE/tests/regression/raycast/assets."""
import argparse
from math import cos, hypot, pi, sin, tau
from pathlib import Path


def torus():
    columns, rings = 12, 6
    points, normals, faces = [], [], []
    for col in range(columns):
        u = tau * col / columns
        for ring in range(rings):
            v = tau * ring / rings
            radius = 1.0 + 0.36 * cos(v)
            points.append((radius * cos(u), radius * sin(u), 0.36 * sin(v)))
            normals.append((cos(v) * cos(u), cos(v) * sin(u), sin(v)))
    for col in range(columns):
        for ring in range(rings):
            a = col * rings + ring
            b = ((col + 1) % columns) * rings + ring
            c = ((col + 1) % columns) * rings + (ring + 1) % rings
            d = col * rings + (ring + 1) % rings
            faces.extend([(a, b, c), (a, c, d)])
    return points, normals, faces


def ellipsoid():
    columns, bands = 14, 7
    axes = (1.32, 0.85, 0.67)
    points, normals, faces = [], [], []

    def vertex(unit):
        points.append(tuple(u * a for u, a in zip(unit, axes)))
        n = tuple(u / a for u, a in zip(unit, axes))
        magnitude = hypot(*n)
        normals.append(tuple(v / magnitude for v in n))

    vertex((0., 0., 1.))
    for band in range(1, bands):
        t = pi * band / bands
        for col in range(columns):
            u = tau * col / columns
            vertex((sin(t) * cos(u), sin(t) * sin(u), cos(t)))
    bottom = len(points)
    vertex((0., 0., -1.))
    for col in range(columns):
        next_col = (col + 1) % columns
        faces.append((0, 1 + col, 1 + next_col))
        for band in range(bands - 2):
            start = 1 + band * columns
            a, b = start + col, start + next_col
            faces.extend([(a, a + columns, b + columns), (a, b + columns, b)])
        last = bottom - columns
        faces.append((last + col, bottom, last + next_col))
    return points, normals, faces


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Separate source root for generated input meshes")
    args = parser.parse_args()
    dest = args.source / "tests/regression/raycast/assets"
    dest.mkdir(parents=True, exist_ok=True)
    for name, build in [("torus144", torus), ("ellipsoid168", ellipsoid)]:
        points, normals, faces = build()
        with (dest / (name + ".obj")).open("w", newline="\n") as f:
            for tag, vecs in [("v", points), ("vn", normals)]:
                for vec in vecs:
                    print(tag, *(format(v, ".9g") for v in vec), file=f)
            for tri in faces:
                print("f", *(f"{v + 1}//{v + 1}" for v in tri), file=f)
        print(name, len(points), "vertices,", len(faces), "triangles")


if __name__ == "__main__":
    main()
