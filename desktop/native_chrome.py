"""The Mac app's native toolbar, menu bar commands and Dock badge.

The owner's decision of 2026-12-14: the app looks like a Mac app without a
change of stack. The five sections sit in a native toolbar, Activity, the
Creator Behind on YouTube, the Pro button and Help beside them; every one of
those commands is in the menu bar too (Go, View, Help); Settings are ordinary
pages of the one window, opened from the gear at the right of the toolbar and
from the app menu (owner, 2026-12-18); the To do count is the Dock badge.

Each page says what to show: aso/desktop_bridge.py chrome() builds it from
the page's own context and static/js/native-chrome.js hands it over through
the window's js_api (desktop/main.py Api). Until the toolbar is installed the
pages keep their web top bar (desktop_bridge.has_native_chrome), so a toolbar
that failed to appear never leaves the person without navigation.

Every Cocoa step runs on the main thread through mac_integration's guards;
loading a page or running script in a window is handed to a thread of its
own, because pywebview waits for the main thread there (see show_window).
Imported only inside the Mac app: it needs AppKit.
"""

from __future__ import annotations

import json
import logging
import threading
from pathlib import Path

import AppKit
import objc
import Quartz  # noqa: F401 (gives a CGColor its type, so a layer colour is set without a warning)
from PyObjCTools import AppHelper

from aso import desktop_bridge

logger = logging.getLogger(__name__)

SECTIONS_ID = "sections"
ACTIVITY_ID = "activity"
YOUTUBE_ID = "youtube"
RESPECTLYTICS_ID = "respectlytics"
PRO_ID = "pro"
RELOAD_ID = "reload"
HELP_ID = "help"
SETTINGS_ID = "settings"
BACKGROUND = (0x0F / 255, 0x17 / 255, 0x2A / 255)   # slate-900, the pages' own ground
# The title bar and the section bar, in the pages' tokens (static/css/tailwind.css): the
# title bar a band of slate-800 over the slate-900 pages, the section bar sunk into it in
# slate-900 with a hairline, the labels slate-200, the section shown purple-600 (the
# pages' main button) while the window is in front and slate-600 behind other windows.
TITLEBAR = (30, 41, 59)
BAR_GROUND = (15, 23, 42)
BAR_LINE = (255, 255, 255, 0.12)
BAR_LABEL = (226, 232, 240)
BAR_HOVER = (255, 255, 255, 0.08)
BAR_ON = (147, 51, 234)
BAR_ON_BEHIND = (71, 85, 105)
ACTIVITY_ICONS = {"running": "arrow.triangle.2.circlepath", "done": "checkmark.circle",
                  "failed": "exclamationmark.circle", "waiting": "moon"}
_NSToolbarDelegate = objc.protocolNamed("NSToolbarDelegate")


def _symbol(name: str, label: str = ""):
    return AppKit.NSImage.imageWithSystemSymbolName_accessibilityDescription_(name, label or None)


# YouTube's own red, so the link to The Creator Behind reads as YouTube at a glance (owner, 2026-12-18).
YOUTUBE_RED = (255, 0, 0)


def _youtube_image(point_size: float = 0):
    """YouTube's play button in its colours: a white triangle on red, never tinted by the bar."""
    image = _symbol("play.rectangle.fill", "YouTube")
    if image is None:
        return None
    config = AppKit.NSImageSymbolConfiguration.configurationWithPaletteColors_(
        [AppKit.NSColor.whiteColor(), _rgb(*YOUTUBE_RED)])
    if point_size:
        config = config.configurationByApplyingConfiguration_(
            AppKit.NSImageSymbolConfiguration.configurationWithPointSize_weight_(point_size, AppKit.NSFontWeightRegular))
    symbol = image.imageWithSymbolConfiguration_(config)
    # Drawn into a plain image of its own: the toolbar of macOS 26 draws a symbol in its own grey
    # whatever its palette, and leaves an ordinary picture as it is.
    size = symbol.size()

    def draw(rect):
        symbol.drawInRect_(rect)
        return True

    picture = AppKit.NSImage.imageWithSize_flipped_drawingHandler_(size, False, draw)
    picture.setTemplate_(False)
    picture.setAccessibilityDescription_("YouTube")
    return picture


def _brand_image(name: str, size: float = 16):
    """A logo from static/images with rounded corners, as an app icon has (Respectlytics' mark
    beside YouTube in the toolbar and beside its line in Help; owner, 2026-12-18)."""
    from django.conf import settings

    path = Path(settings.BASE_DIR) / "static" / "images" / name
    logo = AppKit.NSImage.alloc().initWithContentsOfFile_(str(path)) if path.exists() else None
    if logo is None:
        return None

    def draw(rect):
        radius = rect.size.width * 0.225
        AppKit.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(rect, radius, radius).addClip()
        logo.drawInRect_(rect)
        return True

    picture = AppKit.NSImage.imageWithSize_flipped_drawingHandler_((size, size), False, draw)
    picture.setTemplate_(False)
    return picture


def _in_thread(fn, *args):
    """Hand a pywebview call that waits for the main thread to a thread of its own."""
    from desktop.mac_integration import _guarded

    threading.Thread(target=_guarded, args=(fn, *args), daemon=True, name="window-call").start()


def _dark(native_window):
    native_window.setAppearance_(AppKit.NSAppearance.appearanceNamed_(AppKit.NSAppearanceNameDarkAqua))
    native_window.setBackgroundColor_(AppKit.NSColor.colorWithSRGBRed_green_blue_alpha_(*BACKGROUND, 1.0))


def _rgb(r, g, b, a=1.0):
    return AppKit.NSColor.colorWithSRGBRed_green_blue_alpha_(r / 255, g / 255, b / 255, a)


def _plain_titlebar(native_window):
    """The title bar in the pages' own hue: macOS 26 paints a transparent title bar above a
    web view grey, which read as neither grey, brown nor black under the sections (the
    owner, 2026-12-15). Its container takes TITLEBAR and the backdrop over it is hidden;
    when a later macOS draws the bar another way, nothing is found and the bar stays as
    macOS draws it."""
    frame = native_window.contentView().superview()
    for container in frame.subviews():
        if "Titlebar" not in str(container.className()):
            continue
        if container.layer() is not None:
            container.layer().setBackgroundColor_(_rgb(*TITLEBAR).CGColor())
        for bar in container.subviews():
            for view in bar.subviews():
                layer = view.layer()
                if layer is not None and "Backdrop" in str(layer.className()):
                    view.setHidden_(True)


class SectionButton(AppKit.NSButton):
    """One section in the bar: its name, the Pro lock when it has one, and the look of
    its state (shown, hovered, or neither)."""

    @objc.python_method
    def setup(self, index):
        self.index = index
        self.on = False
        self.hover = False
        self.front = True
        self.setBordered_(False)
        self.setButtonType_(AppKit.NSButtonTypeMomentaryChange)
        self.setWantsLayer_(True)
        self.layer().setCornerRadius_(6)
        self.setTag_(index)
        self.setAccessibilityRole_(AppKit.NSAccessibilityRadioButtonRole)
        self.setTranslatesAutoresizingMaskIntoConstraints_(False)
        self.heightAnchor().constraintEqualToConstant_(24).setActive_(True)
        self._width = self.widthAnchor().constraintEqualToConstant_(60)
        self._width.setActive_(True)

    @objc.python_method
    def draw(self, label: str, *, on: bool, front: bool, lock: str):
        self.on, self.front = on, front
        weight = AppKit.NSFontWeightSemibold if on else AppKit.NSFontWeightMedium
        para = AppKit.NSMutableParagraphStyle.alloc().init()
        para.setAlignment_(AppKit.NSTextAlignmentCenter)
        colour = _rgb(255, 255, 255) if on else _rgb(*BAR_LABEL)
        self.setAttributedTitle_(AppKit.NSAttributedString.alloc().initWithString_attributes_(label, {
            AppKit.NSFontAttributeName: AppKit.NSFont.systemFontOfSize_weight_(13, weight),
            AppKit.NSForegroundColorAttributeName: colour, AppKit.NSParagraphStyleAttributeName: para}))
        image = _symbol("lock.fill", "Pro") if lock else None
        if image is not None:
            image = image.imageWithSymbolConfiguration_(
                AppKit.NSImageSymbolConfiguration.configurationWithPointSize_weight_(10, AppKit.NSFontWeightSemibold))
            self.setContentTintColor_(colour)
        self.setImage_(image)
        self.setImagePosition_(AppKit.NSImageLeading if image is not None else AppKit.NSNoImage)
        self.setImageHugsTitle_(True)
        self.setToolTip_(lock or None)
        self.setAccessibilityLabel_(label)
        self.setAccessibilityValue_(1 if on else 0)
        self._width.setConstant_(self.attributedTitle().size().width + (36 if image is not None else 24))
        self.paint()

    @objc.python_method
    def paint(self):
        if self.on:
            colour = _rgb(*BAR_ON) if self.front else _rgb(*BAR_ON_BEHIND)
        elif self.hover:
            colour = _rgb(*BAR_HOVER)
        else:
            colour = AppKit.NSColor.clearColor()
        self.layer().setBackgroundColor_(colour.CGColor())

    def updateTrackingAreas(self):
        for area in list(self.trackingAreas()):
            self.removeTrackingArea_(area)
        options = (AppKit.NSTrackingMouseEnteredAndExited | AppKit.NSTrackingActiveInKeyWindow
                   | AppKit.NSTrackingInVisibleRect)
        self.addTrackingArea_(AppKit.NSTrackingArea.alloc().initWithRect_options_owner_userInfo_(
            self.bounds(), options, self, None))
        objc.super(SectionButton, self).updateTrackingAreas()

    def mouseEntered_(self, event):
        self.hover = True
        self.paint()

    def mouseExited_(self, event):
        self.hover = False
        self.paint()


def _open_in_page(window, url: str) -> None:
    """Opens a page as a link in the page would, so the pages fade into each other
    (@view-transition in static/css/tailwind.source.css) instead of the window blanking
    between them, which a load started outside the page does (owner, 2026-12-16: "everything
    blinks"). A page that cannot run it (none loaded yet) is loaded directly."""
    try:
        window.evaluate_js(f"window.location.assign({json.dumps(url)})")
    except Exception:  # noqa: BLE001 (no page to run it in: load it directly)
        window.load_url(url)


def _section_bar(labels, target):
    """The five sections as one bar of buttons: a native segmented control cannot take
    the pages' colours on macOS 26, so its labels stayed grey and the section shown
    hardly stood out (the owner, 2026-12-15)."""
    bar = AppKit.NSStackView.alloc().init()
    bar.setOrientation_(AppKit.NSUserInterfaceLayoutOrientationHorizontal)
    bar.setSpacing_(2)
    bar.setEdgeInsets_((3, 3, 3, 3))
    bar.setWantsLayer_(True)
    bar.layer().setCornerRadius_(9)
    bar.layer().setBackgroundColor_(_rgb(*BAR_GROUND).CGColor())
    bar.layer().setBorderWidth_(1)
    bar.layer().setBorderColor_(_rgb(*BAR_LINE).CGColor())
    bar.setAccessibilityRole_(AppKit.NSAccessibilityRadioGroupRole)
    bar.setAccessibilityLabel_("Sections")
    buttons = []
    for index, label in enumerate(labels):
        button = SectionButton.alloc().init()
        button.setup(index)
        button.setTarget_(target)
        button.setAction_("goSection:")
        button.draw(label, on=False, front=True, lock="")
        bar.addArrangedSubview_(button)
        buttons.append(button)
    return bar, buttons


class ChromeTarget(AppKit.NSObject):
    """Receives the toolbar's and the menu bar's actions."""

    chrome = None

    @objc.python_method
    def _run(self, name, *args):
        from desktop.mac_integration import _guarded

        _guarded(getattr(self.chrome, name), *args)

    def windowFrontChanged_(self, notification):
        self._run("draw_sections_later")

    def goSection_(self, sender):
        self._run("go_section", int(sender.tag()))

    def openSettings_(self, sender):
        self._run("open_settings")

    def toggleActivity_(self, sender):
        self._run("toggle_activity")

    def openYouTube_(self, sender):
        self._run("open_link", "youtube")

    def openRespectlytics_(self, sender):
        self._run("open_link", "respectlytics")

    def openPro_(self, sender):
        self._run("open_link", "pro")

    def reloadPage_(self, sender):
        self._run("reload")

    def helpItem_(self, sender):
        self._run("open_help", int(sender.tag()))



class ToolbarDelegate(AppKit.NSObject, protocols=[_NSToolbarDelegate]):
    chrome = None

    def toolbarDefaultItemIdentifiers_(self, toolbar):
        return self.chrome.wanted_items()

    def toolbarAllowedItemIdentifiers_(self, toolbar):
        return [AppKit.NSToolbarFlexibleSpaceItemIdentifier, SECTIONS_ID, ACTIVITY_ID, YOUTUBE_ID, RESPECTLYTICS_ID,
                PRO_ID, RELOAD_ID, HELP_ID, SETTINGS_ID]

    def toolbar_itemForItemIdentifier_willBeInsertedIntoToolbar_(self, toolbar, ident, flag):
        from desktop.mac_integration import _guarded

        return _guarded(self.chrome.make_item, str(ident))


class NativeChrome:
    """The one per process, owned by mac_integration.MacApp."""

    def __init__(self, window):
        self.window = window
        self.installed = False
        self.data: dict = {}
        self.origin = ""
        self.activity_state: dict = {}
        self._target = ChromeTarget.alloc().init()
        self._target.chrome = self
        self._delegate = ToolbarDelegate.alloc().init()
        self._delegate.chrome = self
        self._toolbar = None
        self._segments = None
        self._help_menu = None
        self._menubar_help = None
        self._go_items: list = []
        self._settings_item = None
        self._pro_item = None
        self._activity_item = None

    # ---- installing --------------------------------------------------------

    def install(self):
        """On the main thread, once macOS has launched the app."""
        native = self.window.native
        toolbar = AppKit.NSToolbar.alloc().initWithIdentifier_("RespectASO.main")
        toolbar.setDelegate_(self._delegate)
        toolbar.setDisplayMode_(AppKit.NSToolbarDisplayModeIconOnly)
        toolbar.setAllowsUserCustomization_(False)
        toolbar.setCenteredItemIdentifier_(SECTIONS_ID)
        native.setToolbarStyle_(AppKit.NSWindowToolbarStyleUnified)
        native.setToolbar_(toolbar)
        native.setTitlebarAppearsTransparent_(True)
        _dark(native)
        native.setTitlebarSeparatorStyle_(AppKit.NSTitlebarSeparatorStyleLine)
        _plain_titlebar(native)
        centre = AppKit.NSNotificationCenter.defaultCenter()
        for name in (AppKit.NSWindowDidBecomeMainNotification, AppKit.NSWindowDidResignMainNotification):
            centre.addObserver_selector_name_object_(self._target, "windowFrontChanged:", name, native)
        self._toolbar = toolbar
        self._install_menus()
        self.installed = True
        logger.info("Native toolbar installed")

    def wanted_items(self) -> list:
        items = [AppKit.NSToolbarFlexibleSpaceItemIdentifier, SECTIONS_ID, AppKit.NSToolbarFlexibleSpaceItemIdentifier]
        if self.activity_state.get("visible"):
            items.append(ACTIVITY_ID)
        if (self.data.get("youtube") or {}).get("url"):
            items.append(YOUTUBE_ID)
        if (self.data.get("respectlytics") or {}).get("url"):
            items.append(RESPECTLYTICS_ID)
        if self.data.get("pro"):
            items.append(PRO_ID)
        return items + [RELOAD_ID, HELP_ID, SETTINGS_ID]

    def make_item(self, ident: str):
        item = AppKit.NSToolbarItem.alloc().initWithItemIdentifier_(ident)
        if ident == SECTIONS_ID:
            labels = [label for _key, label in desktop_bridge.SECTION_LABELS]
            bar, self._segments = _section_bar(labels, self._target)
            item.setView_(bar)
            item.setLabel_("Sections")
            item.setVisibilityPriority_(AppKit.NSToolbarItemVisibilityPriorityHigh)
            overflow = AppKit.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_("Sections", None, "")
            submenu = AppKit.NSMenu.alloc().initWithTitle_("Sections")
            for index, label in enumerate(labels):
                entry = submenu.addItemWithTitle_action_keyEquivalent_(label, "goSection:", "")
                entry.setTag_(index)
                entry.setTarget_(self._target)
            overflow.setSubmenu_(submenu)
            item.setMenuFormRepresentation_(overflow)
            self._draw_sections()
        elif ident == ACTIVITY_ID:
            item.setLabel_("Activity")
            item.setTarget_(self._target)
            item.setAction_("toggleActivity:")
            item.setBordered_(True)
            self._activity_item = item
            self._draw_activity()
        elif ident == RESPECTLYTICS_ID:
            entry = self.data.get("respectlytics") or {}
            item.setLabel_(entry.get("label") or "Respectlytics")
            item.setToolTip_(entry.get("tip") or "")
            item.setImage_(_brand_image("respectlytics-mark-64.png", 18))
            item.setTarget_(self._target)
            item.setAction_("openRespectlytics:")
            item.setBordered_(True)
            item.setVisibilityPriority_(AppKit.NSToolbarItemVisibilityPriorityLow)
        elif ident == YOUTUBE_ID:
            youtube = self.data.get("youtube") or {}
            item.setLabel_(youtube.get("label") or "YouTube")
            item.setToolTip_(youtube.get("tip") or "")
            item.setImage_(_youtube_image())
            item.setTarget_(self._target)
            item.setAction_("openYouTube:")
            item.setBordered_(True)
            item.setVisibilityPriority_(AppKit.NSToolbarItemVisibilityPriorityLow)
        elif ident == PRO_ID:
            pro = self.data.get("pro") or {}
            item.setLabel_(pro.get("label") or "")
            item.setTitle_(pro.get("label") or "")
            item.setTarget_(self._target)
            item.setAction_("openPro:")
            item.setBordered_(True)
            self._pro_item = item
        elif ident == RELOAD_ID:
            item.setLabel_("Reload")
            item.setToolTip_("Reload this page")
            item.setImage_(_symbol("arrow.clockwise", "Reload"))
            item.setTarget_(self._target)
            item.setAction_("reloadPage:")
            item.setBordered_(True)
        elif ident == HELP_ID:
            item = AppKit.NSMenuToolbarItem.alloc().initWithItemIdentifier_(ident)
            item.setLabel_("Help")
            item.setToolTip_("Help")
            item.setImage_(_symbol("questionmark.circle", "Help"))
            item.setShowsIndicator_(False)
            self._help_menu = AppKit.NSMenu.alloc().initWithTitle_("Help")
            self._fill_help(self._help_menu)
            item.setMenu_(self._help_menu)
            self._draw_whats_new(item)
        elif ident == SETTINGS_ID:
            item.setLabel_("Settings")
            item.setToolTip_("Open Settings")
            item.setImage_(_symbol("gearshape", "Settings"))
            item.setTarget_(self._target)
            item.setAction_("openSettings:")
            item.setBordered_(True)
        return item

    def _install_menus(self):
        """Settings in the app menu (Command-Comma, as in every Mac app, beside the toolbar's
        gear), the sections in Go
        (Command-1 to 5), Reload in View and the help links in Help."""
        main = AppKit.NSApp.mainMenu()
        app_menu = main.itemAtIndex_(0).submenu()
        settings = AppKit.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_("Settings", "openSettings:", ",")
        settings.setTarget_(self._target)
        app_menu.insertItem_atIndex_(AppKit.NSMenuItem.separatorItem(), 1)
        app_menu.insertItem_atIndex_(settings, 2)
        self._settings_item = settings

        go = AppKit.NSMenu.alloc().initWithTitle_("Go")
        go.setAutoenablesItems_(False)
        self._go_items = []
        for index, (_key, label) in enumerate(desktop_bridge.SECTION_LABELS):
            entry = go.addItemWithTitle_action_keyEquivalent_(label, "goSection:", str(index + 1))
            entry.setTag_(index)
            entry.setTarget_(self._target)
            self._go_items.append(entry)
        go_item = AppKit.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_("Go", None, "")
        go_item.setSubmenu_(go)

        view = None
        for index in range(main.numberOfItems()):
            submenu = main.itemAtIndex_(index).submenu()
            if submenu is not None and str(submenu.title()) == "View":
                view = submenu
        if view is None:
            view = AppKit.NSMenu.alloc().initWithTitle_("View")
            view_item = AppKit.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_("View", None, "")
            view_item.setSubmenu_(view)
            main.addItem_(view_item)
        reload_item = AppKit.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_("Reload Page", "reloadPage:", "r")
        reload_item.setTarget_(self._target)
        view.insertItem_atIndex_(reload_item, 0)
        activity = AppKit.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_("Show Activity", "toggleActivity:", "")
        activity.setTarget_(self._target)
        view.insertItem_atIndex_(activity, 1)
        view.insertItem_atIndex_(AppKit.NSMenuItem.separatorItem(), 2)
        # Go sits after View, as in Finder.
        view_index = next(i for i in range(main.numberOfItems()) if main.itemAtIndex_(i).submenu() == view)
        main.insertItem_atIndex_(go_item, view_index + 1)

        help_menu = AppKit.NSMenu.alloc().initWithTitle_("Help")
        help_item = AppKit.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_("Help", None, "")
        help_item.setSubmenu_(help_menu)
        main.addItem_(help_item)
        AppKit.NSApp.setHelpMenu_(help_menu)
        self._menubar_help = help_menu
        self._fill_help(help_menu)

    def _fill_help(self, menu):
        menu.removeAllItems()
        menu.setAutoenablesItems_(False)
        items = self.data.get("help") or []
        for index, entry in enumerate(items):
            if not entry:
                menu.addItem_(AppKit.NSMenuItem.separatorItem())
                continue
            item = menu.addItemWithTitle_action_keyEquivalent_(entry.get("label") or "", "helpItem:", "")
            item.setTag_(index)
            item.setTarget_(self._target)
            item.setEnabled_(bool(entry.get("url")))
            if entry.get("logo"):
                item.setImage_(_brand_image(entry["logo"]))
            if entry.get("dot") and hasattr(AppKit, "NSMenuItemBadge"):
                item.setBadge_(AppKit.NSMenuItemBadge.alloc().initWithString_("New"))
        youtube = self.data.get("youtube") or {}
        if youtube.get("url"):
            menu.addItem_(AppKit.NSMenuItem.separatorItem())
            item = menu.addItemWithTitle_action_keyEquivalent_(youtube.get("tip") or "", "openYouTube:", "")
            item.setTarget_(self._target)
            item.setImage_(_youtube_image(13))
        if not items:
            item = menu.addItemWithTitle_action_keyEquivalent_("RespectASO is starting", None, "")
            item.setEnabled_(False)

    # ---- what the page says ------------------------------------------------

    def page(self, data: dict, origin: str):
        """A page finished loading (from its own thread)."""
        if not isinstance(data, dict):
            return
        self.data = data
        if isinstance(origin, str) and origin.startswith("http://127.0.0.1:"):
            self.origin = origin
        AppHelper.callAfter(self._draw_main)

    def _draw_main(self):
        from desktop.mac_integration import _guarded

        native = self.window.native
        native.setTitle_(self.data.get("title") or "RespectASO")
        _guarded(_plain_titlebar, native)
        _guarded(self._draw_sections)
        _guarded(self._sync_items)
        if self._pro_item is not None and self.data.get("pro"):
            self._pro_item.setTitle_(self.data["pro"].get("label") or "")
        for menu in (self._help_menu, self._menubar_help):
            if menu is not None:
                _guarded(self._fill_help, menu)
        for item in self._toolbar.items() if self._toolbar else []:
            if item.itemIdentifier() == HELP_ID:
                _guarded(self._draw_whats_new, item)
        ready = bool(self.data.get("sections"))
        for entry in self._go_items:
            entry.setEnabled_(ready)

    def _draw_sections(self):
        buttons = self._segments
        sections = self.data.get("sections") or []
        if not buttons or not sections:
            return
        current = self.data.get("section") or ""
        front = bool(self.window.native.isKeyWindow() or self.window.native.isMainWindow())
        labels = [label for _key, label in desktop_bridge.SECTION_LABELS]
        for index, button in enumerate(buttons):
            section = sections[index] if index < len(sections) else {}
            button.draw(labels[index], on=section.get("key") == current, front=front, lock=section.get("lock") or "")

    def draw_sections_later(self):
        AppHelper.callAfter(self._draw_sections)

    def _draw_whats_new(self, item):
        if hasattr(item, "setBadge_") and hasattr(AppKit, "NSItemBadge"):
            item.setBadge_(AppKit.NSItemBadge.indicatorBadge() if self.data.get("whats_new") else None)

    def _sync_items(self):
        """Show exactly the toolbar items the page asks for, in order."""
        toolbar = self._toolbar
        if toolbar is None:
            return
        wanted = self.wanted_items()
        have = [str(item.itemIdentifier()) for item in toolbar.items()]
        if have == [str(i) for i in wanted]:
            return
        for index in range(len(have) - 1, -1, -1):
            toolbar.removeItemAtIndex_(index)
        self._activity_item = self._pro_item = None
        for index, ident in enumerate(wanted):
            toolbar.insertItemWithItemIdentifier_atIndex_(ident, index)

    def badge(self, count):
        try:
            count = int(count or 0)
        except (TypeError, ValueError):
            count = 0
        AppHelper.callAfter(AppKit.NSApp.dockTile().setBadgeLabel_, str(count) if count > 0 else None)

    def activity(self, state):
        if not isinstance(state, dict):
            return
        self.activity_state = {"visible": bool(state.get("visible")), "label": str(state.get("label") or "")[:80],
                               "icon": state.get("icon") if state.get("icon") in ACTIVITY_ICONS else "running"}

        def draw():
            from desktop.mac_integration import _guarded

            _guarded(self._sync_items)
            _guarded(self._draw_activity)
        AppHelper.callAfter(draw)

    def _draw_activity(self):
        item = self._activity_item
        if item is None:
            return
        state = self.activity_state
        label = state.get("label") or "Activity"
        item.setImage_(_symbol(ACTIVITY_ICONS.get(state.get("icon"), "arrow.triangle.2.circlepath"), "Activity"))
        item.setTitle_(label)
        item.setLabel_("Activity")
        item.setToolTip_(label)

    # ---- actions -----------------------------------------------------------

    def _url(self, path: str) -> str:
        return self.origin + path if self.origin and desktop_bridge.safe_path(path) else ""

    def go_section(self, index: int):
        sections = self.data.get("sections") or []
        if 0 <= index < len(sections):
            self.show_main(sections[index].get("url") or "")
        AppHelper.callAfter(self._draw_sections)    # the page that loads marks its own section

    def show_main(self, path: str):
        url = self._url(path)
        from desktop.mac_integration import _app

        app = _app()
        if app is not None:
            app.show_window()
        if url:
            _in_thread(_open_in_page, self.window, url)

    def reload(self):
        _in_thread(self.window.evaluate_js, "window.location.reload()")

    def toggle_activity(self):
        from desktop.mac_integration import _app

        app = _app()
        if app is not None:
            app.show_window()
        _in_thread(self.window.evaluate_js, "window.NativeChrome && window.NativeChrome.toggleActivity()")

    def open_link(self, which: str):
        entry = self.data.get(which) or {}
        self._open_outside(entry.get("url") or "")

    def open_help(self, index: int):
        items = self.data.get("help") or []
        if not (0 <= index < len(items)) or not items[index]:
            return
        entry = items[index]
        if entry.get("external"):
            self._open_outside(entry.get("url") or "")
        else:
            self.show_main(entry.get("url") or "")

    def _open_outside(self, url: str):
        if url.startswith(("https://", "mailto:")):
            AppKit.NSWorkspace.sharedWorkspace().openURL_(AppKit.NSURL.URLWithString_(url))

    # ---- Settings ----------------------------------------------------------

    def open_settings(self):
        """Settings are pages of the main window, like every other screen, reached from the
        toolbar's gear and the app menu (owner, 2026-12-18: a window of their own was hard to
        find and to move around in)."""
        self.show_main(self.data.get("settings") or "")
