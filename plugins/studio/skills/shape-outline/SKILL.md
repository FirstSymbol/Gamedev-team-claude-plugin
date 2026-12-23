---
name: shape-outline
description: "Use when a model's shape is disputed or refs are unclear: the human traces outlines over pictures in a local page, artists read exact mm."
---
# Shape outline (the human traces, artists read numbers)
Mission: turn "that is not the shape" into measured lines. The human draws over reference pictures in a local
page (pen by points or freehand, own named lines, notes, heights and depth, 3D preview); agents read mm.

## When
- A shape was sent back twice, the references contradict each other, or only the human knows the outline
  (under straps, inside folds, behind other parts).
- Any object with straight front, side or back pictures: prop, weapon, creature, clothing, building part.
- Not for: one number or a yes/no question; perspective or 3/4 pictures (no scale can be set).

## Rules
- Ask the human yes/no BEFORE opening the page for them (`--open` or their browser). No answer is no.
- Their saved lines outrank measured ones (reference silhouettes, IoU, our model).
- Never write, edit or delete anything in `<data>/saved/`, and never stop a server you did not start.
- Build only from objects with `ready: yes`; any later edit by the human clears that flag.
- Data stays local: the server binds 127.0.0.1 only; do not upload pictures or results anywhere.

## Commands
`S=${CLAUDE_PLUGIN_ROOT}/skills/shape-outline/scripts/outline.py` (Python 3, standard library only; if the
variable shows unexpanded, use `scripts/outline.py` next to this skill's Base directory). `<data>` is a
folder in the project, outside the plugin.

| Step | Command |
|---|---|
| Empty folder (`add` also makes one) | `python $S init <data>` |
| Add an object | `python $S add --data <data> --id lid --view front=f.png --scale front=1500 --view left=l.png --ruler left=10,40,610,40,400 --size 400,300,120` |
| Start the page | `python $S serve --data <data> [--port 8947] [--open]` (runs until stopped: start it in the background) |
| Read the result | `python $S read --data <data> [--object ID] [--full]` |

## Add an object
- Views: `front`, `left`, `back`, `right`; straight (orthographic-like) PNG or JPEG pictures, upright pixels.
- Scale per picture: `--scale VIEW=pixels per metre`, or `--ruler VIEW=x1,y1,x2,y2,MM` (two pixels and the
  real distance between them).
- `--origin VIEW=X,Y`: the pixel of the object's axis on the ground; default is the middle of the bottom edge.
  Set it when the object does not stand on the bottom edge, or heights will be shifted.
- `--size W,D,H` (mm) gives a start box for "Height and depth" and 3D; without it (or `--form FILE`) the page
  only traces.
- Zones: repeat `--zone "id;name=Rim;tool=line;views=front+back;drives=extent;pair=1;hint=Trace the rim"`.
  Tools: `line`, `area`, `width`, `section`. `drives` (`extent`, `front`, `back`) says which side of the
  start shape the line moves. Without `--zone` you get side edges, front and back edge, width.
- An id that exists is refused: new pictures or scale get a new id, so old lines stay true.

## Read the result
- `read` prints per zone and line: points and curve as `mm,h` (mm right of the picture axis, mm above the
  ground), `*` corner, notes, levels changed by hand, the ready flag, untraced zones.
- `diff` appears when `objects.json` holds our model's outlines (`views[].model`): drawn minus model,
  `+` outside our model, `-` inside.
- Full JSON (also the built height levels): `<data>/saved/<id>.json`, previous version in `.bak`.
- Page texts are English; `<data>/strings.json` overrides them (same keys as `scripts/page/strings.en.json`).
