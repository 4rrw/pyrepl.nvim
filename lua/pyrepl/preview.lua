local M = {}

local config = require("pyrepl.config")
local core = require("pyrepl.core")
local python = require("pyrepl.python")

local focus_id = "pyrepl_preview"
local ns = vim.api.nvim_create_namespace("PyreplPreview")

---@param message string
---@param level integer
local function notify(message, level)
    vim.notify(config.get_message_prefix() .. message, level)
end

---Focus the open preview float, or go back from it, like a second LSP hover.
---@return boolean
local function toggle_open_preview_focus()
    if vim.w[focus_id] then
        vim.cmd.wincmd("p")
        return true
    end

    local preview_win = vim.b.lsp_floating_preview
    local preview_is_open = preview_win
        and vim.api.nvim_win_is_valid(preview_win)
        and vim.w[preview_win][focus_id]
    if preview_is_open then
        vim.api.nvim_set_current_win(preview_win)
        return true
    end

    return false
end

---@class pyrepl.Preview
---@field summary string[][]
---@field content string

---@class pyrepl.PreviewHighlight
---@field line integer
---@field col_start integer
---@field col_end integer
---@field group string

---Lay out summary rows as a key/value table above the value.
---@param preview pyrepl.Preview
---@return string[]
---@return pyrepl.PreviewHighlight[]
local function build_preview_lines(preview)
    local key_width = 0
    for _, row in ipairs(preview.summary) do
        key_width = math.max(key_width, #row[1])
    end
    local key_cell_width = key_width + 2

    local lines = {}
    local highlights = {}
    local column_separator = "│"

    for _, row in ipairs(preview.summary) do
        local key, value = row[1], row[2]
        local key_cell = " " .. key .. string.rep(" ", key_width - #key) .. " "
        local row_index = #lines
        table.insert(lines, key_cell .. column_separator .. " " .. value .. " ")
        table.insert(highlights, {
            line = row_index,
            col_start = 0,
            col_end = #key_cell,
            group = "PyreplPreviewKey",
        })
        table.insert(highlights, {
            line = row_index,
            col_start = #key_cell,
            col_end = #key_cell + #column_separator,
            group = "PyreplPreviewBorder",
        })
    end

    local content_lines = {}
    for _, content_line in ipairs(vim.split(preview.content, "\n", { plain = true })) do
        table.insert(content_lines, " " .. content_line .. " ")
    end

    local widest_line = 0
    for _, line in ipairs(vim.list_extend(vim.list_slice(lines), content_lines)) do
        widest_line = math.max(widest_line, vim.fn.strdisplaywidth(line))
    end

    local remaining_width = math.max(0, widest_line - key_cell_width - 1)
    local separator = string.rep("─", key_cell_width)
        .. "┴"
        .. string.rep("─", remaining_width)
    table.insert(highlights, {
        line = #lines,
        col_start = 0,
        col_end = #separator,
        group = "PyreplPreviewBorder",
    })
    table.insert(lines, separator)

    return vim.list_extend(lines, content_lines), highlights
end

---@param expression string
---@param preview pyrepl.Preview
local function open_preview_float(expression, preview)
    local lines, highlights = build_preview_lines(preview)

    local buf, win = vim.lsp.util.open_floating_preview(lines, nil, {
        focus_id = focus_id,
        wrap = false,
        border = "rounded",
        title = " " .. expression .. " ",
        max_width = math.floor(vim.o.columns * 0.8),
        max_height = math.floor(vim.o.lines * 0.6),
    })

    vim.wo[win].winhl =
        "NormalFloat:PyreplPreviewNormal,FloatBorder:PyreplPreviewBorder,FloatTitle:PyreplPreviewTitle"

    for _, highlight in ipairs(highlights) do
        vim.api.nvim_buf_set_extmark(buf, ns, highlight.line, highlight.col_start, {
            end_col = highlight.col_end,
            hl_group = highlight.group,
        })
    end
end

---Show the value of an expression from the REPL kernel in a floating window.
---Uses the expression under the cursor when none is given.
---@param expression? string
function M.preview(expression)
    if toggle_open_preview_focus() then
        return
    end

    local connection_file = core.get_connection_file()
    if not connection_file then
        notify("REPL is not running", vim.log.levels.WARN)
        return
    end

    if not expression or expression == "" then
        expression = vim.fn.expand("<cexpr>")
    end
    if expression == "" then
        notify("no expression under cursor", vim.log.levels.WARN)
        return
    end

    local cmd = {
        python.get_python_path(),
        python.get_preview_path(),
        connection_file,
        expression,
    }

    vim.system(
        cmd,
        { text = true },
        vim.schedule_wrap(function(result)
            if result.code ~= 0 then
                notify(vim.trim(result.stderr or ""), vim.log.levels.ERROR)
                return
            end

            open_preview_float(expression, vim.json.decode(result.stdout))
        end)
    )
end

return M
