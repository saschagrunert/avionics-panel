"""The MobiFlight project (.mfproj) of a profile or of an avionics part, for both joysticks.

The format is MobiFlight's JSON project, schema "_version" 0.11, as MobiFlight 11.3.1.4 and newer read and write it
(src/MobiFlightConnector/ in its repository: Base/Project.cs, Base/ConfigFile.cs, Base/ConfigItem.cs,
Base/Controller.cs, MobiFlight/InputConfigItem.cs, MobiFlight/InputConfig/ButtonInputConfig.cs and
MSFS2020CustomInputAction.cs; the shape is that of its Joysticks/wingflex/projects/msfs/*.mfproj), in the order of its
keys and the layout it saves a project in (dumps()), so a project MobiFlight saves again differs only where it was
changed. 0.11's migrations only touch output items: they move the address of an LED module
(V0_11_LedModuleAddressMigration) and, in 11.4.2 (not yet 11.4.0), drop an output's DeviceType and DeviceName
(V0_11_OutputConfigItemDeviceMigration), neither of which these projects have, so a MobiFlight of schema 0.10 (11.2 to
11.3.1.3) reads them as they are, noting only in its log that the project is newer, and saves them as 0.10. Every button
is one InputConfigItem: the joystick as Controller {Name, Serial "JS-" + DirectInput instance GUID}, the button as
Device {"Type": "Button", "Name": "Button N"} (N from 1, as BUTTONS.md numbers them), and its actions as
MSFS2020CustomInputAction {Command, PresetId}, which MobiFlight 11 uses for MSFS 2020 and 2024. With an empty PresetId,
MobiFlight runs the Command as it is and shows it as custom code. With onLongRelease empty it runs onRelease however
long the button was held (ButtonInputConfig, ResolveDispatchedEvent from 11.3, alike in 11.2), which a key held on
purpose relies on; with onLongRelease it runs that one instead for a button held longer than LongReleaseDelay (LONG_MS),
so a key tells a tap from a hold.

MobiFlight matches an event to an item by the serial and the button name. On loading a project it binds each of
its controllers to a connected one (Controllers/ControllerAutoBinder.cs): the one of the same name and serial,
else the one connected controller of its name. Where two connected controllers have that name, as the panel's
joysticks do, it asks for the binding instead (Extras, Controller Bindings). A project made without the user's
GUIDs names both joysticks as the panel does, each with a serial that says which device it is (UNBOUND), so
MobiFlight asks once for both.

A stamp in the project's name, as "Avionics Panel: G1000 NXi (2026-11-14, 5d1c305)", says which commit made it:
the one firmware/version.py names in a release's files (VERSION), or any other text. The item GUIDs leave it out,
as they leave out the joysticks.
"""
import contextlib
import errno
import importlib.util
import io
import json
import os
import re
import shutil
import tempfile
import time
import uuid

from mobiflight.families import parts

HERE = os.path.dirname(os.path.abspath(__file__))
SCHEMA = "0.11"
NAME = "Avionics Panel"          # both joysticks' DirectInput instance name (boot.py)
UNBOUND = {1: (NAME, "JS-device-1"), 2: (NAME, "JS-device-2")}
# the item GUIDs depend on the profile's name or the part's title, the device and the button only, so a project for
# other joysticks differs from this one in the controllers alone
ITEMS = uuid.uuid5(uuid.NAMESPACE_URL, "avionics-panel/mobiflight")
SERIAL = re.compile(r"JS-[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")
BUTTON = re.compile(r"Button ([0-9]+)")
EVENTS = {"press": "onPress", "release": "onRelease", "long": "onLongRelease", "hold": "onHold"}
LONG_MS = 350                    # a button held longer than this is a hold: onLongRelease, not onRelease
HOLD_MS = 350                    # MobiFlight's default for onHold
# what a code sets: (>K:EVENT), (>K:2:EVENT), (>A:VARIABLE, unit) and so on
WRITES = re.compile(r"\(>[ABHKL]:(?:2:)?([^),]+)[^)]*\)")


def filename(key=None):
    """A project's file name: a profile's or a part's by its key (as "g1000" or "autopilot-kap140"), as the
    downloads, the parts zip and the cards name it and the command line writes it by default; without a key, one
    of the parts given on the command line"""
    return f"avionics-panel-{key}.mfproj" if key else "avionics-panel.mfproj"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


BM = _load("_mobiflight_buttonmap", os.path.join(HERE, "..", "firmware", "buttonmap.py"))


VERSION_PY = os.path.join(HERE, "..", "firmware", "version.py")


def version(path=VERSION_PY):
    """The commit of these files as firmware/version.py names it ("2026-11-14, 5d1c305"), which git archive (a
    release's source code) and windows/make_zip.py fill in; None in a git checkout, which keeps the placeholder"""
    text = str(getattr(_load("_mobiflight_version", path), "VERSION", "$")) if os.path.isfile(path) else "$"
    return None if text.startswith("$") else text


VERSION = version()


def actions(entry):
    """A table entry -> {"onPress": code, "onRelease": code, "onLongRelease": code, "onHold": code}, without the events
    that send nothing. An entry is a code (sent on press) or a dict with "press", "release", "long" (sent on a release
    after a hold, when "release" goes after a tap only) and/or "hold" (sent once when held HoldDelay, still down:
    button_config())."""
    if isinstance(entry, str):
        entry = {"press": entry}
    if not entry or set(entry) - set(EVENTS):
        raise ValueError(f"not a table entry: {entry!r}")
    return {EVENTS[event]: code for event, code in entry.items()}


# what VNV keeps for the IFR-1's profiles (parts.descent()): bookkeeping no pilot reads, left out of a code's name
UNNAMED = (parts.VNV_ACTIVE, parts.VNV_RATE, parts.VNV_NEXT)


def label(code):
    """What a code is named by in MobiFlight's list and on the cards: the events and variables it sets, each once
    (an item's codes joined: its press, release and long release), without the bookkeeping (UNNAMED, and when a
    setting was kept, parts.keep())"""
    return ", ".join(name for name in dict.fromkeys(WRITES.findall(code))
                     if name not in UNNAMED and not name.endswith(parts.KEPT_AT))


def lowered(text):
    """A serial with its GUID in lower case, as .NET prints it"""
    return text[:3] + text[3:].lower()


def serial(text):
    """ "JS-<guid>", checked, with the GUID in lower case as .NET prints it (and JS- in upper case, given either way)"""
    out = lowered(text[:3].upper() + text[3:])
    if not SERIAL.fullmatch(out):
        raise ValueError(f"not a joystick serial (JS- and the DirectInput instance GUID): {text!r}")
    return out


def tables(family, vfr=None):
    """A profile's or a part's DEVICE tables, {1: {button: entry}, 2: {button: entry}}, with the VFR key's squawk
    vfr in place of the one in the family's table (None: that one); ValueError for a code that is none, or for a
    family whose VFR key has no VFR toggle."""
    out = {1: dict(family.DEVICE[1]), 2: family.DEVICE[2]}
    if vfr is not None:
        parts.vfr(vfr)                                        # a wrong code fails first
        toggle = parts.vfr_toggle(out[1].get("VFR"))
        if not toggle:
            raise ValueError(f"the VFR key of {family.NAME} has no VFR toggle")
        out[1]["VFR"] = parts.vfr(vfr, toggle["alt"])        # with the family's way to select ALT
    return out


def button_config(acts, long_delay=LONG_MS, hold_delay=HOLD_MS):
    """An item's "button": its actions ({"onPress": code, ...}, actions()) as custom code, in MobiFlight's order and
    without the events that send nothing, as it leaves out a null, and the delays (long_delay: of onLongRelease,
    hold_delay: of onHold)"""
    config = {event: {"Command": acts[event], "PresetId": "", "Type": "MSFS2020CustomInputAction"}
              for event in ("onPress", "onRelease", "onLongRelease", "onHold") if event in acts}
    config.update(LongReleaseDelay=long_delay, HoldDelay=hold_delay, RepeatDelay=0)
    return config


def project(name, label, items, aircraft=()):
    """A project of these items in one embedded config file named label, for these aircraft ({"Name", "Vendor"} as
    HubHop names the aircraft its presets are for; none: any), as MobiFlight saves it. MobiFlight 11.3 and 11.4 only
    limit the presets their wizard offers to them (PresetPanel.tsx: "Presets will be limited to the selected
    aircraft"); the items' custom code takes no preset."""
    return {
        "Name": name,
        "ConfigFiles": [{"Label": label, "ReferenceOnly": False, "EmbedContent": True, "ConfigItems": items}],
        "Sim": "msfs",
        "Aircraft": [dict(one) for one in aircraft],
        "Features": {"FSUIPC": False, "ProSim": False},
        "_version": SCHEMA,
    }


def build(family, controllers=UNBOUND, vfr=None, stamp=None):
    """The project of a profile or a part (families/) as a dict. controllers: {1: (name, serial), 2: (name,
    serial)}, the user's joysticks or UNBOUND. vfr: the squawk the VFR key sets (tables()). stamp: the text in
    brackets after the project's name, as the commit (None: none). A part's project names it in its label, which
    MobiFlight shows as the tab it adds."""
    part = hasattr(family, "KIND")             # a part, as a tab of its own beside others: named in its label
    title = family.TITLE if part else family.NAME
    device_tables = tables(family, vfr)
    items = []
    for device in (1, 2):
        name, joystick = controllers[device]
        for button, entry in sorted(device_tables[device].items(), key=lambda kv: BM.BUTTON[device][kv[0]]):
            acts = actions(entry)
            items.append({                     # in the order MobiFlight writes an InputConfigItem's keys
                "button": button_config(acts),
                "Device": {"Type": "Button", "Name": f"Button {BM.BUTTON[device][button] + 1}"},
                "GUID": str(uuid.uuid5(ITEMS, f"{title}/{device}/{button}")),
                "Active": True,
                "Name": f"{button}{', unit 2' if device == 2 else ''}: {label(' '.join(acts.values()))}",
                "Type": "InputConfigItem",
                "Controller": {"Name": name, "Serial": joystick},
            })
    return project(f"{NAME}: {title}{f' ({stamp})' if stamp else ''}", f"{NAME}: {title}" if part else NAME, items)


# the characters Newtonsoft escapes beyond JSON's own (its JavaScriptUtils, StringEscapeHandling.Default), which
# json.dumps() keeps as they are; none of them in a string's JSON text is a line break
NEWTONSOFT_ESCAPES = {"\u0085": "\\u0085", "\u2028": "\\u2028", "\u2029": "\\u2029"}


def dumps(project):
    """A project as MobiFlight writes it (Newtonsoft's Formatting.Indented on Windows): two spaces, CRLF, any other
    character as it is but those Newtonsoft escapes (NEWTONSOFT_ESCAPES), no newline at the end. A file of it is
    written without translating newlines (replacing())."""
    text = json.dumps(project, indent=2, ensure_ascii=False).replace("\n", "\r\n")
    return text.translate(str.maketrans(NEWTONSOFT_ESCAPES))


RETRIES = 5                      # times replacing() tries to replace a file on Windows, RETRY_S apart
RETRY_S = 0.1


def _replace(new, path):
    """os.replace(), tried again on Windows while the file there is open in another program"""
    for attempt in range(RETRIES):
        try:
            return os.replace(new, path)
        except PermissionError:
            if os.name != "nt" or attempt == RETRIES - 1:
                raise
            time.sleep(RETRY_S)


def _field(obj, key, kind):
    """obj[key] if obj is an object and that is a kind, else kind's empty value: a saved project is read as
    it comes, a field of another type is as good as missing"""
    value = obj.get(key) if isinstance(obj, dict) else None
    return value if isinstance(value, kind) else kind()


def controllers_from(path):
    """{1: (name, serial), 2: (name, serial)} from a project saved in MobiFlight with ENT bound in unit 1
    (device 1, Button 83) and in unit 2 (device 2, Button 10). The two are the joysticks of one name of which
    one has a button bound above device 2's last (device 1) and the other not; other joysticks may be bound
    too, and if they form such a pair as well, the one named like the panel wins. A serial is matched in any
    case and kept as it was saved. ValueError for a file that is no project."""
    with open(path, encoding="utf-8-sig") as f:
        try:
            project = json.load(f)
        except ValueError as e:                      # no JSON, or no UTF-8
            raise ValueError(f"{path}: not a MobiFlight project ({e})") from e
    if not isinstance(project, dict):
        raise ValueError(f"{path}: not a MobiFlight project")
    found = {}                   # (name, serial in lower case) -> button numbers bound to it
    saved = {}                   # its key in found -> (name, serial) as first saved
    for config_file in _field(project, "ConfigFiles", list):
        for item in _field(config_file, "ConfigItems", list):
            controller, device = _field(item, "Controller", dict), _field(item, "Device", dict)
            joystick, match = _field(controller, "Serial", str), BUTTON.fullmatch(_field(device, "Name", str))
            if (_field(item, "Type", str) == "InputConfigItem" and SERIAL.fullmatch(lowered(joystick))
                    and match):
                name = controller.get("Name") if isinstance(controller.get("Name"), str) else None   # (as saved)
                key = (name, lowered(joystick))
                saved.setdefault(key, (name, joystick))
                found.setdefault(key, set()).add(int(match[1]))
    pairs = {}
    for name in {c[0] for c in found}:
        joysticks = [c for c in found if c[0] == name]
        high = [c for c in joysticks if max(found[c]) > BM.SIZE[2]]
        if len(joysticks) == 2 and len(high) == 1:
            pairs[name] = {1: saved[high[0]], 2: saved[next(c for c in joysticks if c != high[0])]}
    if len(pairs) > 1 and NAME in pairs:
        pairs = {NAME: pairs[NAME]}
    if len(pairs) != 1:
        raise ValueError(f"{path}: need ENT bound on both joysticks of the panel, in unit 1 (Button 83) and in "
                         f"unit 2 (Button 10); found {len(pairs)} such pairs of joysticks")
    return next(iter(pairs.values()))


@contextlib.contextmanager
def replacing(path, binary=False):
    """A file to write path through: a new file in its folder, which takes path's place once the block ends without
    an error and is removed after any other end, so nothing half written stays and a file already there is left as
    it was. A file there that may not be written is refused before, as opening it would be. A symbolic link is
    followed, so the file it points to is replaced, and a file there keeps its mode. (The new file needs the right
    to make files in the folder, which writing over a file there alone did not.) The new file, ".mobiflight-*.tmp",
    is on the disk before it takes path's place, so a crash leaves the old file or the new one at path, and may leave
    the new file under its own name beside it, to be removed by hand. On Windows, where a
    file another program has open (MobiFlight, an editor, a virus scanner) may not be replaced for a moment, it tries
    again a few times. An error in making the new file or in putting it in path's place names path as given, not the
    new file, which the user never asked for. Text goes out as written, its newlines untranslated (dumps()). A
    device or a pipe there (/dev/null, /dev/stdout) is written to as it is, never replaced."""
    text = {} if binary else {"encoding": "utf-8", "newline": ""}
    if os.path.exists(path) and not os.path.isfile(path) and not os.path.isdir(path):
        f = io.BytesIO() if binary else io.StringIO()     # a zip needs a file it can seek in
        yield f
        with open(path, "wb" if binary else "w", **text) as out:
            out.write(f.getvalue())
        return
    asked, path = path, os.path.realpath(path)
    if os.path.exists(path) and not os.access(path, os.W_OK):
        raise PermissionError(errno.EACCES, os.strerror(errno.EACCES), asked)
    try:
        fd, new = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".mobiflight-", suffix=".tmp")
    except OSError as e:                             # as a folder that is not there
        raise OSError(e.errno, e.strerror, asked) from e
    try:
        with os.fdopen(fd, "wb" if binary else "w", **text) as f:
            yield f
            f.flush()
            os.fsync(f.fileno())
        if os.path.exists(path):
            shutil.copymode(path, new)
        else:                                        # as open() makes it, not mkstemp()'s rw-------
            mask = os.umask(0o22)
            os.umask(mask)
            os.chmod(new, 0o666 & ~mask)
        try:
            _replace(new, path)
        except OSError as e:                         # as a folder of that name
            raise OSError(e.errno, e.strerror, asked) from e
    except BaseException:
        with contextlib.suppress(OSError):
            os.remove(new)
        raise
