// Shows one input of URP Lit as raw numbers. Uses the vertex, surface and normal functions of URP Lit itself, so what is captured
// is what the engine shades with. _View: 0 pos, 1 nrm, 2 vnr, 3 tan, 4 sgn, 5 alb, 6 msk (metallic, AO, smoothness), 7 nts, 8 emi.
Shader "Hidden/LookParityView"
{
    Properties // the ones of URP Lit that decide a view; a property that is not declared here would not be copied from the material
    {
        _BaseMap("", 2D) = "white" {}
        _BaseColor("", Color) = (1,1,1,1)
        _Cutoff("", Float) = 0.5
        _Smoothness("", Float) = 0.5
        _Metallic("", Float) = 0
        _MetallicGlossMap("", 2D) = "white" {}
        _SpecColor("", Color) = (0.2, 0.2, 0.2)
        _SpecGlossMap("", 2D) = "white" {}
        _BumpScale("", Float) = 1
        _BumpMap("", 2D) = "bump" {}
        _OcclusionStrength("", Float) = 1
        _OcclusionMap("", 2D) = "white" {}
        [HDR] _EmissionColor("", Color) = (0,0,0)
        _EmissionMap("", 2D) = "white" {}
    }
    SubShader
    {
        Tags { "RenderType" = "Opaque" } // no RenderPipeline tag: it would hide the shader until URP has drawn its first frame
        Pass
        {
            Cull Back ZWrite On ZTest LEqual Blend Off
            HLSLPROGRAM
            #pragma target 4.5
            #pragma vertex LitPassVertex
            #pragma fragment ViewFragment
            #pragma multi_compile_local _ _NORMALMAP
            #pragma multi_compile_local_fragment _ _EMISSION
            #pragma multi_compile_local_fragment _ _METALLICSPECGLOSSMAP
            #pragma multi_compile_local_fragment _ _OCCLUSIONMAP
            #pragma multi_compile_local_fragment _ _SMOOTHNESS_TEXTURE_ALBEDO_CHANNEL_A
            #pragma multi_compile_local_fragment _ _SPECULAR_SETUP
            #define REQUIRES_WORLD_SPACE_TANGENT_INTERPOLATOR 1
            #include "Packages/com.unity.render-pipelines.universal/Shaders/LitInput.hlsl"
            #include "Packages/com.unity.render-pipelines.universal/Shaders/LitForwardPass.hlsl"
            int _View;

            float4 ViewFragment(Varyings input) : SV_Target
            {
                SurfaceData s;
                InitializeStandardLitSurfaceData(input.uv, s);
                InputData d;
                InitializeInputData(input, s.normalTS, d);
                float3 v = input.positionWS;
                if (_View == 1) v = d.normalWS;
                else if (_View == 2) v = normalize(input.normalWS);
                else if (_View == 3) v = normalize(input.tangentWS.xyz);
                else if (_View == 4) v = input.tangentWS.www;
                else if (_View == 5) v = s.albedo;
                else if (_View == 6) v = float3(s.metallic, s.occlusion, s.smoothness);
                else if (_View == 7) v = s.normalTS;
                else if (_View == 8) v = s.emission;
                return float4(v, 1);
            }
            ENDHLSL
        }
    }
}
