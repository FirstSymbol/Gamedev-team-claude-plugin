// ArtImport - import settings, URP Lit materials and a check for art that follows texture_contract.json.
// Install: copy ArtImport.cs and texture_contract.json into one Editor folder of the project.
// Scope: only files in or below a folder that holds an art_manifest.json are changed. All values come from the contract.
// Batch: -executeMethod ArtImport.BuildAll            settings, materials, material remap on the model
//        -executeMethod ArtImport.CheckAll -artFolder Assets/Art    lists wrong settings, exit code 1 when there are any
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Runtime.CompilerServices;
using System.Text.RegularExpressions;
using UnityEditor;
using UnityEditor.Rendering.Universal.ShaderGUI;
using UnityEngine;

public sealed class ArtImport : AssetPostprocessor
{
    [Serializable] public class Rule { public string target, key, value, effect; }
    [Serializable] public class Slot { public string map, property, keyword; }
    [Serializable] public class Engine { public string shader; public Slot[] slots; public Rule[] importer, material; }
    [Serializable] public class Contract { public int schema; public string texture_regex; public Engine urp_lit; }
    [Serializable] public class Tex { public string map, file; }
    [Serializable] public class Mat { public string name; public Tex[] textures; }
    [Serializable] public class Manifest { public int schema; public string asset, model; public bool rig; public Mat[] materials; public Rule[] overrides; }
    [Serializable] public class Finding { public string asset, property, found, expected, effect; }
    [Serializable] class Report { public bool ok; public int files; public Finding[] findings; }

    const string ManifestName = "art_manifest.json";
    static Contract contract;

    static string Here([CallerFilePath] string p = "") => p;

    public static Contract Load()
    {
        if (contract != null) return contract;
        string p = Path.Combine(Path.GetDirectoryName(Here()), "texture_contract.json");
        if (!File.Exists(p)) throw new FileNotFoundException("texture_contract.json must lie beside ArtImport.cs", p);
        return contract = JsonUtility.FromJson<Contract>(File.ReadAllText(p));
    }

    // ---------- scope ----------
    static string Full(string dir, string file) =>
        Path.GetFullPath(Path.Combine(dir, file)).Replace('\\', '/').Substring(Path.GetFullPath(".").Length + 1);

    static string FindManifest(string asset)
    {
        for (string d = Path.GetDirectoryName(asset); !string.IsNullOrEmpty(d); d = Path.GetDirectoryName(d))
            if (File.Exists(d + "/" + ManifestName)) return (d + "/" + ManifestName).Replace('\\', '/');
        return null;
    }

    static Manifest Read(string path) => JsonUtility.FromJson<Manifest>(File.ReadAllText(path));

    static string MapOf(string asset, string manifestPath, Manifest m)
    {
        if (m != null)
            foreach (var t in (m.materials ?? new Mat[0]).SelectMany(x => x.textures ?? new Tex[0]))
                if (Full(Path.GetDirectoryName(manifestPath), t.file) == asset) return t.map;
        var hit = Regex.Match(Path.GetFileName(asset), Load().texture_regex);
        return hit.Success ? hit.Groups[2].Value : null;
    }

    static List<Rule> Rules(IEnumerable<Rule> table, Manifest m, params string[] targets)
    {
        var r = new List<Rule>();
        foreach (string t in targets)
            foreach (var x in table.Concat(m?.overrides ?? new Rule[0]).Where(x => x.target == t))
            {
                r.RemoveAll(y => y.key == x.key);
                r.Add(x);
            }
        return r;
    }

    // ---------- settings by name: "sRGBTexture" is an importer property, "Standalone.format" one of a platform ----------
    static object Parse(Type t, string v) => t.IsEnum ? Enum.Parse(t, v, true) : Convert.ChangeType(v, t, CultureInfo.InvariantCulture);

    static object Get(AssetImporter o, string key)
    {
        int dot = key.IndexOf('.');
        object at = dot < 0 ? o : (object)((TextureImporter)o).GetPlatformTextureSettings(key.Substring(0, dot));
        var p = at.GetType().GetProperty(key.Substring(dot + 1)) ?? throw new ArgumentException($"{o.GetType().Name} has no property {key}");
        return p.GetValue(at);
    }

    static object Expected(AssetImporter o, Rule r)
    {
        var now = Get(o, r.key);
        return Parse(now.GetType(), r.value);
    }

    static void Set(AssetImporter o, Rule r)
    {
        int dot = r.key.IndexOf('.');
        object v = Expected(o, r);
        if (dot < 0) { o.GetType().GetProperty(r.key).SetValue(o, v); return; }
        var s = ((TextureImporter)o).GetPlatformTextureSettings(r.key.Substring(0, dot));
        s.overridden = true;
        s.GetType().GetProperty(r.key.Substring(dot + 1)).SetValue(s, v);
        ((TextureImporter)o).SetPlatformTextureSettings(s);
    }

    void Apply(params string[] targets)
    {
        string mp = FindManifest(assetPath);
        if (mp == null) return;
        var m = Read(mp);
        if (targets.Length == 0)
        {
            string map = MapOf(assetPath, mp, m);
            if (map == null) { context.LogImportWarning($"ArtImport: {assetPath} does not follow T_<Name>_<Map>, settings left alone"); return; }
            targets = new[] { "texture", map };
        }
        else if (m.rig) targets = targets.Append("rig").ToArray();
        foreach (var r in Rules(Load().urp_lit.importer, m, targets)) Set(assetImporter, r);
        context.DependsOnSourceAsset(mp);
    }

    void OnPreprocessTexture() => Apply();
    void OnPreprocessModel() => Apply("model");

    // ---------- materials ----------
    public static List<Material> Build(string manifestPath)
    {
        var c = Load().urp_lit;
        var m = Read(manifestPath);
        string dir = Path.GetDirectoryName(manifestPath).Replace('\\', '/');
        var shader = Shader.Find(c.shader) ?? throw new InvalidOperationException($"shader {c.shader} not found: this helper needs URP");
        var made = new List<Material>();
        foreach (var d in m.materials)
        {
            string path = $"{dir}/{(d.name.StartsWith("M_") ? d.name : "M_" + d.name)}.mat";
            var mat = AssetDatabase.LoadAssetAtPath<Material>(path);
            if (mat == null) AssetDatabase.CreateAsset(mat = new Material(shader), path);
            mat.shader = shader;
            foreach (var s in c.slots)
            {
                var t = d.textures.FirstOrDefault(x => x.map == s.map);
                var tex = t == null ? null : AssetDatabase.LoadAssetAtPath<Texture2D>(Full(dir, t.file));
                if (t != null && tex == null) throw new FileNotFoundException($"{manifestPath}: texture not found", Full(dir, t.file));
                mat.SetTexture(s.property, tex);
            }
            var rules = Rules(c.material, m, new[] { "material" }.Concat(d.textures.Select(x => "with " + x.map)).ToArray());
            foreach (var r in rules.Where(r => mat.HasProperty(r.key))) SetValue(mat, r);
            BaseShaderGUI(mat);
            foreach (var r in rules.Where(r => !mat.HasProperty(r.key)))
                if (r.value == "on") mat.EnableKeyword(r.key); else mat.DisableKeyword(r.key);
            EditorUtility.SetDirty(mat);
            made.Add(mat);
        }
        AssetDatabase.SaveAssets();
        if (!string.IsNullOrEmpty(m.model) && AssetImporter.GetAtPath(Full(dir, m.model)) is ModelImporter mi)
        {
            var map = mi.GetExternalObjectMap();
            bool dirty = false;
            for (int i = 0; i < made.Count; i++)
            {
                var id = new AssetImporter.SourceAssetIdentifier(typeof(Material), m.materials[i].name);
                if (map.TryGetValue(id, out var old) && old == made[i]) continue;
                mi.AddRemap(id, made[i]);
                dirty = true;
            }
            if (dirty) mi.SaveAndReimport();
        }
        return made;
    }

    // Keywords as the inspector sets them: a material made by script has none, so its maps are ignored without this call.
    static void BaseShaderGUI(Material mat)
    {
        if (mat.GetTexture("_EmissionMap")) mat.globalIlluminationFlags &= ~MaterialGlobalIlluminationFlags.EmissiveIsBlack;
        UnityEditor.BaseShaderGUI.SetMaterialKeywords(mat, LitGUI.SetMaterialKeywords);
    }

    static void SetValue(Material mat, Rule r)
    {
        if (r.value.Contains(",")) mat.SetColor(r.key, ToColor(r.value));
        else mat.SetFloat(r.key, float.Parse(r.value, CultureInfo.InvariantCulture));
    }

    static Color ToColor(string v)
    {
        var f = v.Split(',').Select(x => float.Parse(x, CultureInfo.InvariantCulture)).ToArray();
        return new Color(f[0], f[1], f[2], f.Length > 3 ? f[3] : 1);
    }

    // ---------- check ----------
    public static List<Finding> Check(string folder, out int files)
    {
        var c = Load().urp_lit;
        var bad = new List<Finding>();
        files = 0;
        void Add(string a, string p, object found, object want, string effect) =>
            bad.Add(new Finding { asset = a, property = p, found = Convert.ToString(found, CultureInfo.InvariantCulture), expected = Convert.ToString(want, CultureInfo.InvariantCulture), effect = effect ?? "" });
        if (PlayerSettings.colorSpace != ColorSpace.Linear)
            Add("ProjectSettings", "colorSpace", PlayerSettings.colorSpace, "Linear", "every map value and light sum is wrong in Gamma");
        foreach (string guid in AssetDatabase.FindAssets("t:Texture2D t:Model t:Material", new[] { folder }).Distinct())
        {
            string path = AssetDatabase.GUIDToAssetPath(guid);
            string mp = FindManifest(path);
            var m = mp == null ? null : Read(mp);
            var imp = AssetImporter.GetAtPath(path);
            string[] targets = null;
            if (imp is TextureImporter ti)
            {
                string map = MapOf(path, mp, m);
                if (map == null) { Add(path, "name", Path.GetFileName(path), "T_<Name>_<Map>", "no rule applies, the role of the map is unknown"); continue; }
                targets = new[] { "texture", map };
                ti.GetSourceTextureWidthAndHeight(out int w, out int h);
                var t = AssetDatabase.LoadAssetAtPath<Texture2D>(path);
                if (Mathf.Max(w, h) > Mathf.Max(t.width, t.height))
                    Add(path, "maxTextureSize", $"{t.width}x{t.height}", $"{w}x{h}", "detail of the bake is thrown away; lower the source on purpose or raise Max Size");
            }
            else if (imp is ModelImporter) targets = m != null && m.rig ? new[] { "model", "rig" } : new[] { "model" };
            else if (path.EndsWith(".mat")) { files++; CheckMaterial(AssetDatabase.LoadAssetAtPath<Material>(path), path, m, c, Add); continue; }
            else continue;
            files++;
            foreach (var r in Rules(c.importer, m, targets))
                if (!Equals(Get(imp, r.key), Expected(imp, r))) Add(path, r.key, Get(imp, r.key), r.value, r.effect);
            if (imp is ModelImporter) CheckModel(path, Add);
        }
        return bad;
    }

    static void CheckModel(string path, Action<string, string, object, object, string> add)
    {
        var go = AssetDatabase.LoadAssetAtPath<GameObject>(path);
        foreach (var t in go.GetComponentsInChildren<Transform>(true).Where(t => t.GetComponent<Renderer>() || t == go.transform))
        {
            if ((t.localScale - Vector3.one).magnitude > 1e-3f) add(path, t.name + " scale", t.localScale.ToString("F3"), "1, 1, 1", "export preset not used or scale not applied in Blender");
            if (t == go.transform && Quaternion.Angle(t.localRotation, Quaternion.identity) > .1f)
                add(path, t.name + " rotation", t.localEulerAngles.ToString("F1"), "0, 0, 0", "export preset not used (Apply Transform missing)");
        }
        foreach (var mesh in go.GetComponentsInChildren<MeshFilter>(true).Select(f => f.sharedMesh).Concat(go.GetComponentsInChildren<SkinnedMeshRenderer>(true).Select(f => f.sharedMesh)))
            if (mesh && !mesh.HasVertexAttribute(UnityEngine.Rendering.VertexAttribute.TexCoord0)) add(path, mesh.name + " UV", "none", "UV0", "maps cannot be shown");
    }

    static void CheckMaterial(Material mat, string path, Manifest m, Engine c, Action<string, string, object, object, string> add)
    {
        if (mat.shader.name != c.shader) return;
        var maps = new List<string>();
        foreach (var s in c.slots)
        {
            var t = mat.GetTexture(s.property);
            string map = t ? MapOf(AssetDatabase.GetAssetPath(t), null, null) : null;
            if (t && map != s.map) add(path, s.property, t.name, "T_<Name>_" + s.map, "a map of another kind is in this slot");
            if (t) maps.Add(s.map);
            if (t && !string.IsNullOrEmpty(s.keyword) && !mat.IsKeywordEnabled(s.keyword)) add(path, s.keyword, "off", "on", "the shader ignores the map in " + s.property);
        }
        foreach (var g in c.slots.GroupBy(s => s.map).Where(g => g.Count() > 1))
        {
            var used = g.Select(s => mat.GetTexture(s.property)).Distinct().ToList();
            if (used.Count > 1) add(path, string.Join(" + ", g.Select(s => s.property)), string.Join(", ", used.Select(t => t ? t.name : "empty")), "the same map in both", "one of its channels is not read");
        }
        foreach (var r in Rules(c.material, m, new[] { "material" }.Concat(maps.Distinct().Select(x => "with " + x)).ToArray()))
        {
            if (!mat.HasProperty(r.key)) continue;
            bool same = r.value.Contains(",") ? ((Vector4)(mat.GetColor(r.key) - ToColor(r.value))).magnitude < 1e-3f
                : Mathf.Abs(mat.GetFloat(r.key) - float.Parse(r.value, CultureInfo.InvariantCulture)) < 1e-4f;
            if (!same) add(path, r.key, r.value.Contains(",") ? mat.GetColor(r.key).ToString() : mat.GetFloat(r.key).ToString(CultureInfo.InvariantCulture), r.value, r.effect);
        }
    }

    // ---------- entry points ----------
    [MenuItem("Tools/Art Import/Build materials from manifests")]
    public static void BuildAll()
    {
        foreach (string g in AssetDatabase.FindAssets("art_manifest t:TextAsset"))
        {
            string p = AssetDatabase.GUIDToAssetPath(g);
            if (Path.GetFileName(p) == ManifestName) Debug.Log($"ArtImport: {p}: {string.Join(", ", Build(p).Select(m => m.name))}");
        }
    }

    [MenuItem("Tools/Art Import/Check")]
    public static void CheckAll()
    {
        var a = Environment.GetCommandLineArgs();
        int i = Array.IndexOf(a, "-artFolder");
        string folder = i >= 0 ? a[i + 1] : "Assets";
        var bad = Check(folder, out int files);
        foreach (var f in bad) Debug.LogWarning($"ArtImport: {f.asset}: {f.property} is {f.found}, expected {f.expected}. {f.effect}");
        if (files == 0) bad.Add(new Finding { asset = folder, property = "files", found = "0", expected = "1 or more", effect = "nothing to check in this folder" });
        Debug.Log("@@JSON@@" + JsonUtility.ToJson(new Report { ok = bad.Count == 0, files = files, findings = bad.ToArray() }));
        if (Application.isBatchMode) EditorApplication.Exit(bad.Count == 0 ? 0 : 1);
    }
}
