#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
# Use the Kotlin compiler from the same Gradle distribution as the Android build.
version=$(sed -nE 's/.*gradle-([0-9.]+)-bin.zip/\1/p' android/gradle/wrapper/gradle-wrapper.properties)
gradle_root=${GRADLE_USER_HOME:-$HOME/.gradle}
libs=("$gradle_root"/wrapper/dists/gradle-"$version"-bin/*/gradle-"$version"/lib)
test "${#libs[@]}" -eq 1 && test -d "${libs[0]}" || { echo "Run the Android wrapper first."; exit 1; }
stdlib=("${libs[0]}"/kotlin-stdlib-[0-9]*.jar)
java -cp "${libs[0]}/*" org.jetbrains.kotlin.cli.jvm.K2JVMCompiler -no-stdlib -no-reflect \
  -classpath "${stdlib[0]}" -d "$out" \
  android/app/src/main/java/com/justmarriage/app/{AnswerReview,VoiceAccess,VideoAccess,PhonePolicy,WaliExchange,Conversation,SignupReferral,AccountRemoval,AccountSetup,Participation,Introduction,PartnerPreferences}.kt tests/ReviewTest.kt tests/PhoneTest.kt tests/VideoTest.kt tests/ReferralTest.kt
java -cp "$out:${stdlib[0]}" com.justmarriage.app.ReviewTestKt
