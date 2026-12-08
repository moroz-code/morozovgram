#!/usr/bin/env python3
"""Route the original Visual Gifts plugin through the paired-device native relay."""
from pathlib import Path
import sys

path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("plugins/visual_gifts.py")
source = path.read_text(encoding="utf-8")

anchor = '            MsgCls = _cls("org.telegram.tgnet.TLRPC$TL_messageService")\n'
marker = '            Relay = _cls("org.telegram.messenger.MorozGiftRelayClient")\n'
if marker not in source:
    if source.count(anchor) != 1:
        raise SystemExit("Visual Gifts _post() insertion point changed")
    replacement = '''            # Morozovgram: send the actual Telegram gift action to the paired
            # installation. The Java relay creates the sender-side local service
            # message after the relay accepts the payload; the receiver reconstructs
            # the same native Telegram action and uses the stock gift renderer.
            Relay = _cls("org.telegram.messenger.MorozGiftRelayClient")
            if Relay is None or int(dialog_id) <= 0:
                return False
            try:
                Relay.sendFromPlugin(int(account), int(dialog_id), action)
                return True
            except Exception:
                return False

''' + anchor
    source = source.replace(anchor, replacement, 1)

path.write_text(source, encoding="utf-8")
compile(source, str(path), "exec")
print("Visual Gifts plugin is wired to the paired native relay")
