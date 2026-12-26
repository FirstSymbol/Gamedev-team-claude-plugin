// LookParity - Unity side of the look check. Imports every case of a parity job, shows it with the cameras and lights of
// parity_scene.py and writes the same views as float32 .npy: linear, no tone mapping, no exposure, no shadows, mip 0 only.
// Batch: Unity -batchmode -quit -projectPath <scratch> -executeMethod LookParity.Run -parityJob <work>/parity.json -logFile -
// Needs a graphics device (never -nographics) and a scratch project: it assigns its own URP asset. run_parity.py makes one.
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using UnityEditor;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

public static class LookParity
{
#pragma warning disable 0649 // filled by JsonUtility
    [Serializable] class Cam { public string name; public float[] pos, fwd, up; public float fov, ortho, near, far; }
    [Serializable] class Li { public string name, type; public float[] dir, pos; public float intensity, ambient, range, angle; }
    [Serializable] class SlotFile { public string property, file; }
    [Serializable] class Case { public string name, src; public string[] views; public SlotFile[] slots; public ArtImport.Rule[] floats; public bool mips; }
    [Serializable] class Job { public int width, height; public float[] axis, mid; public float size; public Cam[] cameras; public Li[] lights; public Case[] cases; }
    [Serializable] class TexInfo { public string file, format; public int width, height, sourceWidth, sourceHeight; public bool mipmaps, linear; }
    [Serializable] class Done
    {
        public string name, error;
        public int vertices, triangles;
        public float[] boundsMin, boundsMax, moved, rootRotation, rootScale;
        public TexInfo[] textures;
        public ArtImport.Finding[] findings;
    }
    [Serializable] class Report { public bool ok; public string unity, device, api, urp; public Done[] cases; }

#pragma warning restore 0649
    static readonly string[] Views = { "pos", "nrm", "vnr", "tan", "sgn", "alb", "msk", "nts", "emi" };
    const string Root = "Assets/LookParity";
    static Job job;
    static Texture2D cpu;
    static RenderTexture rt;

    static string Arg(string name)
    {
        var a = Environment.GetCommandLineArgs();
        int i = Array.IndexOf(a, name);
        return i >= 0 && i + 1 < a.Length ? a[i + 1] : null;
    }

    public static void Run()
    {
        string path = Arg("-parityJob") ?? throw new ArgumentException("-parityJob <parity.json> is missing");
        string work = Path.GetDirectoryName(Path.GetFullPath(path));
        job = JsonUtility.FromJson<Job>(File.ReadAllText(path));
        var rep = new Report { ok = true, unity = Application.unityVersion, device = SystemInfo.graphicsDeviceName, api = SystemInfo.graphicsDeviceType.ToString() };
        var done = new List<Done>();
        try
        {
            Setup();
            rep.urp = UnityEditor.PackageManager.PackageInfo.FindForAssembly(typeof(UniversalRenderPipelineAsset).Assembly).version;
            foreach (var c in job.cases)
            {
                var d = new Done { name = c.name, error = "" };
                try { Capture(c, d, Path.Combine(work, "unity", c.name)); }
                catch (Exception e) { d.error = e.GetType().Name + ": " + e.Message; rep.ok = false; Debug.LogException(e); }
                done.Add(d);
            }
        }
        catch (Exception e)
        {
            rep.ok = false;
            done.Add(new Done { name = "setup", error = e.Message });
            Debug.LogException(e);
        }
        rep.cases = done.ToArray();
        File.WriteAllText(Path.Combine(work, "unity.json"), JsonUtility.ToJson(rep, true));
        Debug.Log("@@JSON@@" + JsonUtility.ToJson(new Report { ok = rep.ok, unity = rep.unity, device = rep.device, api = rep.api, urp = rep.urp }));
        if (Application.isBatchMode) EditorApplication.Exit(rep.ok ? 0 : 1);
    }

    static void Setup()
    {
        if (SystemInfo.graphicsDeviceType == GraphicsDeviceType.Null) throw new InvalidOperationException("no graphics device: start Unity without -nographics");
        if (PlayerSettings.colorSpace != ColorSpace.Linear) throw new InvalidOperationException("the project is in Gamma colour space: set Player > Color Space = Linear");
        ShaderUtil.allowAsyncCompilation = false;
        Directory.CreateDirectory(Root);
        const string p = Root + "/URP.asset";
        var rp = AssetDatabase.LoadAssetAtPath<UniversalRenderPipelineAsset>(p);
        if (!rp)
        {
            var data = ScriptableObject.CreateInstance<UniversalRendererData>();
            AssetDatabase.CreateAsset(data, Root + "/URP_Renderer.asset");
            ResourceReloader.ReloadAllNullIn(data, UniversalRenderPipelineAsset.packagePath);
            AssetDatabase.CreateAsset(rp = UniversalRenderPipelineAsset.Create(data), p);
        }
        rp.supportsHDR = true;
        rp.hdrColorBufferPrecision = HDRColorBufferPrecision._64Bits;
        rp.msaaSampleCount = 1;
        rp.renderScale = 1;
        EditorUtility.SetDirty(rp);
        AssetDatabase.SaveAssets();
        GraphicsSettings.defaultRenderPipeline = rp;
        QualitySettings.renderPipeline = rp;
        if (!(GraphicsSettings.currentRenderPipeline is UniversalRenderPipelineAsset)) throw new InvalidOperationException("URP is not active");
        rt = new RenderTexture(job.width, job.height, 32, RenderTextureFormat.ARGBFloat, RenderTextureReadWrite.Linear);
        rt.Create();
        cpu = new Texture2D(job.width, job.height, TextureFormat.RGBAFloat, false, true);
    }

    static Vector3 V(float[] b) // Blender -> Unity
    {
        var a = job.axis;
        return new Vector3(a[0] * b[0] + a[1] * b[1] + a[2] * b[2], a[3] * b[0] + a[4] * b[1] + a[5] * b[2], a[6] * b[0] + a[7] * b[1] + a[8] * b[2]);
    }

    static float[] A(Vector3 v) => new[] { v.x, v.y, v.z };

    // ---------- one case ----------
    static void Capture(Case c, Done d, string outDir)
    {
        string dir = $"{Root}/{c.name}";
        if (Directory.Exists(dir)) AssetDatabase.DeleteAsset(dir);
        Directory.CreateDirectory(dir);
        foreach (string f in Directory.GetFiles(c.src)) File.Copy(f, dir + "/" + Path.GetFileName(f), true);
        AssetDatabase.Refresh(ImportAssetOptions.ForceSynchronousImport);
        string model = Directory.GetFiles(dir, "*.fbx").Single().Replace('\\', '/');
        List<Material> mats = null;
        Material single = null;
        if (File.Exists(dir + "/art_manifest.json")) mats = ArtImport.Build(dir + "/art_manifest.json");
        else single = ByHand(c, dir);
        d.findings = ArtImport.Check(dir, out _).ToArray();
        var go = (GameObject)PrefabUtility.InstantiatePrefab(AssetDatabase.LoadAssetAtPath<GameObject>(model));
        var temp = new List<UnityEngine.Object> { go };
        try
        {
            var rs = go.GetComponentsInChildren<Renderer>();
            if (rs.Length == 0) throw new InvalidOperationException("the FBX holds no mesh");
            if (single) foreach (var r in rs) r.sharedMaterials = r.sharedMaterials.Select(_ => single).ToArray();
            d.rootRotation = A(go.transform.localEulerAngles);
            d.rootScale = A(go.transform.localScale);
            Bounds b = Exact(rs, d);
            Vector3 off = V(job.mid) - b.center; // where the object stands is not part of the look
            d.moved = A(off.magnitude > 1e-4f * job.size ? off : Vector3.zero);
            go.transform.position += new Vector3(d.moved[0], d.moved[1], d.moved[2]);
            d.boundsMin = A(b.min);
            d.boundsMax = A(b.max);
            var used = rs.SelectMany(r => r.sharedMaterials).Distinct().ToList();
            if (mats != null && used.Any(m => !mats.Contains(m)))
                throw new InvalidOperationException($"material slots of the FBX without an entry in art_manifest.json: {string.Join(", ", used.Where(m => !mats.Contains(m)).Select(m => m ? m.name : "none"))}");
            d.textures = used.SelectMany(m => m.GetTexturePropertyNames().Select(m.GetTexture)).OfType<Texture2D>().Distinct().Select(t => Info(t, c.mips)).ToArray();
            var shader = Shader.Find("Hidden/LookParityView");
            var view = used.ToDictionary(m => m, m => { var v = new Material(shader); v.CopyPropertiesFromMaterial(m); v.shaderKeywords = m.shaderKeywords; temp.Add(v); return v; });
            Directory.CreateDirectory(outDir);
            var camGo = new GameObject("cam");
            var lightGo = new GameObject("light");
            temp.Add(camGo);
            temp.Add(lightGo);
            var cam = camGo.AddComponent<Camera>();
            var light = lightGo.AddComponent<Light>();
            foreach (var k in job.cameras)
            {
                Aim(cam, k);
                var mask = Data(cam, rs, view, 0, null, c.views.Contains("pos") ? $"{outDir}/{k.name}.pos.npy" : null);
                foreach (string v in c.views)
                    if (v != "pos" && Array.IndexOf(Views, v) is int id && id >= 0) Data(cam, rs, view, id, mask, $"{outDir}/{k.name}.{v}.npy");
                foreach (var l in job.lights.Where(l => c.views.Contains("lit_" + l.name))) Lit(cam, light, l, mask, $"{outDir}/{k.name}.lit_{l.name}.npy");
            }
        }
        finally
        {
            foreach (var o in temp) UnityEngine.Object.DestroyImmediate(o);
        }
    }

    // A material the way a person sets it up: these textures in these slots, everything else as Unity creates it.
    static Material ByHand(Case c, string dir)
    {
        if (c.slots == null || c.slots.Length == 0) throw new InvalidOperationException("no art_manifest.json in the case folder and no slots in the job");
        var m = new Material(Shader.Find("Universal Render Pipeline/Lit"));
        AssetDatabase.CreateAsset(m, dir + "/M_ByHand.mat");
        foreach (var s in c.slots) m.SetTexture(s.property, AssetDatabase.LoadAssetAtPath<Texture2D>(dir + "/" + s.file) ?? throw new FileNotFoundException(s.file));
        foreach (var f in c.floats ?? new ArtImport.Rule[0]) m.SetFloat(f.key, float.Parse(f.value, System.Globalization.CultureInfo.InvariantCulture));
        BaseShaderGUI.SetMaterialKeywords(m, UnityEditor.Rendering.Universal.ShaderGUI.LitGUI.SetMaterialKeywords);
        return m;
    }

    static TexInfo Info(Texture2D t, bool mips)
    {
        string p = AssetDatabase.GetAssetPath(t);
        int w = t.width, h = t.height;
        if (AssetImporter.GetAtPath(p) is TextureImporter ti) ti.GetSourceTextureWidthAndHeight(out w, out h);
        t.mipMapBias = mips ? 0 : -16; // -16 = always mip 0: compare the data of the map, not how far the camera is
        return new TexInfo { file = p.StartsWith(Root) ? p.Substring(Root.Length + 1) : p, format = t.format.ToString(), width = t.width, height = t.height, sourceWidth = w, sourceHeight = h, mipmaps = t.mipmapCount > 1, linear = !t.isDataSRGB };
    }

    // Renderer.bounds of a rotated object is too large, so go through the vertices.
    static Bounds Exact(Renderer[] rs, Done d)
    {
        var b = new Bounds();
        bool first = true;
        foreach (var r in rs)
        {
            var mesh = r is SkinnedMeshRenderer s ? s.sharedMesh : r.GetComponent<MeshFilter>().sharedMesh;
            d.vertices += mesh.vertexCount;
            d.triangles += (int)Enumerable.Range(0, mesh.subMeshCount).Sum(i => mesh.GetIndexCount(i) / 3);
            foreach (var v in Read(mesh, (m, l) => m.GetVertices(l)))
            {
                var p = r.transform.TransformPoint(v);
                if (first) b = new Bounds(p, Vector3.zero);
                b.Encapsulate(p);
                first = false;
            }
        }
        return b;
    }

    static List<Vector3> Read(Mesh mesh, Action<Mesh.MeshData, Unity.Collections.NativeArray<Vector3>> get)
    {
        using var all = MeshUtility.AcquireReadOnlyMeshData(mesh); // works for meshes that are not read/write
        using var a = new Unity.Collections.NativeArray<Vector3>(mesh.vertexCount, Unity.Collections.Allocator.Temp);
        get(all[0], a);
        return a.ToList();
    }

    // ---------- pictures ----------
    static void Aim(Camera cam, Cam k)
    {
        cam.transform.SetPositionAndRotation(V(k.pos), Quaternion.LookRotation(V(k.fwd), V(k.up)));
        cam.orthographic = k.ortho > 0;
        if (cam.orthographic) cam.orthographicSize = k.ortho;
        cam.fieldOfView = k.fov;
        cam.nearClipPlane = k.near;
        cam.farClipPlane = k.far;
        cam.aspect = (float)job.width / job.height;
        cam.targetTexture = rt;
        cam.enabled = false;
        cam.allowHDR = true;
        cam.allowMSAA = false;
        cam.clearFlags = CameraClearFlags.SolidColor;
        cam.backgroundColor = Color.clear;
        var u = cam.GetUniversalAdditionalCameraData();
        u.renderPostProcessing = false;
        u.antialiasing = AntialiasingMode.None;
        u.renderShadows = false;
        u.dithering = false;
        u.volumeLayerMask = 0;
    }

    static bool[] Data(Camera cam, Renderer[] rs, Dictionary<Material, Material> view, int id, bool[] mask, string file)
    {
        foreach (var m in view.Values) m.SetInt("_View", id);
        using var cmd = new CommandBuffer { name = "LookParity" };
        cmd.SetRenderTarget(rt);
        cmd.ClearRenderTarget(true, true, Color.clear);
        cmd.SetViewProjectionMatrices(cam.worldToCameraMatrix, cam.projectionMatrix);
        foreach (var r in rs)
            for (int i = 0; i < r.sharedMaterials.Length; i++) cmd.DrawRenderer(r, view[r.sharedMaterials[i]], i, 0);
        Graphics.ExecuteCommandBuffer(cmd);
        return Grab(mask, file);
    }

    static void Lit(Camera cam, Light light, Li l, bool[] mask, string file)
    {
        light.type = l.type == "point" ? LightType.Point : l.type == "spot" ? LightType.Spot : LightType.Directional;
        light.transform.rotation = Quaternion.LookRotation(V(l.dir), Mathf.Abs(V(l.dir).y) > .99f ? Vector3.forward : Vector3.up);
        if (l.pos != null && l.pos.Length == 3) light.transform.position = V(l.pos);
        light.enabled = l.intensity > 0;
        light.color = Color.white; // intensity 1 of a sun = radiance albedo x cos; of a point or spot = albedo x cos / distance squared
        light.useColorTemperature = false;
        light.intensity = l.intensity;
        if (l.range > 0) light.range = l.range;
        if (l.angle > 0) light.spotAngle = light.innerSpotAngle = l.angle;
        light.shadows = LightShadows.None;
        var sh = new SphericalHarmonicsL2();
        sh.AddAmbientLight(new Color(l.ambient, l.ambient, l.ambient));
        RenderSettings.ambientMode = AmbientMode.Custom;
        RenderSettings.ambientProbe = sh;
        RenderSettings.skybox = null;
        RenderSettings.fog = false;
        RenderSettings.defaultReflectionMode = DefaultReflectionMode.Custom;
        RenderSettings.reflectionIntensity = 1;
        var cube = new Cubemap(16, TextureFormat.RGBAHalf, true);
        foreach (CubemapFace f in new[] { CubemapFace.PositiveX, CubemapFace.NegativeX, CubemapFace.PositiveY, CubemapFace.NegativeY, CubemapFace.PositiveZ, CubemapFace.NegativeZ })
            cube.SetPixels(Enumerable.Repeat(new Color(l.ambient, l.ambient, l.ambient), 256).ToArray(), f);
        cube.Apply(true);
        RenderSettings.customReflectionTexture = cube;
        try
        {
            RenderPipeline.SubmitRenderRequest(cam, new RenderPipeline.StandardRequest { destination = rt });
            Grab(mask, file);
        }
        finally
        {
            RenderSettings.customReflectionTexture = null;
            UnityEngine.Object.DestroyImmediate(cube);
        }
    }

    static bool[] Grab(bool[] mask, string file)
    {
        var old = RenderTexture.active;
        RenderTexture.active = rt;
        cpu.ReadPixels(new Rect(0, 0, job.width, job.height), 0, 0, false);
        RenderTexture.active = old;
        var px = cpu.GetRawTextureData<float>();
        int n = job.width * job.height;
        if (mask == null)
        {
            mask = new bool[n];
            for (int i = 0; i < n; i++) mask[i] = px[i * 4 + 3] > .5f;
            if (!mask.Contains(true)) throw new InvalidOperationException("the camera sees nothing: wrong axes or scale in the FBX, or the view shader failed to compile");
        }
        if (file == null) return mask;
        var o = new float[n * 3];
        for (int y = 0; y < job.height; y++)
            for (int x = 0; x < job.width; x++)
            {
                int s = (job.height - 1 - y) * job.width + x, t = (y * job.width + x) * 3; // Unity rows start at the bottom
                for (int k = 0; k < 3; k++) o[t + k] = mask[s] ? px[s * 4 + k] : float.NaN;
            }
        Npy(file, o, job.height, job.width, 3);
        return mask;
    }

    static void Npy(string file, float[] data, params int[] shape)
    {
        string h = $"{{'descr': '<f4', 'fortran_order': False, 'shape': ({string.Join(", ", shape)},), }}";
        h = h.PadRight((h.Length + 11 + 63) / 64 * 64 - 11) + "\n";
        using var w = new BinaryWriter(File.Create(file));
        w.Write(new byte[] { 0x93, (byte)'N', (byte)'U', (byte)'M', (byte)'P', (byte)'Y', 1, 0 });
        w.Write((ushort)h.Length);
        w.Write(Encoding.ASCII.GetBytes(h));
        var bytes = new byte[data.Length * 4];
        Buffer.BlockCopy(data, 0, bytes, 0, bytes.Length);
        w.Write(bytes);
    }
}
