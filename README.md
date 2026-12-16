# pyrepl.nvim

Python REPL inside Neovim powered by Jupyter console!

<img width="1773" height="1096" alt="image" src="https://github.com/user-attachments/assets/e0c4a998-4378-4f23-a155-bde996466e1c" />

## Requirements

- Neovim 0.11+
- Python 3.10+

## Preface

This plugin aims to provide a sensible workflow for working with Python REPL.

Features `pyrepl.nvim` currently provides:

- Hook to convert a notebook to a Python script, command to convert a Python script to a notebook;
- Command to install required Python packages in a configured Python environment;
- UI commands to integrate `jupyter-console` in Neovim: open, close, toggle, etc;
- Commands to send code from Neovim buffers to an open REPL: send visual, configurable block and buffer;
- Hook to display all images in a Neovim floating window;
- Console theme integration: syntax, matched brackets, prompt and autocomplete colors;
- QoL commands: jupytext cell navigation, toggling REPL focus in insert mode for fast testing.

## Quickstart

Minimal `vim.pack` setup with the default config and example keymaps:

```lua
vim.pack.add({
  "https://github.com/dangooddd/pyrepl.nvim",
  "https://github.com/nvim-treesitter/nvim-treesitter",
}, {
  confirm = false,
  load = true,
})

local pyrepl = require("pyrepl")

-- default config
pyrepl.setup({
  split_horizontal = false,
  split_ratio = 0.5,
  style = "default",
  -- generate jupyter-console theme from neovim theme
  style_integration = true,
  image_max_history = 10,
  image_width_ratio = 0.5,
  image_height_ratio = 0.5,
  -- built-in provider, works best for ghostty and kitty
  -- for other terminals use "image" provider
  image_provider = "placeholders",
  -- by default: fenced code blocks in markdown and quarto, `# %%` elsewhere
  -- set a Lua pattern, or a function that returns one, to change it
  cell_pattern = nil,
  python_path = "python",
  preferred_kernel = "python3",
  -- automatically prompt to convert notebook files into python scripts
  jupytext_hook = true,
  -- auto-install missing runtime packages on `:PyreplOpen`
  -- set to "pip" or "uv" to enable; false to disable
  auto_install = false,
  -- set the keymaps below for you, with descriptions
  default_keymaps = false,
  -- run cells sent from a file as lines of that file (breakpoints, tracebacks)
  map_cells_to_file = true,
})

-- repl ui-related commands
vim.keymap.set("n", "<leader>jo", pyrepl.open_repl)
vim.keymap.set("n", "<leader>jh", pyrepl.hide_repl)
vim.keymap.set("n", "<leader>jc", pyrepl.close_repl)
vim.keymap.set("n", "<leader>jt", pyrepl.toggle_repl)
vim.keymap.set("n", "<leader>ji", pyrepl.open_image_history)
vim.keymap.set({ "n", "t" }, "<C-j>", pyrepl.toggle_repl_focus)

-- send commands
vim.keymap.set("n", "<leader>jb", pyrepl.send_buffer)
vim.keymap.set("n", "<leader>jl", pyrepl.send_cell)
vim.keymap.set("v", "<leader>jv", pyrepl.send_visual)

-- show the value of the variable under the cursor
vim.keymap.set("n", "<leader>jw", pyrepl.preview)

-- debug the cell around the cursor with nvim-dap
vim.keymap.set("n", "<leader>jd", pyrepl.debug_cell)

-- QoL commands
vim.keymap.set("n", "<leader>jp", pyrepl.step_cell_backward)
vim.keymap.set("n", "<leader>jn", pyrepl.step_cell_forward)
vim.keymap.set("n", "<leader>je", pyrepl.export_to_notebook)
vim.keymap.set("n", "<leader>js", ":PyreplInstall")
```

Then install REPL runtime packages with `uv` or `pip` directly from Neovim:

```
:PyreplInstall pip
:PyreplInstall uv
```

Alternatively, enable `auto_install` to have pyrepl silently install missing packages
on `:PyreplOpen`:

```lua
require("pyrepl").setup({ auto_install = "uv" }) -- or "pip"
```

To use jupytext integration, make sure jupytext is available in Neovim:

```bash
# pipx install jupytext
uv tool install jupytext
```

For Mason users:

```
:MasonInstall jupytext
```

## Demo

https://github.com/user-attachments/assets/233494d7-c02b-4320-b3c9-f6dfef096fc0

## Tips & Tricks

### Advanced console usage

Pyrepl supports all features of `jupyter-console`, as it is a wrapper around it.
You can pass any flags supported by `jupyter-console` to pyrepl with the user command:

```
:PyreplOpen {args}
:PyreplOpen! forcefully prompts you to choose from local kernels, ignoring args
```

or from Lua:

```lua
-- pass nil instead of a table to achieve PyreplOpen! behavior: require("pyrepl").open_repl()
-- args is a `vim.system`-style list: { "--kernel", "python3" }
require("pyrepl").open_repl(args)
```

For example, you can open remote kernel like this:

```
:PyreplOpen --existing /path/to/connection/file.json --ssh user@remote --sshkey ~/.ssh/id_example
```

You will also get completions for `jupyter-console` CLI arguments.

### Image display

Use `placeholders` provider for [ghostty](https://github.com/ghostty-org/ghostty) and [kitty](https://github.com/kovidgoyal/kitty) terminals.
This allows image display in hard cases (for example, when Neovim is started in nested `ssh`, `tmux`, and `docker`).

For other terminals, change provider to `image` - [image.nvim](https://github.com/3rd/image.nvim) will be used to display images.
For example, to display images in a terminal with `sixel` protocol support:

```lua
vim.pack.add({
  "https://github.com/dangooddd/pyrepl.nvim",
  "https://github.com/nvim-treesitter/nvim-treesitter",
  "https://github.com/3rd/image.nvim",
}, {
  confirm = false,
  load = true,
})

require("image").setup({ backend = "sixel" })
require("pyrepl").setup({ image_provider = "image" })
```

### Use a dedicated Python environment for runtime packages

By default, pyrepl.nvim uses `python` executable (`python_path = "python"`).
If Neovim is started inside a venv, that venv will be used.

You can also install all required packages once in a dedicated Python interpreter and then point to it via `python_path`:

```bash
uv venv ~/.venv_nvim
source ~/.venv_nvim/bin/activate
uv pip install pynvim jupyter-console ipykernel
uv pip install pillow cairosvg # optional, for jpg and svg support
```

Then, in `init.lua`:

```lua
require("pyrepl").setup({ python_path = "~/.venv_nvim/bin/python" })
```

To use an arbitrary kernel in that case, you need to install it globally:

```bash
# from kernel virtual environment
python -m ipykernel install --user --name {kernel_name}
```

### Use a built-in Pygments style

If you do not want pyrepl.nvim to derive REPL colors from your Neovim theme, pick a built-in Pygments style instead:

```lua
require("pyrepl").setup({
  style_integration = false,
  style = "default", -- or another Pygments style, e.g. "gruvbox-dark"
})
```

### Send cell and move forward

Combine `send` and `step` commands:

```lua
vim.keymap.set("n", "<leader>jl", function()
  vim.cmd("PyreplSendCell")
  vim.cmd("PyreplStepCellForward")
end)
```

### Advanced cell pattern options

By default, cells are fenced code blocks in markdown and quarto buffers, and
`# %%` (or `#%%`) comments in other buffers.
You can use a function in place of `cell_pattern` config option.
Example that also treats code blocks in R Markdown as cells:

```lua
require("pyrepl").setup({
  cell_pattern = function()
      if vim.tbl_contains({ "markdown", "quarto", "rmd" }, vim.bo.filetype) then
          return "^```.*$"
      end
      return "^#%s*%%%%.*$"
  end,
})
```

### Debug cells with nvim-dap

pyrepl runs each cell that you send from a file as lines of that file.
Thus breakpoints that [nvim-dap](https://github.com/mfussenegger/nvim-dap) sets in the file work, and tracebacks show the file and the line.

1. Set a breakpoint in the file, for example with `:DapToggleBreakpoint`.
2. Run `:PyreplDebugCell` in the cell that calls the code.
   pyrepl starts `debugpy` in the kernel, attaches nvim-dap and sends the cell.
3. Step through the code with nvim-dap.

While nvim-dap is attached, all sends stop at breakpoints.
`dap.terminate()` only detaches nvim-dap. The kernel keeps its variables.
You do not need to install `debugpy`, because it comes with `ipykernel`.

Limits:

- Code that you type in the REPL and cells with top-level `await` do not stop at breakpoints.
- If you add lines above a function after you send it, send it again.
- While the kernel is paused, `:PyreplPreview` waits for it. Use nvim-dap to see values.

Set `map_cells_to_file = false` to send cells to the REPL without changes.

## Commands and API

Commands:

- `:PyreplOpen {args}` - open the REPL with given args, use `:PyreplOpen!` to pick kernel interactively;
- `:PyreplHide` - hide the REPL window (kernel stays alive);
- `:PyreplClose` - close the REPL and shut down the kernel;
- `:PyreplToggle` - toggle REPL between hidden and opened state;
- `:PyreplToggleFocus` - focus REPL in terminal mode or switch back to previous window;
- `:PyreplSendVisual` - send the last visual selection;
- `:PyreplSendBuffer` - send the entire buffer;
- `:PyreplSendCell` - send the cell around the cursor (cells are separated by `cell_pattern`);
- `:PyreplDebugCell` - attach nvim-dap to the kernel if necessary and send the cell around the cursor, see [Debug cells with nvim-dap](#debug-cells-with-nvim-dap);
- `:PyreplPreview [expr]` - show the value of `expr` (or the variable under the cursor) in a floating window, run it again to focus the window;
- `:PyreplStepCellForward` - move cursor to the start of the next cell separated by `cell_pattern`;
- `:PyreplStepCellBackward` - move cursor to the start of the previous cell separated by `cell_pattern`;
- `:PyreplOpenImageHistory` - open the image manager; use `j`/`h` for previous, `k`/`l` for next, `dd` to delete, `q` or `<Esc>` to close;
- `:PyreplExport` - export current buffer to notebook (`jupytext` should be installed);
- `:PyreplConvert` - prompt to convert current notebook buffer to Python (`jupytext` should be installed);
- `:PyreplInstall {tool}` - install required packages into `python_path` (with `pip` or `uv` tool).

Highlight groups:

- `PyreplImageBorder` (link to `FloatBorder` by default);
- `PyreplImageTitle` (link to `FloatTitle` by default);
- `PyreplImageNormal` (link to `NormalFloat` by default);
- `PyreplPreviewBorder` (link to `FloatBorder` by default), also used for the table lines in the preview;
- `PyreplPreviewTitle` (link to `FloatTitle` by default);
- `PyreplPreviewNormal` (link to `NormalFloat` by default);
- `PyreplPreviewKey` (link to `Identifier` by default), used for row names such as `Type` and `Shape`.

Lua API:

```lua
require("pyrepl").setup(opts)
require("pyrepl").open_repl([args])
require("pyrepl").hide_repl()
require("pyrepl").close_repl()
require("pyrepl").toggle_repl()
require("pyrepl").toggle_repl_focus()
require("pyrepl").send_visual()
require("pyrepl").send_buffer()
require("pyrepl").send_cell()
require("pyrepl").preview([expr])
require("pyrepl").debug_cell()
require("pyrepl").step_cell_forward()
require("pyrepl").step_cell_backward()
require("pyrepl").open_image_history()
require("pyrepl").export_to_notebook()
require("pyrepl").convert_to_python()
require("pyrepl").install_packages(tool)
```

## Thanks

- [molten.nvim](https://github.com/benlubas/molten-nvim)
- [pyrola.nvim](https://github.com/matarina/pyrola.nvim)
- [iron.nvim](https://github.com/Vigemus/iron.nvim)
