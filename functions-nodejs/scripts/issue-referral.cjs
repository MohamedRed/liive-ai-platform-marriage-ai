const { initializeApp } = require("firebase-admin/app");
const { getFirestore } = require("firebase-admin/firestore");
const { issueCampaign } = require("../lib/domains/users/referrals");

async function main() {
  const [projectId, base, channel, expiry] = process.argv.slice(2);
  if (!projectId || !base || !channel || !expiry || process.argv.length !== 6) {
    throw new Error("Expected project ID, Just Married base URL, channel and ISO expiry.");
  }
  const url = new URL(base);
  if (url.username || url.password || url.search || url.hash ||
      (url.protocol !== "https:" && !(process.env.FIRESTORE_EMULATOR_HOST &&
        url.protocol === "http:" && ["localhost", "127.0.0.1"].includes(url.hostname)))) {
    throw new Error("Supply the HTTPS app base URL without credentials, query or fragment.");
  }
  const db = getFirestore(initializeApp({ projectId }));
  try {
    const result = await issueCampaign(db, channel, new Date(expiry));
    url.pathname = url.pathname.replace(/\/$/, "") + "/auth/firebase/sign-up";
    url.hash = "ref=" + result.code;
    console.log(JSON.stringify({ campaignId: result.campaignId, link: url.href }));
  } finally {
    await db.terminate();
  }
}

main().catch(() => {
  console.error("Unable to issue link. Check project, base URL, channel, expiry and credentials.");
  process.exitCode = 1;
});
