"""Own 3D model for a map: .blend .glb .gltf .fbx .obj -> .mdl with textures, collision and LODs.
python tools/mdl.py <map> <name> <file> [--height UNITS | --scale 52.49] [--yaw DEGREES] [--mass KG] [--surface wood]
                    [--collision parts|hull|none] [--tex 512] [--keep-origin]
Output goes to content/<map>/, the build packs it into the bsp. On the map: m.prop("models/<map>/<name>.mdl", ...).
Metres become units (1 m = 52.49). Origin: bottom centre. The front of the model is +X, like game models.
Objects named COL_* are the collision model: convex pieces, not drawn.
Objects named HIGH_* are the high-poly original: relief, colour and AO are baked onto the rest (normal map + base texture)."""
import argparse, json, shutil, subprocess
from pathlib import Path
from PIL import Image
import vtf
from config import BIN, GAME, ROOT, TMP, blender

def smd(path, tris):
    # studiomdl turns the model +90 around z, so turn it -90 first
    v = lambda p: f"0 {p[1]:.5f} {-p[0]:.5f} {p[2]:.5f} {p[4]:.5f} {-p[3]:.5f} {p[5]:.5f} {p[6]:.6f} {p[7]:.6f}"
    path.write_text('version 1\nnodes\n0 "root" -1\nend\nskeleton\ntime 0\n0 0 0 0 0 0 0\nend\ntriangles\n'
                    + "".join(f"{m}\n" + "\n".join(map(v, t)) + "\n" for m, t in tris) + "end\n")

def convert(mapname, name, src, height=0, scale=52.49, yaw=0, mass=20, surface="default", collision="parts", tex=512, center=True, cage=.04):
    name = name.lower(); w = TMP / f"{mapname}-{name}"; w.mkdir(parents=True, exist_ok=True)
    opt = dict(height=height, scale=scale, yaw=yaw, collision=collision, tex=tex, center=center, cage=cage)
    r = subprocess.run([blender(), "-b", "--factory-startup", "--python-exit-code", "1", "-P", ROOT / "tools/mdl_blender.py", "--", Path(src).resolve(), w / "m", json.dumps(opt)],
                       capture_output=True, text=True, errors="ignore")
    if r.returncode or not (w / "m.json").exists(): raise SystemExit("Blender: " + (r.stdout + r.stderr)[-1500:])
    d = json.loads((w / "m.json").read_text())
    ren = {k: f"{name}_{k}" for k in d["mats"]}
    for k, m in d["mats"].items():
        c = tuple(round(255*(x*12.92 if x < .0031308 else 1.055*max(x, 0)**(1/2.4)-.055)) for x in m["color"][:3])
        im = Image.open(m["image"]) if m["image"] else Image.new("RGB", (16, 16), c)
        ex = [f'"$surfaceprop" "{surface}"', '"$model" "1"']
        if m["metal"] > .5 or m["rough"] < .35: ex += ['"$envmap" "env_cubemap"', '"$envmaptint" "[%s]"' % " ".join([f"{.25 if m['metal'] > .5 else .08:.2f}"]*3)]
        if m["normal"]:
            nm = Image.open(m["normal"]).convert("RGB"); R, G, B = nm.split()        # Source expects green down
            vtf.save(mapname, ren[k]+"_n", Image.merge("RGB", (R, G.point(lambda q: 255-q), B)), normal=True)
            (ROOT / "content" / mapname / "materials" / mapname / f"{ren[k]}_n.vmt").unlink(); ex.append(f'"$bumpmap" "{mapname}/{ren[k]}_n"')
            ex += ['"$phong" "1"', f'"$phongexponent" "{round(4+60*(1-m["rough"])**2)}"', f'"$phongboost" "{.4+2.5*(1-m["rough"]):.2f}"', '"$phongfresnelranges" "[.3 .6 1]"']
        if m["alpha"] and not m["image"]: ex += ['"$translucent" "1"', f'"$alpha" "{m["color"][3]:.2f}"']
        if m["alpha"] and m["image"]: print(f"warning: image transparency ({ren[k]}) is not carried over")
        vtf.save(mapname, ren[k], im, "VertexLitGeneric", "\n".join(ex))
    T = lambda t: [(ren[m], v) for m, v in t]
    smd(w / "ref.smd", T(d["tris"]))
    for i, t in enumerate(d["lods"]): smd(w / f"lod{i+1}.smd", T(t))
    qc = [f'$modelname "{mapname}/{name}.mdl"', '$staticprop', f'$surfaceprop "{surface}"', f'$cdmaterials "{mapname}/"', '$body body "ref.smd"', '$sequence idle "ref.smd"']
    for i, dist in zip(range(len(d["lods"])), (18, 45)): qc.append(f'$lod {dist}\n{{\n replacemodel "ref.smd" "lod{i+1}.smd"\n}}')
    if d["hulls"]:
        def flat(f):
            a, b, c = f; u, v = [b[i]-a[i] for i in range(3)], [c[i]-a[i] for i in range(3)]
            n = (u[1]*v[2]-u[2]*v[1], u[2]*v[0]-u[0]*v[2], u[0]*v[1]-u[1]*v[0]); return n
        C = []
        for h in d["hulls"]:  # smooth normals: vphysics welds vertices only this way
            N = {}
            for f in h:
                for p in f: q = N.setdefault(tuple(p), [0, 0, 0]); n = flat(f); [q.__setitem__(i, q[i]+n[i]) for i in range(3)]
            C += [("phy", [[*p, *[x/(sum(y*y for y in N[tuple(p)])**.5 or 1) for x in N[tuple(p)]], 0, 0] for p in f]) for f in h]
        smd(w / "phys.smd", C)
        qc.append(f'$collisionmodel "phys.smd"\n{{\n $mass {mass}\n' + (f' $concave\n $maxconvexpieces {len(d["hulls"])+4}\n' if len(d["hulls"]) > 1 else "") + '}')
        qc.append('$keyvalues\n{\n prop_data\n {\n  "base" "Wooden.Medium"\n  "allowstatic" "1"\n  "health" "0"\n }\n}')
    (w / "m.qc").write_text("\n".join(qc))
    made = GAME / "models" / mapname; before = made.exists()
    r = subprocess.run([BIN / "studiomdl.exe", "-game", GAME, "-nop4", w / "m.qc"], cwd=BIN, capture_output=True, text=True, errors="ignore")
    (w / "studiomdl.log").write_text(r.stdout, encoding="utf-8")
    dst = ROOT / "content" / mapname / "models" / mapname; dst.mkdir(parents=True, exist_ok=True)
    got = list(made.glob(f"{name}.*"))
    if not (made / f"{name}.mdl").exists(): raise SystemExit("studiomdl: " + r.stdout[-1500:])
    for f in got:
        if f.name.endswith((".sw.vtx", ".dx80.vtx")): f.unlink()
        else: shutil.move(f, dst / f.name)
    if not before: made.rmdir()
    for l in r.stdout.splitlines():
        if any(k in l.lower() for k in ("warning", "error")): print("  ", l.strip())
    n = [len(d["tris"]), *map(len, d["lods"])]
    print(f"models/{mapname}/{name}.mdl: triangles {n}, collision pieces {len(d['hulls'])}, materials {len(ren)}")
    return f"models/{mapname}/{name}.mdl"

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a = p.add_argument
    a("map"); a("name"); a("src"); a("--height", type=float, default=0); a("--scale", type=float, default=52.49); a("--yaw", type=float, default=0); a("--mass", type=float, default=20)
    a("--surface", default="default"); a("--collision", default="parts", choices=("parts", "hull", "none")); a("--tex", type=int, default=512); a("--cage", type=float, default=.04, help="bake ray margin, share of the model size"); a("--keep-origin", action="store_true")
    v = vars(p.parse_args()); convert(v.pop("map"), v.pop("name"), v.pop("src"), center=not v.pop("keep_origin"), **v)
