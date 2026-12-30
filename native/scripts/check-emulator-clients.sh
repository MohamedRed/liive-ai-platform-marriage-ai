#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
mkdir "$out/demo.bundle"
cat >"$out/demo.bundle/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0"><dict>
  <key>CFBundleIdentifier</key><string>invalid.example.demotest</string>
  <key>JMSandboxProject</key><string>demo-just-married</string>
  <key>JMSandboxWebKey</key><string>offline-test-public-key</string>
</dict></plist>
PLIST

download_library() {
  curl -fsSL --max-time 60 "https://repo.maven.apache.org/maven2/$1" -o "$out/$2.jar"
  echo "$3  $out/$2.jar" | sha256sum -c -
}
download_library com/vaadin/external/google/android-json/0.0.20131108.vaadin1/android-json-0.0.20131108.vaadin1.jar json \
  dfb7bae2f404cfe0b72b4d23944698cb716b7665171812a0a4d0f5926c0fac79
download_library org/jetbrains/kotlinx/kotlinx-coroutines-core-jvm/1.8.1/kotlinx-coroutines-core-jvm-1.8.1.jar coroutines \
  f3d4f5de1c391bbcc20f3b3435ccbac013521e76b6902d7d59635ec15c1f797e

version=$(sed -nE 's/.*gradle-([0-9.]+)-bin.zip/\1/p' android/gradle/wrapper/gradle-wrapper.properties)
gradle_root=${GRADLE_USER_HOME:-$HOME/.gradle}
libs=("$gradle_root"/wrapper/dists/gradle-"$version"-bin/*/gradle-"$version"/lib)
test "${#libs[@]}" -eq 1 && test -d "${libs[0]}" || { echo "Run the Android wrapper first."; exit 1; }
stdlib=("${libs[0]}"/kotlin-stdlib-[0-9]*.jar)
export JM_CLIENT_CLASSES="$out/classes:${stdlib[0]}:$out/json.jar:$out/coroutines.jar"
modules=(ReviewCopy AnswerReview VoiceAccess VideoAccess PhonePolicy WaliExchange Conversation
  SignupReferral AccountRemoval AccountSetup Participation Introduction PartnerPreferences)
kt=() swift=()
for module in "${modules[@]}"; do
  kt+=("android/app/src/main/java/com/justmarriage/app/$module.kt")
  swift+=("ios/JustMarriage/$module.swift")
done
java -cp "${libs[0]}/*" org.jetbrains.kotlin.cli.jvm.K2JVMCompiler -no-stdlib -no-reflect \
  -classpath "${stdlib[0]}:$out/json.jar:$out/coroutines.jar" -d "$out/classes" "${kt[@]}" \
  android/app/src/main/java/com/justmarriage/app/InterviewClient.kt tests/EmulatorClient.kt tests/EmulatorIntroductions.kt

# Only the session configuration changes in this disposable copy. The test protocol handles every URL.
client=ios/JustMarriage/InterviewClient.swift
test "$(grep -Fc 'URLSession(configuration: .ephemeral,' "$client")" = 1
sed 's/URLSession(configuration: \.ephemeral,/URLSession(configuration: LocalProtocol.configuration,/' \
  "$client" >"$out/InterviewClient.swift"
export JM_CLIENT_OUT="$out"
run=()
if [[ -n "${JM_SWIFT_IMAGE:-}" ]]; then
  run=(docker run --rm --pull never --network none -i --user "$(id -u):$(id -g)" -e HOME=/tmp \
    -v "$PWD:/src:ro" -v "$out:$out" -w /src "$JM_SWIFT_IMAGE")
fi
"${run[@]}" swiftc -swift-version 5 "${swift[@]}" "$out/InterviewClient.swift" tests/EmulatorClient.swift tests/EmulatorIntroductions.swift -o "$out/ios"
node ../scripts/registration-smoke/native-clients.cjs
