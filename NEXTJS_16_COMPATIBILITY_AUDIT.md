# Next.js 16 Compatibility Audit

**Audit date:** 2026-12-29  
**Repository:** `chaibiscuitthegoat/ai-faceless-studio`  
**Audited branch:** `main`  
**Current resolved framework:** Next.js 15.5.31  
**Runtime baseline:** Node.js 24 (already verified by CI)

## Executive finding

The application appears structurally suitable for a controlled Next.js 16 migration, but the dependency upgrade is **not yet approved**. The inspected App Router source does not use the removed synchronous Request APIs, custom Webpack configuration, middleware convention, or experimental PPR. However, the current `lint` script invokes `next lint`, which Next.js 16 removes. The web package has no ESLint dependency or ESLint configuration, so simply upgrading Next.js would leave the lint command broken and would not establish a replacement lint gate.

Do not change Next.js or React dependency versions until the lint toolchain and lockfile can be migrated together and the full CI suite passes.

## Repository findings

| Area | Finding | Assessment |
|---|---|---|
| App Router | `web/src/app/layout.tsx` and `web/src/app/page.tsx` | Compatible architecture |
| Request-time APIs | No `cookies()`, `headers()`, `draftMode()`, page `searchParams`, or route `params` usage found in inspected app source | No async Request API codemod currently indicated |
| Routing middleware | No `middleware.ts` or `middleware.js` found in inspected web tree | No middleware-to-proxy migration indicated |
| Webpack | `web/next.config.ts` contains only `reactStrictMode: true`; no custom webpack callback found | No known Turbopack config conflict |
| PPR / unstable APIs | No `experimental_ppr` or `unstable_` usage found in inspected app source | No corresponding removal migration indicated |
| Runtime | Node.js 24 is used by CI and both web Docker stages | Exceeds Next.js 16 minimum Node.js 20.9 |
| TypeScript | Lockfile resolves TypeScript 5.9.3 | Meets Next.js 16 minimum |
| React | Lockfile resolves React and React DOM 19.3.1 | Verify peer compatibility with exact Next.js 16 release |
| Lint command | `web/package.json` defines `"lint": "next lint"` | **Breaking change:** Next.js 16 removes `next lint` |
| Lint dependencies | No ESLint or `eslint-config-next` dependency and no ESLint config found in web package root | Establish and test supported lint setup |
| Client effects | Main app is a large Client Component with multiple effects and state updates | Review under newer React Hooks lint rules |

The lockfile resolves Next.js 15.5.31 even though `package.json` uses a compatible version range beginning at 15.1.0. Regenerate the lockfile using npm; do not hand-edit transitive dependency records.

## Next.js 16 changes relevant to this repository

1. **`next lint` is removed.** Replace it with a supported ESLint CLI setup (or deliberately selected alternative), add configuration and dependencies, and run lint separately. Next.js 16 builds do not automatically run lint.
2. **Turbopack becomes the default** for development and production builds. The inspected Next config has no custom Webpack callback. Verify the production build under the new default.
3. **Async Request APIs are mandatory.** Next.js 16 removes synchronous compatibility for `cookies`, `headers`, `draftMode`, route `params`, and page `searchParams`. None were found in inspected app source.
4. **Middleware is renamed to Proxy.** No middleware file was found in the inspected web tree.
5. **React Hooks lint rules become stricter** through the Next 16 ESLint configuration. Review effect-driven state updates and address genuine violations rather than globally suppressing rules.
6. **Node.js 20.9+ and TypeScript 5.1+** are required. Current Node 24 and TypeScript 5.9.3 meet these minimums.

## Required migration sequence

- [ ] Select and pin an exact supported Next.js 16.x release; review its release notes and security advisories at migration time.
- [ ] Add a supported ESLint CLI toolchain and flat configuration; replace `next lint` with the ESLint CLI.
- [ ] Add a CI lint job so lint is not silently skipped by `next build`.
- [ ] Review React Hooks lint output, especially effect-driven state updates; fix issues with behavior-preserving changes.
- [ ] Upgrade Next.js, React, React DOM and matching React type packages as a compatible set.
- [ ] Regenerate `web/package-lock.json` using npm in a package-manager environment. Never synthesize or manually edit the lockfile.
- [ ] Run `npm ci`, lint, TypeScript checks (if separately configured), and production build on Node 24.
- [ ] Run complete repository CI: API tests, web build, deployment configuration and all API/worker/web container builds.
- [ ] Smoke-test sign-in/out, dashboard navigation, Auto Studio job polling, asset previews, YouTube read-only connection status, and Plans & Usage in staging.
- [ ] Record final commit and workflow evidence in the readiness audit.

## Decision

**Compatibility assessment: promising, migration pending.** The source-level review did not find major routing/API or custom bundler blockers. The immediate blocker is the missing replacement lint toolchain and the need to regenerate the npm lockfile in a package-manager environment. Keep Next.js 15.5.31 until the controlled migration is completed and verified.

This audit is repository inspection only. It does not prove runtime compatibility, staging behavior, production availability, or live provider integrations.


## Follow-up tracking and baseline CI

- GitHub issue [#14 — Prepare the web lint toolchain before the Next.js 16 upgrade](https://github.com/chaibiscuitthegoat/ai-faceless-studio/issues/14) tracks the implementation acceptance criteria.
- The audit documentation commit `6b6bd3ef39b86d4a1c4cb2538af15eec424cd483` passed CI run #877. The subsequent documentation commit `39888f26be32743bc3e930bf7e66951168c51194` also passed CI run `52459334854` (run #878): API tests, web `npm ci` + production build, deployment configuration and API/worker/web container build all completed successfully.
- No dependency or lockfile edits were made during this follow-up. A package-manager execution environment is required to generate and verify a consistent npm lockfile; preserving the green baseline is safer than committing an untested dependency change.
