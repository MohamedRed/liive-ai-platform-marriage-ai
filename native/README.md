# Just Married native apps

These standalone apps use the design system in `native_handoff`.

- `android/` — Jetpack Compose Android app using `RootScreen()`
- `ios/` — SwiftUI iOS app using `RootView()` with an XcodeGen project spec

Normal launch opens Profile. In a configured sandbox it supports [email registration and identity status](../docs/identity-verification.md#native-email-registration). A separate project setting enables [owner account removal](../docs/account-removal.md#native-profile). Optional [native signup links](../docs/referrals.md#native-signup-links) share the web signup path. The selected language applies across tabs. Only unconfigured debug builds accept visual launch keys. The display name is Just Married. The package and bundle identifiers are unchanged.

Talk and Review support [voice sessions and answer confirmation](docs/ANSWER_REVIEW.md). Settings supports [matching participation and withdrawal](../docs/referrals.md#matching-participation) and [partner preferences](../docs/partner-preferences.md) through separate actions. The Wali tab supports the [private invitation exchange](../docs/wali-invitations.md#native-exchange). Matches and Wali read [current proposals and decisions](../docs/introductions.md#native-review). Participants can exchange [messages visible to both walis](../docs/introductions.md#supervised-messages) after all four decisions. The native previews remain available for visual checks. They do not establish identity, matching, payment or introduction status.

Production backend requirements are captured in `docs/SERVICE_CONTRACTS.md`; it maps the Android/iOS service interfaces to the API semantics required before preview blockers can become real user flows.

## Validate on this Linux environment

```bash
python3 validate_native_projects.py
# or from the repository root:
yarn validate:native
```

The validator is intentionally Linux-safe and now fails if native preview code regresses into misleading production behavior, including fake OTP success, prefilled OTP digits, fake wali notification success, missing service-boundary copy, or oversized Swift/Kotlin files.

Run the same Linux-safe validation/build gates locally:

```bash
native/scripts/run-native-ci-locally.sh
```

This runs the native validator, Swift/Kotlin file-size gate, iOS AppIcon JSON validation, Android Gradle wrapper check, Android `assembleDebug`, and whitespace checks. On macOS with `xcodegen` and `xcodebuild` installed, the same script also generates and builds the iOS project.

## Appetize/Appetizer upload

After the Android debug APK is built, upload it to Appetize from a developer machine or CI environment with:

```bash
APPETIZE_API_TOKEN=... native/scripts/upload-android-to-appetize.sh
```

Optional environment variables:

- `APPETIZE_PUBLIC_KEY` — update an existing Appetize app instead of creating a new one
- `APK_PATH` — upload a specific APK path
- `APPETIZE_TIMEOUT` — Appetize session timeout; default `120`
- `APPETIZE_NOTE` — management-dashboard note for the upload

The script prints `APPETIZE_PUBLIC_KEY` and `APPETIZE_URL` on success. It refuses to upload when `APPETIZE_API_TOKEN` is missing, so credentials are never faked or embedded in the repo.

## Visual parity launch states

Use an unconfigured debug build for screenshots. Release builds ignore preview arguments and Android omits the visual URL scheme. A build with Firebase, a referral domain or a voice or video host also ignores preview launches. The in-app notification bell belongs to visual previews. The signed-in alert controls are in Settings. Android excludes local app files from backup and device transfer.

The available keys are

`onboarding`, `talk-active`, `talk-idle`, `talk-type`, `matches`, `match-detail`, `profile`, `wali`, `verification`, `chat`, `settings`.

Android:

```bash
adb shell am start -n com.justmarriage/.app.MainActivity --es visual_screen match-detail
adb shell am start -a android.intent.action.VIEW -d "justmarriage://visual?screen=chat"
```

iOS simulator:

```bash
xcrun simctl launch booted com.liive.justmarriage --args -visual-screen talk-type
```

Visual states use fictional records and disabled service actions. Legacy pricing examples in these previews are not a participant offer.

## CI

Active GitHub Actions workflows are installed under `.github/workflows`:

- `native-static.yml` runs the native validator, Android Gradle wrapper check, Android `assembleDebug`, macOS XcodeGen generation, iOS `xcodebuild`, and `git diff --check` on PRs/pushes touching `native/**`.
- `android-appetize.yml` builds a debug APK, uploads it as an artifact, and uploads it to Appetize when `APPETIZE_API_TOKEN` is configured.
- `ios-appetize.yml` builds and packages an iOS simulator `.app`, uploads it as an artifact, and uploads it to Appetize when `APPETIZE_API_TOKEN` is configured.
- `native-visual-capture.yml` captures Appetize launch states for visual review. The PR #5 branch is excluded from automatic Android uploads and hosted captures. The iOS upload is manual.

Repository secrets:

- `APPETIZE_API_TOKEN` enables Appetize upload for both platforms.
- `APPETIZE_PUBLIC_KEY` updates an existing Android Appetize app.
- `APPETIZE_IOS_PUBLIC_KEY` updates an existing iOS Appetize app.

Repository variables:

- `APPETIZE_ANDROID_URL` lets `native-visual-capture.yml` capture the latest Android Appetize build on branch pushes.
- `APPETIZE_IOS_URL` lets `native-visual-capture.yml` capture the latest iOS Appetize build on branch pushes.

## Platform build requirements

- Android: JDK 17+, Android SDK 35, committed Gradle wrapper (`native/android/gradlew`).
- iOS: macOS + Xcode + XcodeGen.
