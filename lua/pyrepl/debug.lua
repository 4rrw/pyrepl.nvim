local M = {}

local config = require("pyrepl.config")
local core = require("pyrepl.core")

---Make "terminate" detach, because debugpy would kill the kernel and its variables.
---@param session dap.Session
local function detach_on_terminate(session)
    session.capabilities.supportsTerminateRequest = false
    local disconnect = session.disconnect
    function session:disconnect(_, on_done)
        disconnect(self, { terminateDebuggee = false }, on_done)
    end
end

---Attach nvim-dap to debugpy in the REPL kernel, then call `on_attached`.
---@param on_attached fun()
function M.attach(on_attached)
    local has_dap, dap = pcall(require, "dap")
    if not has_dap then
        local message = config.get_message_prefix() .. "debugging needs nvim-dap"
        vim.notify(message, vim.log.levels.ERROR)
        return
    end

    local session = dap.session()
    if session and session.config.type == "pyrepl" then
        on_attached()
        return
    end

    core.request_kernel({ "debug-port" }, function(output)
        dap.adapters.pyrepl = { type = "server", host = "127.0.0.1", port = tonumber(output) }
        dap.listeners.after.initialize.pyrepl = function(attached_session)
            if attached_session.config.type == "pyrepl" then
                detach_on_terminate(attached_session)
            end
        end
        dap.listeners.after.configurationDone.pyrepl = function(attached_session)
            if attached_session.config.type == "pyrepl" then
                on_attached()
                return true
            end
        end
        dap.run({ type = "pyrepl", request = "attach", name = "pyrepl" })
    end)
end

return M
