-- Trust the resume command that ~/.agents/hooks/rex-kiro.py reports for Kiro
-- CLI sessions, so a Rex restart reopens the same conversation. Rex checks the
-- flags kiro-cli was started with, so the flags that pick a session are listed
-- as dropped; a resumed session was itself started with --resume-id.
rex.set("resume.trust.kiro", {
  command = { "kiro-cli", "chat", "--resume-id", rex.match.id },
  flags = {
    ["--agent"] = { "keep", values = 1 },
    ["--effort"] = { "keep", values = 1 },
    ["--mode"] = { "keep", values = 1 },
    ["--model"] = { "keep", values = 1 },
    ["--resume"] = "drop",
    ["--resume-id"] = { "drop", values = 1 },
    ["--resume-picker"] = "drop",
    ["--trust-all-tools"] = "keep",
    ["--trust-tools"] = { "keep", values = 1 },
    ["-a"] = "keep",
    ["-r"] = "drop",
  },
})

-- Kiro CLI enables the kitty keyboard protocol but drops its encoding of
-- Shift+Space (CSI 32;2u), so typing a space while Shift is held does nothing.
-- Type a literal space instead.
-- https://github.com/kirodotdev/Kiro/issues/11002
rex.bind("shift+space", function()
  rex.block.call("com.superlogical.terminal", "write", { data = " " })
  return true
end)

-- Kiro CLI also drops the super modifier from kitty keyboard protocol
-- encodings (Cmd+C arrives as CSI 99;9u), so a Cmd shortcut that reaches the
-- terminal types its letter. A binding here overrides the Edit menu's
-- shortcut, so bind the Edit menu keys to the pane actions they perform, and
-- swallow the Cmd+letter keys that neither the menus nor Rex's default
-- shortcuts use. Cmd+X and Cmd+Z have nothing to cut or undo in a terminal.
-- https://github.com/kirodotdev/Kiro/issues/11745
rex.bind("cmd+a", "pane.select_all")
rex.bind("cmd+c", "pane.copy")
rex.bind("cmd+v", "pane.paste")
for _, letter in ipairs({ "b", "e", "i", "j", "l", "o", "s", "u", "x", "z" }) do
  rex.bind("cmd+" .. letter, function()
    return true
  end)
end

-- Palette actions that forward this Mac's 1Password SSH agent to the focused
-- session. Rex for Mac runs actions on this Mac even when the session is on
-- another host, so the agent forwarded is this Mac's and its approval prompts
-- appear here. The helpers are global so tests can call them through rex do.
rex_ssh_agent = {}

local home = os.getenv("HOME")
-- Rex Server's PATH may not include its own CLI.
local REX = home
  .. "/Library/Application Support/com.superlogical.rex/RexServer/Versions/Current/Rex Server.app/Contents/MacOS/rex"
local AGENT_SOCK = home .. "/Library/Group Containers/2BUA8C4S2C.com.1password/t/agent.sock"

-- Returns the argv of a rex command aimed at the server that owns ctx's
-- session. ctx.server is absent for a session on this Mac.
local function rex_argv(ctx, ...)
  local argv = { REX }
  if ctx.server then
    table.insert(argv, "-S")
    table.insert(argv, ctx.server)
  end
  for _, arg in ipairs({ ... }) do
    table.insert(argv, arg)
  end
  return argv
end

function rex_ssh_agent.forward_argv(ctx)
  return rex_argv(ctx, "forward", "ssh-agent", "-s", ctx.session_id, "--agent", AGENT_SOCK)
end

function rex_ssh_agent.list_argv(ctx)
  return rex_argv(ctx, "forward", "ls", "-s", ctx.session_id, "--json")
end

function rex_ssh_agent.close_argv(ctx, ids)
  local argv = rex_argv(ctx, "forward", "close", "-s", ctx.session_id)
  for _, id in ipairs(ids) do
    table.insert(argv, id)
  end
  return argv
end

-- Returns the block IDs of the forwards in a `rex forward ls --json` listing
-- that lead to the 1Password agent.
function rex_ssh_agent.forwards_to_close(listing)
  local ids = {}
  for _, forward in ipairs(listing.forwards or {}) do
    if forward.connect == AGENT_SOCK then
      table.insert(ids, forward.block_id)
    end
  end
  return ids
end

-- Returns whether a `rex forward ls --json` listing holds an active forward
-- of the 1Password agent.
function rex_ssh_agent.forward_active(listing)
  for _, forward in ipairs(listing.forwards or {}) do
    if forward.connect == AGENT_SOCK and forward.state == "active" then
      return true
    end
  end
  return false
end

-- Starts argv detached, because Rex stops the commands an action started once
-- it returns and the forward lasts only while its command runs. Then waits up
-- to 5 seconds for is_active() to report the forward, and returns "active",
-- or "pending" when it never does. A command that exits meanwhile, as
-- rex forward ssh-agent does when the server is unreachable, is an error.
function rex_ssh_agent.start_forward(argv, is_active)
  local handle, err = rex.exec.start(argv, { detach = true })
  if not handle then
    error("rex forward ssh-agent did not start: " .. err, 0)
  end
  for _ = 1, 5 do
    -- The config has no rex.sleep, so waiting on the command paces the loop.
    local result = handle:wait(1)
    if result then
      error("rex forward ssh-agent exited: " .. result.stderr, 0)
    end
    if is_active() then
      return "active"
    end
  end
  return "pending"
end

-- Returns the argv that shows message as a macOS notification. Rex offers
-- actions no way to show a message, and a palette action or key otherwise
-- gives no sign that it worked. The message is passed in argv so it needs no
-- AppleScript quoting.
function rex_ssh_agent.notify_argv(message)
  return {
    "/usr/bin/osascript",
    "-e", "on run argv",
    "-e", 'display notification (item 1 of argv) with title "Rex SSH Agent"',
    "-e", "end run",
    "--", message,
  }
end

local function notify(message)
  rex.exec(rex_ssh_agent.notify_argv(message), { timeout = 5 })
end

-- Runs fn(ctx), shows the message it returns, and shows its error instead
-- when it fails.
local function run_with_notice(fn)
  return function(ctx)
    local ok, result = pcall(fn, ctx)
    if not ok then
      local message = tostring(result)
      notify(message)
      error(message, 0)
    end
    notify(result)
  end
end

local function target(ctx)
  return ctx.server or "this Mac"
end

rex.action({
  name = "forward_ssh_agent",
  title = "Forward SSH Agent to This Session",
  category = "SSH",
  run = run_with_notice(function(ctx)
    local state = rex_ssh_agent.start_forward(rex_ssh_agent.forward_argv(ctx), function()
      local listed = rex.exec(rex_ssh_agent.list_argv(ctx), { timeout = 5 })
      if not listed or not listed.ok then
        return false
      end
      local listing = rex.json.decode(listed.stdout)
      return listing ~= nil and rex_ssh_agent.forward_active(listing)
    end)
    if state == "pending" then
      return "Started forwarding the SSH agent to " .. target(ctx) .. ", but it is not active yet"
    end
    return "Forwarding the SSH agent to " .. target(ctx)
  end),
})

rex.action({
  name = "stop_ssh_agent_forward",
  title = "Stop SSH Agent Forward",
  category = "SSH",
  run = run_with_notice(function(ctx)
    local listed, err = rex.exec(rex_ssh_agent.list_argv(ctx), { timeout = 10 })
    if not listed or not listed.ok then
      error("rex forward ls failed: " .. (err or listed.stderr), 0)
    end
    local ids = rex_ssh_agent.forwards_to_close(rex.json.decode(listed.stdout))
    if #ids == 0 then
      return "No SSH agent forward to stop on " .. target(ctx)
    end
    local closed, close_err = rex.exec(rex_ssh_agent.close_argv(ctx, ids), { timeout = 10 })
    if not closed or not closed.ok then
      error("rex forward close failed: " .. (close_err or closed.stderr), 0)
    end
    return "Stopped the SSH agent forward to " .. target(ctx)
  end),
})

rex.bind("shift+cmd+a", "forward_ssh_agent")
