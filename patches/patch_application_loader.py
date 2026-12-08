from pathlib import Path

path = Path("TMessagesProj/src/main/java/org/telegram/messenger/ApplicationLoader.java")
source = path.read_text()
anchor = "        app.nimarkogram.messenger.diagnostics.CrashDiagnostics.startupCompleted();"
marker = "        MorozGiftRelayClient.startPolling(applicationContext);"
if marker not in source:
    if source.count(anchor) != 1:
        raise SystemExit("ApplicationLoader startup insertion anchor changed")
    source = source.replace(anchor, marker + "\n" + anchor, 1)
    path.write_text(source)
print("Installed Morozovgram paired-gift inbox polling startup hook")
