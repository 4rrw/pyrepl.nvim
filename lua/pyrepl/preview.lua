local M = {}

local config = require("pyrepl.config")
local core = require("pyrepl.core")
local python = require("pyrepl.python")

local focus_id = "pyrepl_preview"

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

---@param expression string
---@param preview_text string
local function open_preview_float(expression, preview_text)
    local lines = vim.split(preview_text, "\n", { plain = true })
    lines[1] = expression .. ": " .. lines[1]

    vim.lsp.util.open_floating_preview(lines, nil, {
        focus_id = focus_id,
        wrap = false,
        max_width = math.floor(vim.o.columns * 0.8),
        max_height = math.floor(vim.o.lines * 0.6),
    })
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

            local preview_text = result.stdout:gsub("\n$", "")
            open_preview_float(expression, preview_text)
        end)
    )
end

return M
