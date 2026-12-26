/*
 * Draws the globe's text texture with Canvas 2D.
 *
 * The same logic as scripts/preview_text_map.py:
 *   - the map is cut into rows of equal angular height, so text is the same size everywhere on the sphere
 *   - a row at latitude L is stretched horizontally by 1/cos(L), so after wrapping onto the sphere
 *     the glyphs are not squeezed towards the poles
 *   - each run of same-language land is filled with that language's phrase, repeated, in its own font and
 *     writing direction, and clipped at the run edge; oceans are never drawn
 * Shaping (Arabic joins, Indic clusters, Thai ...) is done by the browser's text engine.
 *
 * Works in the browser and in Node (node-canvas), which is how it is tested.
 */
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.TextGen = factory();
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  /**
   * @param {object}   o
   * @param {function} o.createCanvas  (w, h) => canvas
   * @param {object}   o.runs          contents of output/globe/runs.json
   * @param {object}   o.phrases       {id: {lang, text}}
   * @param {object}   o.langInfo      {id: {family, rtl}}   from output/fonts/manifest.json
   * @param {number}   o.width         texture width in px (height = width / 2)
   * @param {function} [o.onProgress]  (0..1)
   * @returns {Promise<canvas>} white text on black
   */
  async function build(o) {
    const W = o.width,
      H = W / 2;
    const canvas = o.createCanvas(W, H);
    const ctx = canvas.getContext("2d");
    ctx.fillStyle = "#000";
    ctx.fillRect(0, 0, W, H);
    ctx.fillStyle = "#fff";

    const S = W / o.runs.w;
    const rows = o.runs.rows;
    const glyphPx = (H / rows) * 0.9;
    const cache = {};

    function lang(lid) {
      let c = cache[lid];
      if (c) return c;
      const info = o.langInfo[lid],
        p = o.phrases[lid];
      const unit = p.text + "   ";
      ctx.font = glyphPx + 'px "' + info.family + '"';
      ctx.direction = info.rtl ? "rtl" : "ltr";
      const unitW = Math.max(1, ctx.measureText(unit).width);
      c = cache[lid] = {
        font: ctx.font,
        rtl: !!info.rtl,
        unit: unit,
        unitW: unitW,
      };
      return c;
    }

    for (let k = 0; k < rows; k++) {
      const y0 = Math.round((k * H) / rows),
        y1 = Math.round(((k + 1) * H) / rows);
      const lat = 90 - ((k + 0.5) / rows) * 180;
      const c = Math.max(Math.cos((lat * Math.PI) / 180), 0.08);
      const r = o.runs.runs[k];
      for (let i = 0; i < r.length; i += 3) {
        const x0 = Math.round(r[i] * S),
          x1 = Math.round(r[i + 1] * S);
        if (x1 <= x0) continue;
        const L = lang(r[i + 2]);
        const u = (x1 - x0) * c; // run width before the 1/cos stretch
        const phase = (k * 37 + r[i] * 13) % Math.max(1, Math.floor(L.unitW)); // staggers rows
        const text = L.unit.repeat(Math.ceil((u + L.unitW) / L.unitW) + 1);
        ctx.save();
        ctx.beginPath();
        ctx.rect(x0, y0, x1 - x0, y1 - y0);
        ctx.clip();
        ctx.translate(x0, (y0 + y1) / 2);
        ctx.scale(1 / c, 1);
        ctx.font = L.font;
        ctx.textBaseline = "middle";
        ctx.direction = L.rtl ? "rtl" : "ltr";
        ctx.textAlign = L.rtl ? "right" : "left";
        ctx.fillText(text, L.rtl ? u + phase : -phase, 0);
        ctx.restore();
      }
      if (o.onProgress && k % 8 === 7) {
        o.onProgress((k + 1) / rows);
        await new Promise(function (res) {
          setTimeout(res, 0);
        }); // let the page repaint
      }
    }
    if (o.onProgress) o.onProgress(1);
    return canvas;
  }

  return { build: build };
});
