"""Dump a compact index of the RUNNING Blender's modelling API (modifiers, GN nodes, operators, brushes).

Use when unsure of a modifier type, property name, enum value or node idname: ask Blender, don't recall.
Usage:
  blender -b --factory-startup -P api_index.py -- --out api_index.json [--md api_index.md]
      [--filter modifiers|gn|ops]      # default: everything
  MCP: import api_index; d = api_index.run(filter="modifiers"); print(d["modifiers"]["SCREW"])
Output keys: blender, modifiers{TYPE:{name,desc,cls,props{name:"type[enum|..]=default"}}},
gn_nodes{category:[{id,label}]}, ops{mesh|object|sculpt:[names]}, brushes[names].
"""
import inspect
import os
import re
import sys

import bpy

sys.path.insert(0, os.path.dirname(__file__))
import _bpyx as bx  # noqa: E402

_SKIP = {"rna_type", "name", "type", "show_expanded", "show_viewport", "show_render", "show_in_editmode",
         "show_on_cage", "is_override_data", "persistent_uid", "use_pin_to_last", "is_active",
         "show_group_selector", "is_override_data"}


def _fmt(p):
    t = p.type
    if t == "STRING":
        return "str"
    if t == "ENUM":
        items = [i.identifier for i in p.enum_items]
        if p.is_enum_flag:
            return "flags[" + "|".join(items) + "]"
        return "enum[" + "|".join(items[:24]) + ("|..." if len(items) > 24 else "") + "]=" + str(p.default)
    if t == "POINTER":
        return "ptr:" + (p.fixed_type.identifier if p.fixed_type else "?")
    if t == "COLLECTION":
        return "coll"
    base = t.lower()
    if p.is_array:
        try:
            d = [round(v, 4) if isinstance(v, float) else v for v in p.default_array]
        except Exception:
            d = "?"
        return f"{base}[{p.array_length}]={d}"
    d = getattr(p, "default", None)
    if t in ("FLOAT", "INT"):
        lo, hi = p.hard_min, p.hard_max
        rng = "" if abs(hi) > 1e6 else f" [{round(lo, 4)}..{round(hi, 4)}]"
        return f"{base}={round(d, 5) if isinstance(d, float) else d}{rng}"
    if t == "BOOLEAN":
        return f"bool={d}"
    return f"{base}={d!r}" if t == "STRING" else base


def modifiers():
    out = {}
    base = set(bpy.types.Modifier.bl_rna.properties.keys())
    me = bpy.data.meshes.new("_api_idx")
    ob = bpy.data.objects.new("_api_idx", me)
    for item in bpy.types.Modifier.bl_rna.properties["type"].enum_items:
        props, cls = {}, None
        try:
            m = ob.modifiers.new("_t", item.identifier)
            cls = m.bl_rna
            for k, p in cls.properties.items():
                if k in _SKIP or k in base or (p.is_readonly and p.type != "POINTER"):
                    continue
                try:
                    props[k] = _fmt(p)
                except Exception as e:  # keep the name even if the default can't be read
                    props[k] = p.type.lower() + f" (default unreadable: {type(e).__name__})"
            ob.modifiers.remove(m)
        except Exception:
            pass  # e.g. grease-pencil-only types need another object type
        out[item.identifier] = {"name": item.name, "desc": item.description,
                                "cls": cls.identifier if cls else None, "props": props}
    bpy.data.objects.remove(ob)
    bpy.data.meshes.remove(me)
    return out


def gn_nodes():
    """Group node idnames by add-menu category (parsed from bl_ui menu source; fallback 'Other')."""
    cats, seen = {}, set()
    try:
        import bl_ui.node_add_menu_geometry as m
        for name, cls in inspect.getmembers(m, inspect.isclass):
            if not name.startswith("NODE_MT_gn_") and not name.startswith("NODE_MT_category_"):
                continue
            cat = re.sub(r"^NODE_MT_(gn_|category_(gn_|geometry_)?)", "", name)
            cat = re.sub(r"_?base$", "", cat, flags=re.I).replace("_", " ").title().strip()
            try:
                src = inspect.getsource(cls)
            except (OSError, TypeError):
                continue
            for idn in re.findall(r'"((?:GeometryNode|FunctionNode|ShaderNode|NodeGroup)\w+)"', src):
                if idn not in seen:
                    seen.add(idn)
                    cats.setdefault(cat, []).append(idn)
    except Exception:
        pass
    labels = {}
    for n in dir(bpy.types):
        if n.startswith(("GeometryNode", "FunctionNode")):
            c = getattr(bpy.types, n)
            if hasattr(c, "bl_rna") and c.bl_rna.base and c.bl_rna.base.identifier in ("GeometryNode", "FunctionNode"):
                labels[n] = c.bl_rna.name
    out = {}
    for cat, ids in cats.items():
        out[cat] = [{"id": i, "label": labels.get(i, "")} for i in ids]
    other = [i for i in labels if i not in seen]
    if other:
        out["Other"] = [{"id": i, "label": labels[i]} for i in sorted(other)]
    return out


def ops():
    res = {}
    for ns in ("mesh", "object", "sculpt"):
        res[ns] = sorted(n for n in dir(getattr(bpy.ops, ns)) if not n.startswith("_"))
    return res


def brushes():
    names = set(b.name for b in bpy.data.brushes)
    try:
        root = bpy.utils.system_resource("DATAFILES")
        d = os.path.join(root, "assets", "brushes")
        for f in (os.listdir(d) if os.path.isdir(d) else []):
            if f.endswith(".blend"):
                with bpy.data.libraries.load(os.path.join(d, f), assets_only=True) as (src, _dst):
                    names.update(getattr(src, "brushes", []))
    except Exception:
        pass
    return sorted(names)


def to_md(d):
    L = [f"# Blender API index ({d['blender']})", ""]
    if "modifiers" in d:
        L.append("## Modifiers")
        for t, m in d["modifiers"].items():
            L.append(f"### {t} - {m['name']}: {m['desc']}")
            L.append("; ".join(f"{k}: {v}" for k, v in m["props"].items()))
    if "gn_nodes" in d:
        L.append("## Geometry Nodes")
        for c, ns in d["gn_nodes"].items():
            L.append(f"- {c}: " + ", ".join(n["id"] for n in ns))
    if "ops" in d:
        L.append("## Operators")
        for ns, names in d["ops"].items():
            L.append(f"- bpy.ops.{ns}: " + ", ".join(names))
    if "brushes" in d:
        L.append("## Brushes")
        L.append(", ".join(d["brushes"]))
    return "\n".join(L) + "\n"


def run(out=None, md=None, filter=None, **_):
    d = {"blender": bpy.app.version_string}
    if filter in (None, "modifiers"):
        d["modifiers"] = modifiers()
    if filter in (None, "gn"):
        d["gn_nodes"] = gn_nodes()
    if filter in (None, "ops"):
        d["ops"] = ops()
        d["brushes"] = brushes()
    import json
    if out:
        with open(out, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=1)
    if md:
        with open(md, "w", encoding="utf-8") as f:
            f.write(to_md(d))
    summary = {"ok": True, "blender": d["blender"], "out": out, "md": md}
    if "modifiers" in d:
        summary["modifier_types"] = len(d["modifiers"])
    if "gn_nodes" in d:
        summary["gn_nodes"] = sum(len(v) for v in d["gn_nodes"].values())
    if "ops" in d:
        summary["ops"] = {k: len(v) for k, v in d["ops"].items()}
        summary["brushes"] = len(d["brushes"])
    summary["data"] = d if not (out or md) else None
    return summary


if __name__ == "__main__":
    p = bx.parser(__doc__)
    p.add_argument("--out")
    p.add_argument("--md")
    p.add_argument("--filter", choices=["modifiers", "gn", "ops"])
    bx.cli(run, p)
