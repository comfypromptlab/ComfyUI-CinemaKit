"""Writes example_workflows/*.json. Run from the repository root.

The workflows are generated so they stay in step with the nodes: change a
node's widgets here and every example follows.
"""
import json
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "example_workflows"

WIDGETS = {
    "LoadVideo": lambda name: [name, "image"],
    "SaveVideo": lambda prefix: [prefix, "auto", "auto"],
    "PreviewImage": lambda: [],
    "CinemaKitTakeCompare": lambda: [1, 640, 300, True],
    "CinemaKitQualityInspector": lambda: [True, False, 0.04, 8, 0.04, 0.3, 0.5],
    "CinemaKitSceneDetector": lambda: [1, 0.5, 8],
    "CinemaKitTakeRescue": lambda: [0, 0, 0, 0.04, 8, 0.04, 0.3],
}
OUTPUTS = {
    "LoadVideo": [("VIDEO", "VIDEO")],
    "SaveVideo": [], "PreviewImage": [],
    "CinemaKitTakeCompare": [("selected", "VIDEO"), ("take_number", "INT")],
    "CinemaKitQualityInspector": [
        ("video", "VIDEO"), ("report", "STRING"), ("passed", "BOOLEAN"),
        ("warnings", "INT"), ("sheet", "IMAGE"), ("findings_json", "STRING")],
    "CinemaKitSceneDetector": [
        ("shot", "VIDEO"), ("first_frame", "IMAGE"), ("last_frame", "IMAGE"),
        ("filmstrip", "IMAGE"), ("shot_count", "INT"),
        ("shots_json", "STRING")],
    "CinemaKitTakeRescue": [
        ("segment", "VIDEO"), ("first_frame", "IMAGE"),
        ("last_frame", "IMAGE"), ("last_good_frame", "IMAGE"),
        ("map", "IMAGE"), ("section_count", "INT"), ("report", "STRING"),
        ("sections_json", "STRING")],
}


class Graph:
    def __init__(self):
        self.nodes, self.links = [], []

    def node(self, kind, pos, size, *args, title=None, **inputs):
        """inputs: slot name -> (source node, output name, type)."""
        nid = len(self.nodes) + 1
        n = {"id": nid, "type": kind, "pos": list(pos), "size": list(size),
             "flags": {}, "order": nid - 1, "mode": 0, "inputs": [],
             "outputs": [{"name": name, "type": typ, "links": []}
                         for name, typ in OUTPUTS[kind]],
             "properties": {"Node name for S&R": kind},
             "widgets_values": WIDGETS[kind](*args)}
        if title:
            n["title"] = title
        for slot, (src, out, typ) in inputs.items():
            lid = len(self.links) + 1
            index = [o["name"] for o in src["outputs"]].index(out)
            src["outputs"][index]["links"].append(lid)
            n["inputs"].append({"name": slot, "type": typ, "link": lid})
            self.links.append([lid, src["id"], index, nid,
                               len(n["inputs"]) - 1, typ])
        self.nodes.append(n)
        return n

    def save(self, name):
        data = {"last_node_id": len(self.nodes),
                "last_link_id": len(self.links), "nodes": self.nodes,
                "links": self.links, "groups": [], "config": {},
                "extra": {}, "version": 0.4}
        OUT.mkdir(exist_ok=True)
        (OUT / name).write_text(json.dumps(data, indent=2) + "\n",
                                encoding="utf-8")


def compare():
    g = Graph()
    loads = [g.node("LoadVideo", (0, i * 330), (280, 280), f"take_{i + 1}.mp4",
                    title=f"Take {i + 1}") for i in range(4)]
    cmp_ = g.node("CinemaKitTakeCompare", (340, 0), (1280, 1180),
                  **{f"take_{i + 1}": (n, "VIDEO", "VIDEO")
                     for i, n in enumerate(loads)})
    g.node("SaveVideo", (1680, 0), (320, 320), "cinemakit/selected",
           title="Save the starred take", video=(cmp_, "selected", "VIDEO"))
    g.save("compare_takes.json")


def rescue():
    g = Graph()
    load = g.node("LoadVideo", (0, 0), (280, 280), "take.mp4")
    look = g.node("CinemaKitQualityInspector", (340, 0), (420, 520),
                  video=(load, "VIDEO", "VIDEO"))
    fix = g.node("CinemaKitTakeRescue", (820, 0), (560, 560),
                 video=(look, "video", "VIDEO"))
    g.node("SaveVideo", (1440, 0), (320, 320), "cinemakit/usable",
           title="Save the usable stretch", video=(fix, "segment", "VIDEO"))
    g.node("PreviewImage", (1440, 380), (320, 300),
           title="Last good frame (continue from here)",
           images=(fix, "last_good_frame", "IMAGE"))
    g.save("inspect_and_rescue.json")


def shots():
    g = Graph()
    load = g.node("LoadVideo", (0, 0), (280, 280), "edit.mp4")
    cut = g.node("CinemaKitSceneDetector", (340, 0), (560, 420),
                 video=(load, "VIDEO", "VIDEO"))
    g.node("SaveVideo", (960, 0), (320, 320), "cinemakit/shot",
           title="Save the chosen shot", video=(cut, "shot", "VIDEO"))
    g.node("PreviewImage", (960, 380), (320, 300), title="Its first frame",
           images=(cut, "first_frame", "IMAGE"))
    g.node("PreviewImage", (1320, 380), (320, 300), title="Its last frame",
           images=(cut, "last_frame", "IMAGE"))
    g.save("split_into_shots.json")


if __name__ == "__main__":
    compare(), rescue(), shots()
    print("wrote", sorted(p.name for p in OUT.glob("*.json")))
