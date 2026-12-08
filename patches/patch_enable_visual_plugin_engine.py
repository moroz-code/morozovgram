from pathlib import Path

path = Path("TMessagesProj/src/main/java/app/nimarkogram/messenger/AppConfig.java")
source = path.read_text()
old = 'public static boolean pluginsEngine = getPreferences().getBoolean("pluginsEngine", false);'
new = 'public static boolean pluginsEngine = getPreferences().getBoolean("pluginsEngine", true);'
if old in source:
    source = source.replace(old, new, 1)
elif new not in source:
    raise SystemExit("Could not find AppConfig.pluginsEngine default")
path.write_text(source)
print("Enabled the bundled plugin engine by default for fresh Morozovgram installs")
