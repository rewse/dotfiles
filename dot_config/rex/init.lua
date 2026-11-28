-- Trust the resume command that ~/.agents/hooks/rex-kiro.py reports for Kiro
-- CLI sessions, so a Rex restart reopens the same conversation.
rex.set("resume.trust.kiro", {
  command = { "kiro-cli", "chat", "--resume-id", rex.match.id },
  flags = {
    ["--agent"] = { "keep", values = 1 },
    ["--effort"] = { "keep", values = 1 },
    ["--mode"] = { "keep", values = 1 },
    ["--model"] = { "keep", values = 1 },
    ["--trust-all-tools"] = "keep",
    ["--trust-tools"] = { "keep", values = 1 },
  },
})
