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
