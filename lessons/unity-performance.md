# Lessons: unity-performance
| ID | Date | Sev | Tags | Rule | Evidence | Hits | Harm |
|---|---|---|---|---|---|---|---|
| G-358 | 2026-11-18 | S2 | gc,alloc,tests,flaky | Assert zero allocations with a main-thread recorder (GC.Alloc filtered to the current thread) or GC Allocated In Frame plus a control, judged on early and late windows after a full warm-up; never pass on 1 clean retry. | src: p:18488f2c32d61514:L-161(x2),L-234,L-236,L-458,L-556,L-561; single frames caught editor chunks, min-of-all hid a late alloc, 1-of-3 retry hid intermittent allocs | 13 | 0 |
