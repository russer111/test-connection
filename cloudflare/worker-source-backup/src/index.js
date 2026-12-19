const DEFAULT_REPOSITORY = "russer111/test-connection";
const DEFAULT_SOURCE_REF = "foundation/modular-bot";
const DEFAULT_PRIVATE_SECRETS_OBJECT = "project/private-secrets.age";
const MAX_SOURCE_ARCHIVE_BYTES = 50 * 1024 * 1024;
const MAX_PRIVATE_ARCHIVE_BYTES = 10 * 1024 * 1024;

function sha256Hex(buffer) {
  return crypto.subtle.digest("SHA-256", buffer).then((digest) =>
    Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, "0")).join(""),
  );
}

function validateRepository(value) {
  if (!/^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/.test(value)) {
    throw new Error("GITHUB_REPOSITORY must be owner/repository");
  }
  return value;
}

async function createDailyBackup(controller, env) {
  if (!env.BACKUP_BUCKET) {
    throw new Error("Missing R2 binding BACKUP_BUCKET");
  }

  const repository = validateRepository(env.GITHUB_REPOSITORY || DEFAULT_REPOSITORY);
  const sourceRef = env.SOURCE_REF || DEFAULT_SOURCE_REF;
  const privateSecretsObject = env.PRIVATE_SECRETS_OBJECT || DEFAULT_PRIVATE_SECRETS_OBJECT;

  const commitsUrl = new URL(`https://api.github.com/repos/${repository}/commits`);
  commitsUrl.searchParams.set("sha", sourceRef);
  commitsUrl.searchParams.set("per_page", "1");

  const commitResponse = await fetch(commitsUrl, {
    headers: {
      Accept: "application/vnd.github+json",
      "User-Agent": "thorchain-cloudflare-r2-source-backup",
    },
  });
  if (!commitResponse.ok) {
    throw new Error(`GitHub commit lookup failed with HTTP ${commitResponse.status}`);
  }

  const commits = await commitResponse.json();
  const commitSha = commits?.[0]?.sha;
  if (typeof commitSha !== "string" || !/^[a-f0-9]{40}$/i.test(commitSha)) {
    throw new Error("GitHub did not return a valid source commit SHA");
  }

  const archiveUrl = `https://codeload.github.com/${repository}/tar.gz/${commitSha}`;
  const archiveResponse = await fetch(archiveUrl, {
    headers: { "User-Agent": "thorchain-cloudflare-r2-source-backup" },
  });
  if (!archiveResponse.ok) {
    throw new Error(`GitHub source archive download failed with HTTP ${archiveResponse.status}`);
  }

  const sourceArchive = await archiveResponse.arrayBuffer();
  if (sourceArchive.byteLength === 0 || sourceArchive.byteLength > MAX_SOURCE_ARCHIVE_BYTES) {
    throw new Error("Source archive is empty or exceeds the 50 MiB safety limit");
  }

  const createdUtc = new Date(controller.scheduledTime).toISOString();
  const day = createdUtc.slice(0, 10);
  const stamp = createdUtc.replace(/[:.]/g, "-");
  const prefix = `project/source/daily/${day}/${stamp}-${commitSha}`;
  const sourceArchiveKey = `${prefix}/source.tar.gz`;
  const sourceArchiveSha256 = await sha256Hex(sourceArchive);

  await env.BACKUP_BUCKET.put(sourceArchiveKey, sourceArchive, {
    httpMetadata: { contentType: "application/gzip" },
    customMetadata: {
      repository,
      sourceRef,
      commitSha,
      createdUtc,
      sha256: sourceArchiveSha256,
    },
  });

  let privateSecretsIncluded = false;
  let privateSecretsArchiveKey = null;
  let privateSecretsSha256 = null;
  const privateSecretsObjectValue = await env.BACKUP_BUCKET.get(privateSecretsObject);

  if (privateSecretsObjectValue) {
    const privateArchive = await privateSecretsObjectValue.arrayBuffer();
    if (privateArchive.byteLength === 0 || privateArchive.byteLength > MAX_PRIVATE_ARCHIVE_BYTES) {
      throw new Error("Private secrets archive is empty or exceeds the 10 MiB safety limit");
    }

    const ageHeader = new TextDecoder().decode(privateArchive.slice(0, 64));
    if (!ageHeader.startsWith("age-encryption.org/v1")) {
      throw new Error("Private secrets object is not an age-encrypted archive");
    }

    privateSecretsSha256 = await sha256Hex(privateArchive);
    privateSecretsArchiveKey = `${prefix}/private-secrets.age`;
    await env.BACKUP_BUCKET.put(privateSecretsArchiveKey, privateArchive, {
      httpMetadata: { contentType: "application/octet-stream" },
      customMetadata: {
        encrypted: "age",
        sha256: privateSecretsSha256,
        createdUtc,
      },
    });
    privateSecretsIncluded = true;
  }

  const manifest = {
    schemaVersion: 1,
    repository,
    sourceRef,
    commitSha,
    createdUtc,
    sourceArchiveKey,
    sourceArchiveBytes: sourceArchive.byteLength,
    sourceArchiveSha256,
    privateSecrets: {
      included: privateSecretsIncluded,
      sourceObject: privateSecretsObject,
      backupObject: privateSecretsArchiveKey,
      sha256: privateSecretsSha256,
      encryption: privateSecretsIncluded ? "age" : null,
    },
    note: "Source archive is a daily snapshot; it does not contain Git history. Private configuration is copied only as age-encrypted ciphertext.",
  };

  const manifestKey = `${prefix}/manifest.json`;
  await env.BACKUP_BUCKET.put(manifestKey, JSON.stringify(manifest, null, 2), {
    httpMetadata: { contentType: "application/json; charset=utf-8" },
    customMetadata: { commitSha, createdUtc },
  });

  console.log(
    JSON.stringify({
      status: "success",
      repository,
      sourceRef,
      commitSha,
      sourceArchiveKey,
      manifestKey,
      privateSecretsIncluded,
    }),
  );

  if (!privateSecretsIncluded) {
    console.warn("Source backup succeeded, but the private secrets archive is not configured in R2.");
  }
}

export default {
  async scheduled(controller, env) {
    await createDailyBackup(controller, env);
  },
};
