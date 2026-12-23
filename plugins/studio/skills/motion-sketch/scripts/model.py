"""Tasks with a GLB model: copy the files, reduce the clip to a few keys, and repeat the page's compose() for `read`.

Rig description (JSON, saved space: x right, y up, z forward; metres, degrees):
  {"view": "eye" | "free", "blend": 0.2,
   "parts": [{"id", "node", "color": "R"|"L", "grab": [x,y,z], "drag": false, "turn": false, "lead": true,
              "tip": [x,y,z], "limits": {"move": m, "turn": deg},
              "finger": {"bones": [node, ...], "axis": [x,y,z], "share": [w, ...], "tip": [x,y,z]}}],
   "still": true, "orbit": {"target": [x,y,z], "radius": m},
   "limbs": [{"end": id, "bend": id, "wrist": deg, "swing": deg}], "hide": [node, ...]}
`node` names a GLB node. `grab` is where the dot sits, local to the part. A limb's `bend` part is the bone that keeps
its distance to `end` and turns to face it (a forearm). `lead`: dragging it drags what holds it.
`finger`: the part is one finger; its value p[0] is the extra curl in degrees about `axis` (bone space), split over `bones`
by `share`; its dot is the fingertip `tip` in the last bone's space (clip frames: all zeros). `limits.move` is in degrees.
`still`: one pose, no time bar, orbit view around `orbit`.
Clip (JSON): {"length": s, "parts": {id: [[px,py,pz,qx,qy,qz,qw], ...]}, "bones": {node: [[qx,qy,qz,qw], ...]},
              "hang": [{"t": 0, "on": {child id: holder id}}]} - frames evenly spread over the length, camera/world space.
"""
import hashlib
import json
import math
import struct
from pathlib import Path

import motion as m


def euler(q):
    """Quaternion to Unity Euler degrees (z, then x, then y)."""
    x, y, z, w = q
    m12 = 2 * (y * z - x * w)
    ex = math.asin(max(-1, min(1, -m12)))
    ey = math.atan2(2 * (x * z + y * w), 1 - 2 * (x * x + y * y))
    ez = math.atan2(2 * (x * y + z * w), 1 - 2 * (x * x + z * z))
    return [round(math.degrees(v), 2) + 0 for v in (ex, ey, ez)]


def add_(a, b):
    return [x + y for x, y in zip(a, b)]


def sub(a, b):
    return [x - y for x, y in zip(a, b)]


class Clip:
    def __init__(self, rig, clip):
        self.rig, self.length = rig, clip['length']
        self.frames = {n: [dict(p=f[:3], q=f[3:]) for f in v] for n, v in clip['parts'].items()}
        self.count = len(next(iter(self.frames.values())))
        self.hang = clip.get('hang', [])
        self.fingers = {p['id']: p['finger'] for p in rig['parts'] if 'finger' in p}

    def original(self, t):
        f = min(1, max(0, t / self.length)) * (self.count - 1) if self.length > 0 else 0
        a = int(f)
        b, u = min(self.count - 1, a + 1), f - a
        parts = {n: dict(p=[x + (y - x) * u for x, y in zip(v[a]['p'], v[b]['p'])], q=m.slerp(v[a]['q'], v[b]['q'], u))
                 for n, v in self.frames.items()}
        on = {}
        for h in self.hang:
            if h['t'] <= t + 1e-4:
                on = h['on']
        return dict(att=dict(on=on), parts=parts)

    def aim(self, pose, base):
        for limb in self.rig.get('limbs', []):
            end, bend = limb['end'], limb['bend']
            a = sub(base['parts'][end]['p'], base['parts'][bend]['p'])
            b = sub(pose['parts'][end]['p'], pose['parts'][bend]['p'])
            la, lb = math.hypot(*a), math.hypot(*b)
            if la < 1e-6 or lb < 1e-6:
                continue
            a, b = [v / la for v in a], [v / lb for v in b]
            turn = [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0],
                    1 + sum(x * y for x, y in zip(a, b))]
            n = math.hypot(*turn)
            turn = [v / n for v in turn] if n > 1e-9 else [0, 0, 0, 1]
            angle, most = 2 * math.acos(min(1, abs(turn[3]))), math.radians(limb.get('swing', 180))
            if angle > most:
                turn = m.slerp(turn, [0, 0, 0, 1], 1 - most / angle)
            d = m.rotate(turn, a)
            home = base['parts'][bend]['q']
            own = m.qmul(pose['parts'][bend]['q'], m.qconj(home))
            along = sum(x * y for x, y in zip(d, own[:3]))
            roll = [d[0] * along, d[1] * along, d[2] * along, own[3]]
            n = math.hypot(*roll)
            roll = [v / n for v in roll] if n > 1e-4 else [0, 0, 0, 1]
            pose['parts'][bend] = dict(p=sub(pose['parts'][end]['p'], [v * la for v in d]),
                                       q=m.qmul(roll, m.qmul(turn, home)))

    def compose(self, keys, t):
        """keys as returned by motion.parsed(); original plus the changes they hold."""
        base = self.original(t)
        on = base['att']['on']
        last, i = len(keys) - 1, 0
        while i < last - 1 and keys[i + 1]['t'] < t:
            i += 1
        times = [k['t'] for k in keys]
        u = (min(times[-1], max(times[0], t)) - times[i]) / (times[i + 1] - times[i]) if last else 0
        cache, out = {}, {}

        def held(pose, name, holders):
            h = holders.get(name)
            return m.to_local(pose['parts'][h], pose['parts'][name]) if h in pose['parts'] else pose['parts'][name]

        def delta(n, name):
            if (n, name) not in cache:
                then = self.original(keys[n]['t'])
                a, o = held(keys[n], name, then['att']['on']), held(then, name, then['att']['on'])
                cache[n, name] = dict(p=sub(a['p'], o['p']), q=m.qmul(a['q'], m.qconj(o['q'])))
            return cache[n, name]

        def solve(name):
            if name in out:
                return out[name]
            local = held(base, name, on)
            if not last:
                d = delta(0, name)
                p, q = d['p'], d['q']
            else:
                first = max(0, i - 1)
                near = times[first:i + 3]
                p = m.hermite([delta(first + n, name)['p'] for n in range(len(near))], near, i - first, u)
                q = m.slerp(delta(i, name)['q'], delta(i + 1, name)['q'], u)
            changed = dict(p=add_(local['p'], p), q=m.qmul(q, local['q']))
            holder = on.get(name)
            out[name] = m.to_world(solve(holder), changed) if holder in base['parts'] else changed
            return out[name]

        for name in base['parts']:
            solve(name)
        pose = dict(att=base['att'], parts=out)
        self.aim(pose, base)
        return pose


def key(clip, t):
    pose = clip.original(t)
    return dict(t=round(t, 3), att=pose['att'],
                parts={n: dict(p=[round(v, 4) for v in s['p']], r=euler(s['q'])) for n, s in pose['parts'].items()})


def reduce(clip, move=.002, turn=1.0, most=8):
    """The moments offered as poses: the worst-followed frame is added until the keys follow the clip within `move`
    metres and `turn` degrees, but no more than `most`. Playback does not depend on them: the clip itself is kept."""
    step = clip.length / (clip.count - 1) if clip.count > 1 else 0
    times = [round(i * step, 3) for i in range(clip.count)]
    frames = [clip.original(t)['parts'] for t in times]
    chosen = {0, clip.count - 1}
    for h in clip.hang:
        chosen.add(min(range(clip.count), key=lambda i: abs(times[i] - h['t'])))
    while True:
        keys = m.parsed([key(clip, times[i]) for i in sorted(chosen)])
        worst, at = 1, None
        for i, t in enumerate(times):
            if any(abs(t - times[j]) < .055 for j in chosen):      # closer poses cannot be told apart by hand
                continue
            got = m.sample(keys, t)
            err = max(max(math.dist(got[n]['p'], s['p']) / move, m.angle_between(got[n]['q'], s['q']) / turn)
                      for n, s in frames[i].items())
            if err > worst:
                worst, at = err, i
        if at is None or len(chosen) >= most:
            return [key(clip, times[i]) for i in sorted(chosen)]
        chosen.add(at)


def rest(glb, rig):
    """One frame from the model's own pose, for a task without a clip."""
    data = Path(glb).read_bytes()
    doc = json.loads(data[20:20 + struct.unpack_from('<I', data, 12)[0]])
    nodes = doc['nodes']
    above = {c: i for i, n in enumerate(nodes) for c in n.get('children', [])}

    def world(i):
        n = nodes[i]
        if 'matrix' in n:
            raise SystemExit('--model: export the nodes as translation/rotation/scale, not matrices')
        s = dict(p=n.get('translation', [0, 0, 0]), q=n.get('rotation', [0, 0, 0, 1]))
        return m.to_world(world(above[i]), s) if i in above else s

    parts = {}
    for info in rig['parts']:
        if 'finger' in info:
            parts[info['id']] = [[0, 0, 0, 0, 0, 0, 1]]
            continue
        found = [i for i, n in enumerate(nodes) if n.get('name') == info['node']]
        if not found:
            raise SystemExit(f'--rig: the model has no node "{info["node"]}"')
        w = world(found[0])
        parts[info['id']] = [[w['p'][0], w['p'][1], -w['p'][2], -w['q'][0], -w['q'][1], w['q'][2], w['q'][3]]]
    return dict(length=0, parts=parts)


def prepare(data, a):
    """Copy the model and clip into the data folder and return the task fields."""
    if not a.rig:
        raise SystemExit('--model needs --rig')
    rig = json.loads(Path(a.rig).read_text(encoding='utf-8'))
    raw = Path(a.model).read_bytes()
    if raw[:4] != b'glTF':
        raise SystemExit('--model: a binary .glb file is needed')
    model = 'models/' + hashlib.sha256(raw).hexdigest()[:16] + '.glb'
    if a.clip:
        clip = json.loads(Path(a.clip).read_text(encoding='utf-8'))
    else:
        clip = rest(a.model, rig)
        rig['blend'] = 0          # nothing to protect: the keys are the whole motion
    for info in rig['parts']:
        if info['id'] not in clip['parts']:
            raise SystemExit(f'--clip: no samples for part "{info["id"]}"')
    source = Clip(rig, clip)
    if source.length > 0:
        keys = reduce(source)
    else:
        keys = [key(source, 0)]
        keys.append(dict(keys[0], t=a.length or 2))
    (data / 'models').mkdir(exist_ok=True)
    (data / model).write_bytes(raw)
    name = 'clips/' + a.id + '.json'
    m.write_atomic(data / name, json.dumps(clip, separators=(',', ':')))
    print(f'Model {model} ({len(raw) // 1024} KB); {source.count} clip frames -> {len(keys)} keys')
    return dict(model=model, rig=rig, clip=name, blocks=False,
                motion=dict(scene=rig.get('view', 'free'), keys=keys))


def of_task(data, task_id):
    """The Clip of a saved model task."""
    data = Path(data)
    task = json.loads((data / 'tasks' / (task_id + '.json')).read_text(encoding='utf-8'))
    return Clip(task['rig'], json.loads((data / task['clip']).read_text(encoding='utf-8')))
