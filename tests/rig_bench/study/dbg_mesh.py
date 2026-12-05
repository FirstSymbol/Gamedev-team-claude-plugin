import bpy, numpy as np
body = bpy.data.objects["GEO-rain-body_nomask"]
rig = bpy.data.objects["RIG-rain"]
print("mods", [(m.type, m.object.name if getattr(m, "object", None) else None, m.show_viewport) for m in body.modifiers])
print("hide", body.hide_viewport, body.hide_get() if hasattr(body, "hide_get") else None, "in view layer", body.name in bpy.context.view_layer.objects, "visible", body.visible_get())
print("collections", [(c.name) for c in body.users_collection])
def lc(l, d=0):
    for c in l.children:
        print("  " * d, c.name, "excl", c.exclude, "hide", c.hide_viewport)
        lc(c, d + 1)
lc(bpy.context.view_layer.layer_collection)
