"""Generate edge-covering Hanoi GPX chunks from a Geofabrik OSM PBF."""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import zipfile
from collections import defaultdict, deque
from pathlib import Path
from xml.sax.saxutils import escape

import osmium
from shapely.geometry import MultiPolygon, Point, Polygon
from shapely.prepared import prep


EXCLUDED_HIGHWAYS = {
    "construction", "proposed", "raceway", "platform", "elevator",
}
BLOCKED_ACCESS = {"private", "no", "customers"}


def distance2(a, b):
    lat_scale = math.cos(math.radians((a[0] + b[0]) / 2))
    return ((a[0] - b[0]) ** 2
            + ((a[1] - b[1]) * lat_scale) ** 2)


def point_in_ring(lat, lon, ring):
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        yi, xi = ring[i]
        yj, xj = ring[j]
        crosses = ((yi > lat) != (yj > lat))
        if crosses:
            x_at_y = (xj - xi) * (lat - yi) / ((yj - yi) or 1e-15) + xi
            if lon < x_at_y:
                inside = not inside
        j = i
    return inside


class BoundaryRelation(osmium.SimpleHandler):
    def __init__(self):
        super().__init__()
        self.outer_ids = set()
        self.name = ""

    def relation(self, rel):
        tags = rel.tags
        name = tags.get("name", "")
        english = tags.get("name:en", "")
        if (tags.get("boundary") == "administrative"
                and tags.get("admin_level") == "4"
                and ("Hà Nội" in name or english == "Hanoi")):
            self.name = name or english
            self.outer_ids = {
                m.ref for m in rel.members
                if m.type == "w" and m.role in ("", "outer")
            }


class SelectedWays(osmium.SimpleHandler):
    def __init__(self, wanted):
        super().__init__()
        self.wanted = wanted
        self.ways = {}
        self.coords = {}

    def way(self, way):
        if way.id not in self.wanted:
            return
        ids = []
        for node in way.nodes:
            if not node.location.valid():
                continue
            ids.append(node.ref)
            self.coords[node.ref] = (node.lat, node.lon)
        if len(ids) >= 2:
            self.ways[way.id] = ids


def stitch_rings(ways, coords):
    remaining = [list(nodes) for nodes in ways.values()]
    rings = []
    while remaining:
        chain = remaining.pop()
        changed = True
        while changed and chain[0] != chain[-1]:
            changed = False
            for i, part in enumerate(remaining):
                if chain[-1] == part[0]:
                    chain.extend(part[1:])
                elif chain[-1] == part[-1]:
                    chain.extend(reversed(part[:-1]))
                elif chain[0] == part[-1]:
                    chain = part[:-1] + chain
                elif chain[0] == part[0]:
                    chain = list(reversed(part[1:])) + chain
                else:
                    continue
                remaining.pop(i)
                changed = True
                break
        if len(chain) >= 4:
            if chain[0] != chain[-1]:
                chain.append(chain[0])
            rings.append([coords[n] for n in chain if n in coords])
    return [ring for ring in rings if len(ring) >= 4]


class RoadGraph(osmium.SimpleHandler):
    def __init__(self, rings):
        super().__init__()
        self.rings = rings
        polygons = [Polygon([(lon, lat) for lat, lon in ring]) for ring in rings]
        geometry = polygons[0] if len(polygons) == 1 else MultiPolygon(polygons)
        self.prepared = prep(geometry)
        self.ring_bounds = [
            (min(p[0] for p in ring), min(p[1] for p in ring),
             max(p[0] for p in ring), max(p[1] for p in ring))
            for ring in rings
        ]
        self.bounds = (
            min(b[0] for b in self.ring_bounds), min(b[1] for b in self.ring_bounds),
            max(b[2] for b in self.ring_bounds), max(b[3] for b in self.ring_bounds),
        )
        self.adj = defaultdict(set)
        self.coords = {}
        self.inside = {}
        self.highway_counts = defaultdict(int)

    def is_inside(self, ref, lat, lon):
        south, west, north, east = self.bounds
        if not (south <= lat <= north and west <= lon <= east):
            return False
        value = self.inside.get(ref)
        if value is None:
            value = self.prepared.contains(Point(lon, lat))
            self.inside[ref] = value
        return value

    def way(self, way):
        highway = way.tags.get("highway")
        if (not highway or highway in EXCLUDED_HIGHWAYS
                or way.tags.get("access") in BLOCKED_ACCESS):
            return
        nodes = []
        for node in way.nodes:
            if not node.location.valid():
                continue
            coord = (node.lat, node.lon)
            if self.is_inside(node.ref, *coord):
                nodes.append(node.ref)
                self.coords[node.ref] = coord
            else:
                nodes.append(None)
        added = 0
        for a, b in zip(nodes, nodes[1:]):
            if a is None or b is None or a == b:
                continue
            self.adj[a].add(b)
            self.adj[b].add(a)
            added += 1
        if added:
            self.highway_counts[highway] += added


def components(adj):
    unseen = set(adj)
    out = []
    while unseen:
        root = unseen.pop()
        comp = {root}
        queue = deque([root])
        while queue:
            node = queue.popleft()
            for nxt in adj[node]:
                if nxt in unseen:
                    unseen.remove(nxt)
                    comp.add(nxt)
                    queue.append(nxt)
        out.append(comp)
    return out


def edge_cover(adj, start, allowed):
    visited = set()
    route = [start]
    stack = [(start, iter(adj[start]))]
    while stack:
        node, iterator = stack[-1]
        for nxt in iterator:
            if nxt not in allowed:
                continue
            edge = (node, nxt) if node < nxt else (nxt, node)
            if edge in visited:
                continue
            visited.add(edge)
            route.append(nxt)
            stack.append((nxt, iter(adj[nxt])))
            break
        else:
            stack.pop()
            if stack and route[-1] != stack[-1][0]:
                route.append(stack[-1][0])
    return route, len(visited)


def gpx(name, points):
    rows = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<gpx version="1.1" creator="BumpSpoof Hanoi Coverage" '
        'xmlns="http://www.topografix.com/GPX/1/1">',
        f'<trk><name>{escape(name)}</name><trkseg>',
    ]
    rows.extend(f'<trkpt lat="{lat:.7f}" lon="{lon:.7f}"/>' for lat, lon in points)
    rows.extend(['</trkseg></trk>', '</gpx>'])
    return "\n".join(rows) + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("pbf")
    parser.add_argument("output")
    parser.add_argument("--start", default="21.0283203,105.8539236")
    parser.add_argument("--chunk-size", type=int, default=300)
    parser.add_argument("--min-component-edges", type=int, default=2)
    args = parser.parse_args()

    start = tuple(map(float, args.start.split(",")))
    output = Path(args.output)
    chunks_dir = output / "gpx_chunks"
    chunks_dir.mkdir(parents=True, exist_ok=True)

    relation = BoundaryRelation()
    relation.apply_file(args.pbf)
    if not relation.outer_ids:
        raise SystemExit("Không tìm thấy relation địa giới Hà Nội admin_level=4")

    boundary = SelectedWays(relation.outer_ids)
    boundary.apply_file(args.pbf, locations=True, idx="flex_mem")
    rings = stitch_rings(boundary.ways, boundary.coords)
    if not rings:
        raise SystemExit("Không dựng được polygon địa giới Hà Nội")

    graph = RoadGraph(rings)
    graph.apply_file(args.pbf, locations=True, idx="flex_mem")

    comps = []
    for comp in components(graph.adj):
        edge_count = sum(len(graph.adj[n]) for n in comp) // 2
        if edge_count >= args.min_component_edges:
            comps.append((comp, edge_count))
    if not comps:
        raise SystemExit("Không tìm thấy mạng đường Hà Nội")

    remaining = list(comps)
    current = start
    master = []
    total_edges = 0
    component_index = 0
    while remaining:
        best_i = min(
            range(len(remaining)),
            key=lambda i: min(distance2(current, graph.coords[n])
                              for n in remaining[i][0]),
        )
        comp, _edge_count = remaining.pop(best_i)
        root = min(comp, key=lambda n: distance2(current, graph.coords[n]))
        ids, covered = edge_cover(graph.adj, root, comp)
        if not ids:
            continue
        component_index += 1
        if master and master[-1][0:2] != graph.coords[ids[0]]:
            master.append((*graph.coords[ids[0]], component_index, "jump"))
        for node in ids:
            master.append((*graph.coords[node], component_index, "road"))
        total_edges += covered
        current = graph.coords[ids[-1]]

    # The exact requested start is always point 1, followed by the nearest graph node.
    master.insert(0, (start[0], start[1], 0, "start"))

    with (output / "hanoi_all_roads_master.csv").open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(["seq", "lat", "lon", "component", "kind"])
        for seq, (lat, lon, comp, kind) in enumerate(master, 1):
            writer.writerow([seq, f"{lat:.7f}", f"{lon:.7f}", comp, kind])

    chunks = []
    size = max(2, args.chunk_size)
    pos = 0
    chunk_no = 1
    while pos < len(master):
        end = min(len(master), pos + size)
        points = [(r[0], r[1]) for r in master[pos:end]]
        name = f"Hà Nội phủ đường {chunk_no:04d}"
        path = chunks_dir / f"hanoi_{chunk_no:04d}.gpx"
        path.write_text(gpx(name, points), encoding="utf-8")
        chunks.append(path)
        if end == len(master):
            break
        pos = end - 1  # overlap one point, preserving continuity between chunks
        chunk_no += 1

    archive = output / "hanoi_gpx_chunks.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in chunks:
            zf.write(path, path.name)

    summary = {
        "boundary": relation.name,
        "start": {"lat": start[0], "lon": start[1]},
        "road_nodes": len(graph.adj),
        "road_edges_covered": total_edges,
        "components": component_index,
        "route_points": len(master),
        "gpx_chunks": len(chunks),
        "chunk_size": size,
        "highway_segments": dict(sorted(graph.highway_counts.items())),
        "master_csv": str(output / "hanoi_all_roads_master.csv"),
        "zip": str(archive),
    }
    (output / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
