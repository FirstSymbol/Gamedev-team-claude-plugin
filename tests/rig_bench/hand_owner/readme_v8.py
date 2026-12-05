"""v8 README: only the thumb part. blender -b IN.blend -P readme_v8.py -- OUT.blend"""
import sys

import bpy

out = sys.argv[sys.argv.index("--") + 1]
t = bpy.data.texts["README_owner"]
lines = t.as_string().split("\n")
key = "   в ладонь до 60 (thumb.02) и 80 (thumb.03) градусов"
i = next(k for k, ln in enumerate(lines) if ln.startswith(key))
new = [
    "   v8, кулак: ползунок curl_thumb = 1 подтягивает основание большого пальца к указательному (thumb.01 X 17, Z 23),",
    "   сгибает плюсну/фалангу (thumb.02: X 12, Z 9) и конец (thumb.03: Z 61) - большой палец ложится ПОПЕРЁК указательного",
    "   и среднего (над их средними фалангами), ноготь наружу, кончик не торчит вверх. Пределы суставов не менялись.",
]
if not any("v8, кулак" in ln for ln in lines):
    lines[i + 1:i + 1] = new
t.clear()
t.write("\n".join(lines).replace("Кисть v3", "Кисть v8", 1))
bpy.ops.wm.save_as_mainfile(filepath=out, compress=True)
print("SAVED", out)
