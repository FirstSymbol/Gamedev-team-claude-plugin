using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using UnityEditor;
using UnityEngine;

// FBX axis probe: import settings per file suffix, then measure facing/handedness/scale/root motion.
public class ProbePostprocessor : AssetPostprocessor
{
    void OnPreprocessModel()
    {
        if (!assetPath.Contains("/Probe/")) return;
        var mi = (ModelImporter)assetImporter;
        mi.bakeAxisConversion = assetPath.Contains("_bON");
        if (Path.GetFileName(assetPath).StartsWith("rig_"))
        {
            mi.animationType = ModelImporterAnimationType.Generic;
            mi.importAnimation = true;
        }
    }
}

public static class ProbeTool
{
    static readonly CultureInfo C = CultureInfo.InvariantCulture;
    static string V(Vector3 v) => string.Format(C, "[{0:0.###},{1:0.###},{2:0.###}]", v.x, v.y, v.z);

    public static void Measure()
    {
        var paths = Directory.GetFiles("Assets/Probe", "*.fbx").Select(p => p.Replace('\\', '/')).OrderBy(p => p).ToArray();
        foreach (var p in paths) AssetDatabase.ImportAsset(p, ImportAssetOptions.ForceUpdate);
        var sb = new StringBuilder("{\"unity\":\"" + Application.unityVersion + "\",\"files\":{");
        bool first = true;
        foreach (var p in paths)
        {
            var mi = (ModelImporter)AssetImporter.GetAtPath(p);
            var go = AssetDatabase.LoadAssetAtPath<GameObject>(p);
            var inst = Object.Instantiate(go);
            inst.transform.SetPositionAndRotation(Vector3.zero, Quaternion.identity);
            var all = inst.GetComponentsInChildren<Transform>(true);
            Transform Find(string n) => all.FirstOrDefault(t => t.name == n);

            if (!first) sb.Append(','); first = false;
            sb.Append("\"" + Path.GetFileNameWithoutExtension(p) + "\":{");
            sb.Append("\"bakeAxis\":" + (mi.bakeAxisConversion ? "true" : "false"));
            sb.Append(",\"nodes\":[" + string.Join(",", all.Select(t =>
                "{\"n\":\"" + t.name + "\",\"depth\":" + Depth(t, inst.transform) + ",\"lrot\":" + V(t.localEulerAngles) +
                ",\"lscale\":" + V(t.localScale) + ",\"wpos\":" + V(t.position) + ",\"fwd\":" + V(t.forward) + ",\"up\":" + V(t.up) + "}")) + "]");

            // bounds from actual geometry
            var bmin = Vector3.positiveInfinity; var bmax = Vector3.negativeInfinity;
            foreach (var mr in inst.GetComponentsInChildren<MeshFilter>(true))
                foreach (var v in mr.sharedMesh.vertices) { var w = mr.transform.TransformPoint(v); bmin = Vector3.Min(bmin, w); bmax = Vector3.Max(bmax, w); }
            foreach (var smr in inst.GetComponentsInChildren<SkinnedMeshRenderer>(true))
            {
                var m = new Mesh(); smr.BakeMesh(m, true); // true = renderer-local space incl. its scale; then TransformPoint
                foreach (var v in m.vertices) { var w = smr.transform.TransformPoint(v); bmin = Vector3.Min(bmin, w); bmax = Vector3.Max(bmax, w); }
                Object.DestroyImmediate(m);
            }
            sb.Append(",\"bmin\":" + V(bmin) + ",\"bmax\":" + V(bmax));

            var clips = AssetDatabase.LoadAllAssetsAtPath(p).OfType<AnimationClip>().Where(c => !c.name.StartsWith("__preview__")).ToArray();
            sb.Append(",\"clips\":[" + string.Join(",", clips.Select(c => string.Format(C, "{{\"name\":\"{0}\",\"len\":{1:0.###}}}", c.name, c.length))) + "]");
            var root = Find("Root"); var nose = Find("Nose");
            if (clips.Length > 0 && root != null)
            {
                var c = clips[0];
                c.SampleAnimation(inst, 0f); var r0 = root.position; var n0 = nose != null ? nose.position : Vector3.zero;
                c.SampleAnimation(inst, c.length); var r1 = root.position; var n1 = nose != null ? nose.position : Vector3.zero;
                sb.Append(",\"rootStart\":" + V(r0) + ",\"rootEnd\":" + V(r1) + ",\"noseStart\":" + V(n0) + ",\"noseEnd\":" + V(n1));
            }
            sb.Append('}');
            Object.DestroyImmediate(inst);
        }
        sb.Append("}}");
        File.WriteAllText(Path.Combine(Application.dataPath, "../probe_result.json"), sb.ToString());
        Debug.Log("PROBE_DONE " + paths.Length);
    }

    static int Depth(Transform t, Transform root) { int d = 0; while (t != root && t != null) { t = t.parent; d++; } return d; }
}
