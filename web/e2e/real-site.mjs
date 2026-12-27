import { existsSync } from "node:fs";
import { homedir } from "node:os";
import { join, resolve } from "node:path";

const dir = resolve(process.env.LANDFALL_HOSTED_DIR ?? join(homedir(), "Data/landfall-derived/hosted"), "site");
/** Folder of the built results site, or null: CI and a fresh clone do not have it. */
export const REAL_SITE = existsSync(join(dir, "index.html")) ? dir : null;
