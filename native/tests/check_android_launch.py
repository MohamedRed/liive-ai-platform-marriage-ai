"""Check the merged Android manifests and generated preview flags after Gradle."""
import argparse
from pathlib import Path
from xml.etree import ElementTree as ET

app = Path(__file__).resolve().parents[1] / "android/app"
build = app / "build"
android = "{http://schemas.android.com/apk/res/android}"


def inspect(variant: str, preview: bool, referral: bool):
    manifest = build / f"intermediates/merged_manifest/{variant}/process{variant.title()}MainManifest/AndroidManifest.xml"
    root = ET.parse(manifest).getroot()
    assert root.get("package") == "com.justmarriage"
    application = root.find("application")
    assert application is not None
    assert application.get(android + "allowBackup") == "false"
    assert application.get(android + "dataExtractionRules") == "@xml/data_extraction_rules"
    activity = application.find(f"activity[@{android}name='com.justmarriage.app.MainActivity']")
    assert activity is not None
    schemes = [(data.get(android + "scheme"), data.get(android + "host"))
               for data in activity.findall("intent-filter/data")]
    assert (("justmarriage", "visual") in schemes) == preview
    assert any(scheme == "https" for scheme, _ in schemes) == referral
    flags = build / f"generated/source/buildConfig/{variant}/com/justmarriage/BuildConfig.java"
    assert f"boolean VISUAL_PREVIEW = {str(preview).lower()};" in flags.read_text()
    print(f"Android {variant} launch and backup settings passed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--configured", action="store_true")
    parser.add_argument("--referral", action="store_true")
    options = parser.parse_args()
    inspect("debug", not options.configured and not options.referral, options.referral)
    inspect("release", False, options.referral)
    rules = ET.parse(app / "src/main/res/xml/data_extraction_rules.xml")
    for action in ("cloud-backup", "device-transfer"):
        excluded = {item.get("domain") for item in rules.findall(f"{action}/exclude") if item.get("path") == "."}
        assert excluded == {"root", "file", "database", "sharedpref", "external", "device_root", "device_file",
                            "device_database", "device_sharedpref"}
