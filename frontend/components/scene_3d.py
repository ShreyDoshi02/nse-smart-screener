"""Interactive 3D WebGL / Three.js Financial Telemetry Stage for Streamlit.

Provides purposeful, data-driven 3D visualization (3D sector/yearly bars,
luminous orbital pass-rate ring, mouse-responsive perspective camera) with:
- Automatic WebGL + Three.js rendering when available.
- Self-contained Canvas 3D isometric fallback when offline or WebGL unavailable.
- Reduced-motion support and explicit WebGL resource disposal on unload.
"""

from __future__ import annotations

import json
from typing import Any

import streamlit.components.v1 as components


def render_3d_telemetry_stage(
    *,
    title: str,
    subtitle: str,
    bars: list[dict[str, Any]],
    ring_label: str,
    ring_pct: float,
    height: int = 270,
) -> None:
    """Render an interactive 3D financial stage driven strictly by live DB metrics.

    ``bars`` expects items like ``{"label": "IT", "value": 24.5, "highlight": True}``.
    """
    safe_bars = bars[:12] if bars else [{"label": "No Data", "value": 0.0, "highlight": False}]
    clamped_pct = max(0.0, min(100.0, float(ring_pct)))
    payload_json = json.dumps(
        {
            "title": title,
            "subtitle": subtitle,
            "bars": safe_bars,
            "ringLabel": ring_label,
            "ringPct": round(clamped_pct, 1),
        }
    )

    html = f"""
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 100%;
    height: 100%;
    background: transparent;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    overflow: hidden;
    color: #f1f5f9;
  }}
  .stage-shell {{
    position: relative;
    width: 100%;
    height: {height - 6}px;
    border-radius: 16px;
    border: 1px solid rgba(56, 189, 248, 0.30);
    background:
      radial-gradient(circle at 20% 20%, rgba(56, 189, 248, 0.14), transparent 45%),
      radial-gradient(circle at 82% 75%, rgba(251, 113, 133, 0.11), transparent 48%),
      linear-gradient(145deg, rgba(12, 20, 44, 0.94) 0%, rgba(6, 10, 23, 0.97) 100%);
    box-shadow: inset 0 1px 0 rgba(255,255,255,0.08), 0 18px 40px rgba(2, 6, 23, 0.75);
    overflow: hidden;
  }}
  canvas#scene-canvas {{
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    display: block;
  }}
  .hud-overlay {{
    position: relative;
    z-index: 2;
    pointer-events: none;
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    padding: 16px 20px;
    height: 100%;
  }}
  .hud-left {{
    max-width: 62%;
  }}
  .hud-kicker {{
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.12em;
    text-transform: uppercase;
    color: #38bdf8;
    margin-bottom: 4px;
  }}
  .hud-title {{
    font-size: 18px;
    font-weight: 700;
    color: #f8fafc;
    text-shadow: 0 2px 16px rgba(56, 189, 248, 0.32);
    margin-bottom: 4px;
  }}
  .hud-sub {{
    font-size: 12.5px;
    color: #94a3b8;
    line-height: 1.4;
  }}
  .hud-pill {{
    display: inline-block;
    margin-top: 10px;
    padding: 4px 10px;
    border-radius: 999px;
    font-size: 11px;
    font-weight: 600;
    background: rgba(56, 189, 248, 0.12);
    border: 1px solid rgba(56, 189, 248, 0.35);
    color: #bae6fd;
  }}
  .hud-right {{
    text-align: right;
    background: rgba(9, 15, 34, 0.65);
    border: 1px solid rgba(99, 102, 241, 0.32);
    border-radius: 12px;
    padding: 10px 14px;
    backdrop-filter: blur(8px);
  }}
  .ring-val {{
    font-size: 24px;
    font-weight: 800;
    color: #38bdf8;
    line-height: 1.1;
  }}
  .ring-lbl {{
    font-size: 11px;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: #cbd5e1;
    margin-top: 2px;
  }}
  .hud-legend {{
    position: absolute;
    left: 20px;
    bottom: 12px;
    z-index: 2;
    pointer-events: none;
    display: flex;
    gap: 10px;
    flex-wrap: wrap;
    font-size: 11px;
    color: #94a3b8;
  }}
  .legend-chip {{
    background: rgba(15, 23, 46, 0.72);
    border: 1px solid rgba(56, 189, 248, 0.22);
    padding: 2px 8px;
    border-radius: 6px;
  }}
  @media (max-width: 640px) {{
    .hud-left {{ max-width: 58%; }}
    .hud-title {{ font-size: 15px; }}
    .hud-legend {{ display: none; }}
  }}
</style>
</head>
<body>
<div class="stage-shell" id="stage-shell">
  <canvas id="scene-canvas"></canvas>
  <div class="hud-overlay">
    <div class="hud-left">
      <div class="hud-kicker">3D Telemetry Stage · Interactive Perspective</div>
      <div class="hud-title" id="hud-title"></div>
      <div class="hud-sub" id="hud-sub"></div>
      <div class="hud-pill" id="render-mode-pill">Initializing 3D Scene...</div>
    </div>
    <div class="hud-right">
      <div class="ring-val" id="ring-val"></div>
      <div class="ring-lbl" id="ring-lbl"></div>
    </div>
  </div>
  <div class="hud-legend" id="hud-legend"></div>
</div>

<script>
(function() {{
  const DATA = {payload_json};
  document.getElementById("hud-title").textContent = DATA.title;
  document.getElementById("hud-sub").textContent = DATA.subtitle;
  document.getElementById("ring-val").textContent = DATA.ringPct.toFixed(1) + "%";
  document.getElementById("ring-lbl").textContent = DATA.ringLabel;

  const legend = document.getElementById("hud-legend");
  DATA.bars.slice(0, 6).forEach(function(b) {{
    const chip = document.createElement("span");
    chip.className = "legend-chip";
    chip.textContent = b.label + ": " + Number(b.value || 0).toFixed(1);
    legend.appendChild(chip);
  }});

  const shell = document.getElementById("stage-shell");
  const canvas = document.getElementById("scene-canvas");
  const modePill = document.getElementById("render-mode-pill");
  const reducedMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  let pointerX = 0, pointerY = 0;

  shell.addEventListener("mousemove", function(e) {{
    const rect = shell.getBoundingClientRect();
    pointerX = ((e.clientX - rect.left) / rect.width) * 2 - 1;
    pointerY = ((e.clientY - rect.top) / rect.height) * 2 - 1;
  }});
  shell.addEventListener("mouseleave", function() {{
    pointerX = 0;
    pointerY = 0;
  }});

  function startCanvasFallback(reasonText) {{
    modePill.textContent = reasonText;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    let rafId = null;
    let t = 0;

    function resize() {{
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = shell.clientWidth * dpr;
      canvas.height = shell.clientHeight * dpr;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }}
    resize();
    window.addEventListener("resize", resize);

    function draw() {{
      const w = shell.clientWidth;
      const h = shell.clientHeight;
      ctx.clearRect(0, 0, w, h);

      // Perspective floor grid
      ctx.strokeStyle = "rgba(56, 189, 248, 0.12)";
      ctx.lineWidth = 1;
      for (let i = -6; i <= 6; i++) {{
        ctx.beginPath();
        ctx.moveTo(w * 0.5 + i * 55 + pointerX * 14, h * 0.92);
        ctx.lineTo(w * 0.5 + i * 24, h * 0.44);
        ctx.stroke();
      }}

      // Isometric 3D bars
      const bars = DATA.bars;
      const maxV = Math.max(1, ...bars.map(b => Math.abs(Number(b.value || 0))));
      const baseX = w * 0.20;
      const spanW = Math.min(w * 0.56, bars.length * 52);
      const step = spanW / Math.max(1, bars.length);

      bars.forEach(function(b, idx) {{
        const norm = Math.max(0.08, Math.abs(Number(b.value || 0)) / maxV);
        const bh = norm * (h * 0.42);
        const bx = baseX + idx * step + pointerX * 8;
        const by = h * 0.80 + pointerY * 4;
        const bw = Math.max(14, step * 0.56);
        const depth = 10;

        const grad = ctx.createLinearGradient(bx, by - bh, bx, by);
        if (b.highlight) {{
          grad.addColorStop(0, "#fb7185");
          grad.addColorStop(1, "#f59e0b");
        }} else {{
          grad.addColorStop(0, "#38bdf8");
          grad.addColorStop(1, "#4f46e5");
        }}
        ctx.fillStyle = grad;
        ctx.fillRect(bx, by - bh, bw, bh);

        // Top 3D face
        ctx.fillStyle = b.highlight ? "rgba(253, 164, 175, 0.85)" : "rgba(125, 211, 252, 0.85)";
        ctx.beginPath();
        ctx.moveTo(bx, by - bh);
        ctx.lineTo(bx + depth, by - bh - depth * 0.6);
        ctx.lineTo(bx + bw + depth, by - bh - depth * 0.6);
        ctx.lineTo(bx + bw, by - bh);
        ctx.closePath();
        ctx.fill();
      }});

      // Orbital ring on right
      const cx = w * 0.84 + pointerX * 6;
      const cy = h * 0.60 + pointerY * 5;
      const rad = Math.min(48, h * 0.22);
      ctx.beginPath();
      ctx.arc(cx, cy, rad, 0, Math.PI * 2);
      ctx.strokeStyle = "rgba(99, 102, 241, 0.25)";
      ctx.lineWidth = 8;
      ctx.stroke();

      const endAng = -Math.PI / 2 + (Math.PI * 2 * (DATA.ringPct / 100.0));
      ctx.beginPath();
      ctx.arc(cx, cy, rad, -Math.PI / 2, endAng);
      ctx.strokeStyle = "#38bdf8";
      ctx.lineWidth = 8;
      ctx.lineCap = "round";
      ctx.stroke();

      if (!reducedMotion) {{
        t += 0.02;
        rafId = requestAnimationFrame(draw);
      }}
    }}
    draw();
    window.addEventListener("beforeunload", function() {{
      if (rafId) cancelAnimationFrame(rafId);
      window.removeEventListener("resize", resize);
    }});
  }}

  function startThreeScene() {{
    if (typeof THREE === "undefined") {{
      startCanvasFallback("Isometric 3D Canvas Active");
      return;
    }}
    let renderer;
    try {{
      renderer = new THREE.WebGLRenderer({{ canvas: canvas, alpha: true, antialias: true, powerPreference: "high-performance" }});
    }} catch (err) {{
      startCanvasFallback("2D/3D Fallback (WebGL unavailable)");
      return;
    }}

    modePill.textContent = "Three.js WebGL 3D Active · Move mouse to tilt";
    const scene = new THREE.Scene();
    const width = shell.clientWidth || 800;
    const height = shell.clientHeight || 260;
    const camera = new THREE.PerspectiveCamera(42, width / height, 0.1, 100);
    camera.position.set(0.6, 4.1, 9.2);
    camera.lookAt(0, 0.6, 0);

    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(width, height, false);

    // Lighting inspired by dark luminous HUD
    const ambient = new THREE.AmbientLight(0x8ab4f8, 0.75);
    scene.add(ambient);
    const keyLight = new THREE.PointLight(0x38bdf8, 2.6, 28);
    keyLight.position.set(-4, 6, 6);
    scene.add(keyLight);
    const warmLight = new THREE.PointLight(0xfb7185, 2.0, 26);
    warmLight.position.set(5, 4, 4);
    scene.add(warmLight);

    // Subtle cybernetic floor grid
    const grid = new THREE.GridHelper(16, 22, 0x38bdf8, 0x1e293b);
    grid.position.y = -0.8;
    grid.material.opacity = 0.35;
    grid.material.transparent = true;
    scene.add(grid);

    const group = new THREE.Group();
    scene.add(group);

    // Build 3D extruded metric bars from real data
    const geometries = [];
    const materials = [];
    const bars = DATA.bars;
    const maxV = Math.max(1, ...bars.map(b => Math.abs(Number(b.value || 0))));
    const spacing = 0.68;
    const startX = -((bars.length - 1) * spacing) / 2 - 0.9;

    bars.forEach(function(b, idx) {{
      const norm = Math.max(0.12, Math.abs(Number(b.value || 0)) / maxV);
      const hVal = norm * 2.75;
      const geo = new THREE.BoxGeometry(0.42, hVal, 0.42);
      const mat = new THREE.MeshStandardMaterial({{
        color: b.highlight ? 0xfb7185 : 0x38bdf8,
        emissive: b.highlight ? 0x9f1239 : 0x0369a1,
        emissiveIntensity: 0.45,
        roughness: 0.25,
        metalness: 0.55,
      }});
      geometries.push(geo);
      materials.push(mat);
      const mesh = new THREE.Mesh(geo, mat);
      mesh.position.set(startX + idx * spacing, -0.8 + hVal / 2, (idx % 2) * 0.22 - 0.11);
      group.add(mesh);
    }});

    // Luminous 3D Orbital Torus Ring representing primary percentage KPI
    const ringBgGeo = new THREE.TorusGeometry(1.15, 0.08, 16, 64);
    const ringBgMat = new THREE.MeshStandardMaterial({{
      color: 0x334155,
      emissive: 0x1e1b4b,
      roughness: 0.4,
      metalness: 0.6,
    }});
    const ringBg = new THREE.Mesh(ringBgGeo, ringBgMat);
    ringBg.position.set(3.55, 0.85, 0.2);
    group.add(ringBg);
    geometries.push(ringBgGeo);
    materials.push(ringBgMat);

    const arcAngle = Math.max(0.15, Math.PI * 2 * (DATA.ringPct / 100.0));
    const ringFgGeo = new THREE.TorusGeometry(1.15, 0.11, 18, 64, arcAngle);
    const ringFgMat = new THREE.MeshStandardMaterial({{
      color: 0x38bdf8,
      emissive: 0x0ea5e9,
      emissiveIntensity: 0.75,
      roughness: 0.2,
      metalness: 0.7,
    }});
    const ringFg = new THREE.Mesh(ringFgGeo, ringFgMat);
    ringFg.position.copy(ringBg.position);
    ringFg.rotation.z = Math.PI / 2;
    group.add(ringFg);
    geometries.push(ringFgGeo);
    materials.push(ringFgMat);

    function onResize() {{
      const w = shell.clientWidth || 800;
      const h = shell.clientHeight || 260;
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h, false);
    }}
    window.addEventListener("resize", onResize);

    let rafId = null;
    let clock = 0;
    function animate() {{
      if (!reducedMotion) {{
        clock += 0.015;
        group.rotation.y += ((pointerX * 0.28 + Math.sin(clock * 0.6) * 0.06) - group.rotation.y) * 0.07;
        group.rotation.x += ((-pointerY * 0.12) - group.rotation.x) * 0.07;
        ringBg.rotation.y = Math.sin(clock * 0.8) * 0.25;
        ringFg.rotation.y = ringBg.rotation.y;
      }} else {{
        group.rotation.y = 0.08;
      }}
      renderer.render(scene, camera);
      if (!reducedMotion) {{
        rafId = requestAnimationFrame(animate);
      }}
    }}
    animate();

    // Clean WebGL resource disposal to prevent memory leaks
    window.addEventListener("beforeunload", function() {{
      if (rafId) cancelAnimationFrame(rafId);
      window.removeEventListener("resize", onResize);
      geometries.forEach(g => g.dispose());
      materials.forEach(m => m.dispose());
      renderer.dispose();
    }});
  }}

  const script = document.createElement("script");
  script.src = "https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.min.js";
  script.async = true;
  script.onload = startThreeScene;
  script.onerror = function() {{
    startCanvasFallback("Isometric 3D Canvas Active");
  }};
  document.head.appendChild(script);
}})();
</script>
</body>
</html>
"""
    components.html(html, height=height, scrolling=False)
