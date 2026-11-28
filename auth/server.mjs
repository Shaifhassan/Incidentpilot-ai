import { serve } from "@hono/node-server";
import { Hono } from "hono";
import { betterAuth } from "better-auth";
import { getMigrations } from "better-auth/db";
import { jwt } from "better-auth/plugins";
import pg from "pg";

const env = (name, fallback) => process.env[name]?.trim() || fallback;
const required = (name) => {
  const value = env(name);
  if (!value) throw new Error(`Missing environment variable: ${name}`);
  return value;
};

const publicOrigin = env("BETTER_AUTH_URL", "http://localhost:3000");
const port = Number(env("PORT", "3001"));
const basePath = env("AUTH_BASE_PATH", "/api/auth");
const schema = env("AUTH_DB_SCHEMA", "auth");
const connectionString = required("AUTH_DATABASE_URL");

// Keep auth tables in their own schema, away from the backend's application tables.
const bootstrap = new pg.Client({ connectionString });
await bootstrap.connect();
await bootstrap.query(`CREATE SCHEMA IF NOT EXISTS "${schema}"`);
await bootstrap.end();
const pool = new pg.Pool({ connectionString, options: `-c search_path="${schema}"` });

const socialProviders = {};
if (env("GOOGLE_CLIENT_ID") && env("GOOGLE_CLIENT_SECRET")) {
  socialProviders.google = { clientId: env("GOOGLE_CLIENT_ID"), clientSecret: env("GOOGLE_CLIENT_SECRET") };
}
if (env("GITHUB_CLIENT_ID") && env("GITHUB_CLIENT_SECRET")) {
  socialProviders.github = {
    clientId: env("GITHUB_CLIENT_ID"),
    clientSecret: env("GITHUB_CLIENT_SECRET"),
    scope: ["user:email"],
  };
}
if (!Object.keys(socialProviders).length) {
  console.warn("No Google/GitHub credentials set: social sign-in is disabled. See frontend/docs/AUTH_CREDENTIAL_SETUP.md.");
}

export const auth = betterAuth({
  baseURL: publicOrigin,
  basePath,
  secret: required("BETTER_AUTH_SECRET"),
  trustedOrigins: [publicOrigin],
  database: pool,
  socialProviders,
  // Local testing only; the frontend UI uses social sign-in.
  emailAndPassword: { enabled: env("AUTH_ENABLE_EMAIL_PASSWORD", "false") === "true" },
  plugins: [jwt({ jwt: { issuer: publicOrigin, audience: publicOrigin } })],
});

const { runMigrations } = await getMigrations(auth.options);
await runMigrations();

const app = new Hono();
app.get("/healthz", (c) => c.text("ok"));
app.on(["GET", "POST"], `${basePath}/*`, (c) => auth.handler(c.req.raw));

serve({ fetch: app.fetch, port, hostname: "0.0.0.0" }, () =>
  console.log(`Better Auth listening on :${port} (public origin ${publicOrigin})`),
);
