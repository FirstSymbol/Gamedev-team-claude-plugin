import os
import sys

import bpy

_a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
P = _a[0] if _a else os.path.join(os.environ.get("HAND_DIR") or os.path.expanduser("~/OneDrive/Desktop/Human Template/rig-for-owner"), "hand_rig_v3.blend")
bpy.ops.wm.open_mainfile(filepath=P)
rig = bpy.data.objects["RIG_Human"]
names = sorted(pb.name for pb in rig.pose.bones if pb.name.endswith(".L") and ("curl" in pb.name or pb.name.startswith(("f_", "thumb"))))
print("BONES", names)
print("COLL", [c.name for c in rig.data.collections_all if c.is_visible])
for pb in rig.pose.bones:
    if pb.name in ("f_index.01.L", "f_index.02.L", "f_index.03.L", "thumb.01.L", "thumb.02.L", "thumb.03.L", "curl_index.L", "curl_thumb.L"):
        lims = [(c.type, round(c.min_x, 2), round(c.max_x, 2), round(c.min_z, 2), round(c.max_z, 2)) for c in pb.constraints if c.type in ("LIMIT_ROTATION", "LIMIT_LOCATION")]
        print("LIM", pb.name, tuple(pb.lock_rotation), lims)
t = bpy.data.texts.get("README_owner")
txt = (
    "Кисть v3 (модель MakeHuman, CC0). Левая и правая кисти устроены одинаково.\n\n"
    "1. Откройте файл и разрешите скрипты (Allow Execution), иначе панель Rigify (N > Item) пустая.\n"
    "2. Выделите риг RIG_Human, Ctrl+Tab = Pose Mode.\n\n"
    "ПОЛЗУНКИ СГИБА (оранжевые ручки на серых линейках над тыльной стороной кисти):\n"
    "   curl_index / curl_middle / curl_ring / curl_pinky / curl_thumb (.L / .R)\n"
    "   Выделить ручку, G, вести мышью: ручка у основания линейки = прямой палец, у конца = кулак.\n"
    "   Сброс: Alt+G.\n\n"
    "СУСТАВЫ (голубые кольца, одно на каждую костяшку), вращать R:\n"
    "   f_*.01 - первая костяшка: сгиб (R X X) и развод в стороны (R Z Z). Скручивание заблокировано.\n"
    "   f_*.02, f_*.03 - шарниры: только сгиб (R X X), пределы PIP -5..100, DIP -5..80.\n"
    "   thumb.01 - основание большого пальца, 2 оси (R X X и R Z Z);\n"
    "   thumb.02, thumb.03 - шарниры большого пальца, только сгиб R Z Z (у большого пальца ось сгиба - Z).\n"
    "   Ручные повороты суставов складываются с ползунком. Сброс: Alt+R.\n\n"
    "Коллекции костей: 'Fingers Curl' (ползунки), 'Fingers' / '(Detail)' (суставы) - вкл/выкл в N > Item > Rig Layers.\n"
)
if t is None:
    t = bpy.data.texts.new("README_owner")
t.clear()
t.write(txt)
bpy.ops.wm.save_mainfile(filepath=P, compress=True)
print("SAVED")
