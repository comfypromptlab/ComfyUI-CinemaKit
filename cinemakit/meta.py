"""Reading the prompt and seed ComfyUI writes into the files it saves."""
from __future__ import annotations

import json


def generation(metadata: dict) -> dict:
    """{'seed': int, 'prompt': str} when the file carries a ComfyUI graph."""
    raw = metadata.get("prompt") or metadata.get("comment") or ""
    try:
        graph = json.loads(raw)
    except (TypeError, ValueError):
        return {}
    if not isinstance(graph, dict):
        return {}
    out: dict = {}
    longest = ""
    for node in graph.values():
        if not isinstance(node, dict):
            continue
        inputs = node.get("inputs") or {}
        for key in ("seed", "noise_seed"):
            value = inputs.get(key)
            if isinstance(value, int) and "seed" not in out:
                out["seed"] = value
        kind = str(node.get("class_type", ""))
        value = inputs.get("sampler_name")
        if isinstance(value, str) and "sampler" not in out:
            out["sampler"] = value
        for key in ("unet_name", "ckpt_name", "model_name", "model"):
            value = inputs.get(key)
            if isinstance(value, str) and "model" not in out:
                name = value.replace("\\", "/").split("/")[-1]
                out["model"] = name.rsplit(".", 1)[0][:60]
        if "TextEncode" in kind or "Prompt" in kind:
            for key in ("text", "positive_prompt", "prompt"):
                value = inputs.get(key)
                if isinstance(value, str) and len(value) > len(longest) \
                        and "negative" not in key:
                    longest = value
    if longest:
        out["prompt"] = longest[:600]
    return out
