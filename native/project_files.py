"""Required project sources and the design handoff files they mirror."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WORKSPACE_ROOT = ROOT.parent
HANDOFF_ROOT = WORKSPACE_ROOT / "native_handoff"
ANDROID_DESIGN_FILES = ["Color.kt", "Components.kt", "Dimens.kt", "Shape.kt", "Theme.kt", "Type.kt"]
SHARED_MODULES = [
    "AlertCopy", "AccountCopy", "AccountRemoval", "AccountSetup", "Conversation", "ConversationCopy",
    "Introduction", "IntroductionCopy", "Participation", "ParticipationCopy", "PartnerPreferences",
    "PhoneAuth", "PhoneCopy", "PhonePolicy",
    "PreferenceCopy", "RemovalCopy", "SignupReferral", "VideoAccess", "VideoCopy", "SupervisedRoom",
    "VoiceAccess", "VoiceRoom", "WaliCopy", "WaliExchange",
]
SHARED_PANELS = ["AlertPanel", "PhonePanel", "VideoPanel", "ConversationPanel", "IntroductionPanel", "PreferencePanel", "RemovalPanel", "WaliExchangePanel"]
ANDROID_SCREEN_FILES = [
    *[name + ".kt" for name in SHARED_MODULES + SHARED_PANELS],
    "AccountScreen.kt",
    "ParticipationScreen.kt",
    "AnswerReview.kt",
    "AnswerReviewPanel.kt",
    "InterviewClient.kt",
    "ReviewCopy.kt",
    "ChatScreen.kt",
    "CounselorHomeScreen.kt",
    "MatchmakingScreen.kt",
    "Models.kt",
    "MembershipScreen.kt",
    "GuaranteeScreen.kt",
    "OnboardingScreen.kt",
    "ProfileQuestionnaireScreen.kt",
    "RootScreen.kt",
    "Services.kt",
    "SettingsScreen.kt",
    "VerifyScreen.kt",
    "VisualParityLaunch.kt",
    "WaliScreen.kt",
]
IOS_DESIGN_FILES = ["Components.swift", "JMColor.swift", "JMFont.swift", "JMTheme.swift"]
IOS_SCREEN_FILES = [
    *[name + ".swift" for name in SHARED_PANELS],
    "AccountView.swift",
    "ParticipationView.swift",
    "AnswerReviewPanel.swift",
    "ChatView.swift",
    "CounselorHomeView.swift",
    "JMModels.swift",
    "MembershipView.swift",
    "GuaranteeView.swift",
    "MatchmakingView.swift",
    "OnboardingView.swift",
    "ProfileQuestionnaireView.swift",
    "RootView.swift",
    "SettingsView.swift",
    "VerifyView.swift",
    "VisualParityLaunch.swift",
    "WaliView.swift",
]

IOS_REVIEW_FILES = [name + ".swift" for name in SHARED_MODULES] + ["AnswerReview.swift", "InterviewClient.swift", "ReviewCopy.swift"]

REQUIRED = [
    ROOT / "android/app/src/ReferralManifest.xml",
    ROOT / "android/app/src/PreviewManifest.xml",
    ROOT / "android/app/src/main/res/xml/data_extraction_rules.xml",
    ROOT / "tests/check_android_launch.py",
    ROOT / "scripts/check-visual-launch.sh",
    ROOT / "tests/VisualLaunchTest.swift",
    ROOT / "ios/Referral.entitlements",
    ROOT / "tests/PhoneTest.kt",
    ROOT / "tests/PhoneTest.swift",
    ROOT / "tests/VideoTest.swift",
    ROOT / "tests/VideoTest.kt",
    ROOT / "tests/ReferralTest.swift",
    ROOT / "tests/ReferralTest.kt",
    *[ROOT / "ios/JustMarriage" / name for name in IOS_REVIEW_FILES],
    *[HANDOFF_ROOT / "ios" / name for name in IOS_REVIEW_FILES],
    ROOT / "README.md",
    ROOT / "docs/SERVICE_CONTRACTS.md",
    ROOT / "scripts/run-native-ci-locally.sh",
    ROOT / "scripts/upload-android-to-appetize.sh",
    ROOT / "VISUAL_PARITY.md",
    ROOT / "android/.gitignore",
    ROOT / "android/README.md",
    ROOT / "android/gradlew",
    ROOT / "android/gradlew.bat",
    ROOT / "android/gradle/wrapper/gradle-wrapper.jar",
    ROOT / "android/gradle/wrapper/gradle-wrapper.properties",
    ROOT / "android/settings.gradle.kts",
    ROOT / "android/build.gradle.kts",
    ROOT / "android/app/build.gradle.kts",
    ROOT / "android/app/src/main/AndroidManifest.xml",
    ROOT / "android/app/src/main/java/com/justmarriage/app/MainActivity.kt",
    ROOT / "android/app/src/main/res/values/strings.xml",
    ROOT / "android/app/src/main/res/values/styles.xml",
    ROOT / "android/app/src/main/res/values/colors.xml",
    ROOT / "android/app/src/main/res/drawable/ic_launcher_foreground.xml",
    ROOT / "android/app/src/main/res/mipmap-anydpi-v26/ic_launcher.xml",
    ROOT / "android/app/src/main/res/mipmap-anydpi-v26/ic_launcher_round.xml",
    ROOT / "android/app/src/main/res/font/anton_regular.ttf",
    ROOT / "android/app/src/main/res/font/public_sans.ttf",
    ROOT / "ios/README.md",
    ROOT / "ios/project.yml",
    ROOT / "ios/JustMarriage/JustMarriageApp.swift",
    ROOT / "ios/JustMarriage/Info.plist",
    ROOT / "ios/JustMarriage/Services.swift",
    ROOT / "ios/JustMarriage/Assets.xcassets/AppIcon.appiconset/Contents.json",
    ROOT / "ios/JustMarriage/Assets.xcassets/AppIcon.appiconset/Icon-App-1024x1024@1x.png",
    ROOT / "ios/JustMarriage/Resources/Fonts/Anton-Regular.ttf",
    ROOT / "ios/JustMarriage/Resources/Fonts/PublicSans[wght].ttf",
    ROOT / "fonts/licenses/anton-OFL.txt",
    ROOT / "fonts/licenses/public-sans-OFL.txt",
    *[
        ROOT / "android/app/src/main/java/com/justmarriage/design" / name
        for name in ANDROID_DESIGN_FILES
    ],
    *[
        ROOT / "android/app/src/main/java/com/justmarriage/app" / name
        for name in ANDROID_SCREEN_FILES
    ],
    *[ROOT / "ios/JustMarriage/Design" / name for name in IOS_DESIGN_FILES],
    *[ROOT / "ios/JustMarriage/Screens" / name for name in IOS_SCREEN_FILES],
    *[HANDOFF_ROOT / "android" / name for name in ANDROID_DESIGN_FILES],
    *[HANDOFF_ROOT / "android/screens" / name for name in ANDROID_SCREEN_FILES],
    *[HANDOFF_ROOT / "ios" / name for name in IOS_DESIGN_FILES],
    HANDOFF_ROOT / "ios/Services.swift",
    *[HANDOFF_ROOT / "ios/screens" / name for name in IOS_SCREEN_FILES],
]

mirror_pairs = [
    *[(ROOT / "ios/JustMarriage" / name, HANDOFF_ROOT / "ios" / name) for name in IOS_REVIEW_FILES],
    *[
        (
            ROOT / "android/app/src/main/java/com/justmarriage/design" / name,
            HANDOFF_ROOT / "android" / name,
        )
        for name in ANDROID_DESIGN_FILES
    ],
    *[
        (
            ROOT / "android/app/src/main/java/com/justmarriage/app" / name,
            HANDOFF_ROOT / "android/screens" / name,
        )
        for name in ANDROID_SCREEN_FILES
    ],
    *[
        (
            ROOT / "ios/JustMarriage/Design" / name,
            HANDOFF_ROOT / "ios" / name,
        )
        for name in IOS_DESIGN_FILES
    ],
    (ROOT / "ios/JustMarriage/Services.swift", HANDOFF_ROOT / "ios/Services.swift"),
    *[
        (
            ROOT / "ios/JustMarriage/Screens" / name,
            HANDOFF_ROOT / "ios/screens" / name,
        )
        for name in IOS_SCREEN_FILES
    ],
]
