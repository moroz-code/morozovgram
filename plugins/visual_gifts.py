# -*- coding: utf-8 -*-
__id__ = "visual_gifts"
__name__ = "Visual Gifts"
__description__ = "Вкладка visual: локальная отправка подарков и NFT без списания звёзд."
__version__ = "1.0.3"
__author__ = "@tginviolable"
__icon__ = "SvoZov77/14"
__app_version__ = ">=11.12.0"
__host__ = "NimarkoGram"
__sdk_version__ = ">=1.0"

import time
from java import dynamic_proxy, jclass
from java.util import ArrayList
from org.telegram.tgnet import TLRPC
from org.telegram.messenger import (
    UserConfig, MessagesController, MessagesStorage,
    MessageObject, ApplicationLoader, AndroidUtilities,
    NotificationCenter,
)

from base_plugin import BasePlugin, MethodHook
from android_utils import run_on_ui_thread
from ui.bulletin import BulletinHelper
from client_utils import get_last_fragment
from hook_utils import find_class


VISUAL_TAB_ID = 1700949999
FLAG_OUT = 2
FLAG_FROM_ID = 256

GIFT_SHEET = "org.telegram.ui.Gifts.GiftSheet"
TABS_FACTORY = "org.telegram.ui.Gifts.GiftSheet$Tabs$Factory"
SEND_GIFT_SHEET = "org.telegram.ui.Gifts.SendGiftSheet"
STAR_GIFT_SHEET = "org.telegram.ui.Stars.StarGiftSheet"
STARS_CTRL = "org.telegram.ui.Stars.StarsController"
LAUNCH_ACTIVITY = "org.telegram.ui.LaunchActivity"
CONNECTIONS = "org.telegram.tgnet.ConnectionsManager"
NOTIF_CTRL = "org.telegram.messenger.NotificationsController"

_BAD_MSG = (
    "осталось", "remaining", "именем отправителя", "with sender",
    "аноним", "anonymous", "скрыть", "hide sender", "send anonymously",
    "от кого", "from whom", "продано", "sold", "преимуществ",
    "уникальных", "для получения", "visual", "оригинал",
)

_pending_dialog = 0
_pending_dialog_ts = 0.0


def _cls(name):
    try:
        c = find_class(name)
        if c is not None:
            return c
    except Exception:
        pass
    try:
        return jclass(name)
    except Exception:
        return None


def _run_ui(fn, delay=0):
    try:
        r = dynamic_proxy(jclass("java.lang.Runnable"))(type("R", (), {"run": lambda s: fn()})())
        if delay > 0:
            AndroidUtilities.runOnUIThread(r, delay)
        else:
            AndroidUtilities.runOnUIThread(r)
    except Exception:
        try:
            run_on_ui_thread(fn)
        except Exception:
            pass


def _is_gift(obj):
    if obj is None:
        return False
    try:
        n = str(obj.getClass().getName())
    except Exception:
        return False
    for b in ("Action", "Sheet", "Controller", "Fragment", "Message", "GiftSheet", "Saved"):
        if b in n and "TL_starGift" not in n and "StarGift" not in n:
            return False
    for g in ("TL_starGift", "TL_stars$TL_starGift", "tl.TL_stars$StarGift",
              "tl.TL_stars$TL_starGift", "$StarGift", "StarGiftUnique"):
        if g in n:
            return True
    try:
        sn = obj.getClass().getSimpleName()
        if sn in ("TL_starGift", "TL_starGiftUnique", "StarGift", "StarGiftUnique"):
            return True
        if sn.startswith("TL_starGift"):
            return True
    except Exception:
        pass
    return False


def _is_unique(gift):
    if gift is None:
        return False
    try:
        if "unique" in gift.getClass().getSimpleName().lower():
            return True
    except Exception:
        pass
    try:
        if "unique" in str(gift.getClass().getName()).lower():
            return True
    except Exception:
        pass
    for attr in ("slug", "num", "attributes"):
        try:
            v = getattr(gift, attr, None)
            if attr == "slug" and v and str(v).strip():
                return True
            if attr == "num" and v is not None and int(v) > 0:
                return True
            if attr == "attributes" and v is not None and hasattr(v, "size") and int(v.size()) > 0:
                return True
        except Exception:
            pass
    return False


def _extract_gift(obj):
    if obj is None:
        return None
    if _is_gift(obj):
        return obj
    for fname in ("starGift", "gift", "selectedGift", "currentGift", "mGift",
                  "uniqueGift", "giftUnique", "toGift", "resaleGift", "savedGift"):
        try:
            g = getattr(obj, fname, None)
            if g is None:
                continue
            if _is_gift(g):
                return g
            try:
                inner = getattr(g, "gift", None)
                if _is_gift(inner):
                    return inner
            except Exception:
                pass
        except Exception:
            pass
    try:
        cls = obj.getClass()
        for _ in range(6):
            if cls is None or str(cls.getName()) == "java.lang.Object":
                break
            try:
                for f in cls.getDeclaredFields():
                    try:
                        f.setAccessible(True)
                        val = f.get(obj)
                        if _is_gift(val):
                            return val
                    except Exception:
                        continue
            except Exception:
                pass
            try:
                cls = cls.getSuperclass()
            except Exception:
                break
    except Exception:
        pass
    return None


def _bad_text(s):
    if not s:
        return True
    low = s.lower().strip()
    if len(low) < 1 or (low.isdigit() and len(low) <= 4):
        return True
    for b in _BAD_MSG:
        if b in low:
            return True
    return False


def _extract_message(sheet):
    if sheet is None:
        return ""
    obj = None
    try:
        cls = sheet.getClass()
        for _ in range(8):
            if cls is None or str(cls.getName()) == "java.lang.Object":
                break
            for getter in ("getDeclaredMethod", "getMethod"):
                try:
                    m = getattr(cls, getter)("getMessage")
                    m.setAccessible(True)
                    obj = m.invoke(sheet)
                    if obj is not None:
                        break
                except Exception:
                    pass
            if obj is not None:
                break
            try:
                cls = cls.getSuperclass()
            except Exception:
                break
    except Exception:
        pass
    if obj is None:
        try:
            action = getattr(sheet, "action", None)
            if action is not None:
                obj = getattr(action, "message", None)
        except Exception:
            pass
    if obj is None:
        try:
            obj = getattr(sheet, "message", None)
        except Exception:
            pass
    if obj is None:
        return ""
    try:
        t = getattr(obj, "text", None)
        if t is not None:
            s = str(t).strip()
            if s and not _bad_text(s):
                return s
    except Exception:
        pass
    try:
        s = str(obj).strip()
        if s and not s.startswith("org.telegram") and "Object@" not in s and not _bad_text(s) and len(s) < 500:
            return s
    except Exception:
        pass
    return ""


def _extract_anonymous(obj):
    if obj is None:
        return False
    for fname in ("anonymous", "isAnonymous", "anon", "hideSender", "senderHidden", "nameHidden"):
        try:
            v = getattr(obj, fname, None)
            if v is not None:
                return bool(v)
        except Exception:
            pass
    for mname in ("isAnonymous", "getAnonymous", "isHideSender", "isNameHidden"):
        try:
            m = obj.getClass().getDeclaredMethod(mname)
            m.setAccessible(True)
            return bool(m.invoke(obj))
        except Exception:
            pass
    return False


def _extract_dialog_id(obj):
    if obj is None:
        return 0
    for fname in (
        "dialogId", "dialog_id", "currentDialogId", "selectedDialogId",
        "userId", "user_id", "chatId", "chat_id", "to_id", "toId",
        "dialog_id_", "mDialogId",
    ):
        try:
            v = getattr(obj, fname, None)
            if v is None:
                continue
            try:
                uid = getattr(v, "user_id", None)
                if uid is not None and abs(int(uid)) > 1000:
                    return int(uid)
            except Exception:
                pass
            try:
                cid = getattr(v, "chat_id", None)
                if cid is not None and abs(int(cid)) > 1000:
                    return -abs(int(cid))
            except Exception:
                pass
            try:
                iv = int(v)
                if abs(iv) > 1000:
                    return iv
            except Exception:
                pass
        except Exception:
            pass
    for mname in ("getDialogId", "getPeerId", "getUserId", "getChatId", "getId"):
        try:
            m = obj.getClass().getMethod(mname)
            m.setAccessible(True)
            res = m.invoke(obj)
            if res is None:
                continue
            try:
                uid = getattr(res, "user_id", None)
                if uid is not None and abs(int(uid)) > 1000:
                    return int(uid)
            except Exception:
                pass
            try:
                iv = int(res)
                if abs(iv) > 1000:
                    return iv
            except Exception:
                pass
        except Exception:
            pass
    try:
        cls = obj.getClass()
        for _ in range(5):
            if cls is None or str(cls.getName()) == "java.lang.Object":
                break
            for f in cls.getDeclaredFields():
                try:
                    t = str(f.getType().getName())
                    if t not in ("long", "java.lang.Long", "int", "java.lang.Integer"):
                        continue
                    name = f.getName().lower()
                    if not any(k in name for k in ("dialog", "user", "chat", "peer", "to_id", "toid")):
                        continue
                    f.setAccessible(True)
                    v = f.get(obj)
                    if v is None:
                        continue
                    iv = int(v)
                    if abs(iv) > 1000:
                        return iv
                except Exception:
                    continue
            try:
                cls = cls.getSuperclass()
            except Exception:
                break
    except Exception:
        pass
    return 0


def _remember_dialog(did):
    global _pending_dialog, _pending_dialog_ts
    did = int(did or 0)
    if did > 1000:
        _pending_dialog = did
        _pending_dialog_ts = time.time()
    else:
        _pending_dialog = 0
        _pending_dialog_ts = 0.0


def _get_pending():
    if abs(_pending_dialog) > 1000 and (time.time() - _pending_dialog_ts) < 180:
        return _pending_dialog
    return 0


def _dismiss_sheet(sheet):
    def _do():
        if sheet is not None:
            for m in ("dismiss", "lambdaDismiss", "finish", "closeParentSheet",
                      "onDismiss", "dismissInternal", "cancel"):
                try:
                    fn = getattr(sheet, m, None)
                    if callable(fn):
                        fn()
                except Exception:
                    pass
        try:
            la = _cls(LAUNCH_ACTIVITY)
            inst = getattr(la, "instance", None) if la else None
            if inst is not None:
                for _ in range(5):
                    d = getattr(inst, "visibleDialog", None)
                    if d is not None:
                        if callable(getattr(d, "dismiss", None)):
                            d.dismiss()
                        try:
                            parent_sheet = getattr(d, "parentSheet", None)
                            if parent_sheet is not None and callable(getattr(parent_sheet, "dismiss", None)):
                                parent_sheet.dismiss()
                        except Exception:
                            pass
        except Exception:
            pass
        try:
            frag = get_last_fragment()
            if frag is not None:
                for _ in range(5):
                    d = getattr(frag, "visibleDialog", None)
                    if d is not None and callable(getattr(d, "dismiss", None)):
                        d.dismiss()
        except Exception:
            pass
    _run_ui(_do, 0)
    _run_ui(_do, 30)
    _run_ui(_do, 80)
    _run_ui(_do, 150)
    _run_ui(_do, 300)


def _return_to_chat(dialog_id):
    if abs(dialog_id) <= 1000:
        return
    def _do_return():
        try:
            la = _cls(LAUNCH_ACTIVITY)
            inst = getattr(la, "instance", None) if la else None
            if inst is not None:
                try:
                    frag = get_last_fragment()
                    if frag is not None:
                        name = str(frag.getClass().getName())
                        if "Gift" in name or "Stars" in name or "Sheet" in name:
                            if callable(getattr(frag, "finishFragment", None)):
                                frag.finishFragment()
                except Exception:
                    pass

                try:
                    ChatAct = _cls("org.telegram.ui.ChatActivity")
                    if ChatAct is not None:
                        bundle_cls = _cls("android.os.Bundle")
                        bundle = bundle_cls()
                        if dialog_id > 0:
                            bundle.putLong("user_id", int(dialog_id))
                        else:
                            bundle.putLong("chat_id", abs(int(dialog_id)))
                        chat_frag = ChatAct(bundle)
                        if callable(getattr(inst, "presentFragment", None)):
                            inst.presentFragment(chat_frag, True, True)
                            return
                except Exception:
                    pass
        except Exception:
            pass
    _run_ui(_do_return, 250)


class FillHook(MethodHook):
    def __init__(self, plugin):
        self.plugin = plugin

    def after_hooked_method(self, param):
        try:
            this = param.thisObject
            d = _extract_dialog_id(this)
            if d <= 0:
                try:
                    frag = get_last_fragment()
                    d2 = _extract_dialog_id(frag)
                    if d2 != 0:
                        d = d2
                except Exception:
                    pass
            _remember_dialog(d if d > 0 else 0)
            self.plugin.on_fill_items(param, d)
        except Exception:
            pass


class BuyHook(MethodHook):
    def __init__(self, plugin, tag=""):
        self.plugin = plugin
        self.tag = tag

    def before_hooked_method(self, param):
        if not self.plugin.visual_mode:
            return
        try:
            this = param.thisObject
            args = list(param.args) if param.args else []
            gift = None
            dialog_id = 0
            anonymous = False

            if this is not None:
                gift = _extract_gift(this)
                dialog_id = _extract_dialog_id(this)
                anonymous = _extract_anonymous(this)

            for a in args:
                if a is None:
                    continue
                g = _extract_gift(a)
                if g is not None:
                    gift = g
                try:
                    v = int(a)
                    if abs(v) > 10000:
                        dialog_id = v
                except Exception:
                    pass
                d2 = _extract_dialog_id(a)
                if abs(d2) > 1000:
                    dialog_id = d2

            if dialog_id < 0:
                return
            if dialog_id == 0:
                pending = _get_pending()
                if pending > 0:
                    dialog_id = pending
            if dialog_id == 0:
                dialog_id = self.plugin.resolve_dialog()
            if dialog_id <= 0:
                return

            message = _extract_message(this)

            if gift is None:
                return

            unique = _is_unique(gift)
            param.setResult(None)
            _dismiss_sheet(this)
            self.plugin.send_visual(gift, dialog_id, unique, anonymous, message)
            _return_to_chat(dialog_id)
        except Exception:
            pass


class VisualGiftsPlugin(BasePlugin):
    def __init__(self):
        super().__init__()
        self._hooks = []
        self.visual_mode = True
        self._cb = None
        self.inject_count = 0
        self._last_dialog = 0
        self._busy = False

    def create_settings(self):
        try:
            from ui.settings import Header, Switch
            return [
                Header(text="Visual Gifts"),
                Switch(
                    key="send_as_me",
                    text="Отправлять от моего лица",
                    subtext="Выкл — входящий стиль. Анонимность скрывает имя.",
                    default=True,
                ),
                Switch(
                    key="confetti",
                    text="Конфетти",
                    subtext="Анимация после отправки",
                    default=True,
                ),
            ]
        except Exception:
            try:
                from ui.settings import Header, Switch
                return [
                    Header("Visual Gifts"),
                    Switch(key="send_as_me", text="Отправлять от моего лица", default=True),
                    Switch(key="confetti", text="Конфетти", default=True),
                ]
            except Exception:
                return []

    def _bool(self, key, default=False):
        try:
            return bool(self.get_setting(key, default))
        except Exception:
            return default

    def _save_dialog(self, did):
        if abs(int(did or 0)) < 1000:
            return
        self._last_dialog = int(did)
        try:
            self.set_setting("last_dialog_id", int(did))
        except Exception:
            pass

    def on_plugin_load(self):
        try:
            saved = int(self.get_setting("last_dialog_id", 0) or 0)
            if abs(saved) > 1000:
                self._last_dialog = saved
        except Exception:
            pass
        self._hook_fill()
        self._hook_buy()

    def on_plugin_unload(self):
        for h in self._hooks:
            try:
                self.unhook_method(h)
            except Exception:
                pass
        self._hooks.clear()

    def _hook_fill(self):
        gs = _cls(GIFT_SHEET)
        if gs is None:
            return
        try:
            refs = self.hook_all_methods(gs, "fillItems", FillHook(self))
            if refs:
                self._hooks.extend(refs if isinstance(refs, list) else [refs])
        except Exception:
            pass

    def _hook_buy(self):
        for m in ("buyStarGift", "buyGift", "sendStarGift", "buyResaleGift"):
            self._try_hook(STARS_CTRL, m, BuyHook(self, "SC.%s" % m))
        for m in ("buyStarGift", "send", "sendGift", "onSendPressed"):
            self._try_hook(SEND_GIFT_SHEET, m, BuyHook(self, "SGS.%s" % m))
        for m in ("onBuyPressed", "buy", "buyPressed", "send"):
            self._try_hook(STAR_GIFT_SHEET, m, BuyHook(self, "SG.%s" % m))

    def _try_hook(self, cls_name, method, hook):
        c = _cls(cls_name)
        if c is None:
            return
        try:
            refs = self.hook_all_methods(c, method, hook)
            if refs:
                self._hooks.extend(refs if isinstance(refs, list) else [refs])
        except Exception:
            pass

    def on_fill_items(self, param, dialog_id=0):
        if int(dialog_id or 0) <= 0:
            return
        args = param.args
        if not args:
            return
        items = args[0]
        if items is None:
            return
        try:
            size = int(items.size())
        except Exception:
            return
        for i in range(size):
            try:
                it = items.get(i)
                if it is not None and int(getattr(it, "id", 0) or 0) == VISUAL_TAB_ID:
                    return
            except Exception:
                pass
        insert_at = -1
        for i in range(size):
            try:
                it = items.get(i)
                obj = getattr(it, "object", None) if it else None
                if obj is not None and hasattr(obj, "size") and int(obj.size()) > 0:
                    first = obj.get(0)
                    if isinstance(first, str):
                        insert_at = i
                        break
            except Exception:
                pass
        tab = self._make_tabs()
        if tab is None:
            return
        try:
            items.add(insert_at if insert_at >= 0 else min(1, size), tab)
            self.inject_count += 1
        except Exception:
            pass

    def _make_tabs(self):
        try:
            labels = ArrayList()
            labels.add("visual")
            labels.add("Оригинал")
            factory = _cls(TABS_FACTORY)
            if factory is None:
                return None
            cb = self._callback()
            sel = 0 if self.visual_mode else 1
            try:
                return factory.asTabs(VISUAL_TAB_ID, labels, sel, cb)
            except Exception:
                try:
                    return factory.asTabs(VISUAL_TAB_ID, labels, sel, None)
                except Exception:
                    return None
        except Exception:
            return None

    def _callback(self):
        if self._cb is not None:
            return self._cb
        try:
            from java.lang.reflect import Proxy, InvocationHandler
            plugin = self

            class Handler(dynamic_proxy(InvocationHandler)):
                def invoke(self, proxy, method, args):
                    try:
                        if args:
                            plugin.visual_mode = int(args[0]) == 0
                    except Exception:
                        pass
                    return None

            loader = None
            try:
                loader = ApplicationLoader.applicationContext.getClassLoader()
            except Exception:
                pass
            if loader is None:
                try:
                    loader = jclass("java.lang.String").getClassLoader()
                except Exception:
                    pass
            for name in (
                "org.telegram.messenger.Utilities$Callback",
                "org.telegram.messenger.Utilities$Callback1",
            ):
                ic = _cls(name)
                if ic is None or loader is None:
                    continue
                try:
                    self._cb = Proxy.newProxyInstance(loader, [ic], Handler())
                    return self._cb
                except Exception:
                    pass
        except Exception:
            pass
        return None

    def resolve_dialog(self):
        p = _get_pending()
        if abs(p) > 1000:
            return p
        if self._last_dialog and abs(self._last_dialog) > 1000:
            return self._last_dialog
        try:
            saved = int(self.get_setting("last_dialog_id", 0) or 0)
            if abs(saved) > 1000:
                self._last_dialog = saved
                return saved
        except Exception:
            pass
        return 0

    def _my_id(self, account):
        try:
            return int(UserConfig.getInstance(account).getClientUserId())
        except Exception:
            return 0

    def _peer(self, user_id):
        p = TLRPC.TL_peerUser()
        p.user_id = abs(int(user_id))
        return p

    def _new_mid(self, account):
        try:
            mid = UserConfig.getInstance(account).getNewMessageId()
            if mid and int(mid) != 0:
                return int(mid)
        except Exception:
            pass
        return int(time.time() * 1000) & 1073741823

    def _now(self, account):
        try:
            cm = _cls(CONNECTIONS)
            if cm is not None:
                t = cm.getInstance(account).getCurrentTime()
                if t:
                    return int(t)
        except Exception:
            pass
        return int(time.time())

    def _fireworks(self):
        if not self._bool("confetti", True):
            return
        try:
            la = _cls(LAUNCH_ACTIVITY)
            if la is None:
                return
            inst = getattr(la, "instance", None)
            if inst is None:
                return
            overlay = inst.getFireworksOverlay()
            if overlay is None:
                return
            try:
                overlay.start(True)
            except Exception:
                try:
                    overlay.start()
                except Exception:
                    pass
        except Exception:
            pass

    def send_visual(self, gift, dialog_id, unique=False, anonymous=False, message=""):
        if self._busy:
            return
        self._busy = True
        as_me = self._bool("send_as_me", True)
        try:
            account = int(UserConfig.selectedAccount)
            my_id = self._my_id(account)
            peer = int(dialog_id) if dialog_id else 0
            if peer == 0:
                peer = self.resolve_dialog()
            if peer <= 0:
                _run_ui(lambda: BulletinHelper.show_error("Открой личный чат и попробуй снова"))
                return
            self._save_dialog(peer)
            ok = self._post(account, gift, peer, my_id, as_me, anonymous, unique, message)
            if ok:
                _run_ui(self._fireworks, 120)
        except Exception:
            pass
        finally:
            def _unlock():
                self._busy = False
            _run_ui(_unlock, 600)

    def _post(self, account, gift, dialog_id, my_id, as_me, anonymous, unique, message):
        if int(dialog_id or 0) <= 0:
            return False
        try:
            ActionCls = None
            if unique:
                for n in (
                    "org.telegram.tgnet.TLRPC$TL_messageActionStarGiftUnique",
                    "org.telegram.tgnet.tl.TL_stars$TL_messageActionStarGiftUnique",
                ):
                    ActionCls = _cls(n)
                    if ActionCls:
                        break
            if ActionCls is None:
                for n in (
                    "org.telegram.tgnet.TLRPC$TL_messageActionStarGift",
                    "org.telegram.tgnet.tl.TL_stars$TL_messageActionStarGift",
                ):
                    ActionCls = _cls(n)
                    if ActionCls:
                        break
            if ActionCls is None:
                return False

            action = ActionCls()
            try:
                action.gift = gift
            except Exception:
                return False

            if unique:
                for f, v in (
                    ("upgrade", False), ("saved", False), ("refunded", False),
                    ("transferred", True), ("forceIn", True),
                ):
                    try:
                        setattr(action, f, v)
                    except Exception:
                        pass
            else:
                try:
                    action.forceIn = True
                except Exception:
                    pass
                for src in ("convert_stars", "stars"):
                    try:
                        v = getattr(gift, src, None)
                        if v is not None:
                            try:
                                action.convert_stars = int(v)
                            except Exception:
                                pass
                            break
                    except Exception:
                        pass

            if message and str(message).strip() and not _bad_text(message):
                try:
                    Twe = _cls("org.telegram.tgnet.TLRPC$TL_textWithEntities")
                    if Twe is None:
                        Twe = _cls("org.telegram.tgnet.tl.TL_stars$TL_textWithEntities")
                    if Twe is not None:
                        twe = Twe()
                        twe.text = str(message).strip()
                        try:
                            twe.entities = ArrayList()
                        except Exception:
                            pass
                        set_ok = False
                        try:
                            action.message = twe
                            set_ok = True
                        except Exception:
                            try:
                                f = action.getClass().getDeclaredField("message")
                                f.setAccessible(True)
                                f.set(action, twe)
                                set_ok = True
                            except Exception:
                                pass
                        if set_ok:
                            try:
                                action.flags = int(getattr(action, "flags", 0) or 0) | 2
                            except Exception:
                                pass
                except Exception:
                    pass

            if anonymous:
                for fname in ("anonymous", "name_hidden", "nameHidden"):
                    try:
                        setattr(action, fname, True)
                    except Exception:
                        pass
                try:
                    action.flags = int(getattr(action, "flags", 0) or 0) | 32
                except Exception:
                    pass

            MsgCls = _cls("org.telegram.tgnet.TLRPC$TL_messageService")
            if MsgCls is None:
                return False
            msg = MsgCls()
            mid = self._new_mid(account)
            msg.id = mid
            try:
                msg.local_id = mid
            except Exception:
                pass
            msg.dialog_id = int(dialog_id)
            msg.date = self._now(account)
            msg.action = action
            msg.peer_id = self._peer(dialog_id)
            msg.send_state = 0
            try:
                msg.media_unread = False
            except Exception:
                pass

            if as_me and my_id > 0:
                msg.from_id = self._peer(my_id)
                msg.out = True
                msg.unread = False
                msg.flags = FLAG_FROM_ID | FLAG_OUT
            else:
                msg.from_id = self._peer(dialog_id)
                msg.out = False
                msg.unread = True
                msg.flags = FLAG_FROM_ID

            mo = MessageObject(account, msg, False, False)
            try:
                mo.setType()
            except Exception:
                pass

            tl = ArrayList()
            tl.add(msg)
            mol = ArrayList()
            mol.add(mo)

            storage_ok = False
            try:
                MessagesStorage.getInstance(account).putMessages(tl, True, False, False, 0, 0, 0)
                storage_ok = True
            except Exception:
                try:
                    MessagesStorage.getInstance(account).putMessages(tl, True, True, False, 0, 0, 0)
                    storage_ok = True
                except Exception:
                    try:
                        MessagesStorage.getInstance(account).putMessages(tl, True, True, False, 0)
                        storage_ok = True
                    except Exception:
                        pass

            ui_ok = False
            try:
                MessagesController.getInstance(account).updateInterfaceWithMessages(int(dialog_id), mol, 0)
                ui_ok = True
            except Exception:
                try:
                    MessagesController.getInstance(account).updateInterfaceWithMessages(int(dialog_id), mol)
                    ui_ok = True
                except Exception:
                    pass

            try:
                nc = _cls(NOTIF_CTRL)
                if nc is not None:
                    inst = nc.getInstance(account)
                    arr = ArrayList()
                    arr.add(mo)
                    try:
                        inst.processNewMessages(arr, True, False, None)
                    except Exception:
                        try:
                            inst.processNewMessages(arr, True, False)
                        except Exception:
                            pass
            except Exception:
                pass

            try:
                NotificationCenter.getInstance(account).postNotificationName(
                    NotificationCenter.dialogsNeedReload
                )
            except Exception:
                pass

            return storage_ok or ui_ok
        except Exception:
            return False


def create_plugin():
    return VisualGiftsPlugin()


def get_plugin():
    return VisualGiftsPlugin()