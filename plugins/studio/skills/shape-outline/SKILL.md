---
name: shape-outline
description: "Use when a model's shape is disputed or refs are unclear: offer the human a local page to trace outlines over pictures, artists read exact mm."
---
# Shape outline (the human traces, artists read numbers)
Mission: turn "that is not the shape" into measured lines. The human draws over reference pictures in a local
page (brush first: paint each named line in its colour; points for exact work; notes, heights and depth, 3D
preview); agents read mm.

## When
- A shape was sent back twice, the references contradict each other, or only the human knows the outline
  (under straps, inside folds, behind other parts).
- Any object with straight front, side or back pictures: prop, weapon, creature, clothing, building part.
- Not for: one number or a yes/no question; perspective or 3/4 pictures (no scale can be set).

## Rules
- Lay draft lines BEFORE opening the page for the human: we trace first, they only correct.
- Offer it yourself when the signs show; ask yes/no BEFORE opening the page (`--open` or their browser).
  No answer is no; "not now" → stop offering. Readiness check: `studio:orchestrator` (human-tools).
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
| Read the result | `python $S read --data <data> [--object ID] [--full] [--png DIR]` |

## Add an object
- Views: `front`, `left`, `back`, `right`; straight (orthographic-like) PNG or JPEG pictures, upright pixels.
- Scale per picture: `--scale VIEW=pixels per metre`, or `--ruler VIEW=x1,y1,x2,y2,MM` (two pixels and the
  real distance between them). Real size unknown: `--no-scale VIEW`, `read` gives picture px and percent.
- `--origin VIEW=X,Y`: the pixel of the object's axis on the ground; default is the middle of the bottom edge.
  Set it when the object does not stand on the bottom edge, or heights will be shifted.
- `--size W,D,H` (mm) gives a start box for "Height and depth" and 3D; without it (or `--form FILE`) the page
  only traces.
- Lines to paint: repeat `--line "rim;name=Rim as it should be;color=#2ecc71;kind=line;count=one"` (replaces the
  default zones). `kind`: `line`, `measure` (two points), `area` (patch); `count`: `one` or `many`.
- Zones: repeat `--zone "id;name=Rim;tool=line;views=front+back;drives=extent;pair=1;hint=Trace the rim"`.
  Tools: `line`, `area`, `width`, `section`. `drives` (`extent`, `front`, `back`) says which side of the
  start shape the line moves. Without `--zone` or `--line` you get side edges, front and back edge, width.
- An id that exists is refused: new pictures or scale get a new id, so old lines stay true.

## Draft lines (ours first)
1. Take points from our measurements (outline tables, silhouettes, model parts) of the same pictures.
2. Write `lines.json`: `{"zones": {zone: {view: [{"points": [{"mm", "h", "kind"}]}]}}, "own": [{"id": "ours-seam",
   "name": "Seam"}]}`. A point is `{mm,h}` or `{x,y}` picture pixels; `corner` where the outline breaks. One line
   per zone and view (pair zones: one per side; section zones: several), so join the pieces in walking order and
   repeat the first point to close it. `own` adds named lines; their points go in `zones["ours-..."]`.
3. `python $S draft --data <data> --object ID --lines lines.json` validates and writes `<data>/draft/ID.json`
   (replaces the object's whole draft; never touches `saved/`).
4. Look at every view over the picture (screenshot of the page on a COPY of `<data>`): crossed or misplaced
   pieces are fixed before the human sees them.
- One screen: brush, points and pull edit the same lines; lines saved by the former points screen open there.
  Ours are dashed; a changed one becomes the human's (solid); a removed one stays removed (undo brings it
  back). A new draft revision replaces unchanged lines, keeps theirs and clears `ready`. Section depth and the
  note of a line are under the list of lines.

## Read the result
- With a draft, `read` names each line: untouched draft, corrected draft (no shift figure for lines changed on
  this screen), own line, or deleted draft.
- `read` prints per zone and line: points and curve as `mm,h` (mm right of the picture axis, mm above the
  ground), `*` corner, notes, levels changed by hand, the ready flag, untraced zones.
- `diff` appears when `objects.json` holds our model's outlines (`views[].model`): drawn minus model,
  `+` outside our model, `-` inside.
- Full JSON (also the built height levels): `<data>/saved/<id>.json`, previous version in `.bak`.
- Brush lines (`<data>/saved/sketch/<id>.json`), per line (with its kind and count), view and piece: line = few
  points (`--full`: all), open or closed, length, box (closed: size and surface); measure = length, ends, angle;
  area = size, surface, centre, outline. Free brush strokes are remarks: only counted. A line traced both ways is
  printed brush first, with which file is newer. `--png DIR` (needs Pillow) draws the brush lines on the pictures
  with a legend: look at it before building. A server started before an update must be restarted.
- Page texts are English; `<data>/strings.json` overrides them (same keys as `scripts/page/strings.en.json`).
