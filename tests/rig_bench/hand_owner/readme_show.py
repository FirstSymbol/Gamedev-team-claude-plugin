"""Print README_owner lines (optionally only those matching words) from a blend: blender -b IN.blend -P readme_show.py -- [word ...]"""
import sys

import bpy

w = sys.argv[sys.argv.index("--") + 1:]
t = bpy.data.texts.get("README_owner")
for i, ln in enumerate(t.as_string().split("\n")):
    if not w or any(x.lower() in ln.lower() for x in w):
        print("README", i, ln)
