const fs = require("fs");
const PptxGenJS = require("pptxgenjs");

const PX_TO_IN = 1.0 / 144.0;
const PX_TO_PT = 0.5;
let STAGE_W_IN = 13.333333333333334;
let STAGE_H_IN = 7.5;

function xmlSafe(str) {
  return String(str || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&apos;");
}

function sanitizeXmlText(s) {
  if (!s) return "";
  return String(s).replace(/[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]/g, "");
}

function clamp(v, lo, hi) {
  const n = Number(v);
  if (!Number.isFinite(n)) return lo;
  return Math.max(lo, Math.min(hi, n));
}

function clampRect(xIn, yIn, wIn, hIn, minSize = 0.04) {
  let rx = Number.isFinite(xIn) ? xIn : 0;
  let ry = Number.isFinite(yIn) ? yIn : 0;
  let rw = Number.isFinite(wIn) ? wIn : minSize;
  let rh = Number.isFinite(hIn) ? hIn : minSize;
  if (rx < 0) { rw += rx; rx = 0; }
  if (ry < 0) { rh += ry; ry = 0; }
  const x = Math.max(0, Math.min(STAGE_W_IN - minSize, rx));
  const y = Math.max(0, Math.min(STAGE_H_IN - minSize, ry));
  const w = Math.max(minSize, Math.min(STAGE_W_IN - x, rw));
  const h = Math.max(minSize, Math.min(STAGE_H_IN - y, rh));
  return { x, y, w, h };
}

function resolveSchemeColor(C, role) {
  switch (role) {
    case "bg1": return C.background1;
    case "bg2": return C.background2;
    case "tx1": return C.text1;
    case "tx2": return C.text2;
    case "accent1": return C.accent1;
    case "accent2": return C.accent2;
    case "accent3": return C.accent3;
    case "accent4": return C.accent4;
    case "accent5": return C.accent5;
    case "accent6": return C.accent6;
    default: return C.text1;
  }
}

function mapDashType(dashArray) {
  if (!dashArray || dashArray === "none") return "solid";
  const parts = String(dashArray).split(/[\s,]+/).map(Number).filter((n) => !Number.isNaN(n));
  if (!parts.length) return "dash";
  const d = parts[0];
  if (d <= 2) return "sysDot";
  if (d <= 5) return "sysDash";
  return "dash";
}

function objNameWithGroup(groupId, baseName) {
  if (!groupId) return baseName;
  return `wsgrp_${groupId}__${baseName}`;
}

function objNameWithMeta(item, baseName) {
  const parts = [];
  if (item.groupId) parts.push(`grp=${item.groupId}`);
  if (item.gradSpec) parts.push(`grad=${item.gradSpec}`);
  if (item.cpathSpec) parts.push(`cpath=${item.cpathSpec}`);
  if (item.noFill) parts.push("nofill=1");
  if (item.noStroke) parts.push("nostroke=1");
  if (Array.isArray(item.paragraphs)) {
    const buPairs = [];
    let emittedPIdx = 0;
    for (let i = 0; i < item.paragraphs.length; i++) {
      const p = item.paragraphs[i];
      if (!p) continue;
      const nonEmptyRuns = (p.runs || []).filter(r => r && sanitizeXmlText(r.text).length > 0);
      if (nonEmptyRuns.length === 0) continue;
      if (p.bullet && p.bulletColor && /^[0-9A-Fa-f]{6}$/.test(p.bulletColor)) {
        buPairs.push(`${emittedPIdx}:${p.bulletColor.toUpperCase()}`);
      }
      let extraBreaks = 0;
      for (let ri = 0; ri < nonEmptyRuns.length; ri++) {
        const r = nonEmptyRuns[ri];
        const nlCount = (sanitizeXmlText(r.text).match(/\n/g) || []).length;
        extraBreaks += nlCount;
        if (r.breakAfter && ri < nonEmptyRuns.length - 1) extraBreaks += 1;
      }
      emittedPIdx += 1 + extraBreaks;
    }
    if (buPairs.length > 0) parts.push(`buclr=${buPairs.join(",")}`);
  }
  if (parts.length === 0) return baseName;
  if (parts.length === 1 && parts[0].startsWith("grp=")) {
    return `wsgrp_${item.groupId}__${baseName}`;
  }
  return `wsmeta_${parts.join(";")}__${baseName}`;
}

function cleanFallbackText(txt) {
  return String(txt || "").replace(/^-\s*/, "").replace(/^#{1,6}\s+/, "");
}

function estimateDomTextWidthPt(runs) {
  let totalPt = 0;
  for (const rn of runs || []) {
    const opts = rn.options || {};
    const fontPt = Number(opts.fontSize) || 12;
    const scaleB = opts.bold ? 1.04 : 1.0;
    const txt = String(rn.text || "");
    for (const ch of txt) {
      const code = ch.codePointAt(0) || 0;
      if (code > 127) totalPt += 1.06 * fontPt * scaleB;
      else if (ch === " ") totalPt += 0.30 * fontPt;
      else if (ch >= "A" && ch <= "Z") totalPt += 0.68 * fontPt * scaleB;
      else totalPt += 0.56 * fontPt * scaleB;
    }
  }
  return totalPt + 4.0;
}

function renderDomSlide(pres, slide, sl, C, themeSpec, payloadOpts = {}) {
  let seq = 0;
  if (sl.bgImage) {
    slide.addImage({ data: sl.bgImage, x: 0, y: 0, w: STAGE_W_IN, h: STAGE_H_IN });
    if (sl.bgNeedsScrim !== false) {
      slide.addShape(pres.ShapeType.rect, {
        x: 0, y: 0, w: STAGE_W_IN, h: STAGE_H_IN,
        fill: { color: C.background1, transparency: 40 },
        line: { color: C.background1, width: 0, transparency: 100 },
      });
    }
  }

  for (const el of sl.elements || []) {
    seq++;
    const r = clampRect(el.x * PX_TO_IN, el.y * PX_TO_IN, el.w * PX_TO_IN, el.h * PX_TO_IN);
    const hasExplicitRadius = el.radiusPx !== undefined && el.radiusPx !== null;
    const rawRadPx = hasExplicitRadius ? Number(el.radiusPx) : 10;
    const radiusIn = rawRadPx <= 0.2 ? 0 : Math.min(Math.min(r.w, r.h) / 2, Math.max(0.02, rawRadPx * PX_TO_IN));
    const buildShapeFill = (defaultRole) => {
      if (el.noFill) return { type: "none" };
      const f = { color: el.fillHex || resolveSchemeColor(C, el.fillRole || defaultRole) };
      if (typeof el.fillTransparency === "number" && el.fillTransparency > 0) {
        f.transparency = clamp(Math.round(el.fillTransparency), 0, 100);
      }
      return f;
    };
    const buildShapeLine = (defaultRole, defaultWidthPt) => {
      if (el.noStroke) return { type: "none" };
      const widthPt = el.strokeWidthPx ? Math.max(0.5, el.strokeWidthPx * PX_TO_PT) : defaultWidthPt;
      const ln = {
        color: el.borderHex || resolveSchemeColor(C, el.borderRole || defaultRole),
        width: widthPt,
      };
      if (el.dash) ln.dashType = mapDashType(el.dash);
      if (typeof el.strokeTransparency === "number" && el.strokeTransparency > 0) {
        ln.transparency = clamp(Math.round(el.strokeTransparency), 0, 100);
      }
      return ln;
    };

    if (el.kind === "panel") {
      const pType = radiusIn <= 0 ? pres.ShapeType.rect : pres.ShapeType.roundRect;
      const pOpts = {
        x: r.x, y: r.y, w: r.w, h: r.h,
        fill: buildShapeFill("bg2"),
        line: buildShapeLine("tx2", el.isHighlight ? 1.25 : 0.75),
        objectName: objNameWithMeta(el, `Panel ${seq}`),
      };
      if (radiusIn > 0) pOpts.rectRadius = radiusIn;
      slide.addShape(pType, pOpts);
    } else if (el.kind === "card_text") {
      // pptxgenjs addText margin order is [left, right, bottom, top] in pt
      const pad = (el.padPx || [10, 14, 10, 14]).map(v => Math.max(2, Math.round(v * PX_TO_PT)));
      let px = r.x;
      let py = r.y;
      let pw = r.w;
      let ph = r.h;
      const isPill = Boolean(el.isPill);
      const isTopNavPill = Boolean(el.isTopNavPill);
      const textRuns = (el.runs || []).map((run) => ({
        text: sanitizeXmlText(run.text),
        options: {
          bold: Boolean(run.bold),
          fontSize: Math.max(isTopNavPill ? 6.5 : 9.5, Math.min(48, (run.fontSizePx || 18) * PX_TO_PT)),
          color: run.colorHex || resolveSchemeColor(C, run.colorRole || "tx1"),
          bullet: run.bullet ? true : undefined,
          breakLine: Boolean(run.breakAfter),
          paraSpaceAfter: run.paraSpaceAfterPt || undefined,
          align: isPill && pw < 3.2 && (!run.align || run.align === "left") ? "center" : (run.align || "left"),
        },
      }));
      if (textRuns.length > 0) {
        let marginArr = [pad[3], pad[1], pad[2], pad[0]];
        if (isPill) {
          const newH = Math.max(ph, 0.22);
          py = Math.max(0, py - (newH - ph) / 2);
          ph = newH;
          const wPt = pw * 72.0;
          if (isTopNavPill) {
            for (const rn of textRuns) {
              rn.options.fontSize = Math.min(rn.options.fontSize, 7.0);
            }
            const estNavPt = estimateDomTextWidthPt(textRuns);
            if (estNavPt > wPt - 2.0) {
              const scale = (wPt - 2.5) / estNavPt;
              for (const rn of textRuns) {
                rn.options.fontSize = Math.max(6.5, Number((rn.options.fontSize * scale).toFixed(2)));
              }
            }
            marginArr = [0.5, 0.5, 0, 0];
          } else {
            const estPt = estimateDomTextWidthPt(textRuns);
            if (estPt > wPt - 3.5) {
              const scale = (wPt - 4.0) / estPt;
              for (const rn of textRuns) {
                rn.options.fontSize = Math.max(7.5, Number((rn.options.fontSize * scale).toFixed(2)));
              }
              const estPt2 = estimateDomTextWidthPt(textRuns);
              if (estPt2 > wPt - 2.5) {
                const needW = Math.min(STAGE_W_IN - 0.4, (estPt2 + 5.0) / 72.0);
                const delta = needW - pw;
                if (delta > 0) {
                  if (sl.role === "cover" || sl.role === "closing" || Math.abs((px + pw / 2) - STAGE_W_IN / 2) < 1.5) {
                    px = Math.max(0, px - delta / 2);
                  } else if (px > STAGE_W_IN * 0.45) {
                    px = Math.max(0, px - delta);
                  }
                  pw = needW;
                }
              }
            }
            marginArr = [1.5, 1.5, 0, 0];
          }
        }
        const pillRadiusIn = Math.min(Math.min(pw, ph) / 2, radiusIn);
        slide.addText(textRuns, {
          shape: pres.ShapeType.roundRect,
          x: px, y: py, w: pw, h: ph,
          rectRadius: pillRadiusIn,
          fill: { color: el.fillHex || resolveSchemeColor(C, el.fillRole || "bg2") },
          line: {
            color: el.borderHex || resolveSchemeColor(C, el.borderRole || "tx2"),
            width: el.isHighlight ? 1.25 : 0.75,
          },
          margin: marginArr,
          valign: isPill ? "middle" : (el.valign || "top"),
          wrap: (isPill || el.isSingleLine) ? false : true,
          fit: isPill ? undefined : "shrink",
          objectName: objNameWithGroup(el.groupId, `CardText ${seq}`),
        });
      }
    } else if (el.kind === "text") {
      const textRuns = (el.runs || []).map((run) => {
        const opts = {
          bold: Boolean(run.bold),
          fontSize: Math.max(9.5, Math.min(64, (run.fontSizePx || 20) * PX_TO_PT)),
          color: run.colorHex || resolveSchemeColor(C, run.colorRole || "tx1"),
          bullet: run.bullet ? true : undefined,
          breakLine: Boolean(run.breakAfter),
          paraSpaceAfter: run.paraSpaceAfterPt || undefined,
          align: run.align || el.align || "left",
        };
        if (el.isHeading) opts.fontFace = "+mj-lt";
        return { text: sanitizeXmlText(run.text), options: opts };
      });
      if (textRuns.length > 0) {
        slide.addText(textRuns, {
          x: r.x, y: r.y, w: r.w, h: r.h,
          margin: 0,
          isTextBox: true,
          align: el.align || "left",
          valign: el.valign || "top",
          wrap: el.isSingleLine ? false : true,
          fit: "shrink",
          objectName: objNameWithGroup(el.groupId, `Text ${seq}`),
        });
      }
    } else if (el.kind === "table" && el.rows && el.rows.length > 0) {
      const pptRows = el.rows.map((row) =>
        row.map((cell) => {
          const cellOpts = {
            bold: Boolean(cell.isHeader),
            fontSize: cell.isHeader ? 12 : 11,
            color: resolveSchemeColor(C, cell.colorRole || (cell.isHeader ? "accent1" : "tx1")),
            fill: { color: cell.isHeader ? C.background2 : C.background1 },
            border: { pt: 0.5, color: C.text2 },
            align: cell.align || "left",
            valign: "middle",
          };
          if (cell.colspan > 1) cellOpts.colspan = cell.colspan;
          if (cell.rowspan > 1) cellOpts.rowspan = cell.rowspan;
          return { text: sanitizeXmlText(cell.text), options: cellOpts };
        })
      );
      const tblOpts = { x: r.x, y: r.y, w: r.w, autoPage: false };
      if (el.colWidths && el.colWidths.length > 0) {
        const sumPx = el.colWidths.reduce((a, b) => a + b, 0);
        if (sumPx > 0) {
          tblOpts.colW = el.colWidths.map(cw => Math.max(0.4, (cw / sumPx) * r.w));
        }
      }
      slide.addTable(pptRows, tblOpts);
    } else if (el.kind === "line") {
      const x1 = clamp((el.x1 || 0) * PX_TO_IN, 0, STAGE_W_IN);
      const y1 = clamp((el.y1 || 0) * PX_TO_IN, 0, STAGE_H_IN);
      const x2 = clamp((el.x2 || 0) * PX_TO_IN, 0, STAGE_W_IN);
      const y2 = clamp((el.y2 || 0) * PX_TO_IN, 0, STAGE_H_IN);
      const lx = Math.min(x1, x2);
      const ly = Math.min(y1, y2);
      const lw = Math.abs(x2 - x1);
      const lh = Math.abs(y2 - y1);
      if (lw < 0.002 && lh < 0.002) continue;
      const lnCfg = {
        color: el.colorHex || resolveSchemeColor(C, el.colorRole || "tx2"),
        width: Math.max(0.75, (el.widthPx || 1.8) * PX_TO_PT),
        dashType: el.dash ? mapDashType(el.dash) : undefined,
        beginArrowType: el.hasStartArrow ? "triangle" : undefined,
        endArrowType: el.hasEndArrow ? "triangle" : undefined,
      };
      if (typeof el.strokeTransparency === "number" && el.strokeTransparency > 0) {
        lnCfg.transparency = clamp(Math.round(el.strokeTransparency), 0, 100);
      }
      const lOpts = {
        x: lx, y: ly,
        w: lw < 0.001 ? 0 : lw,
        h: lh < 0.001 ? 0 : lh,
        line: lnCfg,
        objectName: objNameWithGroup(el.groupId, `Line ${seq}`),
      };
      if (x2 < x1) lOpts.flipH = true;
      if (y2 < y1) lOpts.flipV = true;
      slide.addShape(pres.ShapeType.line, lOpts);
    } else if (el.kind === "oval") {
      slide.addShape(pres.ShapeType.ellipse, {
        x: r.x, y: r.y, w: Math.max(0.05, r.w), h: Math.max(0.05, r.h),
        fill: buildShapeFill("accent1"),
        line: buildShapeLine(el.fillRole || "accent1", 1.0),
        objectName: objNameWithMeta(el, `Oval ${seq}`),
      });
    } else if (el.kind === "diamond") {
      slide.addShape(pres.ShapeType.diamond, {
        x: r.x, y: r.y, w: Math.max(0.06, r.w), h: Math.max(0.06, r.h),
        fill: buildShapeFill("accent1"),
        line: buildShapeLine(el.fillRole || "accent1", 1.0),
        objectName: objNameWithMeta(el, `Diamond ${seq}`),
      });
    } else if (el.kind === "triangle") {
      slide.addShape(pres.ShapeType.triangle, {
        x: r.x, y: r.y, w: Math.max(0.06, r.w), h: Math.max(0.06, r.h),
        fill: buildShapeFill("accent1"),
        line: buildShapeLine(el.fillRole || "accent1", 1.0),
        objectName: objNameWithMeta(el, `Triangle ${seq}`),
      });
    } else if (el.kind === "chevron") {
      slide.addShape(pres.ShapeType.homePlate, {
        x: r.x, y: r.y, w: Math.max(0.1, r.w), h: Math.max(0.1, r.h),
        fill: buildShapeFill("accent1"),
        line: buildShapeLine(el.fillRole || "accent1", 1.0),
        objectName: objNameWithMeta(el, `Chevron ${seq}`),
      });
    } else if (el.kind === "cust_path" && Array.isArray(el.cmds) && el.cmds.length >= 2) {
      const cpRect = clampRect(el.x * PX_TO_IN, el.y * PX_TO_IN, el.w * PX_TO_IN, el.h * PX_TO_IN, 0.015);
      const wEmu = Math.max(6350, Math.round(cpRect.w * 914400));
      const hEmu = Math.max(6350, Math.round(cpRect.h * 914400));
      const toLocalX = (px) => clamp(Math.round((px * PX_TO_IN - cpRect.x) * 914400), 0, wEmu);
      const toLocalY = (py) => clamp(Math.round((py * PX_TO_IN - cpRect.y) * 914400), 0, hEmu);
      const enc = [];
      for (const pair of el.cmds) {
        if (!Array.isArray(pair) || pair.length < 1) continue;
        const op = pair[0];
        const ns = Array.isArray(pair[1]) ? pair[1] : [];
        if ((op === "M" || op === "L") && ns.length >= 2) {
          enc.push(`${op}${toLocalX(ns[0])},${toLocalY(ns[1])}`);
        } else if (op === "C" && ns.length >= 6) {
          enc.push(
            `C${toLocalX(ns[0])},${toLocalY(ns[1])},${toLocalX(ns[2])},${toLocalY(ns[3])},${toLocalX(ns[4])},${toLocalY(ns[5])}`
          );
        } else if (op === "Q" && ns.length >= 4) {
          enc.push(`Q${toLocalX(ns[0])},${toLocalY(ns[1])},${toLocalX(ns[2])},${toLocalY(ns[3])}`);
        } else if (op === "Z") {
          enc.push("Z");
        }
      }
      if (enc.length >= 2) {
        const lnObj = buildShapeLine("tx2", 1.25);
        if (!el.noStroke) {
          if (el.hasStartArrow) lnObj.beginArrowType = "triangle";
          if (el.hasEndArrow) lnObj.endArrowType = "triangle";
        }
        const metaItem = {
          groupId: el.groupId || null,
          cpathSpec: `${wEmu},${hEmu}:${enc.join("")}`,
          noFill: Boolean(el.noFill),
          noStroke: Boolean(el.noStroke),
        };
        slide.addShape(pres.ShapeType.rect, {
          x: cpRect.x,
          y: cpRect.y,
          w: cpRect.w,
          h: cpRect.h,
          fill: buildShapeFill("accent1"),
          line: lnObj,
          objectName: objNameWithMeta(metaItem, `CustPath ${seq}`),
        });
      }
    } else if (el.kind === "native_chart" && el.series && el.series.length > 0) {
      const colorsObj = (themeSpec && themeSpec.colors) || {};
      const isDark = Boolean(themeSpec && themeSpec.isDark);
      const tx1Hex = isDark ? (colorsObj.lt1 || "F8FAFC") : (colorsObj.dk1 || "0F172A");
      const tx2Hex = isDark ? (colorsObj.lt2 || "94A3B8") : (colorsObj.dk2 || "475569");
      const gridHex = (themeSpec && themeSpec.borderHex) || "CBD5E1";
      const chartPalette = [
        colorsObj.accent1 || "005EB8",
        colorsObj.accent2 || "0369A1",
        colorsObj.accent3 || "4338CA",
        colorsObj.accent4 || "D97706",
        colorsObj.accent5 || "BE123C",
        colorsObj.accent6 || "0F766E",
      ];
      const cleanSeries = el.series.map(s => {
        const entry = {
          name: sanitizeXmlText(s.name || ""),
          values: (s.values || []).map(v => (v === null || v === undefined ? null : (Number.isFinite(Number(v)) ? Number(v) : 0))),
        };
        if (Array.isArray(s.labels)) {
          entry.labels = s.labels.map(l => sanitizeXmlText(l));
        }
        return entry;
      });
      let cType = pres.ChartType.bar;
      if (el.chartType === "radar") cType = pres.ChartType.radar;
      else if (el.chartType === "line") cType = pres.ChartType.line;
      else if (el.chartType === "scatter") cType = pres.ChartType.scatter;
      else if (el.chartType === "waterfall") cType = pres.ChartType.bar;

      const roleHexMap = {
        accent1: colorsObj.accent1 || "005EB8",
        accent2: colorsObj.accent2 || "0369A1",
        accent3: colorsObj.accent3 || "4338CA",
        accent4: colorsObj.accent4 || "D97706",
        accent5: colorsObj.accent5 || "BE123C",
        bg1: isDark ? (colorsObj.dk1 || "0F172A") : (colorsObj.lt1 || "FFFFFF"),
      };
      const chartColors = el.series.map((s, ci) => {
        if (s && s.invisible) return roleHexMap.bg1;
        if (s && s.role && roleHexMap[s.role]) return roleHexMap[s.role];
        return chartPalette[ci % chartPalette.length];
      });
      const chartOpts = {
        x: r.x, y: r.y, w: r.w, h: r.h,
        chartColors,
        showTitle: Boolean(el.title),
        title: sanitizeXmlText(el.title || ""),
        titleColor: tx1Hex,
        titleFontFace: "+mj-lt",
        titleFontSize: 12,
        showLegend: el.chartType === "waterfall" || el.chartType === "scatter" ? false : cleanSeries.length > 1,
        legendPos: "t",
        legendColor: tx2Hex,
        legendFontFace: "+mn-lt",
        catAxisLabelColor: tx2Hex,
        valAxisLabelColor: tx2Hex,
        catAxisLabelFontFace: "+mn-lt",
        valAxisLabelFontFace: "+mn-lt",
        catGridLine: { style: "none" },
        valGridLine: { color: gridHex, size: 0.5 },
      };
      if (el.chartType === "bar") {
        chartOpts.barDir = el.barDir === "bar" ? "bar" : "col";
        chartOpts.barGrouping = el.barGrouping || "clustered";
        chartOpts.showValue = true;
        chartOpts.dataLabelPosition = el.barGrouping === "percentStacked" ? "ctr" : "outEnd";
        chartOpts.dataLabelColor = tx1Hex;
      } else if (el.chartType === "waterfall") {
        chartOpts.barDir = "col";
        chartOpts.barGrouping = "stacked";
        chartOpts.showValue = false;
      } else if (el.chartType === "scatter") {
        chartOpts.lineSize = 0;
      }
      slide.addChart(cType, cleanSeries, chartOpts);
      if (el.chartType === "scatter" && Array.isArray(el.pointLabels)) {
        for (let pi = 0; pi < el.pointLabels.length; pi++) {
          const pl = el.pointLabels[pi];
          if (!pl || !pl.text) continue;
          const lx = clamp(r.x + (Number(pl.nx) || 0.5) * (r.w - 1.1), 0.1, STAGE_W_IN - 1.2);
          const ly = clamp(r.y + (Number(pl.ny) || 0.5) * (r.h - 0.35), 0.1, STAGE_H_IN - 0.35);
          slide.addText(sanitizeXmlText(pl.text), {
            x: lx, y: ly, w: 1.15, h: 0.24,
            fontSize: 9.5,
            bold: Boolean(pl.isSweet),
            color: pl.isSweet ? C.accent1 : C.text1,
            margin: 0,
            isTextBox: true,
            fit: "shrink",
            objectName: `ScatterLabel ${seq}_${pi}`,
          });
        }
      }
    } else if ((el.kind === "image" || el.kind === "raster") && el.dataUri) {
      slide.addImage({
        data: el.dataUri,
        x: r.x, y: r.y, w: r.w, h: r.h,
        objectName: objNameWithGroup(el.groupId, `Image ${seq}`),
      });
    }
  }

  if (sl.sourceText) {
    slide.addText(sanitizeXmlText(sl.sourceText), {
      x: Math.max(0.5, STAGE_W_IN - 7.83), y: Math.max(0.5, STAGE_H_IN - 0.78), w: 7.2, h: 0.24,
      fontSize: 9.5, align: "right", color: C.text2, margin: 0, isTextBox: true, fit: "shrink",
    });
  }

  if (payloadOpts && payloadOpts.perSlideFooter && !payloadOpts.isStage && sl.footerOrg) {
    slide.addText(sanitizeXmlText(sl.footerOrg), {
      x: 0.49, y: Math.max(0.5, STAGE_H_IN - 0.48), w: Math.max(2.0, STAGE_W_IN - 2.6), h: 0.28,
      fontSize: 9.5, align: "left", valign: "middle", color: C.text2, margin: 0, isTextBox: true, wrap: false,
      objectName: "Footer Text",
    });
  }
}

function buildHybridTextRuns(paragraphs, defaultAlign) {
  const textItems = [];
  const paras = paragraphs || [];
  for (let pIdx = 0; pIdx < paras.length; pIdx++) {
    const para = paras[pIdx];
    const cleanRuns = (para.runs || [])
      .map(r => ({ ...r, _cleanText: sanitizeXmlText(r.text) }))
      .filter(r => r._cleanText.length > 0);
    if (!cleanRuns.length) continue;
    const hasNextPara = paras.slice(pIdx + 1).some(np => (np.runs || []).some(r => sanitizeXmlText(r.text).length > 0));
    for (let rIdx = 0; rIdx < cleanRuns.length; rIdx++) {
      const run = cleanRuns[rIdx];
      const isFirstRun = rIdx === 0;
      const isLastRun = rIdx === cleanRuns.length - 1;
      const ropts = {
        fontFace: run.fontFace || "Microsoft YaHei",
        fontSize: Math.max(6, Math.min(96, (run.fontSizePx || 20) * PX_TO_PT)),
        color: run.color || "000000",
        bold: Boolean(run.bold),
        italic: Boolean(run.italic),
        align: para.align || defaultAlign || "left",
      };
      if (isFirstRun && para.bullet) {
        ropts.bullet = { characterCode: "2022", indent: para.bulletIndentPt || 11 };
      }
      if (run.charSpacingPt && Math.abs(run.charSpacingPt) >= 0.2) {
        ropts.charSpacing = run.charSpacingPt;
      }
      if (run.breakAfter || (isLastRun && hasNextPara)) {
        ropts.breakLine = true;
      }
      if (isLastRun && para.paraSpaceAfterPt > 0 && hasNextPara) {
        ropts.paraSpaceAfter = para.paraSpaceAfterPt;
      }
      if (para.lineSpacingPt && para.lineSpacingPt > 0) {
        ropts.lineSpacing = para.lineSpacingPt;
      }
      textItems.push({ text: run._cleanText, options: ropts });
    }
  }
  return textItems;
}

function renderHybridSlide(pres, slide, sl) {
  let seq = 0;
  if (sl.bgColor) {
    slide.background = { color: sl.bgColor };
  }
  if (sl.bgImage) {
    slide.addImage({ data: sl.bgImage, x: 0, y: 0, w: STAGE_W_IN, h: STAGE_H_IN });
  }

  for (const item of sl.items || []) {
    seq++;
    if (item.kind === "image") {
      if (!item.dataUri) continue;
      const r = clampRect(item.x * PX_TO_IN, item.y * PX_TO_IN, item.w * PX_TO_IN, item.h * PX_TO_IN, 0.01);
      slide.addImage({
        data: item.dataUri,
        x: r.x, y: r.y, w: r.w, h: r.h,
        objectName: objNameWithGroup(item.groupId, `Image ${seq}`),
      });
    } else if (item.kind === "shape") {
      const r = clampRect(item.x * PX_TO_IN, item.y * PX_TO_IN, item.w * PX_TO_IN, item.h * PX_TO_IN, 0.004);
      const { x, y, w, h } = r;
      const isCircle = item.shape === "ellipse";
      const isRound = !isCircle && (item.radiusPx || 0) > 0.5;
      const shapeType = isCircle
        ? pres.ShapeType.ellipse
        : isRound
          ? pres.ShapeType.roundRect
          : pres.ShapeType.rect;
      const opts = {
        x, y, w, h,
        objectName: objNameWithMeta(item, `Shape ${seq}`),
      };
      if (isRound) {
        opts.rectRadius = Math.min(Math.min(w, h) / 2, (item.radiusPx || 0) * PX_TO_IN);
      }
      if (item.fillColor) {
        opts.fill = { color: item.fillColor };
        if (typeof item.fillAlpha === "number" && item.fillAlpha < 1) {
          opts.fill.transparency = clamp(Math.round((1 - item.fillAlpha) * 100), 0, 100);
        }
      } else {
        opts.fill = { type: "none" };
      }
      if (item.borderColor && (item.borderWidthPx || 0) > 0) {
        opts.line = {
          color: item.borderColor,
          width: Math.max(0.5, item.borderWidthPx * PX_TO_PT),
        };
        if (item.borderStyle === "dashed") opts.line.dashType = "sysDash";
        else if (item.borderStyle === "dotted") opts.line.dashType = "sysDot";
        if (typeof item.borderAlpha === "number" && item.borderAlpha < 1) {
          opts.line.transparency = clamp(Math.round((1 - item.borderAlpha) * 100), 0, 100);
        }
      }
      slide.addShape(shapeType, opts);
    } else if (item.kind === "card_text") {
      const r = clampRect(item.x * PX_TO_IN, item.y * PX_TO_IN, item.w * PX_TO_IN, item.h * PX_TO_IN, 0.03);
      const { x, y, w, h } = r;
      const textItems = buildHybridTextRuns(item.paragraphs, item.align);
      const isCircle = item.shape === "ellipse";
      const isRound = !isCircle && (item.radiusPx || 0) > 0.5;
      const shapeType = isCircle
        ? pres.ShapeType.ellipse
        : isRound
          ? pres.ShapeType.roundRect
          : pres.ShapeType.rect;
      const pad = item.paddingPx || [0, 0, 0, 0];
      const opts = {
        shape: shapeType,
        x, y, w, h,
        margin: [
          Math.max(0, pad[3] * PX_TO_PT),
          Math.max(0, pad[1] * PX_TO_PT),
          Math.max(0, pad[2] * PX_TO_PT),
          Math.max(0, pad[0] * PX_TO_PT),
        ],
        align: item.align || "left",
        valign: item.valign || "top",
        fit: item.fit || "shrink",
        wrap: (w <= 0.42 && (item.paragraphs || []).length === 1) ? false : true,
        objectName: objNameWithMeta(item, `CardText ${seq}`),
      };
      if (isRound) {
        opts.rectRadius = Math.min(Math.min(w, h) / 2, (item.radiusPx || 0) * PX_TO_IN);
      }
      if (item.fillColor) {
        opts.fill = { color: item.fillColor };
        if (typeof item.fillAlpha === "number" && item.fillAlpha < 1) {
          opts.fill.transparency = clamp(Math.round((1 - item.fillAlpha) * 100), 0, 100);
        }
      } else {
        opts.fill = { type: "none" };
      }
      if (item.borderColor && (item.borderWidthPx || 0) > 0) {
        opts.line = {
          color: item.borderColor,
          width: Math.max(0.5, item.borderWidthPx * PX_TO_PT),
        };
        if (item.borderStyle === "dashed") opts.line.dashType = "sysDash";
        else if (item.borderStyle === "dotted") opts.line.dashType = "sysDot";
        if (typeof item.borderAlpha === "number" && item.borderAlpha < 1) {
          opts.line.transparency = clamp(Math.round((1 - item.borderAlpha) * 100), 0, 100);
        }
      }
      if (textItems.length > 0) {
        slide.addText(textItems, opts);
      } else {
        slide.addShape(shapeType, opts);
      }
    } else if (item.kind === "line") {
      const x1 = clamp(item.x1 * PX_TO_IN, 0, STAGE_W_IN);
      const y1 = clamp(item.y1 * PX_TO_IN, 0, STAGE_H_IN);
      const x2 = clamp(item.x2 * PX_TO_IN, 0, STAGE_W_IN);
      const y2 = clamp(item.y2 * PX_TO_IN, 0, STAGE_H_IN);
      const x = Math.min(x1, x2);
      const y = Math.min(y1, y2);
      const w = Math.abs(x2 - x1);
      const h = Math.abs(y2 - y1);
      if (w < 0.002 && h < 0.002) continue;
      const lineOpts = {
        x, y,
        w: w < 0.001 ? 0 : w,
        h: h < 0.001 ? 0 : h,
        line: {
          color: item.color || "000000",
          width: Math.max(0.5, (item.widthPx || 1) * PX_TO_PT),
          dashType: mapDashType(item.dash),
        },
        objectName: objNameWithGroup(item.groupId, `Line ${seq}`),
      };
      if (x2 < x1) lineOpts.flipH = true;
      if (y2 < y1) lineOpts.flipV = true;
      slide.addShape(pres.ShapeType.line, lineOpts);
    } else if (item.kind === "text") {
      const r = clampRect(item.x * PX_TO_IN, item.y * PX_TO_IN, item.w * PX_TO_IN, item.h * PX_TO_IN, 0.03);
      const { x, y, w, h } = r;
      const textItems = buildHybridTextRuns(item.paragraphs, item.align);
      if (!textItems.length) continue;

      const pad = item.paddingPx || [0, 0, 0, 0];
      slide.addText(textItems, {
        x, y, w, h,
        margin: [
          Math.max(0, pad[3] * PX_TO_PT),
          Math.max(0, pad[1] * PX_TO_PT),
          Math.max(0, pad[2] * PX_TO_PT),
          Math.max(0, pad[0] * PX_TO_PT),
        ],
        isTextBox: true,
        align: item.align || "left",
        valign: item.valign || "top",
        wrap: item.isSingleLine ? false : true,
        objectName: objNameWithMeta(item, `Text ${seq}`),
      });
    } else if (item.kind === "hybrid_table" && item.rows && item.rows.length > 0) {
      const x = clamp(item.x * PX_TO_IN, 0, STAGE_W_IN - 0.1);
      const y = clamp(item.y * PX_TO_IN, 0, STAGE_H_IN - 0.1);
      const w = Math.max(0.2, Math.min(STAGE_W_IN - x, item.w * PX_TO_IN));
      const gapPt = item.colGapPt || 0;
      const rGapPt = item.rowGapPt || 0;
      const gapColor = item.gapColor || "FFFFFF";

      const pptRows = item.rows.map((row, rIdx) =>
        row.map((cell, cIdx) => {
          const runs = buildHybridTextRuns(cell.paragraphs, "left");
          const pad = cell.paddingPx || [6, 8, 6, 8];
          // TableCell margin is [top, right, bottom, left] in inches; border is [top, right, bottom, left]
          const noBdr = { type: "none", pt: 0, color: gapColor };
          let topBdr = cell.topBorderColor
            ? { type: "solid", pt: Math.max(0.75, cell.topBorderPt || 1.5), color: cell.topBorderColor }
            : (rIdx > 0 && rGapPt > 0 ? { type: "solid", pt: rGapPt, color: gapColor } : noBdr);
          let rightBdr = (cIdx < row.length - 1 && gapPt > 0)
            ? { type: "solid", pt: gapPt / 2, color: gapColor }
            : noBdr;
          let botBdr = (rIdx < item.rows.length - 1 && rGapPt > 0)
            ? { type: "solid", pt: rGapPt / 2, color: gapColor }
            : noBdr;
          let leftBdr = cell.leftBorderColor
            ? { type: "solid", pt: Math.max(0.75, cell.leftBorderPt || 1.5), color: cell.leftBorderColor }
            : (cIdx > 0 && gapPt > 0 ? { type: "solid", pt: gapPt / 2, color: gapColor } : noBdr);

          if (cell.uniformBorderColor) {
            const u = { type: "solid", pt: Math.max(0.5, cell.uniformBorderPt || 0.75), color: cell.uniformBorderColor };
            topBdr = u; rightBdr = u; botBdr = u; leftBdr = u;
          }

          const cellOpts = {
            fill: { color: cell.fillColor || "FFFFFF" },
            border: [topBdr, rightBdr, botBdr, leftBdr],
            margin: [pad[0] * PX_TO_IN, pad[1] * PX_TO_IN, pad[2] * PX_TO_IN, pad[3] * PX_TO_IN],
            valign: "top",
          };
          if (cell.colspan > 1) cellOpts.colspan = cell.colspan;
          if (cell.rowspan > 1) cellOpts.rowspan = cell.rowspan;
          return { text: runs.length ? runs : "", options: cellOpts };
        })
      );

      const tblOpts = { x, y, w, autoPage: false };
      if (item.colWidths && item.colWidths.length > 0) {
        const sumPx = item.colWidths.reduce((a, b) => a + b, 0);
        if (sumPx > 0) {
          tblOpts.colW = item.colWidths.map(cw => Math.max(0.3, (cw / sumPx) * w));
        }
      }
      slide.addTable(pptRows, tblOpts);
    }
  }
}

function padUniformTableRows(tblRows) {
  let maxC = 1;
  for (const r of tblRows) {
    if (Array.isArray(r) && r.length > maxC) maxC = r.length;
  }
  return tblRows.map((row) => {
    const out = row.map(c => sanitizeXmlText(c));
    while (out.length < maxC) out.push("");
    return out;
  });
}

function renderTemplateSlide(pres, slide, sl, C, i, payloadTitle) {
  const eyebrowText = sanitizeXmlText((sl.eyebrows && sl.eyebrows[0]) ? sl.eyebrows[0] : (sl.chapter || ""));

  if (sl.role === "cover" || sl.role === "closing" || sl.layout === "hero") {
    if (eyebrowText) {
      slide.addText(eyebrowText, {
        shape: pres.ShapeType.roundRect,
        x: 4.4, y: 2.05, w: 4.53, h: 0.38, rectRadius: 0.18,
        fill: { color: C.background2 }, line: { color: C.accent1, width: 1 },
        fontSize: 11, bold: true, align: "center", valign: "middle",
        color: C.accent1, margin: 0, fit: "shrink", objectName: `eyebrow-pill-${i}`,
      });
    }
    slide.addText(sanitizeXmlText(cleanFallbackText(sl.title || payloadTitle)), {
      x: 0.9, y: 2.68, w: 11.53, h: 1.45,
      fontSize: 34, bold: true, align: "center", valign: "middle",
      fontFace: "+mj-lt", color: C.text1, margin: 0, isTextBox: true, fit: "shrink",
    });
    const sub = (sl.blocks && sl.blocks[0]) ? sanitizeXmlText(cleanFallbackText(sl.blocks[0])) : "";
    if (sub) {
      slide.addText(sub, {
        x: 1.5, y: 4.35, w: 10.33, h: 0.95,
        fontSize: 16, align: "center", valign: "top",
        color: C.text2, margin: 0, isTextBox: true, fit: "shrink",
      });
    }
    return;
  }

  if (sl.role === "section" || sl.layout === "section-divider") {
    slide.addText(sanitizeXmlText(String(sl.number).padStart(2, "0")), {
      x: 0.65, y: 1.55, w: 2.4, h: 1.2,
      fontSize: 56, bold: true, color: C.accent1, margin: 0, isTextBox: true,
    });
    slide.addText(sanitizeXmlText(cleanFallbackText(sl.title || sl.chapter)), {
      x: 0.65, y: 2.85, w: 5.0, h: 1.6,
      fontSize: 28, bold: true, fontFace: "+mj-lt", color: C.text1, margin: 0, isTextBox: true, fit: "shrink",
    });
    const coreQ = (sl.blocks && sl.blocks.length) ? sanitizeXmlText(sl.blocks.map(cleanFallbackText).join("\n\n")) : "";
    if (coreQ) {
      slide.addText(coreQ, {
        shape: pres.ShapeType.roundRect,
        x: 6.0, y: 1.85, w: 6.7, h: 3.6, rectRadius: 0.12,
        fill: { color: C.background2 }, line: { color: C.accent1, width: 1.25 },
        fontSize: 18, bold: true, valign: "middle", color: C.text1, margin: [20, 20, 16, 16], fit: "shrink",
      });
    }
    return;
  }

  if (eyebrowText) {
    slide.addText(eyebrowText.toUpperCase(), {
      x: 0.6, y: 0.42, w: 8.5, h: 0.28,
      fontSize: 10.5, bold: true, color: C.accent1, margin: 0, isTextBox: true,
    });
  }
  slide.addText(sanitizeXmlText(cleanFallbackText(sl.title || "").replace(/[.。]+$/, "")), {
    x: 0.6, y: 0.72, w: 12.1, h: 0.78,
    fontSize: 22, bold: true, fontFace: "+mj-lt", color: C.text1, valign: "top", margin: 0, isTextBox: true, fit: "shrink",
  });

  const contentTop = 1.66;
  const contentH = 5.02;
  const hasVisual = Boolean(sl.visual && sl.visual.dataUri);
  const hasTable = Boolean(sl.tables && sl.tables.length > 0 && sl.tables[0].length > 0);
  const cards = (sl.cards && sl.cards.length > 0) ? sl.cards : (sl.blocks || []);

  if (hasVisual && (cards.length > 0 || hasTable)) {
    const leftW = 4.85;
    const rightX = 5.75;
    const rightW = 6.95;
    if (hasTable) {
      const tbl = padUniformTableRows(sl.tables[0].slice(0, 9));
      if (sl.tables[0].length > 9) console.error(`[PPTX-WARN] Slide ${sl.number} table truncated from ${sl.tables[0].length} to 9 rows.`);
      const pptRows = tbl.map((row, rIdx) =>
        row.map((cell) => ({
          text: sanitizeXmlText(cell),
          options: {
            bold: rIdx === 0, fontSize: rIdx === 0 ? 11.5 : 10.5,
            color: rIdx === 0 ? C.accent1 : C.text1,
            fill: { color: rIdx === 0 ? C.background2 : C.background1 },
            border: { pt: 0.5, color: C.text2 }, valign: "middle",
          },
        }))
      );
      slide.addTable(pptRows, { x: 0.6, y: contentTop, w: leftW, autoPage: false });
    } else {
      const shownCards = cards.slice(0, 4);
      if (cards.length > 4) console.error(`[PPTX-WARN] Slide ${sl.number} split cards truncated from ${cards.length} to 4.`);
      const gap = 0.18;
      const cardH = (contentH - gap * (shownCards.length - 1)) / shownCards.length;
      for (let c = 0; c < shownCards.length; c++) {
        const cy = contentTop + c * (cardH + gap);
        slide.addText(sanitizeXmlText(cleanFallbackText(shownCards[c])), {
          shape: pres.ShapeType.roundRect,
          x: 0.6, y: cy, w: leftW, h: cardH, rectRadius: 0.1,
          fill: { color: C.background2 }, line: { color: C.text2, width: 0.75 },
          fontSize: 13.5, color: C.text1, valign: "middle", margin: [12, 12, 8, 8], fit: "shrink",
        });
      }
    }
    const aspect = sl.visual.aspect || 1.6;
    let imgW = rightW;
    let imgH = imgW / aspect;
    if (imgH > contentH) { imgH = contentH; imgW = imgH * aspect; }
    slide.addImage({
      data: sl.visual.dataUri,
      x: rightX + (rightW - imgW) / 2,
      y: contentTop + (contentH - imgH) / 2,
      w: imgW, h: imgH,
    });
  } else if (hasVisual) {
    const aspect = sl.visual.aspect || 1.75;
    let imgW = 12.1;
    let imgH = imgW / aspect;
    if (imgH > contentH) { imgH = contentH; imgW = imgH * aspect; }
    slide.addImage({
      data: sl.visual.dataUri,
      x: 0.6 + (12.1 - imgW) / 2,
      y: contentTop + (contentH - imgH) / 2,
      w: imgW, h: imgH,
    });
  } else if (hasTable && sl.hammers && sl.hammers.length > 0) {
    slide.addText(sanitizeXmlText(sl.hammers[0]), {
      shape: pres.ShapeType.roundRect,
      x: 0.6, y: contentTop, w: 3.2, h: contentH, rectRadius: 0.12,
      fill: { color: C.background2 }, line: { color: C.accent1, width: 1.25 },
      fontSize: 44, bold: true, color: C.accent1, align: "center", valign: "middle", margin: [10, 10, 10, 10], fit: "shrink",
    });
    const tbl = padUniformTableRows(sl.tables[0].slice(0, 9));
    const pptRows = tbl.map((row, rIdx) =>
      row.map((cell) => ({
        text: sanitizeXmlText(cell),
        options: {
          bold: rIdx === 0, fontSize: rIdx === 0 ? 12 : 11,
          color: rIdx === 0 ? C.accent1 : C.text1,
          fill: { color: rIdx === 0 ? C.background2 : C.background1 },
          border: { pt: 0.5, color: C.text2 }, valign: "middle",
        },
      }))
    );
    slide.addTable(pptRows, { x: 4.05, y: contentTop, w: 8.65, autoPage: false });
  } else if (hasTable) {
    const tbl = padUniformTableRows(sl.tables[0].slice(0, 10));
    if (sl.tables[0].length > 10) console.error(`[PPTX-WARN] Slide ${sl.number} table truncated from ${sl.tables[0].length} to 10 rows.`);
    const pptRows = tbl.map((row, rIdx) =>
      row.map((cell) => ({
        text: sanitizeXmlText(cell),
        options: {
          bold: rIdx === 0, fontSize: rIdx === 0 ? 12.5 : 11.5,
          color: rIdx === 0 ? C.accent1 : C.text1,
          fill: { color: rIdx === 0 ? C.background2 : C.background1 },
          border: { pt: 0.5, color: C.text2 }, valign: "middle",
        },
      }))
    );
    slide.addTable(pptRows, { x: 0.6, y: contentTop, w: 12.1, autoPage: false });
  } else if (sl.hammers && sl.hammers.length > 0 && cards.length <= 3) {
    slide.addText(sanitizeXmlText(sl.hammers[0]), {
      shape: pres.ShapeType.roundRect,
      x: 0.6, y: contentTop, w: 5.2, h: contentH, rectRadius: 0.14,
      fill: { color: C.background2 }, line: { color: C.accent1, width: 1.25 },
      fontSize: 56, bold: true, color: C.accent1, align: "center", valign: "middle", margin: [16, 16, 12, 12], fit: "shrink",
    });
    if (cards.length > 0) {
      const bulletItems = cards.map((txt, idx) => ({
        text: sanitizeXmlText(cleanFallbackText(txt)),
        options: { bullet: true, breakLine: idx < cards.length - 1, paraSpaceAfter: 10 },
      }));
      slide.addText(bulletItems, {
        x: 6.2, y: contentTop + 0.3, w: 6.5, h: contentH - 0.6,
        fontSize: 15, color: C.text1, valign: "top", margin: 0, isTextBox: true, fit: "shrink",
      });
    }
  } else if (cards.length >= 2) {
    const cap = sl.layout === "bento-summary" || sl.role === "summary" ? 14 : 9;
    const shown = cards.slice(0, cap);
    if (cards.length > cap) console.error(`[PPTX-WARN] Slide ${sl.number} cards truncated from ${cards.length} to ${cap}.`);
    const cols = shown.length > 9 ? 4 : (shown.length === 3 || shown.length >= 5 ? 3 : 2);
    const rows = Math.ceil(shown.length / cols);
    const gx = 0.2, gy = 0.18;
    const cw = (12.1 - gx * (cols - 1)) / cols;
    const ch = (contentH - gy * (rows - 1)) / rows;
    for (let idx = 0; idx < shown.length; idx++) {
      const r = Math.floor(idx / cols);
      const c = idx % cols;
      const x = 0.6 + c * (cw + gx);
      const y = contentTop + r * (ch + gy);
      slide.addText(sanitizeXmlText(cleanFallbackText(shown[idx])), {
        shape: pres.ShapeType.roundRect,
        x, y, w: cw, h: ch, rectRadius: 0.08,
        fill: { color: C.background2 }, line: { color: C.text2, width: 0.75 },
        fontSize: shown.length > 6 ? 11.5 : 13.5, color: C.text1, valign: "top", margin: [10, 10, 8, 8], fit: "shrink",
      });
    }
  } else if (sl.blocks && sl.blocks.length > 0) {
    const items = sl.blocks.slice(0, 8).map((b, idx, arr) => ({
      text: sanitizeXmlText(cleanFallbackText(b)),
      options: { bullet: true, breakLine: idx < arr.length - 1, paraSpaceAfter: 10 },
    }));
    slide.addText(items, {
      x: 0.6, y: contentTop, w: 12.1, h: contentH,
      fontSize: 15, color: C.text1, valign: "top", margin: 0, isTextBox: true, fit: "shrink",
    });
  }

  if (sl.sources && sl.sources.length > 0) {
    slide.addText(sanitizeXmlText(sl.sources[0]), {
      x: 5.5, y: 6.72, w: 7.2, h: 0.24,
      fontSize: 9.5, align: "right", color: C.text2, margin: 0, isTextBox: true, fit: "shrink",
    });
  }
}

async function buildPptx(payloadPath, outPath) {
  const payload = JSON.parse(fs.readFileSync(payloadPath, "utf-8"));
  const pres = new PptxGenJS();
  if (payload.stageWidth && payload.stageHeight && (payload.stageWidth !== 1920 || payload.stageHeight !== 1080)) {
    STAGE_W_IN = payload.stageWidth * PX_TO_IN;
    STAGE_H_IN = payload.stageHeight * PX_TO_IN;
    pres.defineLayout({ name: "WS_CUSTOM", width: STAGE_W_IN, height: STAGE_H_IN });
    pres.layout = "WS_CUSTOM";
  } else {
    pres.layout = "LAYOUT_WIDE";
  }
  pres.title = sanitizeXmlText(payload.title || "Strategic Presentation");

  if (payload.mode === "hybrid_dom") {
    pres.theme = {
      headFontFace: "Microsoft YaHei",
      bodyFontFace: "Microsoft YaHei",
    };
    const chromeItems = payload.masterChromeItems || [];
    const hasChromeMaster = chromeItems.length > 0;
    const masterBgColor = payload.hybridMasterBg || "FFFFFF";
    if (hasChromeMaster) {
      pres.defineSlideMaster({
        title: "WS_HYBRID_BLANK",
        background: { color: masterBgColor },
      });
      const masterObjects = [];
      for (const ci of chromeItems) {
        const cr = clampRect((ci.x || 0) * PX_TO_IN, (ci.y || 0) * PX_TO_IN, (ci.w || 1) * PX_TO_IN, (ci.h || 1) * PX_TO_IN, 0.01);
        const { x: cx, y: cy, w: cw, h: ch } = cr;
        if (ci.kind === "image" && ci.dataUri) {
          masterObjects.push({ image: { data: ci.dataUri, x: cx, y: cy, w: cw, h: ch } });
        } else if (ci.kind === "shape" && (ci.fillColor || ci.borderColor)) {
          const rectObj = { x: cx, y: cy, w: cw, h: ch };
          if (ci.fillColor) {
            rectObj.fill = { color: ci.fillColor };
            if (typeof ci.fillAlpha === "number" && ci.fillAlpha < 1) {
              rectObj.fill.transparency = clamp(Math.round((1 - ci.fillAlpha) * 100), 0, 100);
            }
          } else {
            rectObj.fill = { type: "none" };
          }
          if (ci.borderColor && (ci.borderWidthPx || 0) > 0) {
            rectObj.line = { color: ci.borderColor, width: Math.max(0.5, ci.borderWidthPx * PX_TO_PT) };
            if (typeof ci.borderAlpha === "number" && ci.borderAlpha < 1) {
              rectObj.line.transparency = clamp(Math.round((1 - ci.borderAlpha) * 100), 0, 100);
            }
          }
          if ((ci.radiusPx || 0) > 0.5) {
            rectObj.rectRadius = Math.min(Math.min(cw, ch) / 2, ci.radiusPx * PX_TO_IN);
            masterObjects.push({ roundRect: rectObj });
          } else {
            masterObjects.push({ rect: rectObj });
          }
        }
      }
      pres.defineSlideMaster({
        title: "WS_HYBRID_CHROME",
        background: { color: masterBgColor },
        objects: masterObjects,
      });
    }
    for (const sl of payload.slides || []) {
      const slide = hasChromeMaster
        ? pres.addSlide({ masterName: sl.useChromeMaster ? "WS_HYBRID_CHROME" : "WS_HYBRID_BLANK" })
        : pres.addSlide();
      if (sl.notes) slide.addNotes(sanitizeXmlText(sl.notes));
      renderHybridSlide(pres, slide, sl);
    }
    await pres.writeFile({ fileName: outPath });
    return;
  }

  const theme = payload.themeSpec;
  pres.company = xmlSafe(sanitizeXmlText(payload.footerOrg || "Strategic Advisory"));
  pres.theme = {
    headFontFace: theme.headFontFace,
    bodyFontFace: theme.bodyFontFace,
  };

  const C = pres.SchemeColor;

  pres.defineSlideMaster({
    title: "WS_STAGE",
    background: { color: C.background1 },
  });

  pres.defineSlideMaster({
    title: "WS_CONTENT",
    background: { color: C.background1 },
    objects: payload.perSlideFooter ? [] : [
      {
        text: {
          text: sanitizeXmlText(payload.footerOrg || payload.title || ""),
          options: {
            x: 0.6, y: Math.max(0.5, STAGE_H_IN - 0.48), w: Math.max(2.0, STAGE_W_IN - 4.1), h: 0.3,
            fontSize: 9.5, color: C.text2, margin: 0, isTextBox: true,
          },
        },
      },
    ],
    slideNumber: { x: Math.max(2.0, STAGE_W_IN - 1.43), y: Math.max(0.5, STAGE_H_IN - 0.48), w: 0.85, h: 0.3, fontSize: 9.5, color: C.text2 },
  });

  let currentChapter = null;
  let currentSectionTitle = null;
  const seenSections = new Set();

  for (let i = 0; i < payload.slides.length; i++) {
    const sl = payload.slides[i];
    const chap = sanitizeXmlText((sl.chapter || "Main").trim() || "Main") || "Main";
    if (chap !== currentChapter) {
      let secTitle = chap;
      if (seenSections.has(secTitle)) {
        let n = 2;
        while (seenSections.has(`${chap} (${n})`)) n++;
        secTitle = `${chap} (${n})`;
      }
      seenSections.add(secTitle);
      pres.addSection({ title: sanitizeXmlText(secTitle) });
      currentChapter = chap;
      currentSectionTitle = secTitle;
    }

    const isStage = ["cover", "closing", "section"].includes(sl.role) || ["hero", "section-divider"].includes(sl.layout);
    const slide = pres.addSlide({
      masterName: isStage ? "WS_STAGE" : "WS_CONTENT",
      sectionTitle: sanitizeXmlText(currentSectionTitle),
    });

    if (sl.notes) {
      slide.addNotes(sanitizeXmlText(sl.notes));
    }

    if (payload.mode === "dom") {
      renderDomSlide(pres, slide, sl, C, theme, {
        perSlideFooter: Boolean(payload.perSlideFooter),
        isStage,
      });
    } else {
      renderTemplateSlide(pres, slide, sl, C, i, payload.title);
    }
  }

  await pres.writeFile({ fileName: outPath });
}

buildPptx(process.argv[2], process.argv[3]).catch((err) => {
  console.error(err);
  process.exit(1);
});

