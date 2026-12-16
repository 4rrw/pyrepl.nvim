local M = {}

local config = require("pyrepl.config")
local core = require("pyrepl.core")
local debugger = require("pyrepl.debug")
local image = require("pyrepl.image")
local jupytext = require("pyrepl.jupytext")
local preview = require("pyrepl.preview")
local python = require("pyrepl.python")
local send = require("pyrepl.send")

local group = vim.api.nvim_create_augroup("Pyrepl", { clear = true })

function M.open_repl()
    python.ensure_dependencies(function()
        core.open_repl()
    end)
end

function M.hide_repl()
    core.hide_repl()
end

function M.close_repl()
    core.close_repl()
end

function M.toggle_repl()
    core.toggle_repl()
end

function M.toggle_repl_focus()
    core.toggle_repl_focus()
end

function M.open_image_history()
    image.open_image_history()
end

function M.export_to_notebook()
    jupytext.export_to_notebook(0)
end

function M.convert_to_python()
    jupytext.convert_to_python(0)
end

---Feed a package installation command for the given tool to the command line.
---@param tool string
function M.install_packages(tool)
    python.install_packages(tool)
end

---Change mode to normal and send last visual range to REPL.
function M.send_visual()
    local chan = core.get_chan()
    if chan then
        -- update visual selection marks by changing mode to normal
        vim.api.nvim_feedkeys(
            vim.api.nvim_replace_termcodes("<Esc>", true, false, true),
            "n",
            false
        )
        -- schedule to ensure marks are updated
        vim.schedule(function()
            send.send_visual(0, chan)
            core.scroll_repl()
        end)
    end
end

function M.send_buffer()
    local chan = core.get_chan()
    if chan then
        send.send_buffer(0, chan)
        core.scroll_repl()
    end
end

function M.send_cell()
    local chan = core.get_chan()
    if chan then
        local idx = vim.api.nvim_win_get_cursor(0)[1]
        send.send_cell(0, chan, idx, config.get_cell_pattern())
        core.scroll_repl()
    end
end

---Show the value of an expression in a floating window.
---Uses the expression under the cursor when none is given.
---@param expression? string
function M.preview(expression)
    preview.preview(expression)
end

---Attach nvim-dap to the REPL kernel if needed and send the cell around the cursor.
function M.debug_cell()
    debugger.attach(M.send_cell)
end

function M.step_cell_forward()
    send.step_cell_forward(0)
end

function M.step_cell_backward()
    send.step_cell_backward(0)
end

local function prompt_install_packages()
    vim.api.nvim_feedkeys(":PyreplInstall ", "n", false)
end

local function set_default_keymaps()
    local keymaps = {
        { "n", "<leader>jo", M.open_repl, "Open REPL" },
        { "n", "<leader>jh", M.hide_repl, "Hide REPL" },
        { "n", "<leader>jc", M.close_repl, "Close REPL" },
        { "n", "<leader>jt", M.toggle_repl, "Toggle REPL" },
        { "n", "<leader>ji", M.open_image_history, "Open image history" },
        { { "n", "t" }, "<C-j>", M.toggle_repl_focus, "Toggle REPL focus" },
        { "n", "<leader>jb", M.send_buffer, "Send buffer to REPL" },
        { "n", "<leader>jl", M.send_cell, "Send cell to REPL" },
        { "v", "<leader>jv", M.send_visual, "Send selection to REPL" },
        { "n", "<leader>jw", M.preview, "Preview variable" },
        { "n", "<leader>jd", M.debug_cell, "Debug cell" },
        { "n", "<leader>jp", M.step_cell_backward, "Step cell backward" },
        { "n", "<leader>jn", M.step_cell_forward, "Step cell forward" },
        { "n", "<leader>je", M.export_to_notebook, "Export to notebook" },
        { "n", "<leader>js", prompt_install_packages, "Install REPL packages" },
    }

    for _, keymap in ipairs(keymaps) do
        local mode, lhs, callback, description = unpack(keymap)
        vim.keymap.set(mode, lhs, callback, { desc = description, silent = true })
    end
end

---@param opts? pyrepl.ConfigOpts
---@return table
function M.setup(opts)
    config.update_state(opts)
    python.load_console_completions(true)

    -- define plugin commands
    vim.api.nvim_create_user_command("PyreplOpen", function(o)
        if o.bang then
            M.open_repl()
        else
            M.open_repl(o.fargs)
        end
    end, { nargs = "*", bang = true, complete = python.get_console_completions })

    vim.api.nvim_create_user_command("PyreplHide", function()
        M.hide_repl()
    end, { nargs = 0 })

    vim.api.nvim_create_user_command("PyreplClose", function()
        M.close_repl()
    end, { nargs = 0 })

    vim.api.nvim_create_user_command("PyreplToggle", function()
        M.toggle_repl()
    end, { nargs = 0 })

    vim.api.nvim_create_user_command("PyreplToggleFocus", function()
        M.toggle_repl_focus()
    end, { nargs = 0 })

    vim.api.nvim_create_user_command("PyreplOpenImageHistory", function()
        M.open_image_history()
    end, { nargs = 0 })

    vim.api.nvim_create_user_command("PyreplSendVisual", function()
        M.send_visual()
    end, { nargs = 0, range = true })

    vim.api.nvim_create_user_command("PyreplSendBuffer", function()
        M.send_buffer()
    end, { nargs = 0 })

    vim.api.nvim_create_user_command("PyreplSendCell", function()
        M.send_cell()
    end, { nargs = 0 })

    vim.api.nvim_create_user_command("PyreplDebugCell", function()
        M.debug_cell()
    end, { nargs = 0 })

    vim.api.nvim_create_user_command("PyreplPreview", function(o)
        M.preview(o.args)
    end, { nargs = "?" })

    vim.api.nvim_create_user_command("PyreplStepCellBackward", function()
        M.step_cell_backward()
    end, { nargs = 0 })

    vim.api.nvim_create_user_command("PyreplStepCellForward", function()
        M.step_cell_forward()
    end, { nargs = 0 })

    vim.api.nvim_create_user_command("PyreplExport", function()
        M.export_to_notebook()
    end, { nargs = 0 })

    vim.api.nvim_create_user_command("PyreplConvert", function()
        M.convert_to_python()
    end, { nargs = 0 })

    vim.api.nvim_create_user_command("PyreplInstall", function(o)
        M.install_packages(o.args)
    end, { nargs = 1, complete = python.get_tool_completions })

    -- define default highlight groups
    local hl_links = {
        PyreplImageBorder = "FloatBorder",
        PyreplImageTitle = "FloatTitle",
        PyreplImageNormal = "NormalFloat",
        PyreplPreviewBorder = "FloatBorder",
        PyreplPreviewTitle = "FloatTitle",
        PyreplPreviewNormal = "NormalFloat",
        PyreplPreviewKey = "Identifier",
    }

    for name, link in pairs(hl_links) do
        if vim.tbl_isempty(vim.api.nvim_get_hl(0, { name = name })) then
            vim.api.nvim_set_hl(0, name, { link = link })
        end
    end

    if config.get_state().default_keymaps then
        set_default_keymaps()
    end

    -- setup jupytext hook
    if config.get_state().jupytext_hook and vim.fn.executable("jupytext") == 1 then
        vim.api.nvim_clear_autocmds({
            event = "BufReadPost",
            group = group,
            pattern = "*.ipynb",
        })

        vim.api.nvim_create_autocmd("BufReadPost", {
            group = group,
            pattern = "*.ipynb",
            callback = vim.schedule_wrap(M.convert_to_python),
        })
    end

    return M
end

return M
