--[[
twocol_table.lua — Pandoc table → tabularx blocks for two-column LaTeX layouts.

Pandoc's LaTeX writer emits tables as `longtable`, which is not supported in
two-column mode ("longtable not in 1-column mode").  This filter rewrites every
Table into a `tabularx` inside an optional `table` float so that the academic
two-column preset can typeset tables at all.

Trade-off (documented in SKILL.md): a `tabularx` block cannot break across
pages, so a table taller than one column overflows instead of continuing on the
next page.  A hard compile failure is replaced by a visible overfull warning.
]]

local function align_name(spec)
  local align = spec and (spec.alignment or spec[1])
  if type(align) == "table" then
    align = align.t or align[1]
  end
  return tostring(align or "AlignDefault")
end

local function align_command(name)
  if name:match("Right") then
    return "\\raggedleft", "r"
  elseif name:match("Center") then
    return "\\centering", "c"
  end
  return "\\raggedright", "l"
end

local function spec_width(spec)
  local w = spec and (spec.width or spec[2])
  if type(w) == "number" and w > 0 then
    return w
  end
  return nil
end

local function col_spec(colspecs)
  local n = #colspecs
  local has_explicit = false
  local raw_weights = {}
  local explicit_sum = 0
  local unset_count = 0

  for i, spec in ipairs(colspecs) do
    local w = spec_width(spec)
    if w then
      has_explicit = true
      raw_weights[i] = w
      explicit_sum = explicit_sum + w
    else
      unset_count = unset_count + 1
    end
  end

  if has_explicit and unset_count > 0 then
    local fallback = explicit_sum < 1 and ((1 - explicit_sum) / unset_count) or (1 / n)
    for i = 1, n do
      if not raw_weights[i] then
        raw_weights[i] = fallback
        explicit_sum = explicit_sum + fallback
      end
    end
  end

  local out = {}
  for i, spec in ipairs(colspecs) do
    local cmd = align_command(align_name(spec))
    if has_explicit and explicit_sum > 0 then
      local factor = raw_weights[i] * (n / explicit_sum)
      out[#out + 1] = string.format(">{\\hsize=%.4f\\hsize%s\\arraybackslash}X", factor, cmd)
    else
      out[#out + 1] = ">{" .. cmd .. "\\arraybackslash}X"
    end
  end
  return table.concat(out)
end

local function render_blocks(blocks)
  if not blocks or #blocks == 0 then
    return ""
  end
  local tex = pandoc.write(pandoc.Pandoc(blocks), "latex")
  return (tex:gsub("^%s+", ""):gsub("%s+$", ""))
end

local function cell_align_letter(cell, fallback_spec)
  local raw = cell and cell.alignment
  if type(raw) == "table" then
    raw = raw.t or raw[1]
  end
  local name = tostring(raw or "")
  if name == "" or name:match("Default") then
    name = align_name(fallback_spec)
  end
  local _, letter = align_command(name)
  return letter
end

local function render_rows(rows, colspecs, out)
  local ncols = #colspecs
  local rowspan_left = {}
  for c = 1, ncols do
    rowspan_left[c] = 0
  end

  for _, row in ipairs(rows or {}) do
    local cells = row.cells or row
    local parts = {}
    local col = 1

    local function consume_covered_columns()
      while col <= ncols and rowspan_left[col] > 0 do
        parts[#parts + 1] = ""
        rowspan_left[col] = rowspan_left[col] - 1
        col = col + 1
      end
    end

    for _, cell in ipairs(cells) do
      consume_covered_columns()
      if col > ncols then
        break
      end
      local rspan = tonumber(cell.row_span or cell[3]) or 1
      local cspan = tonumber(cell.col_span or cell[4]) or 1
      if col + cspan - 1 > ncols then
        cspan = ncols - col + 1
      end
      if rspan > 1 then
        for c = col, col + cspan - 1 do
          rowspan_left[c] = math.max(rowspan_left[c], rspan - 1)
        end
      end
      local content = cell.contents or cell[5] or {}
      local text = render_blocks(content)
      if cspan > 1 then
        local letter = cell_align_letter(cell, colspecs[col])
        parts[#parts + 1] = string.format("\\multicolumn{%d}{%s}{%s}", cspan, letter, text)
      else
        parts[#parts + 1] = text
      end
      col = col + cspan
    end

    while col <= ncols do
      if rowspan_left[col] > 0 then
        rowspan_left[col] = rowspan_left[col] - 1
      end
      parts[#parts + 1] = ""
      col = col + 1
    end

    out[#out + 1] = table.concat(parts, " & ") .. " \\\\"
  end
end

-- Pandoc >= 3 wraps the header/footer in TableHead/TableFoot objects (with a
-- `rows` field), while TableBody.head/body are plain row lists.  Accept both.
local function rows_of(part)
  if part == nil then
    return {}
  end
  if part.rows ~= nil then
    return part.rows
  end
  return part
end

function Table(tbl)
  local specs = tbl.colspecs
  if not specs or #specs == 0 then
    return nil
  end

  local lines = {}
  render_rows(rows_of(tbl.head), specs, lines)
  local head_rows = #lines

  local body = {}
  for _, part in ipairs(tbl.bodies or {}) do
    render_rows(rows_of(part.head), specs, body)
    render_rows(rows_of(part.body), specs, body)
  end
  render_rows(rows_of(tbl.foot), specs, body)

  local caption = tbl.caption and tbl.caption.long
  local has_caption = caption and #caption > 0

  local tab = { "\\begin{tabularx}{\\linewidth}{" .. col_spec(specs) .. "}", "\\toprule" }
  for i = 1, head_rows do
    tab[#tab + 1] = lines[i]
  end
  if head_rows > 0 and #body > 0 then
    tab[#tab + 1] = "\\midrule"
  end
  for _, row in ipairs(body) do
    tab[#tab + 1] = row
  end
  tab[#tab + 1] = "\\bottomrule"
  tab[#tab + 1] = "\\end{tabularx}"

  local block = {}
  if has_caption then
    local short = tbl.caption.short
    local short_tex = short and #short > 0 and ("[" .. render_blocks({ pandoc.Plain(short) }) .. "]") or ""
    block[#block + 1] = "\\begin{table}[htbp]"
    block[#block + 1] = "\\centering"
    block[#block + 1] = "\\caption" .. short_tex .. "{" .. render_blocks(caption) .. "}"
  else
    block[#block + 1] = "\\begin{center}"
  end
  for _, line in ipairs(tab) do
    block[#block + 1] = line
  end
  block[#block + 1] = has_caption and "\\end{table}" or "\\end{center}"

  return pandoc.RawBlock("latex", table.concat(block, "\n") .. "\n")
end
