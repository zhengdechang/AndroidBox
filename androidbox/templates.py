"""Templates: how to make a new instance, rather than a copy of an existing one.

A clone copies an instance's data, so the copy carries the same accounts, app IDs and everything an app stored
about the phone. A template keeps only the recipe: hardware, Android version, proxy, the phone model and region
its identity is drawn from, and the apps to install. Every instance made from it starts with a blank Android and
a freshly generated serial, MAC and app ID key, so each one looks like a different phone of the same kind."""
from pathlib import Path

from . import fingerprint, installer, instances, paths, profiles, system

# What a template keeps from an instance besides its identity
FIELDS = ("cores", "ram", "width", "height", "density", "fps", "api", "camera", "block_ads", "eco", "disk", "gpu",
          "muted", "network")
MODEL_FIELDS = ("brand", "manufacturer", "model", "device", "name", "fingerprint")
# How each new instance gets its identity: the template's phone model and region with new per-device IDs, a
# random model in the template's region, or none at all
IDENTITY_MODES = {"same_model": "Same phone model, new IDs", "random_model": "A random phone model, new IDs",
                  "none": "The emulator's own"}
FILE = "templates.json"
CLAUDE = "com.anthropic.claude"
# Apps a template gets by package name rather than by file: from the Play Store on Google Play images, or from an
# APK chosen once and kept here on the rootable images, which have no Play Store
APPS = paths.DATA / "apps"
APP_TYPES = (".apk", ".xapk", ".apks", ".apkm")
STORE_APPS = {CLAUDE: "Claude"}
# Ready to use without saving anything: a rootable Android 16 so the whole identity applies, a common phone, and
# Claude. Saving a template with the same name replaces it
DEFAULT = {
    "name": "Default",
    "builtin": True,
    "instance_name": "Android",
    "width": 1080, "height": 2400, "density": 420,
    "api": "36g",
    "identity_mode": "same_model",
    "device": "Pixel 8",
    "region": "Singapore",
    "proxies": [],
    "apps": [],
    "store_apps": [CLAUDE],
}


def path():
    # Kept in the profile beside presets, so templates follow a synced profile to other PCs
    return profiles.folder() / FILE


def load():
    entries = profiles.read_json(path(), [])
    saved = [entry for entry in entries if isinstance(entry, dict) and entry.get("name")] \
        if isinstance(entries, list) else []
    if any(entry["name"].lower() == DEFAULT["name"].lower() for entry in saved):
        return saved
    return [dict(DEFAULT), *saved]


def find(name):
    return next((entry for entry in load() if entry["name"].lower() == name.lower()), None)


def from_instance(name, instance, mode="same_model", apps=()):
    """A template with this instance's settings. Its data, accounts and IDs are left behind"""
    name = name.strip()[:profiles.NAME_LIMIT].strip()
    if not name:
        raise ValueError("Give the template a name")
    if mode not in IDENTITY_MODES:
        raise ValueError("Unknown identity mode")
    identity = instance.identity or {}
    return {
        # One proxy per line: each new instance takes one no other instance uses, so each gets its own IP
        "proxies": [instance.proxy] if instance.proxy else [],
        "name": name,
        **{key: getattr(instance, key) for key in FIELDS},
        "identity_mode": mode if identity or mode == "random_model" else "none",
        "device": identity.get("preset", fingerprint.RANDOM),
        # A model typed in or read from a real phone has no preset to draw from, so its fields are kept
        "model_fields": {key: identity[key] for key in MODEL_FIELDS if key in identity},
        "region": identity.get("region", "Shanghai"),
        "apps": [str(app) for app in apps],
    }


def saved():
    return [entry for entry in load() if not entry.get("builtin")]


def save(template):
    kept = [entry for entry in saved() if entry["name"].lower() != template["name"].lower()]
    profiles.write_json(path(), [*kept, template])
    return template["name"]


def delete(name):
    # The built-in one can't be deleted; deleting a saved one with its name brings the built-in back
    profiles.write_json(path(), [entry for entry in saved() if entry["name"] != name])


def default(name=""):
    """The template a plain New instance uses: the chosen one if it still exists, else the built-in"""
    return (find(name) if name else None) or find(DEFAULT["name"]) or dict(DEFAULT)


def app_file(package):
    """The APK kept for a package, if one was chosen"""
    return next((APPS / f"{package}{kind}" for kind in APP_TYPES if (APPS / f"{package}{kind}").is_file()), None)


def keep_app_file(package, source):
    """Keep a copy of an app's APK so every new instance on a rootable image can install it"""
    source = Path(source)
    if source.suffix.lower() not in APP_TYPES:
        raise ValueError("Choose an .apk, .xapk, .apks or .apkm file")
    APPS.mkdir(parents=True, exist_ok=True)
    for old in APPS.glob(f"{package}.*"):
        old.unlink()
    target = APPS / f"{package}{source.suffix.lower()}"
    target.write_bytes(source.read_bytes())
    return target


def store_app_plan(template, api):
    """For each of the template's store apps, what to do once Android is up: install a kept file, open its Play
    Store page, or nothing because neither is available. Returns (files, play packages, missing packages)"""
    files, play, missing = [], [], []
    for package in template.get("store_apps", []):
        kept = app_file(package)
        if kept:
            files.append(str(kept))
        elif installer.has_playstore(api):
            play.append(package)
        else:
            missing.append(package)
    return files, play, missing


def identity_for(template, api, rng=None):
    """A new identity for one instance made from the template"""
    mode = template.get("identity_mode", "none")
    if mode == "none":
        return {}
    region = template.get("region", "Shanghai")
    if mode == "random_model":
        return fingerprint.generate(fingerprint.RANDOM, region, api, rng)
    device = template.get("device", fingerprint.RANDOM)
    identity = fingerprint.generate(device, region, api, rng)
    model = template.get("model_fields") or {}
    if device not in fingerprint.DEVICES and model:
        # Not one of the known phones but one typed in or read from a real phone: keep it as it was saved. Real
        # phones of one model share their fingerprint, so only the per-device IDs differ
        identity.update(model)
        identity["preset"] = device
    return identity


def pick_proxy(template, everyone):
    """The first of the template's proxies no instance uses yet, or round the list again once all are taken"""
    proxies = [proxy.strip() for proxy in template.get("proxies", []) if proxy.strip()]
    if not proxies:
        return ""
    used = [instance.proxy for instance in everyone]
    free = [proxy for proxy in proxies if proxy not in used]
    return free[0] if free else min(proxies, key=used.count)


def numbered(base, taken):
    """base 1, base 2 and so on, skipping names already used"""
    taken = {name.lower() for name in taken}
    number = 1
    while f"{base} {number}".lower() in taken:
        number += 1
    return f"{base} {number}"


def create(everyone, template, name=None, storage_path="", rng=None):
    """A brand-new instance from the template: its own empty data and a fresh identity. Returns the instance and
    the template's apps that still exist on this PC, to install once Android is up"""
    hardware = {key: template[key] for key in FIELDS if key in template}
    if hardware.get("api") not in installer.ANDROID_VERSIONS:
        hardware.pop("api", None)
    if "cores" not in hardware or "ram" not in hardware:
        # The built-in template leaves these to suit the PC
        hardware["cores"], hardware["ram"] = system.suggested_hardware()
    api = hardware.get("api", installer.DEFAULT_API)
    hardware["identity"] = identity_for(template, api, rng)
    hardware["template"] = template["name"]
    hardware["proxy"] = pick_proxy(template, everyone)
    if storage_path:
        hardware["storage_path"] = storage_path
    base = template.get("instance_name") or template["name"]
    name = (name or "").strip() or numbered(base, [instance.name for instance in everyone])
    instance = instances.create(everyone, name[:profiles.NAME_LIMIT], **hardware)
    apps = [app for app in template.get("apps", []) if Path(app).is_file()]
    return instance, apps + store_app_plan(template, instance.api)[0]


def create_many(everyone, template, count, storage_path="", rng=None):
    """Several instances from one template, each its own phone. Stops early when Androidbox runs out of slots"""
    made = []
    for _ in range(count):
        try:
            instances.free_slot(everyone)
        except RuntimeError:
            break
        made.append(create(everyone, template, storage_path=storage_path, rng=rng))
    return made


def describe(template):
    cores, ram = system.suggested_hardware()
    example = instances.from_dict({"cores": cores, "ram": ram, **template}, id="template", slot=0)
    mode = template.get("identity_mode", "none")
    who = {"same_model": template.get("device", ""), "random_model": "random phone", "none": "emulator"}[mode]
    if mode == "same_model" and template.get("device") not in fingerprint.DEVICES:
        who = (template.get("model_fields") or {}).get("model", "custom phone")
    parts = [example.android, example.resolution, f"{example.cores} cores", f"{example.ram // 1024} GB", who]
    if mode != "none":
        parts.append(template.get("region", ""))
    proxies = template.get("proxies", [])
    if len(proxies) == 1:
        parts.append(instances.proxy_label(proxies[0]))
    elif proxies:
        parts.append(f"{len(proxies)} proxies")
    if template.get("apps"):
        parts.append(f"{len(template['apps'])} apps")
    for package in template.get("store_apps", []):
        parts.append(STORE_APPS.get(package, package))
    return "  ·  ".join(part for part in parts if part)
