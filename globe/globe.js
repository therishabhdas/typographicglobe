/*
 * Typographic globe: a sphere made only of tiny multilingual "I love you" text. Plain WebGL2, no libraries.
 *
 * Page flow: load fonts + data -> draw the text texture with Canvas 2D (textgen.js) -> upload as one
 * mipmapped texture -> a fragment shader ray-casts the sphere and looks the texture up by longitude/latitude.
 *
 * URL options:  ?res=4096|8192   texture width      ?gamma=0.65   text brightness curve (lower = brighter)
 *               ?gain=1.3        text brightness    ?spin=0       turn auto-rotation off
 */
(function () {
  "use strict";
  var DATA = "../output/";
  var q = new URLSearchParams(location.search);
  var hud = document.getElementById("hud");
  var msg = document.getElementById("msg");
  var cv = document.getElementById("gl");

  function say(t) {
    msg.textContent = t || "";
    msg.style.display = t ? "block" : "none";
  }
  function fail(e) {
    console.error(e);
    say("Could not start the globe: " + (e && e.message ? e.message : e));
  }

  var VERT =
    "#version 300 es\n" +
    "void main(){ vec2 p = vec2(float((gl_VertexID<<1)&2), float(gl_VertexID&2));\n" +
    "  gl_Position = vec4(p*2.0-1.0, 0.0, 1.0); }\n";

  var FRAG =
    "#version 300 es\n" +
    "precision highp float;\n" +
    "uniform vec2 uRes; uniform float uRadius; uniform vec2 uView; uniform sampler2D uTex;\n" +
    "uniform float uGamma; uniform float uGain;\n" +
    "out vec4 outColor;\n" +
    "const float PI = 3.14159265358979;\n" +
    "void main(){\n" +
    "  vec2 p = (gl_FragCoord.xy - 0.5*uRes) / uRadius;\n" +
    "  float r2 = dot(p,p);\n" +
    "  float z = sqrt(max(0.0, 1.0 - r2));\n" +
    "  vec3 n = vec3(p, z);\n" +
    // tilt by latitude, then spin by longitude: view-space normal -> world normal
    "  float sl = sin(uView.y), cl = cos(uView.y);\n" +
    "  n = vec3(n.x, n.y*cl + n.z*sl, -n.y*sl + n.z*cl);\n" +
    "  float so = sin(uView.x), co = cos(uView.x);\n" +
    "  n = vec3(n.x*co + n.z*so, n.y, -n.x*so + n.z*co);\n" +
    "  float u = atan(n.x, n.z) * (0.5/PI) + 0.5;\n" +
    "  float t = 0.5 - asin(clamp(n.y, -1.0, 1.0)) / PI;\n" +
    // derivatives that ignore the jump at the longitude seam (otherwise a thin line of coarse mip shows there)
    "  float u2 = fract(u + 0.5) - 0.5;\n" +
    "  vec2 dx1 = vec2(dFdx(u),  dFdx(t)), dy1 = vec2(dFdy(u),  dFdy(t));\n" +
    "  vec2 dx2 = vec2(dFdx(u2), dFdx(t)), dy2 = vec2(dFdy(u2), dFdy(t));\n" +
    "  bool first = abs(dx1.x) + abs(dy1.x) <= abs(dx2.x) + abs(dy2.x);\n" +
    "  vec2 ddx = first ? dx1 : dx2;\n" +
    "  vec2 ddy = first ? dy1 : dy2;\n" +
    "  float a = textureGrad(uTex, vec2(u, t), ddx, ddy).r;\n" +
    "  a = clamp(pow(a, uGamma) * uGain, 0.0, 1.0);\n" +
    "  float shade = mix(0.30, 1.0, pow(z, 0.55));\n" +
    "  vec3 bg = vec3(0.030, 0.039, 0.063);\n" +
    "  vec3 inside = bg + vec3(0.93, 0.96, 1.0) * a * shade;\n" +
    "  float r = sqrt(r2);\n" +
    "  float edge = 1.0 - smoothstep(1.0 - 1.5/uRadius, 1.0, r);\n" +
    "  vec3 outside = bg + vec3(0.20, 0.35, 0.60) * exp(-max(r - 1.0, 0.0) * 9.0) * 0.10;\n" +
    "  outColor = vec4(mix(outside, inside, edge), 1.0);\n" +
    "}\n";

  function compile(gl, type, src) {
    var s = gl.createShader(type);
    gl.shaderSource(s, src);
    gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS))
      throw new Error(gl.getShaderInfoLog(s));
    return s;
  }

  function makeCanvas(w, h) {
    var c = document.createElement("canvas");
    c.width = w;
    c.height = h;
    return c;
  }

  function pickWidth(gl) {
    var w = parseInt(q.get("res"), 10);
    if (!w) {
      var ua = navigator.userAgent;
      var small =
        /Android|iPhone|iPad|iPod/i.test(ua) ||
        (/Mac/.test(ua) && navigator.maxTouchPoints > 1) ||
        (navigator.deviceMemory && navigator.deviceMemory < 4);
      w = small ? 4096 : 8192; // phones cap canvas area and memory
    }
    return Math.min(w, gl.getParameter(gl.MAX_TEXTURE_SIZE));
  }

  function uploadTexture(gl, canvas) {
    var tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.R8, gl.RED, gl.UNSIGNED_BYTE, canvas); // one channel: 4x less memory
    if (gl.getError() !== gl.NO_ERROR) {
      gl.texImage2D(
        gl.TEXTURE_2D,
        0,
        gl.RGBA,
        gl.RGBA,
        gl.UNSIGNED_BYTE,
        canvas,
      );
    }
    gl.generateMipmap(gl.TEXTURE_2D);
    gl.texParameteri(
      gl.TEXTURE_2D,
      gl.TEXTURE_MIN_FILTER,
      gl.LINEAR_MIPMAP_LINEAR,
    );
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.REPEAT);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    var ext = gl.getExtension("EXT_texture_filter_anisotropic");
    if (ext) {
      gl.texParameterf(
        gl.TEXTURE_2D,
        ext.TEXTURE_MAX_ANISOTROPY_EXT,
        Math.min(8, gl.getParameter(ext.MAX_TEXTURE_MAX_ANISOTROPY_EXT)),
      );
    }
    return tex;
  }

  async function loadJSON(url) {
    var r = await fetch(url);
    if (!r.ok) throw new Error("cannot load " + url + " (" + r.status + ")");
    return r.json();
  }

  async function main() {
    if (location.protocol === "file:") {
      throw new Error(
        "open this page through a web server, e.g. run  python -m http.server  in the repo root " +
          "and visit http://localhost:8000/globe/",
      );
    }
    var gl = cv.getContext("webgl2", { antialias: false, alpha: false });
    if (!gl) throw new Error("this browser has no WebGL2");

    say("loading fonts and data...");
    var results = await Promise.all([
      loadJSON(DATA + "fonts/manifest.json"),
      loadJSON(DATA + "globe/runs.json"),
      loadJSON("../source/languages.json"),
    ]);
    var manifest = results[0],
      runs = results[1],
      list = results[2];
    var phrases = {};
    list.forEach(function (p) {
      phrases[p.id] = p;
    });

    var faces = Object.keys(manifest.families).map(function (fam) {
      return new FontFace(
        fam,
        "url(" + DATA + "fonts/" + manifest.families[fam].file + ")",
      );
    });
    await Promise.all(
      faces.map(function (f) {
        return f.load();
      }),
    );
    faces.forEach(function (f) {
      document.fonts.add(f);
    });

    var W = pickWidth(gl);
    var texCanvas = await TextGen.build({
      createCanvas: makeCanvas,
      runs: runs,
      phrases: phrases,
      langInfo: manifest.languages,
      width: W,
      onProgress: function (p) {
        say("setting the text  " + Math.round(p * 100) + "%");
      },
    });
    var tex = uploadTexture(gl, texCanvas);
    texCanvas.width = texCanvas.height = 1; // free the 2D canvas memory
    say("");

    var prog = gl.createProgram();
    gl.attachShader(prog, compile(gl, gl.VERTEX_SHADER, VERT));
    gl.attachShader(prog, compile(gl, gl.FRAGMENT_SHADER, FRAG));
    gl.linkProgram(prog);
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS))
      throw new Error(gl.getProgramInfoLog(prog));
    gl.useProgram(prog);
    var U = {};
    ["uRes", "uRadius", "uView", "uTex", "uGamma", "uGain"].forEach(
      function (n) {
        U[n] = gl.getUniformLocation(prog, n);
      },
    );
    gl.uniform1i(U.uTex, 0);
    gl.uniform1f(U.uGamma, parseFloat(q.get("gamma")) || 0.65);
    gl.uniform1f(U.uGain, parseFloat(q.get("gain")) || 1.3);
    var vao = gl.createVertexArray();
    gl.bindVertexArray(vao);

    // ---- camera: centre longitude / latitude (radians) and zoom
    var S = {
      lon: 0.35,
      lat: 0.35,
      zoom: 1,
      vLon: 0,
      vLat: 0,
      idle: 0,
      spin: q.get("spin") !== "0",
    };
    window.__globe = S;
    var dpr = 1,
      cw = 1,
      ch = 1;
    function resize() {
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      cw = Math.max(1, Math.floor(cv.clientWidth * dpr));
      ch = Math.max(1, Math.floor(cv.clientHeight * dpr));
      if (cv.width !== cw || cv.height !== ch) {
        cv.width = cw;
        cv.height = ch;
      }
      gl.viewport(0, 0, cw, ch);
    }
    window.addEventListener("resize", resize);
    resize();
    function radiusPx() {
      return 0.46 * Math.min(cw, ch) * S.zoom;
    }
    var LIMIT = (85 * Math.PI) / 180;

    var pts = {}; // active pointers (for drag and pinch)
    var pinch0 = 0,
      zoom0 = 1,
      last = null;
    cv.addEventListener("pointerdown", function (e) {
      cv.setPointerCapture(e.pointerId);
      pts[e.pointerId] = { x: e.clientX, y: e.clientY };
      S.vLon = S.vLat = 0;
      S.idle = 0;
      var ids = Object.keys(pts);
      if (ids.length === 2) {
        pinch0 = Math.hypot(
          pts[ids[0]].x - pts[ids[1]].x,
          pts[ids[0]].y - pts[ids[1]].y,
        );
        zoom0 = S.zoom;
      }
      last = performance.now();
    });
    cv.addEventListener("pointermove", function (e) {
      var p = pts[e.pointerId];
      if (!p) return;
      var ids = Object.keys(pts);
      if (ids.length >= 2) {
        pts[e.pointerId] = { x: e.clientX, y: e.clientY };
        var d = Math.hypot(
          pts[ids[0]].x - pts[ids[1]].x,
          pts[ids[0]].y - pts[ids[1]].y,
        );
        if (pinch0 > 0)
          S.zoom = Math.min(3.5, Math.max(0.6, (zoom0 * d) / pinch0));
        return;
      }
      var dx = (e.clientX - p.x) * dpr,
        dy = (e.clientY - p.y) * dpr;
      p.x = e.clientX;
      p.y = e.clientY;
      var k = 1 / radiusPx(),
        now = performance.now(),
        dt = Math.max(1, now - last) / 1000;
      last = now;
      S.lon -= dx * k;
      S.lat = Math.max(-LIMIT, Math.min(LIMIT, S.lat + dy * k));
      S.vLon = (-dx * k) / dt;
      S.vLat = (dy * k) / dt;
      S.idle = 0;
    });
    function up(e) {
      delete pts[e.pointerId];
      pinch0 = 0;
    }
    cv.addEventListener("pointerup", up);
    cv.addEventListener("pointercancel", up);
    cv.addEventListener(
      "wheel",
      function (e) {
        e.preventDefault();
        S.zoom = Math.min(
          3.5,
          Math.max(0.6, S.zoom * Math.exp(-e.deltaY * 0.0015)),
        );
        S.idle = 0;
      },
      { passive: false },
    );
    window.addEventListener("keydown", function (e) {
      if (e.key === "h")
        hud.style.display = hud.style.display === "none" ? "block" : "none";
      if (e.key === "+" || e.key === "=") S.zoom = Math.min(3.5, S.zoom * 1.15);
      if (e.key === "-") S.zoom = Math.max(0.6, S.zoom / 1.15);
    });

    var prev = performance.now();
    function frame(now) {
      var dt = Math.min(0.05, (now - prev) / 1000);
      prev = now;
      if (!Object.keys(pts).length) {
        S.lon += S.vLon * dt;
        S.lat = Math.max(-LIMIT, Math.min(LIMIT, S.lat + S.vLat * dt));
        var f = Math.exp(-3.0 * dt);
        S.vLon *= f;
        S.vLat *= f;
        S.idle += dt;
        if (S.spin && S.idle > 2.5 && S.zoom < 2.2)
          S.lon += 0.07 * dt * Math.min(1, S.idle - 2.5);
      }
      gl.uniform2f(U.uRes, cw, ch);
      gl.uniform1f(U.uRadius, radiusPx());
      gl.uniform2f(U.uView, S.lon, S.lat);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      requestAnimationFrame(frame);
    }
    requestAnimationFrame(frame);
    setTimeout(function () {
      hud.style.opacity = "0.0";
    }, 6000);
  }

  main().catch(fail);
})();
