import fs from "node:fs";
import http from "node:http";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { ConsoleLog, TwaGenerator, TwaManifest } from "@bubblewrap/core";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ICONS_DIR = path.resolve(__dirname, "..", "frontend", "icons");
const FRONTEND_DIR = path.resolve(__dirname, "..", "frontend");
const MANIFEST_PATH = path.join(__dirname, "twa-manifest.json");
const PROJECT_DIR = path.join(__dirname, "twa-project");

function parseArgs(argv) {
  const args = {};
  for (let i = 0; i < argv.length; i++) {
    const k = argv[i];
    if (k.startsWith("--")) {
      const next = argv[i + 1];
      if (!next || next.startsWith("--")) {
        args[k.slice(2)] = true;
      } else {
        args[k.slice(2)] = next;
        i++;
      }
    }
  }
  return args;
}

function startAssetServer() {
  return new Promise((resolve, reject) => {
    const server = http.createServer((req, res) => {
      const clean = path.basename((req.url || "").split("?")[0]);
      if (clean === "manifest.webmanifest") {
        const mf = path.join(FRONTEND_DIR, "manifest.webmanifest");
        res.writeHead(200, { "Content-Type": "application/manifest+json" });
        fs.createReadStream(mf).pipe(res);
        return;
      }
      const full = path.join(ICONS_DIR, clean);
      if (!fs.existsSync(full)) {
        res.writeHead(404);
        res.end("Not found");
        return;
      }
      res.writeHead(200, { "Content-Type": "image/png" });
      fs.createReadStream(full).pipe(res);
    });
    server.on("error", reject);
    server.listen(0, "127.0.0.1", () => {
      const addr = server.address();
      resolve({ server, port: addr.port });
    });
  });
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  let prev = {};
  if (fs.existsSync(MANIFEST_PATH)) {
    prev = JSON.parse(fs.readFileSync(MANIFEST_PATH, "utf8"));
  }

  const host = (args.host || prev.host || "").replace(/^https?:\/\//i, "").replace(/\/.*$/, "").trim();
  if (!host) {
    throw new Error("Falta --host (ejemplo: --host 203.0.113.10.nip.io)");
  }

  const packageId = args["package-id"] || prev.packageId || "ar.com.monittour.central";
  const versionCode = Number(args["version-code"] || prev.appVersionCode || 1);
  const versionName = String(args["version-name"] || prev.appVersionName || `1.0.${versionCode - 1}`);
  const keystorePath = path.resolve(__dirname, args.keystore || prev.signingKey?.path || "monit-tour-release.jks");
  const keyAlias = args.alias || prev.signingKey?.alias || "monittour";
  const sha256 = (args.sha256 || "").trim().toUpperCase();

  const { server, port } = await startAssetServer();
  try {
    const baseManifest = {
      packageId,
      host,
      name: "Monit Tour — Central Operativa",
      launcherName: "Monit Tour",
      display: "standalone",
      themeColor: "#0B1220",
      themeColorDark: "#0B1220",
      navigationColor: "#0B1220",
      navigationColorDark: "#0B1220",
      navigationDividerColor: "#0B1220",
      navigationDividerColorDark: "#0B1220",
      backgroundColor: "#0B1220",
      enableNotifications: true,
      startUrl: `/?app=android&v=${versionCode}`,
      iconUrl: `http://127.0.0.1:${port}/icon-512.png`,
      maskableIconUrl: `http://127.0.0.1:${port}/maskable-512.png`,
      splashScreenFadeOutDuration: 300,
      signingKey: {
        path: keystorePath,
        alias: keyAlias,
      },
      appVersionName: versionName,
      appVersionCode: versionCode,
      shortcuts: [],
      generatorApp: "monit-tour-builder",
      webManifestUrl: `http://127.0.0.1:${port}/manifest.webmanifest`,
      fallbackType: "webview",
      features: {},
      alphaDependencies: { enabled: false },
      enableSiteSettingsShortcut: true,
      isChromeOSOnly: false,
      isMetaQuest: false,
      fullScopeUrl: `https://${host}/`,
      minSdkVersion: 24,
      orientation: "portrait",
      fingerprints: sha256 ? [{ name: "release", value: sha256 }] : (prev.fingerprints || []),
      additionalTrustedOrigins: [],
      retainedBundles: [],
    };

    const twaManifest = new TwaManifest(baseManifest);
    const err = twaManifest.validate();
    if (err) {
      throw new Error(`TwaManifest inválido: ${err}`);
    }

    fs.rmSync(PROJECT_DIR, { recursive: true, force: true });
    fs.mkdirSync(PROJECT_DIR, { recursive: true });

    const log = new ConsoleLog("twa-generator");
    const generator = new TwaGenerator();
    await generator.createTwaProject(PROJECT_DIR, twaManifest, log);

    // Guardamos el twa-manifest.json apuntando a los íconos públicos definitivos (sin el puerto efímero)
    const persisted = {
      ...baseManifest,
      iconUrl: `https://${host}/icons/icon-512.png`,
      maskableIconUrl: `https://${host}/icons/maskable-512.png`,
      webManifestUrl: `https://${host}/manifest.webmanifest`,
      signingKey: {
        path: "./monit-tour-release.jks",
        alias: keyAlias,
      },
    };
    fs.writeFileSync(MANIFEST_PATH, JSON.stringify(persisted, null, 2) + "\n", "utf8");
    console.log(`Proyecto TWA generado en ${PROJECT_DIR} (host=${host}, v${versionName} / code=${versionCode})`);
  } finally {
    server.closeAllConnections?.();
    server.close();
  }
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
