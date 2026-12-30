"""Runs inside Blender, called by mdl.py: model file -> JSON with triangles, LODs, convex pieces, and PNG textures."""
import bpy, bmesh, json, sys
from mathutils import Matrix, Vector
src, out, opt = (a := sys.argv[sys.argv.index("--")+1:])[0], a[1], json.loads(a[2])
ext = src.rsplit(".", 1)[1].lower()
if ext == "blend": bpy.ops.wm.open_mainfile(filepath=src)
else:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    {"glb": lambda: bpy.ops.import_scene.gltf(filepath=src), "gltf": lambda: bpy.ops.import_scene.gltf(filepath=src),
     "fbx": lambda: bpy.ops.import_scene.fbx(filepath=src), "obj": lambda: bpy.ops.wm.obj_import(filepath=src)}[ext]()
objs = [o for o in bpy.context.scene.objects if o.type == "MESH" and not o.hide_render]
if not objs: sys.exit("no meshes in the file")
cols = [o for o in objs if o.name.upper().startswith("COL_")]; high = [o for o in objs if o.name.upper().startswith("HIGH_")]
shown = [o for o in objs if o not in cols and o not in high]   # COL_* = own collision model
def bake():
    """HIGH_* -> low poly: relief into the normal map, colour and AO into the base texture."""
    import numpy as np
    sc = bpy.context.scene; sc.render.engine = "CYCLES"; sc.cycles.device = "CPU"; sc.cycles.samples = 24; sc.render.threads_mode = "FIXED"; sc.render.threads = 4
    def pick(a, sel=()):
        for o in sc.objects: o.select_set(o in sel or o == a)
        bpy.context.view_layer.objects.active = a
    bpy.ops.object.mode_set(mode="OBJECT") if bpy.context.object and bpy.context.object.mode != "OBJECT" else None
    low = shown[0]
    for o in shown:
        pick(o); [bpy.ops.object.modifier_apply(modifier=k.name) for k in list(o.modifiers)]
    pick(low, shown); len(shown) > 1 and bpy.ops.object.join(); del shown[1:]
    if not low.data.uv_layers:
        bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT"); bpy.ops.uv.smart_project(island_margin=.02); bpy.ops.object.mode_set(mode="OBJECT")
    m = bpy.data.materials.new("baked"); m.use_nodes = True; nt = m.node_tree; low.data.materials.clear(); low.data.materials.append(m)
    [setattr(f, "material_index", 0) for f in low.data.polygons]
    size = max(low.dimensions); S = opt["tex"]; im = {}
    b = sc.render.bake; b.use_selected_to_active = True; b.cage_extrusion = size*opt["cage"]; b.max_ray_distance = size*opt["cage"]*2.5; b.margin = 8; b.use_clear = True
    for k, kw in (("NORMAL", {}), ("DIFFUSE", {"pass_filter": {"COLOR"}}), ("AO", {})):
        im[k] = i = bpy.data.images.new(k, S, S, float_buffer=False); i.colorspace_settings.name = "sRGB" if k == "DIFFUSE" else "Non-Color"
        t = nt.nodes.new("ShaderNodeTexImage"); t.image = i; t.name = k; nt.nodes.active = t; pick(low, high); bpy.ops.object.bake(type=k, **kw)
    g = lambda i: np.array(i.pixels[:], dtype=np.float32).reshape(-1, 4)
    c, ao = g(im["DIFFUSE"]), g(im["AO"]); c[:, :3] *= (.35+.65*ao[:, :1]); c[:, 3] = 1; im["DIFFUSE"].pixels = c.ravel()
    for i in im.values(): i.pack()   # otherwise Image.copy() returns a black image
    p = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"); nm = nt.nodes.new("ShaderNodeNormalMap")
    nt.links.new(nt.nodes["DIFFUSE"].outputs["Color"], p.inputs["Base Color"]); nt.links.new(nt.nodes["NORMAL"].outputs["Color"], nm.inputs["Color"]); nt.links.new(nm.outputs["Normal"], p.inputs["Normal"])
    h = next((n for o in high for s in o.material_slots if s.material and s.material.use_nodes for n in s.material.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if h: p.inputs["Roughness"].default_value, p.inputs["Metallic"].default_value = h.inputs["Roughness"].default_value, h.inputs["Metallic"].default_value
if high: bake()
dg = bpy.context.evaluated_depsgraph_get()
pts = [o.matrix_world @ v.co for o in shown for v in o.evaluated_get(dg).data.vertices]
lo, hi = (Vector(f(p[i] for p in pts) for i in range(3)) for f in (min, max))
s = opt["height"]/(hi.z-lo.z) if opt["height"] else opt["scale"]
base = Vector(((lo.x+hi.x)/2, (lo.y+hi.y)/2, lo.z)) if opt["center"] else Vector((0, 0, 0))
M = Matrix.Rotation(__import__("math").radians(opt["yaw"]), 4, "Z") @ Matrix.Scale(s, 4) @ Matrix.Translation(-base)
mats, images = {}, []
def material(m):
    if m is None: m = bpy.data.materials.get("_none") or bpy.data.materials.new("_none")
    if m.name in mats: return mats[m.name][0]
    key = f"m{len(mats)}"; d = {"color": [.8, .8, .8, 1], "image": None, "normal": None, "metal": 0, "rough": .6, "alpha": False}
    n = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None) if m.use_nodes else None
    def img(sock, tag):
        q = [l.from_node for l in sock.links]
        while q:
            x = q.pop()
            if x.type == "TEX_IMAGE" and x.image:
                i = x.image.copy(); f = lambda v: max(4, min(opt["tex"], 2**round(__import__("math").log2(max(1, v)))))
                i.scale(f(i.size[0]), f(i.size[1])); p = f"{out}.{key}.{tag}.png"; i.filepath_raw = p; i.file_format = "PNG"; i.save(); return p
            q += [l.from_node for k in x.inputs for l in k.links]
    if n:
        d["color"] = list(n.inputs["Base Color"].default_value); d["image"] = img(n.inputs["Base Color"], "base"); d["normal"] = img(n.inputs["Normal"], "normal")
        d["metal"], d["rough"] = n.inputs["Metallic"].default_value, n.inputs["Roughness"].default_value
        d["alpha"] = bool(n.inputs["Alpha"].links) or n.inputs["Alpha"].default_value < .99
        if d["alpha"] and not d["image"]: d["color"][3] = n.inputs["Alpha"].default_value
    mats[m.name] = (key, d); return key
def tris(ratio=1):
    r = []
    for o in shown:
        mod = None
        if ratio < 1: mod = o.modifiers.new("lod", "DECIMATE"); mod.ratio = ratio
        e = o.evaluated_get(bpy.context.evaluated_depsgraph_get()); me = e.to_mesh(); W = M @ o.matrix_world; me.transform(W)
        if W.determinant() < 0: me.flip_normals()
        me.calc_loop_triangles(); uv = me.uv_layers.active
        for t in me.loop_triangles:
            if t.area < 1e-6: continue
            r.append([material(o.material_slots[t.material_index].material if t.material_index < len(o.material_slots) else None),
                      [[*me.vertices[v].co, *n, *(uv.data[l].uv if uv else (0, 0))] for v, l, n in zip(t.vertices, t.loops, t.split_normals)]])
        e.to_mesh_clear()
        if mod: o.modifiers.remove(mod)
    return r
def hulls():
    r = []
    for o in cols or shown:
        b = bmesh.new(); b.from_object(o, bpy.context.evaluated_depsgraph_get()); b.transform(M @ o.matrix_world)
        bmesh.ops.remove_doubles(b, verts=b.verts, dist=.01); left = set(b.verts)
        while left:                                   # every loose part becomes one convex piece
            part, q = set(), [left.pop()]
            while q:
                v = q.pop(); part.add(v)
                for g in v.link_edges:
                    w = g.other_vert(v)
                    if w in left: left.discard(w); q.append(w)
            P = [v.co.copy() for v in part]
            if len(P) >= 4: r.append(P)
        b.free()
    if opt["collision"] == "hull": r = [[p for q in r for p in q]]
    res = []
    for P in r:
        d = 0
        while True:                                   # at most 32 vertices per piece
            b = bmesh.new(); seen = set()
            for p in P:
                k = tuple(round(c/d)*d if d else round(c, 3) for c in p)
                if k not in seen: seen.add(k); b.verts.new(k)
            g = bmesh.ops.convex_hull(b, input=b.verts); bmesh.ops.delete(b, geom=list({x for x in g["geom_interior"]+g["geom_unused"] if isinstance(x, bmesh.types.BMVert)}), context="VERTS")
            bmesh.ops.dissolve_limit(b, angle_limit=.02, verts=b.verts, edges=b.edges); bmesh.ops.triangulate(b, faces=b.faces); bmesh.ops.recalc_face_normals(b, faces=b.faces)
            size = max(max(p[i] for p in P)-min(p[i] for p in P) for i in range(3))
            if len(b.verts) <= 32 or d > size/3: break
            b.free(); d = d*1.5 if d else size/40
        if len(b.faces) >= 4: res.append([[list(v.co) for v in f.verts] for f in b.faces])
        b.free()
    return res
full = tris(); lods = []
for k in (.45, .15):
    if len(full) > 400:
        t = tris(k)
        if len(t) < len(full)*.8: lods.append(t)
json.dump({"tris": full, "lods": lods, "hulls": hulls() if opt["collision"] != "none" else [], "mats": {k: d for k, d in mats.values()}}, open(out + ".json", "w"))
