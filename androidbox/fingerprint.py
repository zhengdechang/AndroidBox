"""Device identities: what an instance tells apps about the phone it is, for testing your own app's device
fingerprinting and risk control against many distinct-looking devices.

What can be set depends on the Android image:
- Any image: serial number, time zone, language and GPS location
- The rootable Google APIs images only: model, brand, maker, build fingerprint, Wi-Fi MAC and the key Android
  derives every app's ANDROID_ID from. These need root to rewrite build.prop and Android's settings files, which
  the Google Play images don't allow
- Nothing: the IMEI (the emulator hard-codes 867400022047199 for every instance), hardware attestation, Play
  Integrity, the goldfish/ranchu kernel and devices, and the CPU. A risk-control system that checks those still
  sees an emulator, and that is worth knowing about your own app"""
import hashlib
import json
import random
import re
import string

# Real phones, as their own build.prop describes them. The build ID and incremental only shape the fingerprint
# text; its Android version always follows the instance's image, since a mismatch is itself a giveaway
DEVICES = {
    "Pixel 8": {"brand": "google", "manufacturer": "Google", "model": "Pixel 8", "device": "shiba",
                "name": "shiba", "build_id": "AP2A.240805.005", "incremental": "12025142"},
    "Pixel 7a": {"brand": "google", "manufacturer": "Google", "model": "Pixel 7a", "device": "lynx",
                 "name": "lynx", "build_id": "AP2A.240805.005", "incremental": "12025142"},
    "Galaxy S24 Ultra": {"brand": "samsung", "manufacturer": "samsung", "model": "SM-S9280", "device": "e3q",
                         "name": "e3qzcx", "build_id": "UP1A.231005.007", "incremental": "S9280ZCU2AXD1"},
    "Galaxy A54": {"brand": "samsung", "manufacturer": "samsung", "model": "SM-A5460", "device": "a54x",
                   "name": "a54xzcx", "build_id": "UP1A.231005.007", "incremental": "A5460ZCU4CXC2"},
    "Xiaomi 14": {"brand": "Xiaomi", "manufacturer": "Xiaomi", "model": "23127PN0CC", "device": "houji",
                  "name": "houji", "build_id": "UKQ1.230804.001", "incremental": "V816.0.5.0.UNCCNXM"},
    "Redmi Note 13 Pro": {"brand": "Redmi", "manufacturer": "Xiaomi", "model": "2312DRA50C", "device": "garnet",
                          "name": "garnet", "build_id": "UKQ1.231003.002", "incremental": "V816.0.3.0.UNRCNXM"},
    "OPPO Find X7": {"brand": "OPPO", "manufacturer": "OPPO", "model": "PHZ110", "device": "OP5D2BL1",
                     "name": "PHZ110", "build_id": "UKQ1.231108.001", "incremental": "U.1b0a8f5_1"},
    "vivo X100": {"brand": "vivo", "manufacturer": "vivo", "model": "V2309A", "device": "PD2309",
                  "name": "PD2309", "build_id": "UP1A.231005.007", "incremental": "compiler10231920"},
    "OnePlus 12": {"brand": "OnePlus", "manufacturer": "OnePlus", "model": "PJD110", "device": "OP595DL1",
                   "name": "PJD110", "build_id": "UKQ1.230924.001", "incremental": "U.R4T3.1a0b2c3"},
}
RANDOM = "random"

# Where the phone is: its time zone, language and a point the GPS reports, nudged a little per identity
REGIONS = {
    "Shanghai": ("Asia/Shanghai", "zh-CN", 31.2304, 121.4737),
    "Beijing": ("Asia/Shanghai", "zh-CN", 39.9042, 116.4074),
    "Shenzhen": ("Asia/Shanghai", "zh-CN", 22.5431, 114.0579),
    "Hong Kong": ("Asia/Hong_Kong", "zh-HK", 22.3193, 114.1694),
    "Taipei": ("Asia/Taipei", "zh-TW", 25.0330, 121.5654),
    "Tokyo": ("Asia/Tokyo", "ja-JP", 35.6762, 139.6503),
    "Seoul": ("Asia/Seoul", "ko-KR", 37.5665, 126.9780),
    "Singapore": ("Asia/Singapore", "en-SG", 1.3521, 103.8198),
    "Jakarta": ("Asia/Jakarta", "id-ID", -6.2088, 106.8456),
    "Ho Chi Minh City": ("Asia/Ho_Chi_Minh", "vi-VN", 10.8231, 106.6297),
    "London": ("Europe/London", "en-GB", 51.5072, -0.1276),
    "Berlin": ("Europe/Berlin", "de-DE", 52.5200, 13.4050),
    "New York": ("America/New_York", "en-US", 40.7128, -74.0060),
    "Los Angeles": ("America/Los_Angeles", "en-US", 34.0522, -118.2437),
}
# Android releases by API level, for the fingerprint text
RELEASES = {"36": "16", "35": "15", "34": "14", "33": "13", "31": "12", "30": "11", "16": "4.1"}
# What a phone's identity holds, in the order it's shown and edited
FIELDS = ("brand", "manufacturer", "model", "device", "name", "fingerprint", "serial", "android_key", "mac",
          "timezone", "locale", "latitude", "longitude")
# The fields only a rootable image can take
ROOT_ONLY = ("brand", "manufacturer", "model", "device", "name", "fingerprint", "android_key", "mac")
SERIAL = re.compile(r"^[A-Za-z0-9]{6,20}$")
MAC = re.compile(r"^[0-9a-f]{2}(:[0-9a-f]{2}){5}$")
LOCALE = re.compile(r"^[a-z]{2,3}(-[A-Z][A-Za-z]{1,3})?$")
BEGIN = "# androidbox-identity begin"
END = "# androidbox-identity end"


def fingerprint_text(device, api):
    release = RELEASES.get(api.rstrip("g"), "16")
    return (f"{device['brand']}/{device['name']}/{device['device']}:{release}/{device['build_id']}/"
            f"{device['incremental']}:user/release-keys")


def new_serial(rng, brand=""):
    # Samsung serials start R, and others are mostly hex-like; an emulator's starts EMULATOR, which is what this
    # replaces
    alphabet = string.ascii_uppercase + string.digits
    if brand.lower() == "samsung":
        return "R" + rng.choice("35FG") + "".join(rng.choice(alphabet) for _ in range(9))
    return "".join(rng.choice("0123456789abcdef") for _ in range(rng.choice((8, 12, 16))))


def new_mac(rng):
    # Android 10 and later give each Wi-Fi network a random, locally administered MAC, so that's what a real
    # phone shows: the second-lowest bit of the first byte set, the lowest clear
    first = (rng.randrange(256) | 0x02) & 0xFE
    return ":".join(f"{byte:02x}" for byte in [first, *(rng.randrange(256) for _ in range(5))])


def generate(device=RANDOM, region="Shanghai", api="36", rng=None):
    """A fresh identity: the given phone model (or a random one), with a new serial, MAC and app ID key, in the
    given region with its GPS point nudged by up to a few kilometres"""
    rng = rng or random.SystemRandom()
    if device not in DEVICES:
        device = rng.choice(sorted(DEVICES))
    spec = DEVICES[device]
    timezone, locale, latitude, longitude = REGIONS.get(region, REGIONS["Shanghai"])
    return {
        "preset": device,
        "region": region if region in REGIONS else "Shanghai",
        **{key: spec[key] for key in ("brand", "manufacturer", "model", "device", "name")},
        "fingerprint": fingerprint_text(spec, api),
        "serial": new_serial(rng, spec["brand"]),
        # Android 8 and later derive each app's ANDROID_ID from this key, the app's signing key and the user, so
        # one key means one stable set of app IDs, like one phone
        "android_key": "".join(rng.choice("0123456789ABCDEF") for _ in range(64)),
        "mac": new_mac(rng),
        "timezone": timezone,
        "locale": locale,
        "latitude": round(latitude + rng.uniform(-0.03, 0.03), 6),
        "longitude": round(longitude + rng.uniform(-0.03, 0.03), 6),
    }


def regenerate(identity, api="36", rng=None):
    """The same phone model and region, but every per-device ID new: what a second unit of the same phone in the
    same city looks like"""
    rng = rng or random.SystemRandom()
    fresh = dict(identity)
    fresh["serial"] = new_serial(rng, identity.get("brand", ""))
    fresh["android_key"] = "".join(rng.choice("0123456789ABCDEF") for _ in range(64))
    fresh["mac"] = new_mac(rng)
    return fresh


def parse_getprop(text):
    """An identity's phone fields from what `adb shell getprop` prints on a real phone, so an instance can
    claim to be exactly that model. Only the model fields: per-device IDs are never copied from a real phone"""
    props = dict(re.findall(r"^\[([^\]]+)\]:\s*\[([^\]]*)\]", text, re.MULTILINE))
    if not props:
        # A build.prop file, key=value
        props = dict(line.split("=", 1) for line in text.splitlines() if "=" in line and not line.startswith("#"))
        props = {key.strip(): value.strip() for key, value in props.items()}

    def first(*keys):
        return next((props[key] for key in keys if props.get(key)), "")

    found = {
        "brand": first("ro.product.brand", "ro.product.vendor.brand", "ro.product.product.brand"),
        "manufacturer": first("ro.product.manufacturer", "ro.product.vendor.manufacturer"),
        "model": first("ro.product.model", "ro.product.vendor.model", "ro.product.product.model"),
        "device": first("ro.product.device", "ro.product.vendor.device", "ro.build.product"),
        "name": first("ro.product.name", "ro.product.vendor.name", "ro.product.product.name"),
        "fingerprint": first("ro.build.fingerprint", "ro.vendor.build.fingerprint", "ro.product.build.fingerprint"),
    }
    return {key: value for key, value in found.items() if value}


def problems(identity):
    """Plain-language reasons an identity can't be used, empty when it's fine"""
    notes = []
    for key in ("brand", "manufacturer", "model", "device", "name", "fingerprint"):
        value = str(identity.get(key, ""))
        if not value or any(char in value for char in "\n\r\"'`$\\"):
            notes.append(f"The {key} is blank or has characters Android can't take")
    if not SERIAL.match(str(identity.get("serial", ""))):
        notes.append("The serial number should be 6 to 20 letters and digits")
    if not MAC.match(str(identity.get("mac", ""))):
        notes.append("The MAC address should look like 3c:5a:b4:11:22:33")
    if not re.fullmatch(r"[0-9A-F]{64}", str(identity.get("android_key", ""))):
        notes.append("The app ID key should be 64 hex digits")
    if not LOCALE.match(str(identity.get("locale", ""))):
        notes.append("The language should look like zh-CN or en-US")
    if not re.fullmatch(r"[A-Za-z]+(/[A-Za-z0-9_+-]+)+|UTC", str(identity.get("timezone", ""))):
        notes.append("The time zone should look like Asia/Shanghai")
    try:
        if not (-90 <= float(identity.get("latitude", 0)) <= 90 and -180 <= float(identity.get("longitude", 0)) <= 180):
            raise ValueError
    except (TypeError, ValueError):
        notes.append("The location should be a latitude and longitude")
    return notes


def signature(identity):
    """Changes whenever the identity does. Quick Boot brings back the serial, language and files of the identity
    it was saved with, so a changed one needs a full start and writing into Android again"""
    if not identity:
        return ""
    values = {key: identity.get(key) for key in FIELDS}
    return hashlib.sha256(json.dumps(values, sort_keys=True).encode()).hexdigest()[:16]


def build_prop(identity):
    """The lines appended to /product/etc/build.prop. Android reads the product partition's properties last, so
    these win over the image's own, and each partition's copy is set too since apps can read any of them"""
    lines = [BEGIN]
    for key in ("brand", "manufacturer", "model", "device", "name"):
        value = identity[key]
        lines.append(f"ro.product.{key}={value}")
        for partition in ("product", "vendor", "system", "system_ext", "odm"):
            lines.append(f"ro.product.{partition}.{key}={value}")
    for key in ("ro.build.fingerprint", "ro.product.build.fingerprint", "ro.vendor.build.fingerprint",
                "ro.system.build.fingerprint", "ro.bootimage.build.fingerprint"):
        lines.append(f"{key}={identity['fingerprint']}")
    lines.append(END)
    return "\n".join(lines) + "\n"


def launch_arguments(identity, first=False):
    """Emulator options for what any image can take. The language one restarts Android's framework, so it's only
    given on the first start with a new identity"""
    if not identity:
        return []
    args = []
    if first and LOCALE.match(str(identity.get("locale", ""))):
        args += ["-change-locale", identity["locale"]]
    if SERIAL.match(str(identity.get("serial", ""))):
        # -android-serialno crashes the current emulator, but the kernel option it would set works
        args += ["-append-userspace-opt", f"androidboot.serialno={identity['serial']}"]
    if identity.get("timezone"):
        args += ["-timezone", identity["timezone"]]
    return args


def with_android_key(xml, key):
    """Android's per-app ID file with a new key and every app's stored ID dropped, so each app gets a new
    ANDROID_ID derived from the new key the next time it asks"""
    xml = re.sub(r'(name="userkey" value=")[0-9A-Fa-f]+(" package="android" defaultValue=")[0-9A-Fa-f]+',
                 rf"\g<1>{key}\g<2>{key}", xml)
    return "\n".join(line for line in xml.splitlines()
                     if "<setting " not in line or 'name="userkey"' in line) + "\n"


def summary(identity):
    if not identity:
        return "The emulator's own (sdk_gphone64_x86_64)"
    return (f"{identity.get('manufacturer', '')} {identity.get('model', '')}  ·  {identity.get('serial', '')}  ·  "
            f"{identity.get('timezone', '')}  ·  {identity.get('locale', '')}")
