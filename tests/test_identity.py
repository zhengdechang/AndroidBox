"""Device identities and templates. Run from the repo root: python -m unittest discover tests"""
import os
import random
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("ANDROIDBOX_HOME", tempfile.mkdtemp(prefix="androidbox-test-"))
os.environ.setdefault("LOCALAPPDATA", tempfile.mkdtemp(prefix="androidbox-local-"))

from androidbox import emulator, fingerprint, installer, instances, paths, profiles, templates  # noqa: E402

GETPROP = """[ro.product.brand]: [samsung]
[ro.product.manufacturer]: [samsung]
[ro.product.model]: [SM-S9280]
[ro.product.device]: [e3q]
[ro.product.name]: [e3qzcx]
[ro.build.fingerprint]: [samsung/e3qzcx/e3q:14/UP1A.231005.007/S9280ZCU2AXD1:user/release-keys]
[ro.serialno]: [R5CW1234567]
"""
SSAID = """<?xml version='1.0' encoding='utf-8' standalone='yes' ?>
<settings version="-1">
  <setting id="0" name="userkey" value="6BA2FFD2" package="android" defaultValue="6BA2FFD2" defaultSysSet="true" tag="null" />
  <setting id="1" name="10144" value="6d20e5152059fb54" package="com.google.android.gms" defaultValue="6d20e5152059fb54" defaultSysSet="false" tag="null" />
</settings>
"""


class Identity(unittest.TestCase):
    def test_generated_identity_is_valid(self):
        for device in [*fingerprint.DEVICES, fingerprint.RANDOM]:
            identity = fingerprint.generate(device, "Tokyo", "36", random.Random(device))
            self.assertEqual(fingerprint.problems(identity), [], device)
            self.assertEqual(identity["timezone"], "Asia/Tokyo")

    def test_fingerprint_follows_the_image_android(self):
        self.assertIn(":16/", fingerprint.generate("Pixel 8", api="36")["fingerprint"])
        self.assertIn(":11/", fingerprint.generate("Pixel 8", api="30g")["fingerprint"])

    def test_mac_is_locally_administered_unicast(self):
        for seed in range(50):
            first = int(fingerprint.new_mac(random.Random(seed)).split(":")[0], 16)
            self.assertEqual(first & 0x03, 0x02)

    def test_regenerate_keeps_model_but_changes_ids(self):
        rng = random.Random(1)
        one = fingerprint.generate("Xiaomi 14", "Beijing", "36", rng)
        two = fingerprint.regenerate(one, "36", rng)
        for key in ("model", "fingerprint", "timezone"):
            self.assertEqual(one[key], two[key])
        for key in ("serial", "mac", "android_key"):
            self.assertNotEqual(one[key], two[key])

    def test_model_is_read_from_a_real_phone_but_not_its_serial(self):
        found = fingerprint.parse_getprop(GETPROP)
        self.assertEqual(found["model"], "SM-S9280")
        self.assertTrue(found["fingerprint"].startswith("samsung/"))
        self.assertNotIn("serial", found)

    def test_build_prop_file_is_read_too(self):
        found = fingerprint.parse_getprop("# x\nro.product.model=Pixel 8\nro.product.brand=google\n")
        self.assertEqual(found, {"model": "Pixel 8", "brand": "google"})

    def test_bad_values_are_refused(self):
        identity = fingerprint.generate("Pixel 8")
        self.assertTrue(fingerprint.problems({**identity, "model": "x'; reboot"}))
        self.assertTrue(fingerprint.problems({**identity, "mac": "zz:00"}))
        self.assertTrue(fingerprint.problems({**identity, "serial": "a b"}))
        self.assertTrue(fingerprint.problems({**identity, "latitude": 100}))

    def test_build_prop_sets_every_partition(self):
        text = fingerprint.build_prop(fingerprint.generate("vivo X100"))
        self.assertTrue(text.startswith(fingerprint.BEGIN) and text.rstrip().endswith(fingerprint.END))
        for line in ("ro.product.model=V2309A", "ro.product.vendor.model=V2309A", "ro.product.product.brand=vivo"):
            self.assertIn(line, text)

    def test_new_app_id_key_drops_stored_app_ids(self):
        key = "A" * 64
        rewritten = fingerprint.with_android_key(SSAID, key)
        self.assertIn(f'value="{key}" package="android" defaultValue="{key}"', rewritten)
        self.assertNotIn("com.google.android.gms", rewritten)
        self.assertIn("</settings>", rewritten)

    def test_signature_changes_with_the_identity(self):
        identity = fingerprint.generate("Pixel 8", rng=random.Random(3))
        self.assertEqual(fingerprint.signature(identity), fingerprint.signature(dict(identity)))
        self.assertNotEqual(fingerprint.signature(identity), fingerprint.signature({**identity, "serial": "ABC123"}))
        self.assertEqual(fingerprint.signature({}), "")

    def test_launch_arguments(self):
        identity = fingerprint.generate("Pixel 8", "Berlin")
        args = fingerprint.launch_arguments(identity)
        self.assertIn(f"androidboot.serialno={identity['serial']}", args)
        self.assertEqual(args[args.index("-timezone") + 1], "Europe/Berlin")
        self.assertNotIn("-change-locale", args)
        self.assertIn("-change-locale", fingerprint.launch_arguments(identity, first=True))
        self.assertEqual(fingerprint.launch_arguments({}), [])


class RootableImages(unittest.TestCase):
    def test_rootable_api_uses_the_google_apis_image(self):
        self.assertEqual(installer.image_tag("36g"), "google_apis")
        self.assertEqual(installer.image_dir("36g").as_posix(), "system-images/android-36/google_apis/x86_64")
        self.assertTrue(installer.rootable("36g"))
        self.assertFalse(installer.rootable("36"))
        self.assertFalse(installer.has_playstore("36g"))
        self.assertEqual(installer.image_dir("36").as_posix(),
                         "system-images/android-36/google_apis_playstore/x86_64")
        self.assertFalse(installer.needs_legacy_emulator("36g"))

    def test_rootable_avd_targets_the_plain_api_level(self):
        everyone = []
        instance = instances.create(everyone, "Rooted", api="36g")
        marker = (paths.AVD_HOME / f"{instance.id}.ini").read_text()
        config = (instance.folder / "config.ini").read_text()
        self.assertIn("target=android-36\n", marker)
        self.assertIn("tag.id=google_apis\n", config)
        self.assertIn("PlayStore.enabled=false\n", config)
        instances.forget(everyone, instance)
        instances.erase(instance)

    def test_rootable_instance_is_recovered_as_rootable(self):
        everyone = []
        instance = instances.create(everyone, "Lost", api="30g")
        found = []
        instances.recover(found)
        self.assertEqual(next(item for item in found if item.id == instance.id).api, "30g")
        instances.forget(everyone, instance)
        instances.erase(instance)


class Templates(unittest.TestCase):
    def setUp(self):
        self.everyone = []
        source = instances.Instance(id="src", name="Source", slot=0, api="36g", cores=2, ram=3072,
                                    proxy="socks5://a:b@1.2.3.4:1080",
                                    identity=fingerprint.generate("Galaxy A54", "Jakarta", "36g"))
        self.source = source
        self.template = templates.from_instance("Shop phones", source)
        self.template["proxies"] = ["1.1.1.1:8080", "2.2.2.2:8080"]

    def tearDown(self):
        for instance in list(self.everyone):
            instances.forget(self.everyone, instance)
            instances.erase(instance)

    def test_template_keeps_the_recipe_not_the_ids(self):
        self.assertEqual(self.template["device"], "Galaxy A54")
        self.assertEqual(self.template["region"], "Jakarta")
        self.assertEqual(self.template["cores"], 2)
        self.assertNotIn("identity", self.template)
        self.assertNotIn("serial", str(self.template))

    def test_each_instance_is_a_new_phone_of_the_same_kind(self):
        made = templates.create_many(self.everyone, self.template, 3, rng=random.Random(5))
        self.assertEqual(len(made), 3)
        ids = [instance.identity for instance, _ in made]
        self.assertEqual({identity["model"] for identity in ids}, {"SM-A5460"})
        for key in ("serial", "mac", "android_key"):
            self.assertEqual(len({identity[key] for identity in ids}), 3, key)
        for instance, _ in made:
            self.assertEqual(instance.api, "36g")
            self.assertEqual(instance.template, "Shop phones")
            self.assertEqual(instance.identity_applied, "")
            # A fresh AVD: only the config Androidbox wrote, no copied data
            self.assertEqual(sorted(path.name for path in instance.folder.iterdir()), ["config.ini"])
        self.assertEqual([instance.name for instance, _ in made], ["Shop phones 1", "Shop phones 2", "Shop phones 3"])

    def test_proxies_are_shared_out(self):
        made = templates.create_many(self.everyone, self.template, 3)
        self.assertEqual([instance.proxy for instance, _ in made], ["1.1.1.1:8080", "2.2.2.2:8080", "1.1.1.1:8080"])

    def test_random_model_mode(self):
        self.template["identity_mode"] = "random_model"
        identity = templates.identity_for(self.template, "36", random.Random(2))
        self.assertEqual(fingerprint.problems(identity), [])

    def test_no_identity_mode(self):
        self.template["identity_mode"] = "none"
        instance, _ = templates.create(self.everyone, self.template)
        self.assertEqual(instance.identity, {})

    def test_model_from_a_real_phone_is_kept(self):
        self.source.identity.update(fingerprint.parse_getprop(GETPROP), preset="SM-S9280")
        template = templates.from_instance("Real", self.source)
        identity = templates.identity_for(template, "36g", random.Random(1))
        self.assertEqual(identity["model"], "SM-S9280")
        self.assertTrue(identity["fingerprint"].startswith("samsung/e3qzcx/e3q:14/"))

    def test_only_apps_still_on_this_pc_are_installed(self):
        with tempfile.NamedTemporaryFile(suffix=".apk", delete=False) as apk:
            pass
        self.template["apps"] = [apk.name, "/nowhere/gone.apk"]
        _, apps = templates.create(self.everyone, self.template)
        self.assertEqual(apps, [apk.name])
        os.unlink(apk.name)

    def test_saved_and_loaded_from_the_profile(self):
        templates.save(self.template)
        self.assertEqual(templates.find("shop PHONES")["region"], "Jakarta")
        templates.delete("Shop phones")
        self.assertIsNone(templates.find("Shop phones"))

    def test_default_template_is_built_in(self):
        default = templates.default()
        self.assertEqual(default["name"], "Default")
        self.assertIn(templates.CLAUDE, default["store_apps"])
        self.assertEqual(templates.find("default")["device"], "Pixel 8")
        # Never written out, and can't be deleted
        templates.delete("Default")
        self.assertIsNotNone(templates.find("Default"))
        self.assertNotIn("Default", str(profiles.read_json(templates.path(), [])))

    def test_default_template_makes_a_full_identity_phone(self):
        instance, _ = templates.create(self.everyone, templates.default(), rng=random.Random(3))
        self.assertEqual(instance.name, "Android 1")
        self.assertEqual(instance.api, "36g")
        self.assertEqual(instance.identity["model"], "Pixel 8")
        self.assertEqual(fingerprint.problems(instance.identity), [])
        self.assertGreaterEqual(instance.cores, 2)

    def test_chosen_default_falls_back_to_the_built_in(self):
        templates.save(self.template)
        self.assertEqual(templates.default("Shop phones")["name"], "Shop phones")
        templates.delete("Shop phones")
        self.assertEqual(templates.default("Shop phones")["name"], "Default")

    def test_saving_one_named_default_replaces_the_built_in(self):
        self.template["name"] = "Default"
        templates.save(self.template)
        self.assertEqual(templates.default()["region"], "Jakarta")
        self.assertEqual(len([entry for entry in templates.load() if entry["name"] == "Default"]), 1)
        templates.delete("Default")
        self.assertTrue(templates.default().get("builtin"))

    def test_claude_comes_from_play_or_a_kept_apk(self):
        default = templates.default()
        for kept in templates.APPS.glob("*"):
            kept.unlink()
        self.assertEqual(templates.store_app_plan(default, "36"), ([], [templates.CLAUDE], []))
        self.assertEqual(templates.store_app_plan(default, "36g"), ([], [], [templates.CLAUDE]))
        with tempfile.NamedTemporaryFile(suffix=".apk", delete=False) as apk:
            apk.write(b"PK")
        kept = templates.keep_app_file(templates.CLAUDE, apk.name)
        os.unlink(apk.name)
        self.assertEqual(templates.store_app_plan(default, "36g"), ([str(kept)], [], []))
        _, apps = templates.create(self.everyone, default)
        self.assertEqual(apps, [str(kept)])
        with self.assertRaises(ValueError):
            templates.keep_app_file(templates.CLAUDE, "/tmp/notes.txt")
        kept.unlink()

    def test_old_instances_without_identity_still_load(self):
        old = {"id": "boxold", "name": "Old", "slot": 3}
        instance = instances.from_dict(old)
        self.assertEqual(instance.identity, {})
        self.assertEqual(emulator.Emulator(instance).apply_identity({}, True), "")


if __name__ == "__main__":
    unittest.main()
