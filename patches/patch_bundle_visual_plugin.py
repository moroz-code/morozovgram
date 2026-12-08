#!/usr/bin/env python3
"""Install and enable the bundled Visual Gifts plugin in NimarkoGram."""
from pathlib import Path
import sys

path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(
    "TMessagesProj/src/main/java/app/nimarkogram/messenger/plugins/PluginsController.java"
)
source = path.read_text(encoding="utf-8")

anchor = """        File file = new File(ApplicationLoader.getFilesDirFixed(), PluginsConstants.PLUGINS);
        this.pluginsDir = file;
        if (!file.exists()) {
            this.pluginsDir.mkdirs();
        }
        List<PluginsEngine> engineSnapshot =
                new ArrayList<>(engines.values());"""
call = "        installBundledVisualGiftsPlugin();\n"
if call not in source:
    if source.count(anchor) != 1:
        raise SystemExit("Cannot uniquely locate PluginsController initialization point")
    source = source.replace(anchor, call + anchor, 1)

method_marker = "    public File getPluginsDir() {"
if "private void installBundledVisualGiftsPlugin()" not in source:
    if source.count(method_marker) != 1:
        raise SystemExit("Cannot uniquely locate PluginsController helper insertion point")
    helper = r'''
    private void installBundledVisualGiftsPlugin() {
        try {
            if (this.pluginsDir == null) {
                return;
            }
            File bundledPlugin = new File(this.pluginsDir, "visual_gifts.py");
            if (!bundledPlugin.isFile()) {
                try (java.io.InputStream input =
                             ApplicationLoader.applicationContext.getAssets().open("visual_gifts.py");
                     java.io.FileOutputStream output =
                             new java.io.FileOutputStream(bundledPlugin)) {
                    byte[] buffer = new byte[8192];
                    int count;
                    while ((count = input.read(buffer)) != -1) {
                        output.write(buffer, 0, count);
                    }
                    output.flush();
                }
            }
            String enabledKey = PREF_PLUGIN_ENABLED_KEY_PREFIX + "visual_gifts";
            if (!this.preferences.contains(enabledKey)) {
                this.preferences.edit().putBoolean(enabledKey, true).apply();
            }
            FileLog.d("Morozovgram: bundled Visual Gifts plugin installed");
        } catch (Throwable error) {
            FileLog.e("Morozovgram: cannot install bundled Visual Gifts plugin", error);
        }
    }

'''
    source = source.replace(method_marker, helper + method_marker, 1)

path.write_text(source, encoding="utf-8")
print("Bundled Visual Gifts plugin installer injected into PluginsController")
